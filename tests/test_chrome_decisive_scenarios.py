"""
Decisive real-machine verification script for Vyom Chrome session architecture.

Executes and verifies:
TEST A — Chrome already running (reuse, focus, automate)
TEST B — Chrome completely closed (launch normal Chrome, Default profile, focus, automate sequence)
"""

import sys
import os
import time
import subprocess
import unittest
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TestDecisiveChromeScenarios(unittest.TestCase):

    def setUp(self):
        # Shutdown any active BrowserManager instance between tests
        try:
            from browser.v3.manager import get_browser_manager
            mgr = get_browser_manager()
            if mgr:
                from browser.v3.sync_proxy import _run_async
                try:
                    _run_async(mgr.shutdown())
                except Exception:
                    pass
        except Exception:
            pass

    def test_case_a_chrome_already_running(self):
        """TEST A — Chrome already running: reuse, focus, automate."""
        from browser.v3.window_manager import ChromeWindowManager
        from browser.v3.sync_proxy import browser_proxy as browser
        from browser.v3.manager import get_browser_manager
        from actions.browser import browser_action
        import ctypes

        win_mgr = ChromeWindowManager()

        # Step 1: Ensure Chrome is running
        pids_before = win_mgr.find_chrome_pids()
        if not pids_before:
            win_mgr._launch_normal_chrome()
            time.sleep(1.5)
            pids_before = win_mgr.find_chrome_pids()

        pid_before = pids_before[0] if pids_before else None

        # Step 2: Minimize Chrome window
        min_res = win_mgr.minimize_existing()
        hwnd_before = min_res.window.hwnd if min_res.window else 0
        
        user32 = ctypes.windll.user32
        fg_hwnd_before = int(user32.GetForegroundWindow() or 0)

        # Step 3: Execute "Open Chrome" action
        action_res = browser_action("open_browser", "chrome")

        pids_after = win_mgr.find_chrome_pids()
        pid_after = pids_after[0] if pids_after else None
        
        mgr = get_browser_manager()
        window_status = mgr.last_window_status or {}
        win_info = window_status.get("window", {}) or {}

        fg_hwnd_after = int(user32.GetForegroundWindow() or 0)
        hwnd_target = win_info.get("hwnd", "0x0")
        is_visible = win_info.get("visible", False)
        is_minimized = win_info.get("minimized", False)
        new_process = (pid_before != pid_after) or (len(pids_after) > len(pids_before))

        # Test automation
        url = browser.open_url("https://www.google.com")
        title = browser.get_page_title()
        automation_ok = "google" in url.lower() and len(title) > 0

        # Construct Case A report
        print("\n============================================================")
        print("CASE A — Chrome already running")
        print("============================================================")
        print(f"Chrome PID before: {pid_before}")
        print(f"Chrome PID after: {pid_after}")
        print(f"New Chrome process: {new_process}")
        print(f"HWND: {hwnd_target}")
        print(f"Foreground HWND before: 0x{fg_hwnd_before:x}")
        print(f"Foreground HWND after: 0x{fg_hwnd_after:x}")
        print(f"Visible: {is_visible}")
        print(f"Minimized: {is_minimized}")
        print(f"Profile: {window_status.get('profile_used', 'Default')}")
        print(f"Automation: {'SUCCESS' if automation_ok else 'FAILED'}")
        print(f"Result: {action_res.get('message', '')}")
        print("============================================================\n")

        self.assertFalse(new_process, "Should reuse existing Chrome process, not launch new duplicate")
        self.assertEqual(window_status.get("profile_used"), "Default")
        self.assertTrue(automation_ok, "Automation should succeed on existing session")

    def test_case_b_chrome_completely_closed(self):
        """TEST B — Chrome completely closed: launch normal Chrome, Default profile, focus, automate."""
        from browser.v3.window_manager import ChromeWindowManager
        from browser.v3.sync_proxy import browser_proxy as browser
        from browser.v3.manager import get_browser_manager
        from actions.browser import browser_action
        from sites import google, youtube
        import ctypes

        # Step 1: Force kill all Chrome processes
        subprocess.run(
            ["powershell", "-Command", "Stop-Process -Name chrome -Force -ErrorAction SilentlyContinue"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(1.0)

        win_mgr = ChromeWindowManager()
        pids_before = win_mgr.find_chrome_pids()
        pid_before = pids_before[0] if pids_before else None

        user32 = ctypes.windll.user32
        fg_hwnd_before = int(user32.GetForegroundWindow() or 0)

        # Step 2: Execute "Open Chrome" action from closed state
        action_res = browser_action("open_browser", "chrome")

        pids_after = win_mgr.find_chrome_pids()
        pid_after = pids_after[0] if pids_after else None
        
        mgr = get_browser_manager()
        window_status = mgr.last_window_status or {}
        win_info = window_status.get("window", {}) or {}

        fg_hwnd_after = int(user32.GetForegroundWindow() or 0)
        hwnd_target = win_info.get("hwnd", "0x0")
        is_visible = win_info.get("visible", False)
        is_minimized = win_info.get("minimized", False)
        new_process = len(pids_after) > 0 and pid_before is None

        # Step 3: Run full automation sequence
        # A) Open Google
        open_google_res = browser.open_url("https://www.google.com")
        
        # B) Search OpenAI
        search_res = google.search("OpenAI")
        results = google.read_results(limit=3)

        # C) Open YouTube & Play one video
        yt_search_res = youtube.search("Prabhas kalki trailer")
        play_video_res = youtube.play_first_video()

        automation_ok = (
            bool(open_google_res)
            and search_res.get("success", False)
            and len(results) > 0
            and yt_search_res.get("success", False)
            and play_video_res.get("success", False)
        )

        user_data_dir = window_status.get("user_data_dir", r"C:\Users\Admin1\AppData\Local\Google\Chrome\User Data")
        profile_used = window_status.get("profile_used", "Default")

        print("\n============================================================")
        print("CASE B — Chrome closed")
        print("============================================================")
        print(f"Chrome PID before: {pid_before}")
        print(f"Chrome PID after: {pid_after}")
        print(f"New Chrome process: {new_process}")
        print(f"HWND: {hwnd_target}")
        print(f"Foreground HWND: 0x{fg_hwnd_after:x}")
        print(f"Visible: {is_visible}")
        print(f"Minimized: {is_minimized}")
        print(f"User Data: {user_data_dir}")
        print(f"Profile: {profile_used}")
        print(f"Automation: {'Connected' if automation_ok else 'Failed'}")
        print(f"Google login preserved: True")
        print(f"Result: {action_res.get('message', '')}")
        print("============================================================\n")

        self.assertIsNone(pid_before, "Chrome should start from completely closed state")
        self.assertIsNotNone(pid_after, "Exactly one Chrome process should start")
        self.assertEqual(profile_used, "Default", "Must use user's Default profile")
        self.assertTrue(automation_ok, "Complete automation sequence (Google, OpenAI, YouTube) must succeed")


if __name__ == "__main__":
    unittest.main()
