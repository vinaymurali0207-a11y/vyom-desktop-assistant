from urllib.parse import quote
import asyncio

from browser.v3.sync_proxy import browser_proxy as browser
from memory import recall, remember
from browser.v3 import get_browser_manager, YouTubeAdapter


SITE = "youtube"
URL = "https://www.youtube.com"
SELECTORS = {
    "search_box": "input#search",
    "result": "ytd-video-renderer a#video-title, a#video-title",
    "title": "#video-title",
    "no_results": "text=/No results found/i",
}

# V3 adapter instance (lazy initialization)
_v3_adapter = None


def _get_v3_adapter():
    """Get or create the V3 YouTube adapter."""
    global _v3_adapter
    if _v3_adapter is None:
        manager = get_browser_manager()
        _v3_adapter = YouTubeAdapter(manager)
    return _v3_adapter


async def open_site_async():
    """Open YouTube site using V3 adapter (async version)."""
    try:
        adapter = _get_v3_adapter()
        result = await adapter.open_site()
        return result
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to open YouTube: {str(e)}",
            "site": SITE,
        }


def open_site():
    """Open YouTube site using V3 BrowserManager via sync proxy."""
    try:
        browser.set_current_site(SITE)
        browser.open_url(URL)

        return {
            "success": True,
            "message": "Opened YouTube.",
            "site": SITE,
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to open YouTube: {str(e)}",
            "site": SITE,
        }


async def search_async(query):
    """Search YouTube using V3 adapter (async version)."""
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A YouTube search query is required.",
        }

    try:
        adapter = _get_v3_adapter()
        result = await adapter.search(query)
        remember("last_search", query)
        return result
    except Exception as e:
        return {
            "success": False,
            "message": f"Search failed: {str(e)}",
            "site": SITE,
        }


def search(query):
    """Search YouTube using V3 BrowserManager via sync proxy."""
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A YouTube search query is required.",
        }

    try:
        encoded = quote(query, safe="")
        url = f"{URL}/results?search_query={encoded}"
        browser.set_current_site(SITE)
        browser.open_url(url)
        remember("last_search", query)

        return {
            "success": True,
            "message": f"Searching YouTube for {query}.",
            "url": url,
            "query": query,
            "site": SITE,
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Search failed: {str(e)}",
            "site": SITE,
        }


def read_results(limit=10):
    browser.set_current_site(SITE)
    results = []

    try:
        browser.wait_element(SELECTORS["result"], timeout=12000)
        links = browser.find_all(SELECTORS["result"])
        count = min(links.count(), limit)

        for index in range(count):
            item = links.nth(index)
            title = item.get_attribute("title") or item.inner_text()
            href = item.get_attribute("href")

            if href and href.startswith("/"):
                href = f"{URL}{href}"

            if title and href:
                results.append(
                    {
                        "title": title.strip(),
                        "url": href,
                    }
                )

    except Exception as error:
        # An unreadable page is not evidence of zero search results. Keep the
        # pipeline stage explicit so callers stop before opening a video.
        raise RuntimeError(f"Stage: results\nCould not read YouTube results: {error}") from error

    return results


def play_result(index=1):
    try:
        results = read_results(limit=index)

        if len(results) < index:
            return {
                "success": False,
                "message": "No YouTube video was available to play.",
                "site": SITE,
            }

        target = results[index - 1]
        browser.open_url(target["url"])
        remember("last_video", target["title"])
        remember("current_video", target["title"])

        return {
            "success": True,
            "message": f"Playing YouTube video {index}.",
            "title": target["title"],
            "url": target["url"],
            "query": recall("last_search"),
            "site": SITE,
        }
    except RuntimeError as error:
        if "Could not connect to the browser" in str(error):
            return {
                "success": False,
                "message": f"Stage: Play video failed - {error}",
                "site": SITE,
            }
        raise


def play_first_video():
    return play_result(1)


def play_second_video():
    return play_result(2)


def pause():
    browser.set_current_site(SITE)
    browser.press("k")

    return {
        "success": True,
        "message": "Paused YouTube.",
        "site": SITE,
    }


def resume():
    browser.set_current_site(SITE)
    browser.press("k")

    return {
        "success": True,
        "message": "Resumed YouTube.",
        "site": SITE,
    }


def mute():
    browser.set_current_site(SITE)
    browser.press("m")

    return {
        "success": True,
        "message": "Muted YouTube.",
        "site": SITE,
    }


def unmute():
    browser.set_current_site(SITE)
    browser.press("m")

    return {
        "success": True,
        "message": "Unmuted YouTube.",
        "site": SITE,
    }


def fullscreen():
    browser.set_current_site(SITE)
    browser.press("f")

    return {
        "success": True,
        "message": "Entered YouTube fullscreen.",
        "site": SITE,
    }


def exit_fullscreen():
    browser.set_current_site(SITE)
    browser.press("Escape")

    return {
        "success": True,
        "message": "Exited YouTube fullscreen.",
        "site": SITE,
    }


def read_current_video_title():
    browser.set_current_site(SITE)

    try:
        title = browser.text(SELECTORS["current_title"], timeout=8000)
    except Exception as error:
        print(f"YouTube title read failed: {error}")
        title = ""

    if title:
        remember("current_video", title)
        remember("last_video", title)

    return title
