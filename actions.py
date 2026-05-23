import os
import webbrowser
import pyautogui

# =========================================
# APP REGISTRY
# =========================================

apps = {

    "chrome":
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",

    "notepad":
    "notepad.exe",

    "calculator":
    "calc.exe"

}

# =========================================
# EXECUTE ACTION
# =========================================

def execute_action(action, value):

    action = action.lower().strip()

    value = value.lower().strip()

    # =====================================
    # OPEN APP
    # =====================================

    if action == "open_app":

        if value in apps:

            try:

                os.startfile(
                    apps[value]
                )

                return True

            except Exception as e:

                print(e)

                return False

    # =====================================
    # SEARCH GOOGLE
    # =====================================

    if action == "search_google":

        webbrowser.open(
            f"https://www.google.com/search?q={value}"
        )

        return True

    # =====================================
    # TYPE TEXT
    # =====================================

    if action == "type_text":

        pyautogui.write(
            value,
            interval=0
        )

        return True

    return False