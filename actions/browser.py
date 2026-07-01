from browser.chrome import (
    new_tab,
    close_tab,
    refresh,
    back,
    forward,
)

import webbrowser
from urllib.parse import quote


# --------------------------
# Browser shortcuts
# --------------------------

def browser_action(intent):

    actions = {
        "new_tab": (new_tab, "Opened a new tab."),
        "close_tab": (close_tab, "Closed the current tab."),
        "refresh": (refresh, "Refreshed the page."),
        "back": (back, "Went back."),
        "forward": (forward, "Went forward."),
    }

    if intent not in actions:
        return {
            "success": False,
            "message": f"Unsupported browser action: {intent}.",
        }

    action, message = actions[intent]

    try:
        action()
        return {
            "success": True,
            "message": message,
        }

    except Exception as error:
        print(f"Browser Action Error: {error}")
        return {
            "success": False,
            "message": f"Browser action failed: {error}",
        }


# --------------------------
# Search helpers
# --------------------------

def google_search(query):

    return webbrowser.open(
        f"https://www.google.com/search?q={query}"
    )


def youtube_search(query):

    return webbrowser.open(
        f"https://www.youtube.com/results?search_query={query}"
    )


def spotify_search(query):

    return webbrowser.open(
        f"https://open.spotify.com/search/{query}"
    )


def search_google(query):

    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A search query is required.",
        }

    try:
        opened = google_search(
            quote(query)
        )

        if not opened:
            return {
                "success": False,
                "message": "Windows could not open the browser for the search.",
            }

        return {
            "success": True,
            "message": f"Searching for {query}.",
        }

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
        opened = youtube_search(
            quote(query)
        )

        return {
            "success": bool(opened),
            "message": (
                f"Searching YouTube for {query}."
                if opened
                else "Windows could not open YouTube."
            ),
        }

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
        opened = spotify_search(
            quote(query)
        )

        return {
            "success": bool(opened),
            "message": (
                f"Searching Spotify for {query}."
                if opened
                else "Windows could not open Spotify."
            ),
        }

    except Exception as error:
        print(f"Spotify Search Error: {error}")
        return {
            "success": False,
            "message": f"Spotify search failed: {error}",
        }


def open_url(url, site=None):

    try:
        return webbrowser.open(url)

    except Exception as error:
        print(f"Open URL Error: {error}")
        return False
