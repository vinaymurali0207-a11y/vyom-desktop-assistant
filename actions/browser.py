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

    if intent == "new_tab":
        new_tab()

    elif intent == "close_tab":
        close_tab()

    elif intent == "refresh":
        refresh()

    elif intent == "back":
        back()

    elif intent == "forward":
        forward()


# --------------------------
# Search helpers
# --------------------------

def google_search(query):

    webbrowser.open(
        f"https://www.google.com/search?q={query}"
    )


def youtube_search(query):

    webbrowser.open(
        f"https://www.youtube.com/results?search_query={query}"
    )


def spotify_search(query):

    webbrowser.open(
        f"https://open.spotify.com/search/{query}"
    )


def search_google(query):

    google_search(
        quote(query)
    )

    return True


def search_youtube(query):

    youtube_search(
        quote(query)
    )

    return True


def search_spotify(query):

    spotify_search(
        quote(query)
    )

    return True


def open_url(url, site=None):

    webbrowser.open(url)

    return True