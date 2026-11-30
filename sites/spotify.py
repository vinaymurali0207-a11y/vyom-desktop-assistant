from urllib.parse import quote

from browser.v3.sync_proxy import browser_proxy as browser
from memory import recall, remember


SITE = "spotify"
URL = "https://open.spotify.com"
SELECTORS = {
    "play_button": (
        "button[data-testid='play-button'], "
        "button[aria-label*='Play']"
    ),
    "pause_button": "button[aria-label*='Pause']",
    "next_button": "button[data-testid='control-button-skip-forward']",
    "previous_button": "button[data-testid='control-button-skip-back']",
    "shuffle_button": "button[data-testid='control-button-shuffle']",
    "repeat_button": "button[data-testid='control-button-repeat']",
    "mute_button": "button[aria-label='Mute']",
    "unmute_button": "button[aria-label='Unmute']",
    "current_song": (
        "[data-testid='context-item-info-title'] a, "
        "[data-testid='now-playing-widget'] a"
    ),
    "volume_slider": "[data-testid='volume-bar'] input, input[aria-label='Volume']",
}


def open_site():
    browser.set_current_site(SITE)
    browser.open_url(URL)

    return {
        "success": True,
        "message": "Opened Spotify.",
        "site": SITE,
    }


def search(query):
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A Spotify search query is required.",
        }

    encoded = quote(query, safe="")
    url = f"{URL}/search/{encoded}"
    browser.set_current_site(SITE)
    browser.open_url(url)
    remember("last_search", query)

    return {
        "success": True,
        "message": f"Searching Spotify for {query}.",
        "url": url,
        "query": query,
        "site": SITE,
    }


def play_first_result(query=""):
    if query:
        result = search(query)

        if not result.get("success"):
            return result

    browser.set_current_site(SITE)

    try:
        browser.click(SELECTORS["play_button"], timeout=15000)
    except Exception as error:
        return {
            "success": False,
            "message": f"Could not play Spotify result: {error}",
            "site": SITE,
        }

    song = query or read_current_song() or recall("last_search")

    if song:
        remember("current_song", song)
        remember("last_song", song)

    return {
        "success": True,
        "message": f"Playing {song or 'the first Spotify result'}.",
        "query": song,
        "site": SITE,
    }


def pause():
    browser.click(SELECTORS["pause_button"], timeout=8000)

    return {
        "success": True,
        "message": "Paused Spotify.",
        "site": SITE,
    }


def resume():
    browser.click(SELECTORS["play_button"], timeout=8000)

    return {
        "success": True,
        "message": "Resumed Spotify.",
        "site": SITE,
    }


def next_track():
    browser.click(SELECTORS["next_button"], timeout=8000)

    return {
        "success": True,
        "message": "Skipped to the next Spotify track.",
        "site": SITE,
    }


def previous_track():
    browser.click(SELECTORS["previous_button"], timeout=8000)

    return {
        "success": True,
        "message": "Returned to the previous Spotify track.",
        "site": SITE,
    }


def shuffle():
    browser.click(SELECTORS["shuffle_button"], timeout=8000)

    return {
        "success": True,
        "message": "Toggled Spotify shuffle.",
        "site": SITE,
    }


def repeat():
    browser.click(SELECTORS["repeat_button"], timeout=8000)

    return {
        "success": True,
        "message": "Toggled Spotify repeat.",
        "site": SITE,
    }


def mute():
    browser.click(SELECTORS["mute_button"], timeout=8000)

    return {
        "success": True,
        "message": "Muted Spotify.",
        "site": SITE,
    }


def unmute():
    browser.click(SELECTORS["unmute_button"], timeout=8000)

    return {
        "success": True,
        "message": "Unmuted Spotify.",
        "site": SITE,
    }


def volume_up():
    browser.press("ArrowUp", selector=SELECTORS["volume_slider"])

    return {
        "success": True,
        "message": "Raised Spotify volume.",
        "site": SITE,
    }


def volume_down():
    browser.press("ArrowDown", selector=SELECTORS["volume_slider"])

    return {
        "success": True,
        "message": "Lowered Spotify volume.",
        "site": SITE,
    }


def read_current_song():
    browser.set_current_site(SITE)

    try:
        song = browser.text(SELECTORS["current_song"], timeout=5000)
    except Exception as error:
        print(f"Spotify song read failed: {error}")
        song = ""

    if song:
        remember("current_song", song)
        remember("last_song", song)

    return song
