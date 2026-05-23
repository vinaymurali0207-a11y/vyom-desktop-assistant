import pyautogui
import time

# =========================================
# TYPING COMMANDS
# =========================================

def handle_typing(text):

    original_text = text

    text = text.lower().strip()

    # =====================================
    # TYPE TEXT
    # =====================================

    if text.startswith("type "):

        try:

            content = original_text[5:]

            pyautogui.write(
                content,
                interval=0
            )

            return {
                "success": True,
                "reply": "Typing completed."
            }

        except Exception as e:

            print(e)

            return {
                "success": True,
                "reply": "Typing failed."
            }

    # =====================================
    # ENTER
    # =====================================

    if (
        text == "enter"
        or
        text == "press enter"
        or
        text == "hit enter"
    ):

        pyautogui.press(
            "enter"
        )

        return {
            "success": True,
            "reply": "Pressed enter."
        }

    # =====================================
    # CLEAR EVERYTHING
    # IMPORTANT:
    # MUST COME BEFORE DELETE
    # =====================================

    if (
        "clear text" in text
        or
        "clear everything" in text
        or
        "delete all" in text
        or
        "delete everything" in text
    ):

        pyautogui.hotkey(
            "ctrl",
            "a"
        )

        time.sleep(0.1)

        pyautogui.press(
            "backspace"
        )

        return {
            "success": True,
            "reply": "Cleared text."
        }

    # =====================================
    # BACKSPACE / DELETE SINGLE CHARACTER
    # =====================================

    if (
        text == "backspace"
        or
        text == "delete"
        or
        text == "delete character"
    ):

        pyautogui.press(
            "backspace"
        )

        return {
            "success": True,
            "reply": "Deleted character."
        }

    # =====================================
    # SELECT ALL
    # =====================================

    if "select all" in text:

        pyautogui.hotkey(
            "ctrl",
            "a"
        )

        return {
            "success": True,
            "reply": "Selected everything."
        }

    # =====================================
    # COPY SELECTED
    # =====================================

    if (
        "copy selected" in text
        or
        "copy selection" in text
    ):

        pyautogui.hotkey(
            "ctrl",
            "c"
        )

        return {
            "success": True,
            "reply": "Copied selected text."
        }

    # =====================================
    # NO MATCH
    # =====================================

    return {
        "success": False,
        "reply": ""
    }