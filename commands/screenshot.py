import pyautogui
from datetime import datetime

# =========================================
# SCREENSHOT COMMANDS
# =========================================

def handle_screenshot(text):

    text = text.lower().strip()

    # =====================================
    # VALID SCREENSHOT COMMANDS
    # =====================================

    valid_commands = [

        "screenshot",
        "take screenshot",
        "take a screenshot"

    ]

    # =====================================
    # TAKE SCREENSHOT
    # =====================================

    if any(
        text.startswith(cmd)
        for cmd in valid_commands
    ):

        try:

            screenshot = (
                pyautogui.screenshot()
            )

            timestamp = datetime.now().strftime(
                "%Y%m%d_%H%M%S"
            )

            path = (
                r"C:\Users\Admin1\OneDrive"
                r"\Pictures\Screenshots"
                rf"\screenshot_{timestamp}.png"
            )

            screenshot.save(path)

            return {
                "success": True,
                "message":
                "Screenshot saved successfully."
            }

        except Exception as e:

            print(e)

            return {
                "success": False,
                "message": f"Screenshot failed: {e}"
            }

    # =====================================
    # ASK SCREENSHOT LOCATION
    # =====================================

    if (
        "where" in text
        and
        "screenshot" in text
    ):

        return {
            "success": True,
            "message":
            (
                "Screenshots are saved in "
                "your Pictures Screenshots folder."
            )
        }

    # =====================================
    # NO MATCH
    # =====================================

    return {
        "success": False,
        "message": ""
    }
