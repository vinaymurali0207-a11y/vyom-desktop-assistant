import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path
import sys

# Ensure pyautogui and pyperclip are mockable/imported
import pyautogui
import ctypes

# Import functions to test
from commands.windows import hibernate_pc, monitor_off
from commands.screenshot import (
    take_screenshot,
    region_screenshot,
    window_screenshot,
    open_screenshots_folder,
    open_latest_screenshot,
    copy_screenshot,
)
from actions.browser import browser_action
from actions.file_manager import duplicate, recent_files, empty_recycle_bin

class TestPowerScreenshotBrowser(unittest.TestCase):

    # ---------------------------------------------------------
    # Power Controls Tests
    # ---------------------------------------------------------
    @patch("commands.windows._run_shutdown_command")
    def test_hibernate(self, mock_run):
        mock_run.return_value = {"success": True, "message": ""}
        res = hibernate_pc()
        self.assertTrue(res["success"])
        mock_run.assert_called_with("/h")

    @patch("commands.windows._windows_dll")
    def test_monitor_off(self, mock_dll):
        mock_user32 = MagicMock()
        mock_user32.SendMessageTimeoutW.return_value = 1
        mock_dll.return_value = mock_user32

        res = monitor_off()
        self.assertTrue(res["success"])
        self.assertIn("Turning monitor off", res["message"])

    # ---------------------------------------------------------
    # Screenshot Actions Tests
    # ---------------------------------------------------------
    @patch("commands.screenshot.pyautogui")
    @patch("commands.screenshot._screenshot_path")
    def test_take_screenshot(self, mock_path, mock_pyautogui):
        mock_path.return_value = Path("test_screenshot.png")
        res = take_screenshot()
        self.assertTrue(res["success"])
        mock_pyautogui.screenshot.assert_called_once()

    @patch("commands.screenshot.pyautogui")
    def test_screenshot_shortcuts(self, mock_pyautogui):
        res_region = region_screenshot()
        self.assertTrue(res_region["success"])
        mock_pyautogui.hotkey.assert_called_with("win", "shift", "s")

        res_window = window_screenshot()
        self.assertTrue(res_window["success"])
        mock_pyautogui.hotkey.assert_called_with("alt", "printscreen")

        res_copy = copy_screenshot()
        self.assertTrue(res_copy["success"])
        mock_pyautogui.press.assert_called_with("printscreen")

    @patch("commands.screenshot._latest_screenshot")
    @patch("commands.screenshot.os.startfile")
    def test_open_latest_screenshot(self, mock_startfile, mock_latest):
        mock_latest.return_value = Path("test.png")
        res = open_latest_screenshot()
        self.assertTrue(res["success"])
        mock_startfile.assert_called_with("test.png")

    # ---------------------------------------------------------
    # Browser Actions Tests
    # ---------------------------------------------------------
    @patch("actions.browser.browser")
    @patch("pyautogui.hotkey")
    def test_browser_pages(self, mock_hotkey, mock_browser):
        # Test downloads page
        mock_browser.detect_current_browser.return_value = "chrome"
        mock_browser.open_url.side_effect = Exception("No browser connection")
        res_dl = browser_action("open_downloads_page")
        self.assertTrue(res_dl["success"])
        mock_hotkey.assert_called_with("ctrl", "j")

        # Test history page
        res_hist = browser_action("open_history_page")
        self.assertTrue(res_hist["success"])
        mock_hotkey.assert_called_with("ctrl", "h")

        # Test bookmarks page
        res_bm = browser_action("open_bookmarks")
        self.assertTrue(res_bm["success"])
        mock_hotkey.assert_called_with("ctrl", "shift", "o")

        # Test incognito page
        mock_browser._find_browser_executable.return_value = None
        res_inc = browser_action("open_incognito")
        self.assertTrue(res_inc["success"])
        mock_hotkey.assert_called_with("ctrl", "shift", "n")

    # ---------------------------------------------------------
    # File Manager Action Tests
    # ---------------------------------------------------------
    @patch("actions.file_manager._require_exists")
    @patch("actions.file_manager.shutil.copy2")
    @patch("actions.file_manager.shutil.copytree")
    @patch("actions.file_manager._check_read_permission")
    @patch("actions.file_manager._check_write_permission")
    def test_duplicate(self, mock_check_w, mock_check_r, mock_copytree, mock_copy2, mock_exists):
        source = Path("notes.txt")
        mock_exists.return_value = source
        
        # We need parent.exists() mock to not throw a StopIteration
        # Let's mock resolve_path parent folder exists
        with patch.object(Path, "exists", return_value=True):
            res = duplicate("notes.txt")
            self.assertTrue(res["success"])
            mock_copy2.assert_called_once()

    @patch("actions.file_manager._get_search_roots")
    @patch("actions.file_manager.os.walk")
    def test_recent_files(self, mock_walk, mock_roots):
        mock_roots.return_value = [Path("test_root")]
        mock_walk.return_value = [
            ("test_root", [], ["a.txt", "b.txt"])
        ]
        with patch.object(Path, "stat") as mock_stat:
            mock_stat.return_value.st_mtime = 1000.0
            res = recent_files()
            self.assertTrue(res["success"])

    @patch("ctypes.windll.shell32.SHEmptyRecycleBinW")
    def test_empty_recycle_bin(self, mock_empty_bin):
        mock_empty_bin.return_value = 0
        res = empty_recycle_bin()
        self.assertTrue(res["success"])
        mock_empty_bin.assert_called_once()

if __name__ == "__main__":
    unittest.main()
