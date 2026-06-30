from actions.browser import (
    search_google,
    browser_action,
)

from actions.spotify import play_song

from actions.youtube import (
    play_first_video,
    play_second_video,
)

from memory import remember
from core.app_manager import open_app


def execute_plan(plan):

    steps = plan.get("steps", [])

    for step in steps:

        intent = step.get("intent", "")
        value = step.get("value", "")

        print(f"\nExecuting -> {intent}: {value}")

        # ---------------------------------
        # OPEN APP / WEBSITE
        # ---------------------------------

        if intent == "open":

            if open_app(value):

                remember("current_app", value)
                remember("last_app", value)
                remember("last_command", "open")

        # ---------------------------------
        # OPEN FOLDER
        # ---------------------------------

        elif intent == "open_folder":

            if open_app(value):

                remember("current_folder", value)
                remember("last_command", "open_folder")

        # ---------------------------------
        # SEARCH
        # ---------------------------------

        elif intent == "search":

            search_google(value)

            remember("last_search", value)
            remember("last_topic", value)
            remember("last_command", "search")

        # ---------------------------------
        # SPOTIFY
        # ---------------------------------

        elif intent == "play_song":

            play_song(value)

            remember("current_song", value)
            remember("last_command", "play_song")

        # ---------------------------------
        # YOUTUBE
        # ---------------------------------

        elif intent == "play_first_video":

            play_first_video()

            remember("last_command", "play_first_video")

        elif intent == "play_second_video":

            play_second_video()

            remember("last_command", "play_second_video")

        # ---------------------------------
        # SCREENSHOT
        # ---------------------------------

        elif intent == "take_screenshot":

            from commands.screenshot import handle_screenshot

            handle_screenshot("take screenshot")

            remember("last_command", "take_screenshot")

        # ---------------------------------
        # CLOSE WINDOW
        # ---------------------------------

        elif intent == "close_window":

            import pyautogui

            pyautogui.hotkey("alt", "f4")

            remember("last_command", "close_window")

        # ---------------------------------
        # BROWSER COMMANDS
        # ---------------------------------

        elif intent in (

            "new_tab",
            "close_tab",
            "refresh",
            "back",
            "forward"

        ):

            browser_action(intent)

            remember("last_command", intent)

        # ---------------------------------
        # UNKNOWN
        # ---------------------------------

        else:

            print(f"Unknown intent: {intent}")