import re
from urllib.parse import quote


class BaseMediaPlatform:
    name = "generic"
    display_name = "Browser"
    base_url = "https://www.google.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://www.google.com/search?q={encoded}"

    def get_result_selectors(self):
        return ["div.g a[href^='http']", "a[href^='http']"]

    def is_ad_or_promoted(self, title, href, text_content=""):
        combined = f"{title} {text_content}".lower()
        if any(token in combined for token in ["sponsored", "promoted", "ad\n", " ad ", "[ad]"]):
            return True
        if "googleadservices" in href or "/aclk?" in href:
            return True
        return False

    def is_unavailable(self, title, href, text_content=""):
        combined = f"{title} {text_content}".lower()
        if any(token in combined for token in ["[deleted video]", "[private video]", "unavailable"]):
            return True
        return False

    def check_page_blockers(self, page):
        """
        Inspect current page DOM for login barriers, age restrictions, or unavailable notices.
        Returns error reason string if blocked, else None.
        """
        try:
            content = page.content().lower()
            if "login required" in content or "sign in to continue" in content:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return "video, audio, .media-player"

    def get_play_button_selector(self):
        return "button[aria-label*='Play'], button[title*='Play'], .play-button"

    def press_play(self, browser_controller):
        selector = self.get_play_button_selector()
        try:
            browser_controller.click(selector, timeout=5000)
            return True
        except Exception:
            try:
                browser_controller.press("Space")
                return True
            except Exception:
                return False

    def verify_playing(self, browser_controller):
        try:
            page = browser_controller.page
            if not page or page.is_closed():
                return False
            # Check HTML5 media elements state
            is_playing = page.evaluate("""() => {
                const media = document.querySelector('video, audio');
                if (media) {
                    return !media.paused && media.currentTime > 0;
                }
                return false;
            }""")
            if is_playing:
                return True
        except Exception:
            pass
        return False


class YouTubePlatform(BaseMediaPlatform):
    name = "youtube"
    display_name = "YouTube"
    base_url = "https://www.youtube.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://www.youtube.com/results?search_query={encoded}"

    def get_result_selectors(self):
        return [
            "ytd-video-renderer a#video-title",
            "a#video-title",
            "a[href*='/watch?v=']",
        ]

    def is_ad_or_promoted(self, title, href, text_content=""):
        combined = f"{title} {text_content}".lower()
        if any(token in combined for token in ["sponsored", "promoted", "ad\n", " ad ", "[ad]"]):
            return True
        if "/pagead/" in href or "googleadservices" in href:
            return True
        return False

    def is_unavailable(self, title, href, text_content=""):
        combined = f"{title} {text_content}".lower()
        if any(token in combined for token in ["[deleted video]", "[private video]", "unavailable"]):
            return True
        return False

    def check_page_blockers(self, page):
        try:
            content = page.content().lower()
            url = page.url.lower()
            if "sign in to confirm your age" in content or "age-restricted" in content:
                return "Age restricted."
            if "this video is unavailable" in content or "video unavailable" in content or "private video" in content:
                return "Video unavailable."
            if "sign in to continue" in content and "accounts.google.com" in url:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return "div#player-container, video.html5-main-video, #ytd-player"

    def get_play_button_selector(self):
        return "button.ytp-play-button"

    def press_play(self, browser_controller):
        try:
            page = browser_controller.page
            if page and not page.is_closed():
                # Check if already playing
                playing = page.evaluate("""() => {
                    const video = document.querySelector('video');
                    return video && !video.paused && video.currentTime > 0;
                }""")
                if playing:
                    return True
            browser_controller.press("k")
            return True
        except Exception:
            return super().press_play(browser_controller)

    def verify_playing(self, browser_controller):
        try:
            page = browser_controller.page
            if not page or page.is_closed():
                return False
            result = page.evaluate("""() => {
                const video = document.querySelector('video');
                if (video) {
                    return (!video.paused && video.readyState >= 2) || video.currentTime > 0;
                }
                const btn = document.querySelector('.ytp-play-button');
                if (btn && btn.getAttribute('data-title-no-tooltip')) {
                    return btn.getAttribute('data-title-no-tooltip').toLowerCase().includes('pause');
                }
                return false;
            }""")
            return bool(result)
        except Exception:
            return False


class SpotifyPlatform(BaseMediaPlatform):
    name = "spotify"
    display_name = "Spotify"
    base_url = "https://open.spotify.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://open.spotify.com/search/{encoded}"

    def get_result_selectors(self):
        return [
            "[data-testid='search-track-result-item']",
            "[data-testid='top-result-card']",
            "[data-testid='tracklist-row']",
            "a[href*='/track/']",
            "a[href*='/album/']",
            "a[href*='/playlist/']",
        ]

    def is_ad_or_promoted(self, title, href, text_content=""):
        combined = f"{title} {text_content}".lower()
        return "sponsored" in combined or "promoted" in combined

    def check_page_blockers(self, page):
        try:
            content = page.content().lower()
            url = page.url.lower()
            if "log in to spotify" in content or "accounts.spotify.com/login" in url:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return "[data-testid='now-playing-widget'], [data-testid='player-controls']"

    def get_play_button_selector(self):
        return "button[data-testid='play-button'], button[aria-label*='Play']"

    def press_play(self, browser_controller):
        try:
            browser_controller.click(self.get_play_button_selector(), timeout=8000)
            return True
        except Exception:
            return super().press_play(browser_controller)

    def verify_playing(self, browser_controller):
        try:
            page = browser_controller.page
            if not page or page.is_closed():
                return False
            result = page.evaluate("""() => {
                const pauseBtn = document.querySelector("button[data-testid='control-button-pause'], button[aria-label*='Pause']");
                if (pauseBtn) return true;
                const media = document.querySelector('audio, video');
                if (media) return !media.paused;
                return false;
            }""")
            return bool(result)
        except Exception:
            return False


class NetflixPlatform(BaseMediaPlatform):
    name = "netflix"
    display_name = "Netflix"
    base_url = "https://www.netflix.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://www.netflix.com/search?q={encoded}"

    def get_result_selectors(self):
        return [
            ".title-card a",
            "a[href*='/watch/']",
            "a[href*='/title/']",
        ]

    def check_page_blockers(self, page):
        try:
            content = page.content().lower()
            url = page.url.lower()
            if "netflix.com/login" in url or "sign in" in content or "join now" in content:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return ".netflix-sans-font-loaded, .watch-video, video"

    def get_play_button_selector(self):
        return "button.hasLabel[aria-label*='Play'], a[href*='/watch/']"


class PrimeVideoPlatform(BaseMediaPlatform):
    name = "primevideo"
    display_name = "Prime Video"
    base_url = "https://www.primevideo.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://www.primevideo.com/search/ref=atv_sr_sug?phrase={encoded}"

    def get_result_selectors(self):
        return [
            "a[href*='/detail/']",
            "a[href*='/gp/video/detail/']",
            ".av-grid-item a",
        ]

    def check_page_blockers(self, page):
        try:
            content = page.content().lower()
            url = page.url.lower()
            if "/ap/signin" in url or "sign in to watch" in content:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return ".dv-player-container, video"

    def get_play_button_selector(self):
        return "a[href*='/watch/'], button[aria-label*='Play'], .pv-play-button"


class DisneyPlusPlatform(BaseMediaPlatform):
    name = "disney"
    display_name = "Disney+"
    base_url = "https://www.disneyplus.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://www.disneyplus.com/search?q={encoded}"

    def get_result_selectors(self):
        return [
            "a[href*='/series/']",
            "a[href*='/movies/']",
            "a[href*='/video/']",
        ]

    def check_page_blockers(self, page):
        try:
            content = page.content().lower()
            url = page.url.lower()
            if "/login" in url or "log in" in content or "subscribe now" in content:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return ".btm-media-client, video"

    def get_play_button_selector(self):
        return "button[aria-label*='Play'], a[href*='/play/']"


class JioHotstarPlatform(BaseMediaPlatform):
    name = "jiohotstar"
    display_name = "JioHotstar"
    base_url = "https://www.hotstar.com"

    def build_search_url(self, query):
        encoded = quote(query, safe="")
        return f"https://www.hotstar.com/in/explore?q={encoded}"

    def get_result_selectors(self):
        return [
            "a[href*='/movies/']",
            "a[href*='/shows/']",
            "a[href*='/sports/']",
            ".card-container a",
        ]

    def check_page_blockers(self, page):
        try:
            content = page.content().lower()
            url = page.url.lower()
            if "subscribe" in content and "watch" not in content:
                return "Login required."
        except Exception:
            pass
        return None

    def get_player_selector(self):
        return ".hotstar-player, video"

    def get_play_button_selector(self):
        return "button[aria-label*='Play'], .watch-button"


PLATFORM_REGISTRY = {
    "youtube": YouTubePlatform(),
    "spotify": SpotifyPlatform(),
    "netflix": NetflixPlatform(),
    "primevideo": PrimeVideoPlatform(),
    "prime": PrimeVideoPlatform(),
    "disney": DisneyPlusPlatform(),
    "disneyplus": DisneyPlusPlatform(),
    "jiohotstar": JioHotstarPlatform(),
    "hotstar": JioHotstarPlatform(),
    "generic": BaseMediaPlatform(),
    "browser": BaseMediaPlatform(),
}


def get_platform_adapter(name):
    normalized = str(name or "").lower().strip()
    return PLATFORM_REGISTRY.get(normalized, PLATFORM_REGISTRY["generic"])
