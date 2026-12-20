"""Safe application launcher restricted to a small app allowlist."""

import os
from pathlib import Path
import shutil
import subprocess
from typing import Callable

from vyom_v2.core.contracts import ActionResult


ALLOWED_APPS = frozenset({"chrome", "vscode", "notepad", "calculator"})


class AppLauncher:
    def __init__(self, launcher: Callable[[str], object] | None = None) -> None:
        self._launcher = launcher or self._launch

    @staticmethod
    def _launch(executable: str) -> None:
        subprocess.Popen([executable], shell=False)

    @staticmethod
    def _candidates(app_name: str) -> list[str]:
        if app_name == "notepad":
            return ["notepad.exe"]
        if app_name == "calculator":
            return ["calc.exe"]

        local = os.getenv("LOCALAPPDATA", "")
        program_files = os.getenv("ProgramFiles", r"C:\Program Files")
        program_files_x86 = os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")

        if app_name == "chrome":
            return [
                str(Path(local) / "Google/Chrome/Application/chrome.exe") if local else "",
                str(Path(program_files) / "Google/Chrome/Application/chrome.exe"),
                str(Path(program_files_x86) / "Google/Chrome/Application/chrome.exe"),
                "chrome.exe",
            ]
        if app_name == "vscode":
            return [
                str(Path(local) / "Programs/Microsoft VS Code/Code.exe") if local else "",
                str(Path(program_files) / "Microsoft VS Code/Code.exe"),
                "code.exe",
            ]
        return []

    def open(self, app_name: str) -> ActionResult:
        if not isinstance(app_name, str):
            return ActionResult.fail("App name must be text.")
        normalized = app_name.strip().casefold()
        if normalized not in ALLOWED_APPS:
            return ActionResult.fail("That app is not in Vyom's approved app list.")

        candidates = [item for item in self._candidates(normalized) if item]
        executable = next(
            (
                item
                for item in candidates
                if (Path(item).is_file() if ("/" in item or "\\" in item) else shutil.which(item))
            ),
            None,
        )
        if executable is None:
            return ActionResult.fail(f"Could not find {normalized}. Check that it is installed.")

        try:
            self._launcher(executable)
        except Exception:
            return ActionResult.fail(f"Failed to open {normalized}.")
        return ActionResult.ok(f"Opening {normalized}.", app=normalized)
