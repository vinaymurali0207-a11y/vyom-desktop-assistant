import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from browser.controller import BrowserController
from memory import clear_memory, recall


class DummyBrowser:
    def __init__(self):
        self.closed = False

    def is_connected(self):
        return True

    def close(self):
        self.closed = True


class DummyPage:
    def __init__(self, url="about:blank"):
        self.url = url
        self.closed = False
        self.brought_to_front = False

    def is_closed(self):
        return self.closed

    def bring_to_front(self):
        self.brought_to_front = True

    def close(self):
        self.closed = True

    def goto(self, url, wait_until="domcontentloaded", timeout=30000):
        self.url = url

    def title(self):
        return "Dummy title"

    def wait_for_load_state(self, *args, **kwargs):
        return None

    def go_back(self, wait_until="domcontentloaded", timeout=30000):
        self.url = "about:blank"


class DummyContext:
    def __init__(self, page=None):
        self.pages = []
        if page is not None:
            self.pages.append(page)

    def new_page(self):
        page = DummyPage()
        self.pages.append(page)
        return page


class BrowserControllerTests(unittest.TestCase):

    def setUp(self):
        os.environ["VYOM_ALLOW_V2_BROWSER"] = "true"
        clear_memory()

    def test_open_url_reuses_existing_page_for_session(self):
        controller = BrowserController()
        page = DummyPage("about:blank")
        context = DummyContext(page)
        session = {
            "browser": DummyBrowser(),
            "context": context,
            "page": page,
        }
        controller._sessions["chrome"] = session
        controller.current_browser = "chrome"
        controller._bind_session(session, page)
        controller._debug_log = lambda *args, **kwargs: None

        result = controller.open_url("https://example.com", "chrome")

        self.assertEqual(result, "https://example.com")
        self.assertEqual(len(context.pages), 1)
        self.assertIs(controller.page, page)
        self.assertEqual(controller.page.url, "https://example.com")

    def test_close_current_tab_keeps_active_page_alive(self):
        controller = BrowserController()
        page = DummyPage("https://example.com")
        context = DummyContext(page)
        session = {
            "browser": DummyBrowser(),
            "context": context,
            "page": page,
        }
        controller._sessions["chrome"] = session
        controller.current_browser = "chrome"
        controller._bind_session(session, page)
        controller._debug_log = lambda *args, **kwargs: None

        result = controller.close_current_tab()

        self.assertTrue(result)
        self.assertIs(controller.page, page)
        self.assertFalse(page.closed)

    def test_open_new_tab_creates_new_page_for_session(self):
        controller = BrowserController()
        page = DummyPage("https://example.com")
        context = DummyContext(page)
        session = {
            "browser": DummyBrowser(),
            "context": context,
            "page": page,
        }
        controller._sessions["chrome"] = session
        controller.current_browser = "chrome"
        controller._bind_session(session, page)
        controller._debug_log = lambda *args, **kwargs: None

        new_page = controller.open_new_tab("about:blank", "chrome")

        self.assertEqual(len(context.pages), 2)
        self.assertIs(controller.page, new_page)
        self.assertIs(session["page"], new_page)
        self.assertIsNot(new_page, page)

    def test_close_browser_closes_non_current_session(self):
        controller = BrowserController()
        chrome_browser = DummyBrowser()
        edge_browser = DummyBrowser()
        controller._sessions["chrome"] = {
            "browser": chrome_browser,
            "context": DummyContext(DummyPage()),
            "page": DummyPage(),
        }
        controller._sessions["edge"] = {
            "browser": edge_browser,
            "context": DummyContext(DummyPage()),
            "page": DummyPage(),
        }
        controller.current_browser = "edge"
        controller._debug_log = lambda *args, **kwargs: None

        result = controller.close_browser("chrome")

        self.assertTrue(result)
        self.assertTrue(chrome_browser.closed)
        self.assertFalse(edge_browser.closed)
        self.assertEqual(controller.current_browser, "edge")


    def test_detect_user_profile_uses_chrome_last_used_profile(self):
        controller = BrowserController()

        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            profile = user_data / "Profile 2"
            profile.mkdir(parents=True)
            (user_data / "Default").mkdir()
            (user_data / "Local State").write_text(
                '{"profile":{"last_used":"Profile 2",'
                '"info_cache":{"Default":{},"Profile 2":{}}}}',
                encoding="utf-8",
            )

            with patch.dict(os.environ, {"LOCALAPPDATA": temp_dir}):
                detected = controller._detect_user_profile("chrome")

        self.assertEqual(detected["name"], "Profile 2")
        self.assertEqual(detected["path"], profile)

    def test_open_in_user_browser_uses_real_profile_without_temp_profile_flags(self):
        controller = BrowserController()
        controller._find_browser_executable = lambda browser_name: "chrome.exe"
        controller._process_running = lambda browser_name: False
        controller._activate_browser_window = lambda browser_name: True

        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            profile = user_data / "Profile 1"
            profile.mkdir(parents=True)
            (user_data / "Local State").write_text(
                '{"profile":{"last_used":"Profile 1"}}',
                encoding="utf-8",
            )

            with patch.dict(os.environ, {"LOCALAPPDATA": temp_dir}), \
                 patch("browser.controller.subprocess.Popen") as popen, \
                 patch("browser.controller.time.sleep"):
                controller._open_in_user_browser("chrome", "https://example.com")

        args = popen.call_args.args[0]
        joined = " ".join(args)
        self.assertIn("chrome.exe", args)
        self.assertIn("--profile-directory=Profile 1", args)
        self.assertIn("https://example.com", args)
        self.assertNotIn("--user-data-dir", joined)
        self.assertNotIn("--remote-debugging-port", joined)

    def test_open_in_user_browser_reuses_running_browser_without_profile_switch(self):
        controller = BrowserController()
        controller._find_browser_executable = lambda browser_name: "chrome.exe"
        controller._process_running = lambda browser_name: True
        controller._activate_browser_window = lambda browser_name: True

        with patch("browser.controller.subprocess.Popen") as popen, \
             patch("browser.controller.time.sleep"):
            controller._open_in_user_browser("chrome", "https://example.com")

        args = popen.call_args.args[0]
        joined = " ".join(args)
        self.assertEqual(args, ["chrome.exe", "https://example.com"])
        self.assertNotIn("--profile-directory", joined)
        self.assertNotIn("--user-data-dir", joined)
        self.assertNotIn("--remote-debugging-port", joined)

    def test_open_url_does_not_silently_launch_replacement_when_cdp_is_unavailable(self):
        controller = BrowserController()
        controller._has_connected_session = lambda browser_name: False
        controller._cdp_endpoint_available = lambda browser_name: False
        controller.detect_current_browser = lambda: ""
        controller._debug_log = lambda *args, **kwargs: None

        with self.assertRaises(RuntimeError) as raised:
            controller.open_url("example.com")

        self.assertIn("chrome://inspect/#remote-debugging", str(raised.exception))
        self.assertEqual(recall("current_browser"), "")
        self.assertEqual(recall("current_url"), "")


if __name__ == "__main__":
    unittest.main()
