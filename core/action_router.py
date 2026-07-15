import re
from urllib.parse import quote

from actions import automation
from actions.browser import (
    open_url,
    search_google,
    search_spotify,
    search_youtube,
)
from actions.spotify import play_song
from actions.youtube import play_first_video, play_second_video
from memory import recall


APP_ALIASES = {
    "chat gpt": "chatgpt",
    "chrome": "chrome",
    "claude ai": "claude",
    "code": "vscode",
    "fire fox": "firefox",
    "git hub": "github",
    "google chrome": "chrome",
    "microsoft edge": "edge",
    "mozilla firefox": "firefox",
    "visual studio code": "vscode",
    "vs code": "vscode",
}

SUPPORTED_APPS = {
    "google",
    "chrome",
    "edge",
    "firefox",
    "youtube",
    "spotify",
    "github",
    "chatgpt",
    "claude",
    "gemini",
    "gmail",
    "vscode",
}

SEARCH_ROUTES = {
    "google": ("action", "search_google"),
    "chrome": ("action", "search_google"),
    "edge": ("action", "search_google"),
    "firefox": ("action", "search_google"),
    "youtube": ("action", "search_youtube"),
    "spotify": ("action", "search_spotify"),
    "github": ("url", "https://github.com/search?q={query}"),
    "chatgpt": ("url", "https://chatgpt.com/?q={query}"),
    "claude": ("url", "https://claude.ai/new?q={query}"),
    "gemini": ("url", "https://gemini.google.com/app?q={query}"),
    "gmail": (
        "url",
        "https://mail.google.com/mail/u/0/#search/{query}",
    ),
    "vscode": ("keyboard", "workspace_search"),
}

PLAY_ROUTES = {
    "youtube": "youtube",
    "spotify": "spotify",
}

INTENT_ALIASES = {
    "pause": "pause",
    "pause_media": "pause",
    "resume": "resume",
    "resume_media": "resume",
    "next": "next",
    "next_media": "next",
    "next_song": "next",
    "next_track": "next",
    "next_video": "next",
    "previous": "previous",
    "previous_media": "previous",
    "previous_song": "previous",
    "previous_track": "previous",
    "previous_video": "previous",
    "mute": "mute",
    "mute_media": "mute",
    "unmute": "unmute",
    "unmute_media": "unmute",
    "volume_up": "volume_up",
    "volume_down": "volume_down",
    "shuffle": "shuffle",
    "shuffle_media": "shuffle",
    "repeat": "repeat",
    "repeat_media": "repeat",
    "fullscreen": "fullscreen",
    "fullscreen_media": "fullscreen",
    "exit_fullscreen": "exit_fullscreen",
}

MEDIA_KEYS = {
    "pause": ("press", "playpause"),
    "resume": ("press", "playpause"),
    "next": ("press", "nexttrack"),
    "previous": ("press", "prevtrack"),
    "mute": ("press", "volumemute"),
    "unmute": ("press", "volumemute"),
    "volume_up": ("press", "volumeup"),
    "volume_down": ("press", "volumedown"),
    "fullscreen": ("press", "f11"),
    "exit_fullscreen": ("press", "esc"),
}

MEDIA_OVERRIDES = {
    "youtube": {
        "fullscreen": ("press", "f"),
    },
    "spotify": {
        "shuffle": ("hotkey", "ctrl", "s"),
        "repeat": ("hotkey", "ctrl", "r"),
    },
}

ROUTED_INTENTS = {
    "search",
    "play",
    "play_song",
    "play_first_video",
    "play_second_video",
    "open_first_result",
    *INTENT_ALIASES,
}

_APP_PATTERN = "|".join(
    re.escape(name)
    for name in sorted(
        SUPPORTED_APPS | set(APP_ALIASES),
        key=len,
        reverse=True,
    )
)


def normalize_app(app):

    if not isinstance(app, str):
        return ""

    normalized = (
        app.lower()
        .replace(".", " ")
        .replace(",", " ")
        .replace("-", " ")
    )
    normalized = " ".join(normalized.split())
    normalized = APP_ALIASES.get(normalized, normalized)

    return normalized if normalized in SUPPORTED_APPS else ""


def _extract_route(value, target_app):

    explicit_app = normalize_app(target_app)

    if isinstance(value, dict):
        routed_value = value.get(
            "query",
            value.get("value", value.get("title", "")),
        )
        value_app = normalize_app(
            value.get("app", value.get("target_app", ""))
        )
        return routed_value, explicit_app or value_app, bool(
            explicit_app or value_app
        )

    if not isinstance(value, str):
        return value, explicit_app, bool(explicit_app)

    match = re.search(
        rf"\s+on\s+({_APP_PATTERN})\s*$",
        value,
        flags=re.IGNORECASE,
    )

    if match:
        mentioned_app = normalize_app(match.group(1))
        routed_value = value[:match.start()].strip()
        return routed_value, explicit_app or mentioned_app, True

    return value, explicit_app, bool(explicit_app)


def resolve_target_app(value="", target_app="", intent="search"):

    _, explicit_app, _ = _extract_route(value, target_app)

    if explicit_app:
        return explicit_app

    current_app = normalize_app(recall("current_app"))

    if intent in ("play", "play_song", "play_first_video", "play_second_video"):
        return current_app if current_app in PLAY_ROUTES else "spotify"

    if intent in INTENT_ALIASES:
        return current_app

    return current_app if current_app in SEARCH_ROUTES else "google"


def explicit_target_app(value="", target_app=""):

    _, app, is_explicit = _extract_route(value, target_app)

    return app if is_explicit else ""


def is_routable(intent):

    return intent in ROUTED_INTENTS


def _valid_result(result, fallback_message):

    if isinstance(result, dict):
        return result

    return {
        "success": bool(result),
        "message": fallback_message if result else "The action failed.",
    }


def _run_search(query, app):

    route_type, route_value = SEARCH_ROUTES.get(
        app,
        SEARCH_ROUTES["google"],
    )
    encoded_query = quote(query, safe="")

    if route_type == "action":
        result = _valid_result(
            globals()[route_value](query),
            f"Searching {app} for {query}.",
        )
    elif route_type == "url":
        url = route_value.format(query=encoded_query)
        result = {
            "success": bool(open_url(url, app)),
            "message": f"Searching {app} for {query}.",
            "url": url,
        }
    else:
        try:
            automation.hotkey("ctrl", "shift", "f")
            automation.write(query)
            automation.press("enter")
            result = {
                "success": True,
                "message": f"Searching VS Code for {query}.",
            }
        except Exception as error:
            result = {
                "success": False,
                "message": f"VS Code search failed: {error}",
            }

    if route_type == "action":
        urls = {
            "google": f"https://www.google.com/search?q={encoded_query}",
            "chrome": f"https://www.google.com/search?q={encoded_query}",
            "edge": f"https://www.google.com/search?q={encoded_query}",
            "firefox": f"https://www.google.com/search?q={encoded_query}",
            "youtube": (
                "https://www.youtube.com/results"
                f"?search_query={encoded_query}"
            ),
            "spotify": f"https://open.spotify.com/search/{encoded_query}",
        }
        result["url"] = urls.get(app, urls["google"])

    result["app"] = app
    result["query"] = query
    result["action"] = "search"
    return result


def _selection_index(value):

    normalized = str(value or "").lower().strip()

    if normalized in {
        "second",
        "second result",
        "second video",
        "2",
        "2nd",
    }:
        return 2

    if normalized in {
        "",
        "first",
        "first result",
        "first video",
        "it",
        "latest video",
        "latest",
    }:
        return 1

    return 0


def _run_youtube_play(value):

    index = _selection_index(value)
    messages = []
    query = value

    if not index:
        search_result = _run_search(value, "youtube")

        if not search_result.get("success"):
            return search_result

        messages.append(search_result.get("message", ""))
        index = 1
    else:
        query = recall("last_search") or value

    play_result = _valid_result(
        play_second_video() if index == 2 else play_first_video(),
        f"Playing YouTube result {index}.",
    )

    if play_result.get("success"):
        messages.append(play_result.get("message", ""))
        play_result["message"] = " ".join(filter(None, messages))

    play_result["query"] = query
    return play_result


def _run_spotify_play(value):

    query = value

    if _selection_index(value):
        query = recall("last_search")

    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "Search for a song before asking to play a result.",
        }

    result = _valid_result(
        play_song(query),
        f"Playing {query} on Spotify.",
    )
    result["query"] = query
    return result


def _run_play(value, app):

    handler = PLAY_ROUTES.get(app, PLAY_ROUTES["spotify"])

    if handler == "youtube":
        result = _run_youtube_play(value)
    else:
        result = _run_spotify_play(value)

    result["app"] = app
    result.setdefault("query", value)
    result["action"] = "play"
    return result


def _open_result(index, app):

    if app == "youtube":
        result = _run_youtube_play(
            "second result" if index == 2 else "first result"
        )
    elif app == "spotify" and recall("last_search"):
        result = _run_spotify_play("first result")
    else:
        try:
            automation.press_multiple("tab", index)
            automation.press("enter")
            result = {
                "success": True,
                "message": f"Opened result {index}.",
            }
        except Exception as error:
            result = {
                "success": False,
                "message": f"Could not open result {index}: {error}",
            }

    result["app"] = app
    result["action"] = "play"
    return result


def _run_media_control(action, app):

    key_action = MEDIA_OVERRIDES.get(app, {}).get(
        action,
        MEDIA_KEYS.get(action),
    )

    if not key_action:
        return {
            "success": False,
            "message": f"{action.replace('_', ' ').capitalize()} is not "
            f"available for {app or 'the current app'}.",
            "app": app,
            "action": action,
        }

    method, *keys = key_action

    try:
        if method == "hotkey":
            automation.hotkey(*keys)
        else:
            automation.press(*keys)

        return {
            "success": True,
            "message": f"{action.replace('_', ' ').capitalize()} applied.",
            "app": app,
            "action": action,
        }
    except Exception as error:
        return {
            "success": False,
            "message": f"Could not {action.replace('_', ' ')}: {error}",
            "app": app,
            "action": action,
        }


def route_action(intent, value="", target_app=""):
    """
    Route one app-aware action using an explicit target or session memory.
    """

    routed_value, explicit_app, _ = _extract_route(
        value,
        target_app,
    )
    app = resolve_target_app(
        routed_value,
        explicit_app,
        intent,
    )

    if intent == "search":
        if not isinstance(routed_value, str) or not routed_value.strip():
            return {
                "success": False,
                "message": "A search query is required.",
            }
        result = _run_search(routed_value.strip(), app)
    elif intent in ("play", "play_song"):
        result = _run_play(routed_value, app)
    elif intent == "play_first_video":
        result = _open_result(1, app)
    elif intent == "play_second_video":
        result = _open_result(2, app)
    elif intent == "open_first_result":
        result = _open_result(1, app)
    elif intent in INTENT_ALIASES:
        result = _run_media_control(INTENT_ALIASES[intent], app)
    else:
        return {
            "success": False,
            "message": f"Unsupported routed action: {intent}.",
        }

    return result
