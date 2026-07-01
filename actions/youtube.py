import time
import pyautogui


def search_video(query):

    print(f"YouTube -> Searching: {query}")

    # Wait until YouTube finishes loading
    time.sleep(3)

    # Focus search box
    pyautogui.press("/")

    time.sleep(0.3)

    # Clear existing text
    pyautogui.hotkey("ctrl", "a")

    pyautogui.press("backspace")

    # Type search
    pyautogui.write(
        query,
        interval=0.03
    )

    pyautogui.press("enter")

    time.sleep(2)


def play_first_video():

    print("YouTube -> Playing first video")

    try:
        time.sleep(2)

        pyautogui.press("tab")

        pyautogui.press("enter")

        return {
            "success": True,
            "message": "Playing the first YouTube video.",
        }

    except Exception as error:
        print(f"YouTube Error: {error}")
        return {
            "success": False,
            "message": f"Could not play the first YouTube video: {error}",
        }


def play_second_video():

    print("YouTube -> Playing second video")

    try:
        time.sleep(2)

        pyautogui.press("tab", presses=2)

        pyautogui.press("enter")

        return {
            "success": True,
            "message": "Playing the second YouTube video.",
        }

    except Exception as error:
        print(f"YouTube Error: {error}")
        return {
            "success": False,
            "message": f"Could not play the second YouTube video: {error}",
        }
