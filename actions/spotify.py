import time
import pyautogui


def play_song(song):

    print(f"Spotify -> Playing: {song}")

    # Wait until Spotify opens
    time.sleep(4)

    # Focus search box
    pyautogui.hotkey("ctrl", "l")

    time.sleep(0.3)

    # Open Spotify search URL in current tab
    pyautogui.write(
        f"https://open.spotify.com/search/{song}",
        interval=0.02
    )

    pyautogui.press("enter")

    # Wait for results
    time.sleep(5)

    # Go to first playable result
    pyautogui.press(
        "tab",
        presses=5,
        interval=0.15
    )

    pyautogui.press("enter")