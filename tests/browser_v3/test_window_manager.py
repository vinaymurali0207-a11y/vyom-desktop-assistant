import unittest
from unittest.mock import patch
from pathlib import Path

from browser.v3.window_manager import (
    ChromeWindowInfo,
    ChromeWindowManager,
    ChromeWindowResult,
)


class ChromeWindowManagerTests(unittest.TestCase):
    def setUp(self):
        self.manager = ChromeWindowManager()

    def test_selects_current_visible_browser_before_other_windows(self):
        windows = [
            ChromeWindowInfo(10, 100, "Other tab", True, False, False, False),
            ChromeWindowInfo(11, 101, "DevTools", True, False, False, True),
            ChromeWindowInfo(12, 102, "Target", True, True, False, False),
        ]

        selected = self.manager._select_window(windows)

        self.assertEqual(selected.hwnd, 101)

    def test_reuses_existing_process_without_launching_duplicate(self):
        window = ChromeWindowInfo(123, 456, "Google", True, False, False, False)
        activation = ChromeWindowResult(
            True,
            "Chrome is ready.",
            window=window,
            foreground_after=456,
            foreground_verified=True,
        )
        with patch.object(self.manager, "find_chrome_pids", return_value=[123]), \
             patch.object(self.manager, "_wait_for_window", return_value=(window, [123])), \
             patch.object(self.manager, "activate_window", return_value=activation) as activate, \
             patch.object(self.manager, "_launch_normal_chrome") as launch:
            result = self.manager.ensure_ready()

        launch.assert_not_called()
        activate.assert_called_once_with(window)
        self.assertTrue(result.success)
        self.assertEqual(result.process_count_before, 1)
        self.assertEqual(result.process_count_after, 1)
        self.assertFalse(result.launched)
        self.assertIsInstance(result.window, ChromeWindowInfo)
        self.assertEqual(result.to_dict()["window"]["hwnd"], "0x1c8")

    def test_launches_normal_profile_only_when_chrome_is_closed(self):
        window = ChromeWindowInfo(123, 456, "Google", True, False, False, False)
        activation = ChromeWindowResult(
            True,
            "Chrome is ready.",
            window=window,
            foreground_after=456,
            foreground_verified=True,
        )
        with patch.object(self.manager, "find_chrome_pids", side_effect=[[], [123]]), \
             patch.object(
                 self.manager,
                 "_wait_for_window",
                 side_effect=[(None, [123]), (window, [123])],
             ), \
             patch.object(self.manager, "activate_window", return_value=activation), \
             patch.object(self.manager, "_launch_normal_chrome") as launch:
            result = self.manager.ensure_ready()

        launch.assert_called_once_with()
        self.assertTrue(result.success)
        self.assertTrue(result.launched)
        self.assertEqual(result.process_count_before, 0)
        self.assertEqual(result.process_count_after, 1)

    def test_background_singleton_without_hwnd_gets_normal_window_request(self):
        """A --no-startup-window process is not accepted as browser readiness."""
        window = ChromeWindowInfo(123, 456, "Google", True, False, False, False)
        activation = ChromeWindowResult(
            True,
            "Chrome is ready.",
            window=window,
            foreground_after=456,
            foreground_verified=True,
        )
        with patch.object(self.manager, "find_chrome_pids", return_value=[123]), \
             patch.object(
                 self.manager,
                 "_wait_for_window",
                 side_effect=[(None, [123]), (window, [123])],
             ), \
             patch.object(self.manager, "_launch_normal_chrome") as launch, \
             patch.object(self.manager, "_close_and_relaunch_chrome") as close, \
             patch.object(self.manager, "activate_window", return_value=activation):
            result = self.manager.ensure_ready()

        launch.assert_called_once_with()
        close.assert_not_called()
        self.assertTrue(result.success)
        self.assertTrue(result.launched)
        self.assertEqual(result.process_count_before, 1)
        self.assertEqual(result.process_count_after, 1)

    def test_background_state_remains_explicit_if_window_request_produces_no_hwnd(self):
        with patch.object(self.manager, "find_chrome_pids", return_value=[123]), \
             patch.object(
                 self.manager,
                 "_wait_for_window",
                 side_effect=[(None, [123]), (None, [123])],
             ), \
             patch.object(self.manager, "_launch_normal_chrome") as launch, \
             patch.object(self.manager, "_close_and_relaunch_chrome") as close:
            result = self.manager.ensure_ready()

        launch.assert_called_once_with()
        close.assert_not_called()
        self.assertFalse(result.success)
        self.assertTrue(result.launched)
        self.assertIn("BACKGROUND_CHROME_NO_WINDOW", result.message)

    def test_minimized_chrome_window_is_restored_without_launching(self):
        window = ChromeWindowInfo(123, 456, "Google", True, True, False, False)
        activation = ChromeWindowResult(
            True,
            "Chrome is ready.",
            window=window,
            foreground_after=456,
            foreground_verified=True,
        )
        with patch.object(self.manager, "find_chrome_pids", return_value=[123]), \
             patch.object(self.manager, "_wait_for_window", return_value=(window, [123])), \
             patch.object(self.manager, "activate_window", return_value=activation) as activate, \
             patch.object(self.manager, "_launch_normal_chrome") as launch:
            result = self.manager.ensure_ready()

        launch.assert_not_called()
        activate.assert_called_once_with(window)
        self.assertTrue(result.success)
        self.assertFalse(result.launched)

    def test_window_failure_is_not_reported_as_ready(self):
        window = ChromeWindowInfo(123, 456, "Google", True, False, False, False)
        activation = ChromeWindowResult(
            False,
            "Chrome is running, but Windows did not allow the window to come to the foreground.",
            window=window,
            foreground_after=789,
            foreground_verified=False,
        )
        with patch.object(self.manager, "find_chrome_pids", return_value=[123]), \
             patch.object(self.manager, "_wait_for_window", return_value=(window, [123])), \
             patch.object(self.manager, "activate_window", return_value=activation):
            result = self.manager.ensure_ready()

        self.assertFalse(result.success)
        self.assertFalse(result.foreground_verified)
        self.assertIn("foreground", result.message)

    def test_normal_launch_uses_existing_default_profile_without_fake_cdp_flags(self):
        with patch.object(Path, "is_file", return_value=True), \
             patch.object(Path, "is_dir", return_value=True), \
             patch("browser.v3.window_manager.subprocess.Popen") as popen:
            self.manager._launch_normal_chrome()

        command = popen.call_args.args[0]
        self.assertEqual(command[0], r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        self.assertIn(
            f"--user-data-dir={self.manager._normal_profile_details()[1]}",
            command,
        )
        self.assertIn("--profile-directory=Default", command)
        self.assertNotIn("--remote-debugging-port=0", command)
        self.assertNotIn("VyomProfile", " ".join(command))
        self.assertNotIn("VyomCDPTest", " ".join(command))


if __name__ == "__main__":
    unittest.main()
