import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from actions.browser import (
    browser_action,
)

from actions.file_manager import (
    copy,
    create_file,
    create_folder,
    delete,
    move,
    rename,
)

from actions.process_window_manager import (
    bring_to_front,
    close_app,
    get_active_window_title,
    kill_process,
    list_running_apps,
    maximize_window,
    minimize_window,
    restart_app,
    restore_window,
    switch_window,
)

from commands.windows import (
    lock_pc,
    restart_pc,
    shutdown_pc,
    sign_out,
    sleep_pc,
)

from memory import recall, remember
from core.action_router import (
    explicit_target_app,
    is_routable,
    normalize_app,
    route_action,
)
from core.app_manager import open_app
from core.context_resolver import resolve_step
from core.websites import WEBSITES


COLLAPSIBLE_ROUTED_INTENTS = {
    "play",
    "play_song",
    "search",
}


def _run_file(value):

    if not isinstance(value, str) or not value.strip():
        return {
            "success": False,
            "message": "A file path is required.",
        }

    path = Path(
        os.path.expandvars(value.strip().strip("\"'"))
    ).expanduser()

    if not path.is_absolute():
        path = path.resolve()

    if not path.is_file():
        return {
            "success": False,
            "message": f"File not found: {path}",
        }

    try:

        if path.suffix.lower() == ".py":
            subprocess.Popen([sys.executable, str(path)])
        else:
            os.startfile(str(path))

        return {
            "success": True,
            "message": f"Running {path.name}.",
        }

    except OSError as error:
        return {
            "success": False,
            "message": f"Could not run {path.name}: {error}",
        }


def _destination_after_file_action(source, destination):

    if not isinstance(destination, str) or not destination:
        return destination

    destination_path = Path(destination)

    if (
        isinstance(source, str)
        and source
        and not destination_path.is_absolute()
        and len(destination_path.parts) == 1
    ):
        return str(Path(source).with_name(destination))

    return destination


def _remember_current_url(value):

    if not isinstance(value, str):
        return

    normalized = (
        value.lower()
        .replace(".", "")
        .replace(",", "")
        .strip()
    )
    url = value if value.startswith(("http://", "https://")) else WEBSITES.get(
        normalized,
        "",
    )

    if url:
        remember("current_url", url)
        remember("last_url", url)


def _remember_current_app(value):

    app = normalize_app(value) or value
    previous_app = recall("current_app")

    if previous_app and previous_app != app:
        remember("last_app", previous_app)
    elif not recall("last_app"):
        remember("last_app", app)

    remember("current_app", app)


def _routed_step_target_app(step):

    if not isinstance(step, dict):
        return ""

    target_app = step.get(
        "app",
        step.get("target_app", ""),
    )
    app = explicit_target_app(
        step.get("value", ""),
        target_app,
    )

    if app:
        return app

    return normalize_app(step.get("target", ""))


def _collapse_routed_open_steps(steps):

    collapsed = []
    index = 0

    while index < len(steps):

        step = steps[index]
        next_step = steps[index + 1] if index + 1 < len(steps) else None

        if (
            isinstance(step, dict)
            and step.get("intent") == "open"
            and isinstance(next_step, dict)
            and next_step.get("intent", "") in COLLAPSIBLE_ROUTED_INTENTS
        ):
            opened_app = normalize_app(step.get("value", ""))
            routed_app = _routed_step_target_app(next_step)

            if opened_app and (not routed_app or routed_app == opened_app):
                routed_step = deepcopy(next_step)

                if not routed_app:
                    routed_step["target_app"] = opened_app

                collapsed.append(routed_step)
                index += 2
                continue

        collapsed.append(step)
        index += 1

    return collapsed


def execute_plan(plan):

    steps = _collapse_routed_open_steps(plan.get("steps", []))

    if not steps:
        return {
            "success": False,
            "message": "",
        }

    messages = []

    for unresolved_step in steps:

        step = resolve_step(unresolved_step)
        intent = step.get("intent", "")
        value = step.get("value", "")

        print(f"\nExecuting -> {intent}: {value}")

        try:

            if intent in ("open", "open_folder"):
                result = open_app(value)

            elif intent == "create_folder":
                result = create_folder(value)

            elif intent == "create_file":
                result = create_file(value)

            elif intent in ("rename", "move", "copy"):
                if isinstance(value, dict):
                    source = value.get(
                        "source",
                        value.get("target", step.get("target", "")),
                    )
                    destination = value.get("destination", "")
                else:
                    source = step.get("target", "")
                    destination = value

                file_actions = {
                    "rename": rename,
                    "move": move,
                    "copy": copy,
                }
                result = file_actions[intent](source, destination)

            elif intent == "delete":
                result = delete(value or step.get("target", ""))

            elif intent in ("run", "run_file"):
                result = _run_file(value or step.get("target", ""))

            elif intent in (
                "close_app",
                "kill_process",
                "restart_app",
                "list_running_apps",
            ):
                process_actions = {
                    "close_app": close_app,
                    "kill_process": kill_process,
                    "restart_app": restart_app,
                    "list_running_apps": list_running_apps,
                }
                result = process_actions[intent](value)

            elif intent in (
                "minimize_window",
                "maximize_window",
                "restore_window",
                "switch_window",
                "bring_to_front",
            ):
                window_actions = {
                    "minimize_window": minimize_window,
                    "maximize_window": maximize_window,
                    "restore_window": restore_window,
                    "switch_window": switch_window,
                    "bring_to_front": bring_to_front,
                }
                result = window_actions[intent](value)

            elif intent in (
                "lock_pc",
                "sleep_pc",
                "restart_pc",
                "shutdown_pc",
                "sign_out",
            ):
                system_actions = {
                    "lock_pc": lock_pc,
                    "sleep_pc": sleep_pc,
                    "restart_pc": restart_pc,
                    "shutdown_pc": shutdown_pc,
                    "sign_out": sign_out,
                }
                result = system_actions[intent]()

            elif is_routable(intent):
                target_app = step.get(
                    "app",
                    step.get("target_app", ""),
                )

                if not target_app:
                    possible_target = normalize_app(step.get("target", ""))

                    if possible_target:
                        target_app = possible_target

                result = route_action(
                    intent,
                    value,
                    target_app=target_app,
                )

            elif intent == "take_screenshot":
                from commands.screenshot import handle_screenshot

                result = handle_screenshot("take screenshot")

            elif intent == "close_window":
                import pyautogui

                pyautogui.hotkey("alt", "f4")
                result = {
                    "success": True,
                    "message": "Closed the current window.",
                }

            elif intent in (
                "new_tab",
                "close_tab",
                "refresh",
                "back",
                "forward",
            ):
                result = browser_action(intent)

            else:
                result = {
                    "success": False,
                    "message": f"Unknown action: {intent}.",
                }

        except Exception as error:
            print(f"Action Executor Error: {error}")
            result = {
                "success": False,
                "message": f"{intent or 'Action'} failed: {error}",
            }

        if (
            not isinstance(result, dict)
            or "success" not in result
            or "message" not in result
        ):
            result = {
                "success": False,
                "message": (
                    f"{intent or 'Action'} returned an invalid action result."
                ),
            }

        if not result["success"]:
            message = result["message"] or f"{intent or 'Action'} failed."
            print(f"Action failed: {intent}: {message}")
            return {
                "success": False,
                "message": message,
            }

        message = result["message"] or f"Completed {intent}."
        messages.append(message)

        if intent == "open":
            _remember_current_app(value)
            _remember_current_url(value)

        elif intent == "open_folder":
            remember("current_folder", value)

        elif intent == "create_folder":
            remember("last_created_folder", str(value))

        elif intent == "create_file":
            remember("last_file", str(value))
            remember("last_created_file", str(value))

        elif intent in ("rename", "move", "copy"):
            if isinstance(value, dict):
                source = value.get(
                    "source",
                    value.get("target", step.get("target", "")),
                )
                destination = value.get("destination", "")
            else:
                source = step.get("target", "")
                destination = value

            remembered_destination = _destination_after_file_action(
                source,
                destination,
            )
            remember("last_file", remembered_destination)

            if source == recall("last_created_file"):
                remember("last_created_file", remembered_destination)

            if source == recall("last_created_folder"):
                remember("last_created_folder", remembered_destination)

            if source == recall("current_folder"):
                remember("current_folder", remembered_destination)

        elif intent == "delete":
            remember("last_file", str(value))

        elif intent in ("run", "run_file"):
            remember("last_file", str(value))

        elif intent in ("close_app", "kill_process"):
            remember("current_app", "")

        elif intent == "restart_app":
            remember("current_app", value)

        elif intent in (
            "minimize_window",
            "maximize_window",
            "restore_window",
            "switch_window",
            "bring_to_front",
        ):
            window_title = get_active_window_title()

            if window_title:
                remember("current_window", window_title)

            if value and intent in ("switch_window", "bring_to_front"):
                remember("current_app", value)

        elif is_routable(intent):
            routed_action = result.get("action", intent)
            routed_app = result.get("app", "")
            routed_query = result.get("query", value)

            if routed_app and routed_action in ("search", "play"):
                _remember_current_app(routed_app)

            if routed_action == "search":
                remember("last_search", routed_query)
                remember("last_topic", routed_query)

                if result.get("url"):
                    remember("current_url", result["url"])
                    remember("last_url", result["url"])

            elif routed_action == "play":
                current_media = (
                    routed_query
                    or recall("last_search")
                    or recall("current_url")
                )

                if routed_app == "spotify":
                    remember("current_song", current_media)
                elif routed_app == "youtube":
                    remember("current_video", current_media)

            intent = routed_action

        remember("last_command", intent)

    return {
        "success": True,
        "message": " ".join(messages),
    }
