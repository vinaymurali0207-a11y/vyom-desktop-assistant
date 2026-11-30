from browser.v3.sync_proxy import browser_proxy as browser
from memory import remember
from runtime_debug import (
    log_runtime_checkpoint,
)
from sites import normalize_site
from sites import github
from sites import gmail
from sites import google
from sites import spotify
from sites import youtube
from browser.v3 import get_browser_manager


BROWSER_INTENTS = {
    "open_browser",
    "close_browser",
    "new_tab",
    "close_tab",
    "switch_tab",
    "back",
    "forward",
    "refresh",
    "open_url",
    "get_current_url",
    "get_page_title",
    "open_downloads_page",
    "open_history_page",
    "open_bookmarks",
    "open_incognito",
}


def _display_browser(browser_name):
    normalized = browser.normalize_browser_name(browser_name)

    if normalized == "edge":
        return "Edge"

    return "Chrome"


def browser_action(intent, value=""):
    log_runtime_checkpoint(f"Entering browser router: {intent}", include_stack=True)

    actions = {
        "open_browser": _open_browser_action,
        "close_browser": _close_browser_action,
        "new_tab": _new_tab_action,
        "close_tab": _close_tab_action,
        "switch_tab": _switch_tab_action,
        "back": _back_action,
        "forward": _forward_action,
        "refresh": _refresh_action,
        "open_url": _open_url_action,
        "get_current_url": _get_current_url_action,
        "get_page_title": _get_page_title_action,
        "open_downloads_page": _open_downloads_page_action,
        "open_history_page": _open_history_page_action,
        "open_bookmarks": _open_bookmarks_action,
        "open_incognito": _open_incognito_action,
    }

    if intent not in actions:
        return {
            "success": False,
            "message": f"Unsupported browser action: {intent}.",
        }

    try:
        return actions[intent](value)

    except Exception as error:
        print(f"Browser Action Error: {error}")
        return {
            "success": False,
            "message": f"Browser action failed: {error}",
        }


def _open_browser_action(value):
    browser_name = browser.normalize_browser_name(value) or "chrome"

    try:
        success = browser.launch_browser(browser_name, focus_window=True)
        if not success:
            return {
                "success": False,
                "message": "Stage: connect\nCould not establish browser control for Chrome.",
                "browser": browser_name,
            }

        mgr = get_browser_manager()
        window_details = mgr.last_window_status or {}

        # "Open Chrome" has a stronger contract than background automation:
        # the exact HWND must be visible, restored, and confirmed by
        # GetForegroundWindow().  A missing diagnostic is also a failure.
        if (
            not window_details
            or not window_details.get("success", False)
            or not window_details.get("foreground_verified", False)
        ):
            message = window_details.get(
                "message",
                "Chrome is running, but its browser window was not verified in the foreground.",
            ) if window_details else "Chrome window activation was not verified."
            if not str(message).startswith("Stage:"):
                message = f"Stage: window\n{message}"
            return {
                "success": False,
                "message": message,
                "browser": browser_name,
                "diagnostics": window_details,
            }

        return {
            "success": True,
            "message": f"{_display_browser(browser_name)} is ready.",
            "browser": browser_name,
            "diagnostics": window_details,
        }
    except Exception as error:
        message = str(error)
        if not message.startswith("Stage:"):
            message = f"Stage: connect\n{message}"
        return {
            "success": False,
            "message": message,
            "browser": browser_name,
        }


def _close_browser_action(value):
    browser_name = browser.normalize_browser_name(value)
    display_name = _display_browser(browser_name or browser.current_browser)
    closed = browser.close_browser(browser_name)

    return {
        "success": closed,
        "message": (
            f"Closed {display_name}."
            if closed
            else "No supported browser is currently open."
        ),
        "browser": browser_name,
    }


def _new_tab_action(value):
    try:
        tab_id = browser.open_new_tab()
        return {
            "success": bool(tab_id),
            "message": "Opened a new tab." if tab_id else "Could not open a new tab.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _close_tab_action(value):
    try:
        success = browser.close_current_tab()
        return {
            "success": bool(success),
            "message": "Closed the current tab." if success else "Could not close the current tab.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _switch_tab_action(value):
    try:
        success = browser.switch_tab(value)
        return {
            "success": bool(success),
            "message": "Switched tabs." if success else "Could not switch tabs.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _back_action(value):
    try:
        success = browser.go_back()
        return {
            "success": bool(success),
            "message": "Went back." if success else "Could not go back.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _forward_action(value):
    try:
        success = browser.go_forward()
        return {
            "success": bool(success),
            "message": "Went forward." if success else "Could not go forward.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _refresh_action(value):
    try:
        success = browser.refresh_page()
        return {
            "success": bool(success),
            "message": "Refreshed the page." if success else "Could not refresh the page.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _open_url_action(value):
    try:
        current_url = browser.open_url(value)
        return {
            "success": True,
            "message": f"Opened {current_url}.",
            "url": current_url,
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _get_current_url_action(value):
    try:
        current_url = browser.get_current_url()
        return {
            "success": True,
            "message": f"The current URL is {current_url}.",
            "url": current_url,
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _get_page_title_action(value):
    try:
        title = browser.get_page_title()
        return {
            "success": True,
            "message": (
                f"You are on {title}."
                if title
                else "The current page has no title."
            ),
            "title": title,
        }
    except Exception as error:
        return {
            "success": False,
            "message": str(error),
        }


def _open_downloads_page_action(value):
    from memory import recall
    active = browser.detect_current_browser() or recall("current_browser") or "chrome"
    url = "chrome://downloads" if active == "chrome" else "edge://downloads"
    try:
        current_url = browser.open_url(url)
        if not current_url:
            raise RuntimeError("Browser navigation failed")
        return {
            "success": True,
            "message": f"Opened downloads page in {active}.",
            "url": current_url,
        }
    except Exception:
        import pyautogui
        pyautogui.hotkey("ctrl", "j")
        return {
            "success": True,
            "message": "Opened downloads page via shortcut.",
        }


def _open_history_page_action(value):
    from memory import recall
    active = browser.detect_current_browser() or recall("current_browser") or "chrome"
    url = "chrome://history" if active == "chrome" else "edge://history"
    try:
        current_url = browser.open_url(url)
        if not current_url:
            raise RuntimeError("Browser navigation failed")
        return {
            "success": True,
            "message": f"Opened history page in {active}.",
            "url": current_url,
        }
    except Exception:
        import pyautogui
        pyautogui.hotkey("ctrl", "h")
        return {
            "success": True,
            "message": "Opened history page via shortcut.",
        }


def _open_bookmarks_action(value):
    from memory import recall
    active = browser.detect_current_browser() or recall("current_browser") or "chrome"
    url = "chrome://bookmarks" if active == "chrome" else "edge://favorites"
    try:
        current_url = browser.open_url(url)
        if not current_url:
            raise RuntimeError("Browser navigation failed")
        return {
            "success": True,
            "message": f"Opened bookmarks page in {active}.",
            "url": current_url,
        }
    except Exception:
        import pyautogui
        if active == "chrome":
            pyautogui.hotkey("ctrl", "shift", "o")
        else:
            pyautogui.hotkey("ctrl", "shift", "e")
        return {
            "success": True,
            "message": "Opened bookmarks/favorites via shortcut.",
        }


def _open_incognito_action(value):
    # Incognito is opened via keyboard shortcut; BrowserManager owns the Chrome process.
    import pyautogui
    pyautogui.hotkey("ctrl", "shift", "n")
    return {
        "success": True,
        "message": "Opened an incognito/private window via shortcut.",
    }


def open_browser(browser_name="chrome"):
    return browser_action("open_browser", browser_name)


def close_browser(browser_name=""):
    return browser_action("close_browser", browser_name)


def get_current_url():
    return browser.get_current_url()


def get_page_title():
    return browser.get_page_title()


# --------------------------
# Search helpers
# --------------------------

def google_search(query):
    return search_google(query).get("success", False)


def youtube_search(query):
    return search_youtube(query).get("success", False)


def spotify_search(query):
    return search_spotify(query).get("success", False)


def search_google(query):
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A search query is required.",
        }

    try:
        return google.search(query)

    except Exception as error:
        print(f"Search Error: {error}")
        return {
            "success": False,
            "message": f"Search failed: {error}",
        }


def search_youtube(query):
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A YouTube search query is required.",
        }

    try:
        return youtube.search(query)

    except Exception as error:
        print(f"YouTube Search Error: {error}")
        return {
            "success": False,
            "message": f"YouTube search failed: {error}",
        }


def search_spotify(query):
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A Spotify search query is required.",
        }

    try:
        return spotify.search(query)

    except Exception as error:
        print(f"Spotify Search Error: {error}")
        return {
            "success": False,
            "message": f"Spotify search failed: {error}",
        }


def search_github(query):
    try:
        return github.search_repository(query)
    except Exception as error:
        return {
            "success": False,
            "message": f"GitHub search failed: {error}",
        }


def search_gmail(query):
    try:
        return gmail.search_email(query)
    except Exception as error:
        return {
            "success": False,
            "message": f"Gmail search failed: {error}",
        }


def open_url(url, site=None):
    try:
        browser_name = browser.normalize_browser_name(site)
        site_name = normalize_site(site)

        if site_name:
            remember("current_site", site_name)

        browser.open_url(url, browser_name)
        return True

    except Exception as error:
        print(f"Open URL Error: {error}")
        return False
