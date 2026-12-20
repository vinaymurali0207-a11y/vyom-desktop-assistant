"""Common window and tab shortcuts."""

from importlib import import_module
from typing import Any

from vyom_v2.core.contracts import ActionResult


class WindowSkill:
    def __init__(self, pyautogui_module: Any | None = None) -> None:
        self._pyautogui = pyautogui_module or import_module("pyautogui")

    def _shortcut(self, keys: tuple[str, ...], message: str) -> ActionResult:
        try:
            self._pyautogui.hotkey(*keys)
        except Exception:
            return ActionResult.fail(f"Could not {message.lower()}.")
        return ActionResult.ok(message)

    def new_tab(self, _: str = "") -> ActionResult:
        return self._shortcut(("ctrl", "t"), "Opened a new tab.")

    def new_window(self, _: str = "") -> ActionResult:
        return self._shortcut(("ctrl", "n"), "Opened a new window.")

    def switch_window(self, _: str = "") -> ActionResult:
        return self._shortcut(("alt", "tab"), "Switched window.")

    def close_window(self, _: str = "") -> ActionResult:
        return self._shortcut(("alt", "f4"), "Closed the active window.")

    def minimize_window(self, _: str = "") -> ActionResult:
        return self._shortcut(("win", "down"), "Minimized the active window.")

    def maximize_window(self, _: str = "") -> ActionResult:
        return self._shortcut(("win", "up"), "Maximized the active window.")
