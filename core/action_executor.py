from actions.browser import (
    browser_action,
    search_google,
)

from actions.spotify import play_song

from actions.youtube import (
    play_first_video,
    play_second_video,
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

from memory import remember
from core.app_manager import open_app


def execute_plan(plan):

    steps = plan.get("steps", [])

    if not steps:
        return {
            "success": False,
            "message": "",
        }

    messages = []

    for step in steps:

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
                source = (
                    value.get("source", "")
                    if isinstance(value, dict)
                    else ""
                )
                destination = (
                    value.get("destination", "")
                    if isinstance(value, dict)
                    else ""
                )
                file_actions = {
                    "rename": rename,
                    "move": move,
                    "copy": copy,
                }
                result = file_actions[intent](source, destination)

            elif intent == "delete":
                result = delete(value)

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

            elif intent == "search":
                result = search_google(value)

            elif intent == "play_song":
                result = play_song(value)

            elif intent == "play_first_video":
                result = play_first_video()

            elif intent == "play_second_video":
                result = play_second_video()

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
            remember("current_app", value)
            remember("last_app", value)

        elif intent == "open_folder":
            remember("current_folder", value)

        elif intent == "create_folder":
            remember("last_created_folder", str(value))

        elif intent == "create_file":
            remember("last_file", str(value))
            remember("last_created_file", str(value))

        elif intent in ("rename", "move", "copy"):
            destination = (
                value.get("destination", "")
                if isinstance(value, dict)
                else ""
            )
            remember("last_file", destination)

        elif intent == "delete":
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

        elif intent == "search":
            remember("last_search", value)
            remember("last_topic", value)

        elif intent == "play_song":
            remember("current_song", value)

        remember("last_command", intent)

    return {
        "success": True,
        "message": " ".join(messages),
    }
