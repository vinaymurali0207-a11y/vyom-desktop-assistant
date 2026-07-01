import time
import pyautogui


def play_song(song):

    if not isinstance(song, str) or not song.strip():
        return {
            "success": False,
            "message": "A song name is required.",
        }

    print(f"Spotify -> Playing: {song}")

    try:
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

        return {
            "success": True,
            "message": f"Playing {song} on Spotify.",
        }

    except Exception as error:
        print(f"Spotify Error: {error}")
        return {
            "success": False,
            "message": f"Could not play {song}: {error}",
        }
