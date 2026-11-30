import copy
import os

from pathlib import Path

from actions.file_manager import find_item, resolve_item_path
from core.folders import FOLDERS, folder_path
from memory import get_memory


REFERENCE_WORDS = {
    "it",
    "this",
    "that",
    "there",
    "previous folder",
    "previous file",
    "previous app",
    "current app",
    "current folder",
}

APP_INTENTS = {
    "bring_to_front",
    "close_app",
    "kill_process",
    "maximize_window",
    "minimize_window",
    "restart_app",
    "restore_window",
    "switch_window",
}

FILE_INTENTS = {
    "append_text",
    "copy",
    "delete",
    "delete_file",
    "delete_folder",
    "get_file_info",
    "move",
    "open_file",
    "open_folder",
    "read_file",
    "rename",
    "run",
    "run_file",
    "search_file",
    "search_folder",
    "write_file",
}

BARE_NAME_FILE_INTENTS = {
    "copy",
    "delete",
    "delete_file",
    "delete_folder",
    "get_file_info",
    "move",
    "open_file",
    "open_folder",
    "read_file",
    "run",
    "run_file",
    "write_file",
    "append_text",
}

MEDIA_INTENTS = {
    "fullscreen",
    "fullscreen_media",
    "mute",
    "mute_media",
    "next",
    "next_media",
    "pause",
    "pause_media",
    "play",
    "play_song",
    "previous",
    "previous_media",
    "repeat",
    "repeat_media",
    "resume",
    "resume_media",
    "shuffle",
    "shuffle_media",
    "unmute",
    "unmute_media",
    "volume_down",
    "volume_up",
}


def _clean_reference(value):

    if not isinstance(value, str):
        return ""

    return value.lower().strip().strip(".,!?\"'")


def _first(memory, *keys):

    for key in keys:

        value = memory.get(key, "")

        if value:
            return value

    return ""


def _recent_file_system_item(memory):

    last_command = memory.get("last_command", "")

    if last_command == "create_folder":
        return _first(memory, "last_created_folder", "current_folder"), "folder"

    if last_command == "open_folder":
        return _first(memory, "current_folder", "last_created_folder"), "folder"

    if last_command == "create_file":
        return _first(memory, "last_created_file", "last_file"), "file"

    if last_command in ("run", "run_file"):
        return _first(memory, "last_file", "last_created_file"), "file"

    if last_command in ("rename", "move", "copy"):
        value = _first(
            memory,
            "last_file",
            "last_created_file",
            "last_created_folder",
        )
        kind = (
            "folder"
            if value in (
                memory.get("current_folder", ""),
                memory.get("last_created_folder", ""),
            )
            else "file"
        )
        return value, kind

    value = _first(
        memory,
        "last_created_file",
        "last_created_folder",
        "last_file",
        "current_folder",
    )
    kind = (
        "folder"
        if value in (
            memory.get("current_folder", ""),
            memory.get("last_created_folder", ""),
        )
        else "file"
    )
    return value, kind


def _generic_reference(memory, intent):

    if intent in APP_INTENTS:
        return _first(memory, "current_app"), "app"

    if intent in FILE_INTENTS:
        return _recent_file_system_item(memory)

    if intent == "open_folder":
        return _first(memory, "last_created_folder", "current_folder"), "folder"

    if intent in MEDIA_INTENTS:

        song = _first(memory, "current_song")

        if song:
            return song, "song"

        video = _first(memory, "current_video")

        if video:
            return video, "video"

        return _first(memory, "last_search"), "search"

    if intent == "search":
        return _first(memory, "last_search"), "search"

    if intent in ("open_first_result", "play_first_video", "play_second_video"):
        return _first(memory, "current_url", "last_search"), "url"

    last_command = memory.get("last_command", "")

    if last_command == "create_folder":
        return _first(memory, "last_created_folder"), "folder"

    if last_command == "open_folder":
        return _first(memory, "current_folder"), "folder"

    if last_command in ("create_file", "run", "run_file"):
        return _first(memory, "last_created_file", "last_file"), "file"

    if last_command == "play_song":
        return _first(memory, "current_song"), "song"

    if last_command in ("play_first_video", "play_second_video"):
        return _first(memory, "current_video"), "video"

    if last_command == "search":
        return _first(memory, "current_url", "last_search"), "url"

    if last_command in ("rename", "move", "copy"):
        return _first(memory, "last_file"), "file"

    return _first(
        memory,
        "current_app",
        "last_created_file",
        "last_created_folder",
        "last_file",
        "current_folder",
        "current_song",
        "current_video",
        "last_search",
        "current_url",
    ), "app"


def _resolve_reference(value, intent, memory):

    reference = _clean_reference(value)

    if reference == "previous folder":
        return _first(memory, "last_created_folder", "current_folder"), "folder"

    if reference == "previous file":
        return _first(memory, "last_file", "last_created_file"), "file"

    if reference == "previous app":
        return _first(memory, "last_app", "current_app"), "app"

    if reference == "current app":
        return _first(memory, "current_app"), "app"

    if reference == "current folder":
        return _first(memory, "current_folder"), "folder"

    if reference == "there":

        folder = _first(memory, "current_folder")

        if folder:
            return folder, "folder"

        return _first(memory, "current_url"), "url"

    if reference in ("it", "this", "that"):
        return _generic_reference(memory, intent)

    return value, ""


def _folder_path(value):

    if not isinstance(value, str):
        return value

    resolved = folder_path(value)

    if resolved:
        return resolved

    return value


def _is_bare_name(value):

    if not isinstance(value, str) or not value.strip():
        return False

    if _is_qualified_path(value):
        return False

    parts = Path(value.replace("\\", "/")).parts
    return len(parts) == 1


def _resolve_bare_name(value, intent):

    folders_only = intent in ("search_folder", "open_folder")
    files_only = intent in (
        "run",
        "run_file",
        "open_file",
        "read_file",
        "write_file",
        "append_text",
        "search_file",
    )

    try:
        path = resolve_item_path(
            value,
            folders_only=folders_only,
            files_only=files_only,
        )
    except ValueError:
        path = find_item(
            value,
            folders_only=folders_only,
            files_only=files_only,
        )

    return str(path)


def _resolve_file_reference(value, intent):

    if not isinstance(value, str) or not value.strip():
        return value

    if intent in ("search_folder", "search_file", "rename"):
        return value

    if _is_bare_name(value):
        return _resolve_bare_name(value, intent)

    return value


def _join_folder(folder, value):

    folder = _folder_path(folder)

    if not folder:
        return value

    return os.path.normpath(
        os.path.join(
            str(folder),
            str(value).strip().strip("/\\"),
        )
    )


def _resolve_context_path(value, memory):

    if not isinstance(value, str):
        return value

    stripped = value.strip()
    lowered = stripped.lower()

    prefixes = (
        "there",
        "current folder",
        "previous folder",
    )

    for prefix in prefixes:

        for separator in ("/", "\\"):

            marker = prefix + separator

            if lowered.startswith(marker):

                base, _ = _resolve_reference(prefix, "", memory)
                return _join_folder(base, stripped[len(marker):])

    for suffix in (" in there", " in current folder", " in previous folder"):

        if lowered.endswith(suffix):

            base_reference = suffix.removeprefix(" in ")
            base, _ = _resolve_reference(base_reference, "", memory)
            return _join_folder(base, stripped[:-len(suffix)])

    return value


def _is_qualified_path(value):

    if not isinstance(value, str) or not value.strip():
        return False

    if os.path.isabs(value) or value.startswith(("~", ".")):
        return True

    first_part = value.replace("\\", "/").split("/", 1)[0].lower().strip()
    return first_part in FOLDERS


def _resolve_value(value, intent, memory):

    if isinstance(value, dict):

        resolved = copy.deepcopy(value)

        for key in ("source", "target"):

            if key in resolved:
                resolved[key], _ = _resolve_reference(
                    resolved[key],
                    intent,
                    memory,
                )

        if "destination" in resolved:
            destination = _resolve_context_path(
                resolved["destination"],
                memory,
            )
            destination, _ = _resolve_reference(
                destination,
                intent,
                memory,
            )
            resolved["destination"] = _resolve_file_reference(
                destination,
                intent,
            )

        for key in ("source", "target"):
            if key in resolved and isinstance(resolved[key], str):
                resolved[key] = _resolve_file_reference(
                    resolved[key],
                    intent,
                )

        return resolved, ""

    contextual_value = _resolve_context_path(value, memory)
    return _resolve_reference(contextual_value, intent, memory)


def resolve_step(step, memory=None):
    """
    Resolve one planner step against Vyom's existing session memory.
    """

    resolved = copy.deepcopy(step)

    if not isinstance(resolved, dict):
        return resolved

    memory = get_memory() if memory is None else memory
    intent = resolved.get("intent", "")
    value = resolved.get("value", "")

    if "target" in resolved:
        resolved["target"], _ = _resolve_reference(
            resolved["target"],
            intent,
            memory,
        )

    if intent == "rename" and not isinstance(value, dict):

        if not resolved.get("target"):
            target, _ = _recent_file_system_item(memory)
            resolved["target"] = target

        resolved["value"] = _resolve_context_path(value, memory)

    else:
        resolved_value, kind = _resolve_value(value, intent, memory)
        resolved["value"] = resolved_value

        if intent == "open" and kind == "folder":
            resolved["intent"] = "open_folder"

    if intent in ("create_folder", "create_file"):

        value = resolved.get("value", "")

        if (
            isinstance(value, str)
            and value
            and not _is_qualified_path(value)
            and _clean_reference(value) not in REFERENCE_WORDS
        ):
            resolved["value"] = _join_folder(
                memory.get("current_folder", ""),
                value,
            )

    if intent in ("delete", "run", "run_file") and not resolved.get("value"):
        resolved["value"] = resolved.get("target", "")

    if intent in BARE_NAME_FILE_INTENTS.union({"delete"}):
        value = resolved.get("value", "")

        if isinstance(value, str) and value:
            resolved["value"] = _resolve_file_reference(value, intent)

        elif isinstance(value, dict):
            for key in ("source", "target", "path"):
                if key in value and isinstance(value[key], str):
                    value[key] = _resolve_file_reference(value[key], intent)

            if "destination" in value and isinstance(value["destination"], str):
                value["destination"] = _resolve_file_reference(
                    value["destination"],
                    intent,
                )

    if (
        intent in ("pause", "pause_media", "resume", "resume_media")
        and not resolved.get("target")
    ):
        resolved["target"], _ = _generic_reference(memory, intent)

    if (
        intent in ("open_first_result", "play_first_video", "play_second_video")
        and not resolved.get("target")
    ):
        resolved["target"] = _first(memory, "current_url", "last_search")

    return resolved


def resolve_plan(plan, memory=None):
    """
    Return a resolved copy of either a single action or a multi-action plan.
    """

    resolved = copy.deepcopy(plan)

    if not isinstance(resolved, dict):
        return resolved

    memory = get_memory() if memory is None else memory

    if isinstance(resolved.get("steps"), list):
        resolved["steps"] = [
            resolve_step(step, memory)
            for step in resolved["steps"]
        ]
        return resolved

    return resolve_step(resolved, memory)


resolve_context = resolve_plan
