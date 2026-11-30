import logging
import re
from urllib.parse import quote

from browser.v3.sync_proxy import browser_proxy as browser
from memory import recall, remember
from sites.media_platforms import get_platform_adapter, PLATFORM_REGISTRY

logger = logging.getLogger(__name__)


# Keywords for inferring platform when none is specified
_MUSIC_KEYWORDS = {
    "song", "songs", "music", "track", "tracks", "album", "soundtrack",
    "lo-fi", "lofi", "beats", "audio", "remix", "single", "playlist"
}
_VIDEO_KEYWORDS = {
    "video", "videos", "trailer", "trailers", "teaser", "tutorial",
    "lecture", "episode", "clip", "clips", "movie", "show",
    "scene", "gameplay", "review"
}
_PODCAST_KEYWORDS = {
    "podcast", "podcasts", "episode", "ted talk", "interview"
}


class MediaController:
    """
    Generic, platform-agnostic MediaController for Vyom.
    Coordinates platform detection, searching, result selection, ad-skipping,
    player initialization, play triggering, verification, and exact error reporting.
    """

    def __init__(self, browser_instance=None):
        self.browser = browser_instance or browser

    def detect_platform(self, query="", target_app=""):
        """
        Detect platform based on explicit target_app, query tokens, or media type heuristic.
        """
        # Explicit target app check
        if target_app:
            normalized_app = str(target_app).lower().strip()
            if normalized_app in PLATFORM_REGISTRY:
                return normalized_app

        # Extract "on <platform>" from query
        query_str = str(query or "")
        match = re.search(
            r"\s+on\s+(youtube|spotify|netflix|prime video|prime|disney\+?|disney|jiohotstar|hotstar)\s*$",
            query_str,
            flags=re.IGNORECASE,
        )

        if match:
            raw_platform = match.group(1).lower().replace(" ", "").replace("+", "")
            if raw_platform in {"primevideo", "prime"}:
                return "primevideo"
            if raw_platform in {"disney", "disneyplus"}:
                return "disney"
            if raw_platform in {"jiohotstar", "hotstar"}:
                return "jiohotstar"
            if raw_platform in PLATFORM_REGISTRY:
                return raw_platform

        # Context fallback if active site matches a supported platform
        current_site = recall("current_site") or ""
        if current_site and current_site in PLATFORM_REGISTRY and current_site != "generic":
            return current_site

        # Heuristic media category detection from query terms
        clean_query = query_str.lower()
        words = set(clean_query.split())

        if words & _VIDEO_KEYWORDS:
            return "youtube"

        if words & (_MUSIC_KEYWORDS | _PODCAST_KEYWORDS):
            return "spotify"

        # Default for general queries (e.g. "Play Believer"): prefer Spotify first (falls back to YouTube if unavailable)
        return "spotify"

    def clean_query(self, query, platform):
        """Strip 'on <platform>' from user query if present."""
        query_str = str(query or "").strip()
        pattern = r"\s+on\s+(youtube|spotify|netflix|prime video|prime|disney\+?|disney|jiohotstar|hotstar)\s*$"
        return re.sub(pattern, "", query_str, flags=re.IGNORECASE).strip()

    def log_pipeline_step(self, label, value):
        """Format step logging strictly as required."""
        msg = f"{label}:\n{value}\n\n↓"
        try:
            print(msg)
        except UnicodeEncodeError:
            print(f"{label}:\n{value}\n\nv")
        logger.info(f"[MediaController] {label}: {value}")

    def _stage_failure(self, stage, message, platform, cause=None):
        """Return one consistent, stage-aware failure response."""
        detail = f"{message} ({cause})" if cause else message
        self.log_pipeline_step("Failure", f"Stage: {stage}\n{detail}")
        return {
            "success": False,
            "message": message,
            "platform": platform.display_name,
            "stage": stage,
            "action": "play",
        }

    def play_media(self, query, target_app=""):
        """
        Full universal Play Media execution pipeline.
        """
        raw_query = str(query or "").strip()
        if not raw_query:
            return {
                "success": False,
                "message": "A media query is required to play.",
                "action": "play",
            }

        # Step 1: Detect platform
        platform_key = self.detect_platform(raw_query, target_app)
        adapter = get_platform_adapter(platform_key)
        cleaned_query = self.clean_query(raw_query, platform_key)

        self.log_pipeline_step("Planner", f'Play "{cleaned_query}"')
        self.log_pipeline_step("Platform", adapter.display_name)

        # Stage 1: Launch browser.  launch_browser also establishes a
        # Playwright session; it must never silently leave us with a normal
        # browser process that the remaining stages cannot control.
        self.log_pipeline_step("Connect to browser", "Connecting to the existing Chrome session")
        try:
            self.browser.launch_browser(recall("current_browser") or "chrome")
        except Exception as error:
            # Connection failures stop the pipeline before any
            # search, result scraping, clicking, or playback is attempted.
            return self._stage_failure(
                "connect",
                "Could not connect to the browser.",
                adapter,
                cause=error,
            )

        self.log_pipeline_step("Connect to browser", "Browser control established")

        # Stage 3: Navigate
        search_url = adapter.build_search_url(cleaned_query)
        try:
            self.browser.set_current_site(adapter.name)
            self.browser.open_url(search_url)
            remember("last_search", cleaned_query)
        except Exception as error:
            return self._stage_failure(
                "navigate",
                "Could not navigate to search results.",
                adapter,
                cause=error,
            )

        self.log_pipeline_step("Navigate", f"Navigated to search for {cleaned_query}")

        # Stage 4: Wait for page.  Keep this separate from result scraping so
        # a page/control failure cannot be represented as an empty result set.
        try:
            wait_page = getattr(self.browser, "wait_page", None)
            if callable(wait_page):
                wait_page(timeout=15000)
            else:
                wait_loaded = getattr(self.browser, "wait_until_loaded", None)
                if callable(wait_loaded):
                    wait_loaded(timeout=15000)
        except Exception as error:
            return self._stage_failure(
                "wait_page",
                "Could not wait for the page.",
                adapter,
                cause=error,
            )

        self.log_pipeline_step("Wait for page", "Search page is ready")

        # Stage 5: Read results and select best playable item (#1 -> #2 -> #3)
        try:
            candidate_results = self.read_results(adapter, limit=10)
        except Exception as error:
            return self._stage_failure(
                "read_results",
                "Could not read search results.",
                adapter,
                cause=error,
            )

        self.log_pipeline_step("Read results", f"Found {len(candidate_results)} results")

        if not candidate_results:
            # Fallback if Spotify search produced no results, try YouTube
            if adapter.name == "spotify" and not target_app:
                logger.info("Spotify produced no results; falling back to YouTube.")
                return self.play_media(cleaned_query, target_app="youtube")

            self.log_pipeline_step("Failure", "No search results found.")
            return {
                "success": False,
                "message": "No search results found.",
                "platform": adapter.display_name,
                "action": "play",
            }

        attempted_indices = set()
        chosen_result = None
        play_failure_reason = None

        # Existing-browser playback is deliberately single-shot.  Opening a
        # second result after a verification problem can start multiple videos
        # in the user's real Chrome session and hides the original failure.
        while len(attempted_indices) < min(1, len(candidate_results)):
            candidate, idx = self.choose_best_result(adapter, candidate_results, attempted_indices)
            if not candidate:
                break

            attempted_indices.add(idx)
            self.log_pipeline_step("Selected result", f"Selected result #{idx + 1}")

            # Stage 6: Click/open chosen result
            self.log_pipeline_step("Click result", f"Opening '{candidate.get('title', 'media')}'")
            open_ok, open_err = self.open_result(adapter, candidate)

            if not open_ok:
                play_failure_reason = open_err or "Failed to open result."
                if not self._browser_control_available():
                    return self._stage_failure(
                        "connect",
                        "Could not connect to the browser.",
                        adapter,
                        cause=open_err,
                    )
                continue

            # Stage 7: Wait for player & check blockers
            self.log_pipeline_step("Wait for player", "Checking media player state")
            try:
                blocker = adapter.check_page_blockers(self.browser.page)
            except Exception as error:
                return self._stage_failure(
                    "wait_page",
                    "Could not wait for the page.",
                    adapter,
                    cause=error,
                )
            if blocker:
                play_failure_reason = blocker
                continue

            player_ready = self.wait_for_player(adapter)
            if not player_ready:
                blocker_check = adapter.check_page_blockers(self.browser.page)
                play_failure_reason = blocker_check or "Playback button not found."
                # Go back to results to avoid opening multiple video pages in sequence
                try:
                    if hasattr(self.browser, "go_back"):
                        self.browser.go_back()
                except Exception:
                    pass
                continue

            self.log_pipeline_step("Player ready", "Player container loaded")

            # Stage 8: Play media
            self.log_pipeline_step("Play media", "Starting playback")
            try:
                self.press_play(adapter)
            except Exception as error:
                return self._stage_failure(
                    "play_media",
                    "Could not play media.",
                    adapter,
                    cause=error,
                )

            try:
                is_playing = self.verify_playing(adapter)
            except Exception as error:
                return self._stage_failure(
                    "play_media",
                    "Could not play media.",
                    adapter,
                    cause=error,
                )

            if is_playing:
                self.log_pipeline_step("Playback started", "Verified active playback")
                chosen_result = candidate
                break
            else:
                blocker_check = adapter.check_page_blockers(self.browser.page)
                play_failure_reason = blocker_check or "Playback button not found."
                # Return to search results before trying the next video
                try:
                    if hasattr(self.browser, "go_back"):
                        self.browser.go_back()
                except Exception:
                    pass

        if not chosen_result:
            # If Spotify fails on playback/blockers and platform wasn't explicit, try YouTube
            if adapter.name == "spotify" and not target_app:
                logger.info("Spotify playback failed; falling back to YouTube.")
                return self.play_media(cleaned_query, target_app="youtube")

            reason = play_failure_reason or "Playback button not found."
            return {
                "success": False,
                "message": reason,
                "platform": adapter.display_name,
                "action": "play",
            }

        title = chosen_result.get("title") or cleaned_query
        remember("current_video", title)
        remember("current_song", title)
        remember("last_played", title)

        success_msg = f"Playing {title} on {adapter.display_name}."
        return {
            "success": True,
            "message": success_msg,
            "title": title,
            "url": chosen_result.get("url", ""),
            "platform": adapter.display_name,
            "site": adapter.name,
            "query": cleaned_query,
            "action": "play",
        }

    def _browser_control_available(self):
        """Check whether the active browser/page is still controllable."""
        page = getattr(self.browser, "page", None)
        if page is None:
            return False

        try:
            # Test doubles and some browser wrappers return a truthy proxy
            # rather than a real bool here.  Only an explicit True means the
            # page is closed.
            if page.is_closed() is True:
                return False
        except (AttributeError, TypeError):
            pass

        connected_browser = getattr(self.browser, "browser", None)
        if connected_browser is not None:
            try:
                return bool(connected_browser.is_connected())
            except (AttributeError, TypeError):
                pass

        return True

    def read_results(self, adapter, limit=10):
        """Scrape candidate items from current search page."""
        results = []
        selectors = adapter.get_result_selectors()

        selector_errors = []

        for selector in selectors:
            try:
                self.browser.wait_element(selector, timeout=8000)
                locator = self.browser.find_all(selector)
                count = locator.count()

                for index in range(min(count, limit)):
                    item = locator.nth(index)
                    raw_title = item.get_attribute("title") or item.inner_text() or ""
                    raw_href = item.get_attribute("href") or ""
                    raw_text = item.inner_text() or ""

                    title = str(raw_title).strip()
                    href = str(raw_href).strip()
                    text_content = str(raw_text).strip()

                    if href and href.startswith("/"):
                        href = f"{adapter.base_url}{href}"

                    if adapter.is_ad_or_promoted(title, href, text_content):
                        continue

                    if adapter.is_unavailable(title, href, text_content):
                        continue

                    if title or href:
                        results.append({
                            "title": title,
                            "url": href,
                            "index": index,
                        })

                if results:
                    break
            except Exception as error:
                selector_errors.append(error)
                logger.debug(f"Selector {selector} read failed: {error}")

        if selector_errors and not self._browser_control_available():
            raise RuntimeError("Browser control was lost while reading results.")

        return results

    def choose_best_result(self, adapter, results, attempted_indices):
        """
        Choose the best playable result (prefer #0, then #1, then #2).
        """
        for i, res in enumerate(results):
            if i in attempted_indices:
                continue
            return res, i
        return None, -1

    def open_result(self, adapter, result):
        """Navigate to or click the selected result."""
        url = result.get("url")
        if url:
            try:
                self.browser.open_url(url)
                return True, None
            except Exception as error:
                return False, f"Failed to open URL: {error}"
        return False, "No valid link to open."

    def wait_for_player(self, adapter):
        """Wait until media player container or play button is present."""
        player_selector = adapter.get_player_selector()
        play_btn_selector = adapter.get_play_button_selector()

        for sel in [player_selector, play_btn_selector]:
            try:
                self.browser.wait_element(sel, timeout=7000)
                
                # Specifically wait for HTML5 video on YouTube
                if adapter.name == "youtube":
                    try:
                        self.browser.wait_element("video.html5-main-video", timeout=5000)
                    except Exception:
                        pass
                
                return True
            except Exception:
                continue
        return False

    def press_play(self, adapter):
        """Trigger play action on page."""
        return adapter.press_play(self.browser)

    def verify_playing(self, adapter):
        """Verify active media playback state."""
        return adapter.verify_playing(self.browser)


media_controller = MediaController()
