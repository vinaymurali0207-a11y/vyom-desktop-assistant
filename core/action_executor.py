import os
import logging
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from runtime_debug import (
    log_runtime_checkpoint,
)

from actions.browser import (
    BROWSER_INTENTS,
    browser_action,
)

from actions.file_manager import (
    append_text,
    copy,
    create_file,
    create_folder,
    delete,
    delete_file,
    delete_folder,
    get_file_info,
    move,
    open_file,
    open_folder,
    read_text_file,
    rename,
    search_file,
    search_folder,
    write_text_file,
    duplicate,
    recent_files,
    empty_recycle_bin,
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
    snap_window,
    new_window,
)

from commands.windows import (
    cancel_shutdown,
    lock_pc,
    restart_pc,
    shutdown_pc,
    sign_out,
    sleep_pc,
    hibernate_pc,
    monitor_off,
)
from commands import display as display_controls

from memory import recall, remember
from core.action_router import (
    explicit_target_app,
    is_routable,
    normalize_app,
    route_action,
)
from core.app_manager import open_app
from core.context_resolver import resolve_step
from core.folders import resolve_path
from core.websites import WEBSITES

from commands.screenshot import (
    take_screenshot,
    region_screenshot,
    window_screenshot,
    open_screenshots_folder,
    open_latest_screenshot,
    copy_screenshot,
)
from actions.keyboard_actions import KEYBOARD_ACTIONS


logger = logging.getLogger(__name__)

MIN_COMMAND_CONFIDENCE = 0.75
LOW_CONFIDENCE_MESSAGE = "I didn't understand. Could you repeat that?"
ACTION_STATUSES = {
    "SUCCESS",
    "FAILED",
    "NOT SUPPORTED",
    "PERMISSION DENIED",
    "ALREADY IN DESIRED STATE",
    "UNKNOWN ERROR",
}


def _user_facing_failure(intent, message):
    """Hide implementation details while retaining useful validation errors."""
    message = str(message or "").strip()
    # Browser V3 deliberately exposes stage-aware failures so callers can
    # distinguish window activation, CDP, page, selector, and result stages.
    # Keep those diagnostics intact; replacing them with a generic sentence
    # makes a real browser failure look like an unrelated action failure.
    if message.startswith("Stage:"):
        return message
    technical_markers = (
        "traceback",
        "exception",
        "[errno",
        "return code",
        "failed:",
        "error:",
    )
    if any(marker in message.lower() for marker in technical_markers):
        return "I couldn't complete that action. Please try again."
    return message or f"I couldn't complete {intent or 'that action'}."


COLLAPSIBLE_ROUTED_INTENTS = {
    "play",
    "play_song",
    "search",
}


def _is_supported_browser(value):

    return normalize_app(value) in ("chrome", "edge")


def _looks_like_url(value):

    if not isinstance(value, str):
        return False

    value = value.strip()

    return bool(
        value.startswith(("http://", "https://"))
        or re.match(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}([/?#].*)?$", value)
    )


def _run_file(value):

    if not isinstance(value, str) or not value.strip():
        return {
            "success": False,
            "message": "A file path is required.",
        }

    try:
        path = resolve_path(value.strip().strip("\"'"))
    except ValueError as error:
        return {
            "success": False,
            "message": str(error),
        }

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


def _set_volume(level):
    try:
        level_val = int(level)
    except (ValueError, TypeError):
        return {"success": False, "status": "FAILED", "message": "Invalid volume level."}
    if not 0 <= level_val <= 100:
        return {"success": False, "status": "FAILED", "message": "Volume must be between 0% and 100%."}
    try:
        from commands import media
        return media.set_volume(level_val)
    except Exception:
        logger.exception("Verified volume control failed")
        return {
            "success": False,
            "status": "NOT SUPPORTED",
            "message": "Windows could not verify volume control on this device.",
        }


def _run_brightness_powershell(command):
    """Run a bounded PowerShell brightness command without shell quoting."""
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            command,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Windows brightness API failed")
    return result.stdout.strip()


def _set_brightness_wmi(level):
    return display_controls.set_wmi_brightness(level)


def _set_brightness_ddc_fallback(level=None, change=None):
    try:
        if level is None:
            values = display_controls.get_ddc_brightness()
            if not values:
                raise NotImplementedError
            level = max(0, min(100, values[0] + int(change or 0)))
        actual = display_controls.set_ddc_brightness(level)
        return {
            "success": True,
            "status": "SUCCESS",
            "message": f"Brightness set to {actual}%.",
        }
    except NotImplementedError:
        return None
    except Exception:
        logger.exception("DDC/CI brightness fallback failed")
        return None


def _set_brightness_fallback(level=None, change=None):
    """Use optional brightness backends, with read-back verification."""
    try:
        import screen_brightness_control as brightness

        if level is None:
            current = brightness.get_brightness(display=0)
            if isinstance(current, (list, tuple)):
                current = current[0]
            level = max(0, min(100, int(current) + int(change)))
        brightness.set_brightness(int(level))
        actual = brightness.get_brightness(display=0)
        if isinstance(actual, (list, tuple)):
            actual = actual[0] if actual else None
        if actual is None or abs(int(actual) - int(level)) > 2:
            raise RuntimeError("brightness library read-back did not change")
        return {
            "success": True,
            "status": "SUCCESS",
            "message": f"Brightness set to {int(level)}%.",
        }
    except ImportError:
        ddc_result = _set_brightness_ddc_fallback(level=level, change=change)
        if ddc_result:
            return ddc_result
    except Exception:
        logger.exception("screen_brightness_control fallback failed")
        ddc_result = _set_brightness_ddc_fallback(level=level, change=change)
        if ddc_result:
            return ddc_result

    return {
        "success": False,
        "status": "NOT SUPPORTED",
        "message": (
            "Windows could not verify a brightness change. The display may be an "
            "unsupported external monitor, a desktop without a controllable panel, "
            "or WMI/DDC/CI may be unavailable."
        ),
    }


def _set_brightness(level):
    try:
        match = re.fullmatch(r"\s*(\d{1,3})\s*%?\s*", str(level or ""))
        if not match:
            raise ValueError
        level = int(match.group(1))
    except (TypeError, ValueError):
        return {
            "success": False,
            "status": "FAILED",
            "message": "Brightness must be a percentage from 0 to 100.",
        }

    if not 0 <= level <= 100:
        return {
            "success": False,
            "status": "FAILED",
            "message": "Brightness must be between 0% and 100%.",
        }

    try:
        _set_brightness_wmi(level)
        return {
            "success": True,
            "status": "SUCCESS",
            "message": f"Brightness set to {level}%.",
        }
    except Exception:
        logger.exception("WMI brightness set failed")
        fallback = _set_brightness_fallback(level=level)
        if (
            not fallback.get("success")
            and "access denied" in str(sys.exc_info()[1]).lower()
        ):
            fallback["status"] = "PERMISSION DENIED"
            fallback["message"] = "Windows denied access to the display brightness interface."
        return fallback


def _adjust_brightness(change):
    try:
        current = display_controls.get_wmi_brightness()
        level = max(0, min(100, current + int(change)))
        _set_brightness_wmi(level)
        actual = display_controls.get_wmi_brightness()
        if abs(actual - level) > 1:
            raise RuntimeError(f"WMI brightness read-back was {actual}%")
        if actual == current:
            return {
                "success": False,
                "status": "ALREADY IN DESIRED STATE",
                "message": f"Brightness is already {actual}%.",
            }
        message = (
            f"Brightness increased to {actual}%."
            if change > 0 else f"Brightness decreased to {actual}%."
        )
        return {"success": True, "status": "SUCCESS", "message": message}
    except Exception:
        logger.exception("WMI brightness adjustment failed")
        return _set_brightness_fallback(change=change)

def _validate_execution_plan(plan):
    """Validate every step before the first desktop action is dispatched."""
    if not isinstance(plan, dict) or not isinstance(plan.get("steps"), list):
        return False, LOW_CONFIDENCE_MESSAGE

    for step in plan["steps"]:
        if not isinstance(step, dict) or not str(step.get("intent", "")).strip():
            return False, LOW_CONFIDENCE_MESSAGE

        # Plans created before confidence was introduced remain compatible.
        confidence = step.get("confidence", 1.0)
        if isinstance(confidence, bool):
            return False, LOW_CONFIDENCE_MESSAGE
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            return False, LOW_CONFIDENCE_MESSAGE

        if not 0.0 <= confidence <= 1.0 or confidence < MIN_COMMAND_CONFIDENCE:
            logger.info(
                "Blocked low-confidence action %s (confidence=%s)",
                step.get("intent"),
                confidence,
            )
            return False, LOW_CONFIDENCE_MESSAGE

    return True, ""


def execute_plan(plan):
    log_runtime_checkpoint("Entering executor")

    valid, validation_message = _validate_execution_plan(plan)
    if not valid:
        return {"success": False, "message": validation_message}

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

            if intent == "clarification":
                # Return the question directly as a user-facing message.
                # Stop execution of any following steps.
                return {
                    "success": False,
                    "status": "CLARIFICATION",
                    "message": str(value) if value else "Could you clarify what you meant?",
                }

            elif intent == "open" and _is_supported_browser(value):
                intent = "open_browser"
                result = browser_action(intent, value)

            elif intent == "open" and _looks_like_url(value):
                intent = "open_url"
                result = browser_action(intent, value)

            elif intent == "open_folder":
                from core.folders import is_special_folder
                if is_special_folder(value):
                    result = open_app(value)
                else:
                    result = open_folder(value)

            elif intent == "open":
                is_folder = False
                is_file_path = False
                try:
                    from core.folders import is_filesystem_folder, resolve_path
                    if is_filesystem_folder(value):
                        is_folder = True
                    else:
                        resolved = resolve_path(value)
                        if resolved.is_dir():
                            is_folder = True
                        elif resolved.is_file():
                            is_file_path = True
                except Exception:
                    pass

                if is_folder:
                    result = open_folder(value)
                elif is_file_path:
                    result = open_file(value)
                else:
                    result = open_app(value)

            elif intent == "open_file":
                result = open_file(value)

            elif intent == "search_file":
                result = search_file(value)

            elif intent == "search_folder":
                result = search_folder(value)

            elif intent == "read_file":
                result = read_text_file(value)

            elif intent == "write_file":
                result = write_text_file(value)

            elif intent == "append_text":
                result = append_text(value)

            elif intent == "get_file_info":
                result = get_file_info(value)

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

            elif intent == "duplicate":
                result = duplicate(value)

            elif intent == "recent_files":
                result = recent_files(value)

            elif intent == "empty_recycle_bin":
                result = empty_recycle_bin()

            elif intent == "delete_file":
                result = delete_file(value or step.get("target", ""))

            elif intent == "delete_folder":
                result = delete_folder(value or step.get("target", ""))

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
                "snap_window",
                "new_window",
            ):
                window_actions = {
                    "minimize_window": minimize_window,
                    "maximize_window": maximize_window,
                    "restore_window": restore_window,
                    "switch_window": switch_window,
                    "bring_to_front": bring_to_front,
                    "snap_window": snap_window,
                    "new_window": new_window,
                }
                if intent == "new_window":
                    result = new_window()
                else:
                    result = window_actions[intent](value)

            elif intent in (
                "lock_pc",
                "sleep_pc",
                "restart_pc",
                "shutdown_pc",
                "sign_out",
                "hibernate_pc",
                "monitor_off",
                "cancel_shutdown",
            ):
                system_actions = {
                    "lock_pc": lock_pc,
                    "sleep_pc": sleep_pc,
                    "restart_pc": restart_pc,
                    "shutdown_pc": shutdown_pc,
                    "sign_out": sign_out,
                    "hibernate_pc": hibernate_pc,
                    "monitor_off": monitor_off,
                    "cancel_shutdown": cancel_shutdown,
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

            elif intent in (
                "take_screenshot",
                "region_screenshot",
                "window_screenshot",
                "open_screenshots_folder",
                "open_latest_screenshot",
                "copy_screenshot",
            ):
                screenshot_actions = {
                    "take_screenshot": take_screenshot,
                    "region_screenshot": region_screenshot,
                    "window_screenshot": window_screenshot,
                    "open_screenshots_folder": open_screenshots_folder,
                    "open_latest_screenshot": open_latest_screenshot,
                    "copy_screenshot": copy_screenshot,
                }
                result = screenshot_actions[intent]()

            elif intent == "close_window":
                import pyautogui

                pyautogui.hotkey("alt", "f4")
                result = {
                    "success": True,
                    "status": "SUCCESS",
                    "message": "Closed the current window.",
                }

            elif intent == "set_volume":
                result = _set_volume(value)

            elif intent == "brightness_up":
                result = _adjust_brightness(10)

            elif intent == "brightness_down":
                result = _adjust_brightness(-10)

            elif intent == "set_brightness":
                result = _set_brightness(value)

            elif intent in KEYBOARD_ACTIONS:
                action_func = KEYBOARD_ACTIONS[intent]
                import inspect
                sig = inspect.signature(action_func)
                if len(sig.parameters) > 0:
                    result = action_func(value)
                else:
                    result = action_func()

            elif intent in BROWSER_INTENTS:
                result = browser_action(intent, value)

            else:
                result = {
                    "success": False,
                    "message": f"Unknown action: {intent}.",
                }

        except Exception:
            logger.exception("Action executor failed for %s", intent)
            result = {
                "success": False,
                "message": "I couldn't complete that action. Please try again.",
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

        result.setdefault(
            "status",
            "SUCCESS" if result.get("success") else "FAILED",
        )
        if result["status"] not in ACTION_STATUSES:
            result["success"] = False
            result["status"] = "UNKNOWN ERROR"
            result["message"] = f"{intent or 'Action'} returned an invalid status."

        if not result["success"]:
            message = _user_facing_failure(intent, result["message"])
            print(f"Action failed: {intent}: {message}")
            return {
                "success": False,
                "status": result["status"],
                "message": message,
            }

        message = result["message"] or f"Completed {intent}."
        messages.append(message)

        if result.get("site"):
            remember("current_site", result["site"])

        if result.get("title"):
            remember("last_page_title", result["title"])
            remember("current_page_title", result["title"])

        if intent == "open":
            _remember_current_app(value)
            _remember_current_url(value)

        elif intent == "open_browser":
            # Track the newly opened browser as the current app and site context.
            browser_name = result.get("browser", str(value or "").lower().strip())
            if browser_name:
                _remember_current_app(browser_name)
                remember("current_browser", browser_name)
            if result.get("url"):
                remember("current_url", result["url"])
                remember("last_url", result["url"])

        elif intent in BROWSER_INTENTS:
            if result.get("url"):
                remember("current_url", result["url"])
                remember("last_url", result["url"])

            if result.get("title"):
                remember("last_page_title", result["title"])
                remember("current_page_title", result["title"])

        elif intent == "open_folder":
            remember("current_folder", value)

        elif intent == "create_folder":
            remember("last_created_folder", str(value))

        elif intent == "create_file":
            remember("last_file", str(value))
            remember("last_created_file", str(value))

        elif intent in ("open_file", "read_file", "write_file", "append_text", "get_file_info"):
            remember("last_file", str(value))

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

        elif intent in ("delete", "delete_file", "delete_folder"):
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
                remember("current_site", routed_app)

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
        "status": "SUCCESS",
        "message": " ".join(messages),
    }
