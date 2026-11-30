import re
import logging
from urllib.parse import quote

from actions import automation
from actions.browser import (
    open_url,
    search_github,
    search_gmail,
    search_google,
    search_spotify,
    search_youtube,
)
from actions.spotify import play_song
from actions.youtube import play_first_video, play_second_video
from memory import recall
from core.command_validation import is_casual_utterance
from core.media_controller import media_controller
from sites import chatgpt as chatgpt_site
from sites import claude as claude_site
from sites import gemini as gemini_site
from sites import google as google_site
from sites import github as github_site
from sites import gmail as gmail_site
from sites import spotify as spotify_site
from sites import youtube as youtube_site
from commands import media as media_controls


logger = logging.getLogger(__name__)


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
    "prime video": "primevideo",
    "amazon prime": "primevideo",
    "disney plus": "disney",
    "disney+": "disney",
    "hotstar": "jiohotstar",
    "jio hotstar": "jiohotstar",
}

SUPPORTED_APPS = {
    "google",
    "chrome",
    "edge",
    "firefox",
    "youtube",
    "spotify",
    "netflix",
    "primevideo",
    "disney",
    "jiohotstar",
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
    "github": ("action", "search_github"),
    "chatgpt": ("url", "https://chatgpt.com/?q={query}"),
    "claude": ("url", "https://claude.ai/new?q={query}"),
    "gemini": ("url", "https://gemini.google.com/app?q={query}"),
    "gmail": ("action", "search_gmail"),
    "vscode": ("keyboard", "workspace_search"),
}

PLAY_ROUTES = {
    "youtube": "youtube",
    "spotify": "spotify",
    "netflix": "netflix",
    "primevideo": "primevideo",
    "disney": "disney",
    "jiohotstar": "jiohotstar",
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

SITE_MEDIA_ACTIONS = {
    "youtube": {
        "pause": lambda: media_controls.media_action_sync("pause"),
        "resume": lambda: media_controls.media_action_sync("play"),
        "mute": lambda: media_controls.set_mute(True),
        "unmute": lambda: media_controls.set_mute(False),
        "fullscreen": lambda: youtube_site.fullscreen(),
        "exit_fullscreen": lambda: youtube_site.exit_fullscreen(),
    },
    "spotify": {
        "pause": lambda: media_controls.media_action_sync("pause"),
        "resume": lambda: media_controls.media_action_sync("play"),
        "next": lambda: media_controls.media_action_sync("next"),
        "previous": lambda: media_controls.media_action_sync("previous"),
        "mute": lambda: media_controls.set_mute(True),
        "unmute": lambda: media_controls.set_mute(False),
        "volume_up": lambda: media_controls.adjust_volume(2),
        "volume_down": lambda: media_controls.adjust_volume(-2),
        "shuffle": lambda: spotify_site.shuffle(),
        "repeat": lambda: spotify_site.repeat(),
    },
}

ROUTED_INTENTS = {
    "search",
    "play",
    "play_song",
    "play_first_video",
    "play_second_video",
    "open_first_result",
    "open_result",
    "read_results",
    "read_titles",
    "read_urls",
    "read_current_video_title",
    "read_current_song",
    "new_chat",
    "type_prompt",
    "submit_prompt",
    "read_latest_response",
    "continue_conversation",
    "open_repository",
    "search_issues",
    "search_pull_requests",
    "open_first_email",
    "compose_email",
    "reply_email",
    "archive_email",
    "delete_email",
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

    current_site = normalize_app(recall("current_site"))
    current_app = normalize_app(recall("current_app"))
    current_browser = normalize_app(recall("current_browser"))
    # Prefer site > app > browser for context resolution.
    current_context = current_site or current_app or current_browser

    if intent in ("play", "play_song", "play_first_video", "play_second_video"):
        return current_context if current_context in PLAY_ROUTES else "spotify"

    if intent in INTENT_ALIASES:
        return current_context

    return current_context if current_context in SEARCH_ROUTES else "google"


def explicit_target_app(value="", target_app=""):

    _, app, is_explicit = _extract_route(value, target_app)

    return app if is_explicit else ""


def is_routable(intent):

    return intent in ROUTED_INTENTS


def _valid_result(result, fallback_message):

    if isinstance(result, dict):
        result.setdefault(
            "status",
            "SUCCESS" if result.get("success") else "FAILED",
        )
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

        if app in urls:
            result.setdefault("url", urls[app])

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


def _chat_adapter(app):

    adapters = {
        "chatgpt": chatgpt_site,
        "claude": claude_site,
        "gemini": gemini_site,
    }

    remembered = normalize_app(recall("last_chat_site"))
    return adapters.get(app) or adapters.get(remembered) or chatgpt_site


def _coerce_index(value, default=1):

    match = re.search(r"\d+", str(value or ""))

    if match:
        return max(1, int(match.group(0)))

    index = _selection_index(value)
    return index or default


def _run_site_action(intent, value, app):

    if intent == "read_results":
        try:
            from browser.v3.sync_proxy import browser_proxy
            browser_proxy._ensure_initialized()
            results = google_site.read_results()
        except Exception as error:
            return {
                "success": False,
                "message": f"Stage: results\nCould not read Google results: {error}",
                "app": "google",
                "action": intent,
            }
        return {
            "success": True,
            "message": f"Found {len(results)} Google results.",
            "results": results,
            "app": "google",
            "action": intent,
        }

    if intent == "read_titles":
        try:
            from browser.v3.sync_proxy import browser_proxy
            browser_proxy._ensure_initialized()
            titles = google_site.read_titles()
        except Exception as error:
            return {
                "success": False,
                "message": f"Stage: results\nCould not read Google result titles: {error}",
                "app": "google",
                "action": intent,
            }
        return {
            "success": True,
            "message": "\n".join(titles) if titles else "No titles found.",
            "titles": titles,
            "app": "google",
            "action": intent,
        }

    if intent == "read_urls":
        try:
            from browser.v3.sync_proxy import browser_proxy
            browser_proxy._ensure_initialized()
            urls = google_site.read_urls()
        except Exception as error:
            return {
                "success": False,
                "message": f"Stage: results\nCould not read Google result URLs: {error}",
                "app": "google",
                "action": intent,
            }
        return {
            "success": True,
            "message": "\n".join(urls) if urls else "No URLs found.",
            "urls": urls,
            "app": "google",
            "action": intent,
        }

    if intent == "open_result":
        result = google_site.open_result(_coerce_index(value))
        result["app"] = "google"
        result["action"] = intent
        return result

    if intent == "read_current_video_title":
        title = youtube_site.read_current_video_title()
        return {
            "success": bool(title),
            "message": title or "No current YouTube video title was found.",
            "title": title,
            "app": "youtube",
            "action": intent,
        }

    if intent == "read_current_song":
        song = spotify_site.read_current_song()
        return {
            "success": bool(song),
            "message": song or "No current Spotify song was found.",
            "title": song,
            "app": "spotify",
            "action": intent,
        }

    if intent in (
        "new_chat",
        "type_prompt",
        "submit_prompt",
        "read_latest_response",
        "continue_conversation",
    ):
        adapter = _chat_adapter(app)
        chat_actions = {
            "new_chat": lambda: adapter.new_chat(),
            "type_prompt": lambda: adapter.type_prompt(value),
            "submit_prompt": lambda: adapter.submit_prompt(),
            "read_latest_response": lambda: adapter.read_latest_response(),
            "continue_conversation": lambda: adapter.continue_conversation(value),
        }
        result = chat_actions[intent]()
        result["app"] = result.get("site", app or recall("last_chat_site"))
        result["action"] = intent
        return result

    if intent == "open_repository":
        result = github_site.open_repository(value)
        result["app"] = "github"
        result["action"] = intent
        return result

    if intent == "search_issues":
        if isinstance(value, dict):
            query = value.get("query", "")
            repository = value.get("repository", "")
        else:
            query = value
            repository = recall("last_repository")

        result = github_site.search_issues(query, repository=repository)
        result["app"] = "github"
        result["action"] = intent
        return result

    if intent == "search_pull_requests":
        if isinstance(value, dict):
            query = value.get("query", "")
            repository = value.get("repository", "")
        else:
            query = value
            repository = recall("last_repository")

        result = github_site.search_pull_requests(query, repository=repository)
        result["app"] = "github"
        result["action"] = intent
        return result

    if intent == "open_first_email":
        result = gmail_site.open_first_email()
        result["app"] = "gmail"
        result["action"] = intent
        return result

    if intent == "compose_email":
        if isinstance(value, dict):
            result = gmail_site.compose_email(
                value.get("to", ""),
                value.get("subject", ""),
                value.get("body", ""),
            )
        else:
            result = gmail_site.compose_email(body=value)

        result["app"] = "gmail"
        result["action"] = intent
        return result

    if intent == "reply_email":
        result = gmail_site.reply(value)
        result["app"] = "gmail"
        result["action"] = intent
        return result

    if intent == "archive_email":
        result = gmail_site.archive()
        result["app"] = "gmail"
        result["action"] = intent
        return result

    if intent == "delete_email":
        result = gmail_site.delete()
        result["app"] = "gmail"
        result["action"] = intent
        return result

    return {
        "success": False,
        "message": f"Unsupported site action: {intent}.",
        "app": app,
        "action": intent,
    }


def _run_youtube_play(value):
    return media_controller.play_media(value, target_app="youtube")


def _run_spotify_play(value):
    return media_controller.play_media(value, target_app="spotify")


def _run_play(value, app):
    result = media_controller.play_media(value, target_app=app)
    result.setdefault("app", app or result.get("site", "youtube"))
    result.setdefault("query", value)
    result["action"] = "play"
    return result


def _open_result(index, app):
    if app == "youtube":
        result = play_second_video() if index == 2 else play_first_video()
    elif app in ("google", "chrome", "edge", "firefox"):
        result = google_site.open_result(index)
    else:
        last_q = recall("last_search") or ""
        result = media_controller.play_media(last_q or f"result {index}", target_app=app)

    result["app"] = app
    result["action"] = "play"
    return result


def _run_media_control(action, app):

    site_actions = SITE_MEDIA_ACTIONS.get(app, {})
    site_action = site_actions.get(action)

    if site_action:
        try:
            result = _valid_result(
                site_action(),
                f"{action.replace('_', ' ').capitalize()} applied.",
            )
            result["app"] = app
            result["action"] = action
            return result
        except Exception as error:
            return {
                "success": False,
                "status": "FAILED",
                "message": f"Could not {action.replace('_', ' ')}: {error}",
                "app": app,
                "action": action,
            }

    key_action = MEDIA_KEYS.get(action)

    if not key_action:
        return {
            "success": False,
            "status": "NOT SUPPORTED",
            "message": f"{action.replace('_', ' ').capitalize()} is not "
            f"available for {app or 'the current app'}.",
            "app": app,
            "action": action,
        }

    method, *keys = key_action

    try:
        if action in {"mute", "unmute"}:
            return media_controls.set_mute(action == "mute") | {
                "app": app,
                "action": action,
            }
        if action == "volume_up":
            return media_controls.adjust_volume(2) | {"app": app, "action": action}
        if action == "volume_down":
            return media_controls.adjust_volume(-2) | {"app": app, "action": action}
        if action in {"pause", "resume", "next", "previous"}:
            media_action = "play" if action == "resume" else action
            return media_controls.media_action_sync(media_action) | {
                "app": app,
                "action": action,
            }

        if method == "hotkey":
            automation.hotkey(*keys)
        else:
            automation.press(*keys)

        return {
            "success": True,
            "status": "SUCCESS",
            "message": f"{action.replace('_', ' ').capitalize()} applied.",
            "verified": "OS accepted keyboard input",
            "app": app,
            "action": action,
        }
    except Exception as error:
        return {
            "success": False,
            "status": "FAILED",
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
        if is_casual_utterance(routed_value):
            return {
                "success": False,
                "message": "I didn't understand. Could you repeat that?",
            }
        if not isinstance(routed_value, str) or not routed_value.strip():
            return {
                "success": False,
                "message": "A search query is required.",
            }
        result = _run_search(routed_value.strip(), app)
    elif intent in ("play", "play_song"):
        if intent == "play" and not str(routed_value or "").strip():
            result = media_controls.media_action_sync("play")
            result["app"] = app
            result["action"] = "play"
        else:
            result = _run_play(routed_value, app)
    elif intent == "play_first_video":
        result = _open_result(1, app)
    elif intent == "play_second_video":
        result = _open_result(2, app)
    elif intent == "open_first_result":
        result = _open_result(1, app)
    elif intent in ROUTED_INTENTS and intent not in INTENT_ALIASES:
        result = _run_site_action(intent, routed_value, app)
    elif intent in INTENT_ALIASES:
        result = _run_media_control(INTENT_ALIASES[intent], app)
    else:
        return {
            "success": False,
            "message": f"Unsupported routed action: {intent}.",
        }

    return result
