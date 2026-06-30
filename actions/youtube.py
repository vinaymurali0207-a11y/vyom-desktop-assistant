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

    time.sleep(2)

    pyautogui.press("tab")

    pyautogui.press("enter")


def play_second_video():

    print("YouTube -> Playing second video")

    time.sleep(2)

    pyautogui.press("tab", presses=2)

    pyautogui.press("enter")