"""Screenshot capture using a user-profile-relative folder."""

from datetime import datetime
from importlib import import_module
from pathlib import Path
from typing import Any

from vyom_v2.core.contracts import ActionResult


class ScreenshotSkill:
    def __init__(
        self,
        *,
        directory: str | Path | None = None,
        pyautogui_module: Any | None = None,
    ) -> None:
        self.directory = (
            Path(directory).expanduser()
            if directory is not None
            else Path.home() / "Pictures" / "Screenshots"
        )
        self._pyautogui = pyautogui_module or import_module("pyautogui")

    def take_screenshot(self, _: str = "") -> ActionResult:
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = self.directory / f"vyom_{timestamp}.png"
            image = self._pyautogui.screenshot()
            image.save(path)
            if not path.is_file() or path.stat().st_size == 0:
                return ActionResult.fail("Screenshot was not saved.")
        except Exception:
            return ActionResult.fail("Could not take a screenshot.")
        return ActionResult.ok(
            "Screenshot saved.",
            path=str(path),
            response_text=f"Screenshot saved to {path}.",
        )
