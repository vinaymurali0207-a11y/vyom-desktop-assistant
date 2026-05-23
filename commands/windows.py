import pyautogui
import pygetwindow as gw

# =========================================
# WINDOWS COMMANDS
# =========================================

def handle_windows(text):

    text = text.lower().strip()

    # =====================================
    # STT NORMALIZATION
    # =====================================

    replacements = {

        "di": "the",
        "switch the window": "switch window",
        "switch to another window": "switch window",
        "switch another window": "switch window"

    }

    for old, new in replacements.items():

        text = text.replace(
            old,
            new
        )

    # =====================================
    # GET ACTIVE WINDOW
    # =====================================

    active_window = ""

    try:

        current = gw.getActiveWindow()

        if current:

            active_window = (
                current.title.lower()
            )

    except:

        pass

    # =====================================
    # NEW TAB
    # =====================================

    if "new tab" in text:

        pyautogui.keyDown("ctrl")

        pyautogui.press("t")

        pyautogui.keyUp("ctrl")

        return {
            "success": True,
            "reply": "Opened new tab."
        }

    # =====================================
    # NEW WINDOW
    # =====================================

    if "new window" in text:

        # =================================
        # VS CODE
        # =================================

        if (
            "visual studio code"
            in active_window
            or
            "code"
            in active_window
        ):

            pyautogui.keyDown("ctrl")

            pyautogui.keyDown("shift")

            pyautogui.press("n")

            pyautogui.keyUp("shift")

            pyautogui.keyUp("ctrl")

        # =================================
        # NORMAL APPS
        # =================================

        else:

            pyautogui.keyDown("ctrl")

            pyautogui.press("n")

            pyautogui.keyUp("ctrl")

        return {
            "success": True,
            "reply": "Opened new window."
        }

    # =====================================
    # SWITCH WINDOW
    # =====================================

    if (
        "switch window" in text
        or
        "another window" in text
    ):

        pyautogui.keyDown("alt")

        pyautogui.press("tab")

        pyautogui.keyUp("alt")

        return {
            "success": True,
            "reply": "Switching window."
        }

    # =====================================
    # CLOSE WINDOW
    # =====================================

    if text.startswith("close"):

        pyautogui.keyDown("alt")

        pyautogui.press("f4")

        pyautogui.keyUp("alt")

        return {
            "success": True,
            "reply": "Closing window."
        }

    # =====================================
    # MINIMIZE
    # =====================================

    if "minimize" in text:

        pyautogui.hotkey(
            "win",
            "down"
        )

        return {
            "success": True,
            "reply": "Minimizing window."
        }

    # =====================================
    # MAXIMIZE
    # =====================================

    if "maximize" in text:

        pyautogui.hotkey(
            "win",
            "up"
        )

        return {
            "success": True,
            "reply": "Maximizing window."
        }

    # =====================================
    # NO MATCH
    # =====================================

    return {
        "success": False,
        "reply": ""
    }