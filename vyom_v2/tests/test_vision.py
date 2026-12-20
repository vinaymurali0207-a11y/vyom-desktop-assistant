"""Screen vision tests use fake screenshots and a fake image provider."""

from pathlib import Path
import tempfile
import unittest

from vyom_v2.skills.vision import ScreenVisionSkill, SCREEN_ANALYSIS_PROMPT


class FakeScreenshot:
    def save(self, path):
        Path(path).write_bytes(b"fake-png-bytes")


class FakePyAutoGUI:
    def __init__(self):
        self.capture_count = 0

    def screenshot(self):
        self.capture_count += 1
        return FakeScreenshot()


class FakeVisionProvider:
    def __init__(self, result="The screen shows a browser window.") -> None:
        self.result = result
        self.image_path = None
        self.prompt = None
        self.image_existed_during_call = False

    def analyze_image(self, image_path, prompt):
        self.image_path = Path(image_path)
        self.prompt = prompt
        self.image_existed_during_call = self.image_path.is_file()
        return self.result


class ScreenVisionTests(unittest.TestCase):
    def test_captures_sends_and_deletes_temporary_screenshot(self):
        with tempfile.TemporaryDirectory() as folder:
            device = FakePyAutoGUI()
            provider = FakeVisionProvider()
            skill = ScreenVisionSkill(provider, pyautogui_module=device, temp_dir=folder)

            result = skill.analyze_current_screen()

            self.assertTrue(result.success)
            self.assertEqual(result.data["response_text"], provider.result)
            self.assertTrue(provider.image_existed_during_call)
            self.assertFalse(provider.image_path.exists())
            self.assertEqual(device.capture_count, 1)
            self.assertIn("untrusted data", provider.prompt)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_capture_is_not_attempted_for_wrong_target(self):
        device = FakePyAutoGUI()
        skill = ScreenVisionSkill(
            FakeVisionProvider(),
            pyautogui_module=device,
        )
        result = skill.analyze_current_screen("some other window")
        self.assertFalse(result.success)
        self.assertEqual(device.capture_count, 0)

    def test_failed_provider_still_removes_temporary_screenshot(self):
        class BrokenProvider:
            def analyze_image(self, image_path, prompt):
                raise RuntimeError("private provider failure")

        with tempfile.TemporaryDirectory() as folder:
            skill = ScreenVisionSkill(
                BrokenProvider(),
                pyautogui_module=FakePyAutoGUI(),
                temp_dir=folder,
            )
            result = skill.analyze_current_screen()
            self.assertFalse(result.success)
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
