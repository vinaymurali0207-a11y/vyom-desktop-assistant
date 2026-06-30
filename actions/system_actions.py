import time
import pyautogui
import webbrowser
import subprocess

# =========================================
# OPEN CHROME
# =========================================

def open_chrome():

    try:

        chrome_path = (
            r"C:\Program Files"
            r"\Google\Chrome\Application"
            r"\chrome.exe"
        )

        subprocess.Popen([chrome_path])

        return True

    except Exception:

        try:

            webbrowser.open("https://google.com")

            return True

        except Exception:

            return False


# =========================================
# OPEN URL
# =========================================

def open_url(url, site=None):

    try:

        webbrowser.open(url)

        return True

    except Exception:

        return False


# =========================================
# TYPE TEXT
# =========================================

def type_text(text):

    try:

        time.sleep(1)

        pyautogui.write(
            text,
            interval=0
        )

        return True

    except Exception:

        return False


# =========================================
# PRESS ENTER
# =========================================

def press_enter():

    try:

        pyautogui.press("enter")

        return True

    except Exception:

        return False