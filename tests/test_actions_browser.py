import unittest
from unittest.mock import MagicMock, patch

from actions.browser import browser_action, search_google
from core.action_router import route_action


class BrowserActionTests(unittest.TestCase):

    @patch("actions.browser.browser.launch_browser")
    def test_open_browser_failure_reports_false(self, mock_launch):
        mock_launch.side_effect = RuntimeError(
            "Could not connect to the existing Chrome browser. Enable remote debugging from chrome://inspect/#remote-debugging."
        )

        result = browser_action("open_browser")

        self.assertFalse(result["success"])
        self.assertEqual(
            result["message"],
            "Stage: connect\nCould not connect to the existing Chrome browser. Enable remote debugging from chrome://inspect/#remote-debugging.",
        )
        self.assertEqual(result["browser"], "chrome")

    @patch("actions.browser.get_browser_manager")
    @patch("actions.browser.browser.launch_browser")
    def test_open_browser_success_reports_true(self, mock_launch, mock_manager):
        mock_launch.return_value = True
        mock_manager.return_value = MagicMock(
            last_window_status={
                "success": True,
                "foreground_verified": True,
                "window": {"hwnd": "0x1"},
            }
        )

        result = browser_action("open_browser")

        self.assertTrue(result["success"])
        self.assertEqual(result["message"], "Chrome is ready.")
        self.assertEqual(result["browser"], "chrome")

    @patch("browser.v3.sync_proxy.browser_proxy.open_url")
    def test_search_google_failure_reports_false(self, mock_open_url):
        mock_open_url.side_effect = RuntimeError("Could not navigate to the requested URL.")

        result = route_action("search", "OpenAI", "google")

        self.assertFalse(result["success"])
        self.assertIn("Could not navigate to the requested URL.", result["message"])
        self.assertEqual(result["app"], "google")
        self.assertEqual(result["action"], "search")

    @patch("browser.v3.sync_proxy.browser_proxy.open_url")
    def test_search_google_success_reports_true(self, mock_open_url):
        mock_open_url.return_value = "https://www.google.com/search?q=OpenAI"

        result = route_action("search", "OpenAI", "google")

        self.assertTrue(result["success"])
        self.assertEqual(result["message"], "Searching Google for OpenAI.")
        self.assertEqual(result["app"], "google")
        self.assertEqual(result["action"], "search")
        self.assertEqual(result["url"], "https://www.google.com/search?q=OpenAI")


if __name__ == "__main__":
    unittest.main()
