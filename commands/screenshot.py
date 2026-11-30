"""
Screenshot actions for Vyom.

Every function returns ``{"success": bool, "message": str}``.
"""

import os
from datetime import datetime
from pathlib import Path

import pyautogui

from core.folders import FOLDERS


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def _screenshots_folder():
    """Return the screenshots folder path, creating it if needed."""
    # Try OneDrive Pictures/Screenshots first, then local Pictures/Screenshots
    pictures = FOLDERS.get("pictures", "")

    if pictures and isinstance(pictures, str):
        folder = Path(pictures) / "Screenshots"
    else:
        folder = Path.home() / "Pictures" / "Screenshots"

    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _screenshot_path():
    """Generate a timestamped screenshot file path."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return _screenshots_folder() / f"screenshot_{timestamp}.png"


def _latest_screenshot():
    """Find the most recently modified image file in the screenshots folder."""
    folder = _screenshots_folder()

    if not folder.is_dir():
        return None

    image_extensions = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
    images = [
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in image_extensions
    ]

    if not images:
        return None

    return max(images, key=lambda f: f.stat().st_mtime)


# ---------------------------------------------------------
# Actions
# ---------------------------------------------------------

def take_screenshot():
    """Capture the entire screen and save to the screenshots folder."""
    try:
        path = _screenshot_path()
        screenshot = pyautogui.screenshot()
        screenshot.save(str(path))

        return {
            "success": True,
            "message": f"Screenshot saved to {path.name}.",
            "path": str(path),
        }
    except Exception as error:
        print(f"Screenshot Error: {error}")
        return {
            "success": False,
            "message": f"Screenshot failed: {error}",
        }


def region_screenshot():
    """Open the Windows Snip & Sketch tool for a region screenshot."""
    try:
        pyautogui.hotkey("win", "shift", "s")
        return {
            "success": True,
            "message": "Snipping tool opened. Select a region to capture.",
        }
    except Exception as error:
        print(f"Screenshot Error: {error}")
        return {
            "success": False,
            "message": f"Region screenshot failed: {error}",
        }


def window_screenshot():
    """Capture only the active window to the clipboard."""
    try:
        pyautogui.hotkey("alt", "printscreen")
        return {
            "success": True,
            "message": "Active window captured to clipboard.",
        }
    except Exception as error:
        print(f"Screenshot Error: {error}")
        return {
            "success": False,
            "message": f"Window screenshot failed: {error}",
        }


def copy_screenshot():
    """Take a full-screen screenshot and copy it to the clipboard."""
    try:
        pyautogui.press("printscreen")
        return {
            "success": True,
            "message": "Screenshot copied to clipboard.",
        }
    except Exception as error:
        print(f"Screenshot Error: {error}")
        return {
            "success": False,
            "message": f"Copy screenshot failed: {error}",
        }


def open_screenshots_folder():
    """Open the screenshots folder in Explorer."""
    try:
        folder = _screenshots_folder()
        os.startfile(str(folder))
        return {
            "success": True,
            "message": f"Opened screenshots folder.",
        }
    except Exception as error:
        print(f"Screenshot Error: {error}")
        return {
            "success": False,
            "message": f"Could not open screenshots folder: {error}",
        }


def open_latest_screenshot():
    """Open the most recent screenshot file."""
    try:
        latest = _latest_screenshot()

        if not latest:
            return {
                "success": False,
                "message": "No screenshots found.",
            }

        os.startfile(str(latest))
        return {
            "success": True,
            "message": f"Opened {latest.name}.",
            "path": str(latest),
        }
    except Exception as error:
        print(f"Screenshot Error: {error}")
        return {
            "success": False,
            "message": f"Could not open latest screenshot: {error}",
        }


# ---------------------------------------------------------
# Legacy compatibility
# ---------------------------------------------------------

def handle_screenshot(text):
    """
    Legacy entry point kept for backward compatibility with router.py.
    Delegates to the proper action functions above.
    """
    text = text.lower().strip()

    if any(
        text.startswith(cmd)
        for cmd in ("screenshot", "take screenshot", "take a screenshot")
    ):
        return take_screenshot()

    if "where" in text and "screenshot" in text:
        return {
            "success": True,
            "message": (
                "Screenshots are saved in "
                "your Pictures Screenshots folder."
            ),
        }

    return {"success": False, "message": ""}
