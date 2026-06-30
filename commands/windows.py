import re
import pyautogui
import pygetwindow as gw

# =========================================
# WINDOWS COMMANDS
# =========================================

def handle_windows(text):

    text = text.lower().strip()

    # =====================================
    # REMOVE PUNCTUATION
    # =====================================

    text = re.sub(
        r"[^\w\s]",
        "",
        text
    )

    # =====================================
    # STT NORMALIZATION
    # =====================================

    replacements = {

    "di": "the",

    "switch the window": "switch window",
    "switch to another window": "switch window",
    "switch another window": "switch window",

    "change the window": "switch window",
    "change window": "switch window",

    "next window": "switch window",

    "go to another window": "switch window",

    "move to another window": "switch window"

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
    # SWITCH TO SPECIFIC APP
    # =====================================

    if text.startswith("switch to"):

        target = (
            text.replace(
                "switch to",
                ""
            ).strip()
        )

        # =================================
        # REMOVE DUPLICATES
        # =================================

        target = " ".join(
            dict.fromkeys(
                target.split()
            )
        )

        try:

            windows = gw.getAllTitles()

            for title in windows:

                lower_title = title.lower()

                # =============================
                # CHROME
                # =============================

                if (
                    target == "chrome"
                    and
                    "chrome" in lower_title
                ):

                    win = gw.getWindowsWithTitle(
                        title
                    )[0]

                    try:

                        if win.isMinimized:

                            win.restore()

                        win.activate()

                    except:

                        pass

                    return {
                        "success": True,
                        "reply":
                        "Switched to Chrome."
                    }

                # =============================
                # VS CODE
                # =============================

                if (
                    target == "vscode"
                    or
                    target == "vs code"
                ):

                    if (
                        "visual studio code"
                        in lower_title
                        or
                        "code" in lower_title
                    ):

                        win = (
                            gw.getWindowsWithTitle(
                                title
                            )[0]
                        )

                        try:

                            if win.isMinimized:

                                win.restore()

                            win.activate()

                        except:

                            pass

                        return {
                            "success": True,
                            "reply":
                            "Switched to VS Code."
                        }

                # =============================
                # NOTEPAD
                # =============================

                if (
                    target == "notepad"
                    and
                    "notepad" in lower_title
                ):

                    win = gw.getWindowsWithTitle(
                        title
                    )[0]

                    try:

                        if win.isMinimized:

                            win.restore()

                        win.activate()

                    except:

                        pass

                    return {
                        "success": True,
                        "reply":
                        "Switched to Notepad."
                    }

            return {
                "success": True,
                "reply":
                f"{target} window not found."
            }

        except Exception as e:

            print(e)

            return {
                "success": True,
                "reply":
                "Failed to switch app."
            }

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
    # MINIMIZE WINDOW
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
    # MAXIMIZE WINDOW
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
