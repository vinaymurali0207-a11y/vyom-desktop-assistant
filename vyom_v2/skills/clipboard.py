"""Clipboard operations using explicit keyboard shortcuts."""

from importlib import import_module
import time
from typing import Any

from vyom_v2.core.contracts import ActionResult


class ClipboardSkill:
    def __init__(
        self,
        *,
        pyautogui_module: Any | None = None,
        pyperclip_module: Any | None = None,
    ) -> None:
        self._pyautogui = pyautogui_module or import_module("pyautogui")
        self._pyperclip = pyperclip_module or import_module("pyperclip")

    def copy_selected(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.hotkey("ctrl", "c")
            time.sleep(0.15)
        except Exception:
            return ActionResult.fail("Could not copy the selection.")
        return ActionResult.ok("Copied the selected content.")

    def copy_all(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.hotkey("ctrl", "a")
            self._pyautogui.hotkey("ctrl", "c")
            time.sleep(0.15)
        except Exception:
            return ActionResult.fail("Could not copy all content.")
        return ActionResult.ok("Copied all content.")

    def paste(self, _: str = "") -> ActionResult:
        try:
            self._pyautogui.hotkey("ctrl", "v")
        except Exception:
            return ActionResult.fail("Could not paste the clipboard.")
        return ActionResult.ok("Pasted the clipboard.")

    def read(self, _: str = "") -> ActionResult:
        try:
            content = self._pyperclip.paste()
        except Exception:
            return ActionResult.fail("Could not read the clipboard.")
        if not isinstance(content, str) or not content:
            return ActionResult.ok(
                "The clipboard is empty.",
                response_text="The clipboard is empty.",
                sensitive_output=True,
            )
        clipped = content[:3000]
        return ActionResult.ok(
            "Read the clipboard.",
            response_text=f"The clipboard contains: {clipped}",
            truncated=len(content) > len(clipped),
            sensitive_output=True,
        )
