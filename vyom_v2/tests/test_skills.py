"""Unit tests for deterministic desktop command parsing and skills."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from vyom_v2.core import ActionRequest
from vyom_v2.skills.apps import AppLauncher
from vyom_v2.skills.browser import BrowserSkill
from vyom_v2.skills.command_parser import DesktopCommandParser
from vyom_v2.skills.screenshot import ScreenshotSkill
from vyom_v2.skills.typing import TypingSkill
from vyom_v2.skills.windows import WindowSkill


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = DesktopCommandParser()

    def test_type_command_preserves_original_case_and_trailing_spaces(self):
        plan = self.parser("type Hello Vinay!  ")
        self.assertEqual(plan.action, ActionRequest("type_text", "Hello Vinay!  "))

    def test_search_preserves_query_case(self):
        plan = self.parser("Search for Python 3.13 Windows")
        self.assertEqual(plan.action.value, "Python 3.13 Windows")

    def test_known_apps_and_websites_are_allowlisted(self):
        self.assertEqual(self.parser("open Chrome").action.value, "chrome")
        self.assertEqual(self.parser("open YouTube").action.value, "youtube")
        self.assertIsNone(self.parser("open unknown application"))

    def test_exact_stop_detection_is_not_a_substring_rule(self):
        self.assertIsNone(self.parser("please don't stop the music"))

    def test_clear_memory_command_is_a_structured_action(self):
        plan = self.parser("clear memory")
        self.assertEqual(plan.action.name, "clear_memory")


class FakePyAutoGUI:
    def __init__(self):
        self.calls = []

    def write(self, text, **kwargs):
        self.calls.append(("write", text, kwargs))

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, *keys):
        self.calls.append(("hotkey", keys))

    def screenshot(self):
        class Image:
            def save(inner_self, path):
                Path(path).write_bytes(b"png")
        return Image()


class SkillTests(unittest.TestCase):
    def test_typing_preserves_case(self):
        fake = FakePyAutoGUI()
        result = TypingSkill(fake).type_text("Hello Vinay!")
        self.assertTrue(result.success)
        self.assertEqual(fake.calls[0][1], "Hello Vinay!")

    def test_app_launcher_rejects_unknown_apps_and_launches_known_app(self):
        launched = []
        launcher = AppLauncher(launcher=lambda command: launched.append(command))
        result = launcher.open("powershell")
        self.assertFalse(result.success)
        self.assertEqual(launched, [])

        launcher._candidates = lambda app: ["notepad.exe"]
        with patch("vyom_v2.skills.apps.shutil.which", return_value="notepad.exe"):
            result = launcher.open("notepad")
        self.assertTrue(result.success)
        self.assertEqual(launched, ["notepad.exe"])

    def test_browser_search_encodes_query(self):
        opened = []
        result = BrowserSkill(open_url=lambda url: opened.append(url) or True).search_web(
            "Python & Windows"
        )
        self.assertTrue(result.success)
        self.assertIn("Python+%26+Windows", opened[0])

    def test_window_shortcuts_use_expected_hotkeys(self):
        fake = FakePyAutoGUI()
        windows = WindowSkill(fake)
        self.assertTrue(windows.switch_window().success)
        self.assertTrue(windows.close_window().success)
        self.assertEqual(fake.calls, [
            ("hotkey", ("alt", "tab")),
            ("hotkey", ("alt", "f4")),
        ])

    def test_screenshot_uses_configured_folder(self):
        fake = FakePyAutoGUI()
        with tempfile.TemporaryDirectory() as folder:
            result = ScreenshotSkill(directory=folder, pyautogui_module=fake).take_screenshot()
            self.assertTrue(result.success)
            path = Path(result.data["path"])
            self.assertTrue(path.exists())
            self.assertEqual(path.parent, Path(folder))


if __name__ == "__main__":
    unittest.main()
