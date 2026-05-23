import time

import pyautogui
import pyperclip

# =========================================
# MEMORY
# =========================================

LAST_COPIED_TEXT = ""

# =========================================
# CLIPBOARD COMMANDS
# =========================================

def handle_clipboard(text):

    global LAST_COPIED_TEXT

    text = text.lower().strip()

    # =====================================
    # COPY
    # =====================================

    if text.startswith("copy"):

        try:

            print("\nCopying.\n")

            # =============================
            # COPY EVERYTHING
            # =============================

            if (
                "everything" in text
                or
                "all" in text
            ):

                pyautogui.hotkey(
                    "ctrl",
                    "a"
                )

                time.sleep(0.2)

            pyautogui.hotkey(
                "ctrl",
                "c"
            )

            time.sleep(0.2)

            LAST_COPIED_TEXT = (
                pyperclip.paste()
            )

            return {
                "success": True,
                "reply": "Copied successfully."
            }

        except Exception as e:

            print(e)

            return {
                "success": True,
                "reply": "Copy failed."
            }

    # =====================================
    # PASTE
    # =====================================

    if text.startswith("paste"):

        try:

            pyautogui.hotkey(
                "ctrl",
                "v"
            )

            return {
                "success": True,
                "reply": "Pasted successfully."
            }

        except Exception as e:

            print(e)

            return {
                "success": True,
                "reply": "Paste failed."
            }

    # =====================================
    # READ CLIPBOARD
    # =====================================

    if (
        "what did you copy" in text
        or
        "what is copied" in text
        or
        "read clipboard" in text
    ):

        if LAST_COPIED_TEXT.strip():

            short_text = (
                LAST_COPIED_TEXT[:300]
            )

            return {
                "success": True,
                "reply": short_text
            }

        return {
            "success": True,
            "reply": "Clipboard is empty."
        }

    # =====================================
    # NO MATCH
    # =====================================

    return {
        "success": False,
        "reply": ""
    }