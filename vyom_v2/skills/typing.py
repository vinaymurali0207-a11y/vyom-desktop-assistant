"""Keyboard typing and editing actions."""

from importlib import import_module
from typing import Any

from vyom_v2.core.contracts import ActionResult


class TypingSkill:
    def __init__(self, pyautogui_module: Any | None = None) -> None:
        self._pyautogui = pyautogui_module or import_module("pyautogui")

    def type_text(self, value: str) -> ActionResult:
        if not isinstance(value, str) or not value:
            return ActionResult.fail("There is no text to type.")
        if len(value) > 2000:
            return ActionResult.fail("The text is too long to type in one action.")
        try:
            self._pyautogui.write(value, interval=0)
        except Exception:
            return ActionResult.fail("Could not type into the active window.")
        return ActionResult.ok("Typing completed.")

    def press_enter(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.press("enter")
        except Exception:
            return ActionResult.fail("Could not press Enter.")
        return ActionResult.ok("Pressed Enter.")

    def clear_text(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.hotkey("ctrl", "a")
            self._pyautogui.press("backspace")
        except Exception:
            return ActionResult.fail("Could not clear the selected text.")
        return ActionResult.ok("Cleared the selected text.")

    def delete_character(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.press("backspace")
        except Exception:
            return ActionResult.fail("Could not delete the previous character.")
        return ActionResult.ok("Deleted the previous character.")

    def select_all(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.hotkey("ctrl", "a")
        except Exception:
            return ActionResult.fail("Could not select all text.")
        return ActionResult.ok("Selected all text.")
