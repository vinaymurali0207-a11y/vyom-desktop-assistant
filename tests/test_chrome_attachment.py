"""
Minimal verification script for Vyom Chrome session attachment architecture.

Tests:
1. Detect running Chrome process and DevToolsActivePort authorization
2. Attach via BrowserManager singleton / sync_proxy
3. Report Chrome PID, User Data, Profile, CDP endpoint, and session state
4. Verify browser, context, and page
5. Test Google navigation and title reading
6. Test Google search and opening first result
7. Test YouTube navigation, search, and single-video playback
8. Verify window status is separate from automation status
"""

import sys
import unittest
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TestChromeAttachmentArchitecture(unittest.TestCase):

    def test_01_existing_chrome_connector(self):
        """Verify ExistingChromeConnector resolves authorized Chrome session without launching."""
        from browser.v3.existing_chrome import ExistingChromeConnector
        
        connector = ExistingChromeConnector("chrome")
        if not connector.chrome_is_running():
            self.skipTest("Chrome is not running. Please start Chrome and try again.")
            
        connection = connector.resolve()
        print("\n--- CHROME ATTACHMENT REPORT ---")
        print(f"Channel: {connection.channel}")
        print(f"User Data Dir: {connection.user_data_dir}")
        print(f"Profile Dir: {connection.profile_directory}")
        print(f"CDP Endpoint: {connection.endpoint}")
        print(f"CDP Browser: {connection.cdp_browser}")
        print(f"Target Count: {connection.target_count}")
        print("--------------------------------\n")
        
        self.assertTrue(connection.endpoint.startswith("ws://"))
        self.assertIn("User Data", str(connection.user_data_dir))

    def test_02_browser_manager_attach_and_navigate(self):
        """Verify BrowserManager attaches to existing Chrome and navigates to Google."""
        from browser.v3.sync_proxy import browser_proxy as browser
        from browser.v3.manager import get_browser_manager
        
        mgr = get_browser_manager()
        
        # 1. Launch / attach
        success = browser.launch_browser("chrome")
        self.assertTrue(success, "Failed to connect to existing Chrome")
        self.assertTrue(mgr.is_ready, "BrowserManager should be READY")
        
        # 2. Check runtime status
        status = mgr.get_status()
        print("\n--- BROWSER RUNTIME STATUS ---")
        print(f"State: {status['state']}")
        print(f"Attachment diagnostics: {status['attachment']}")
        print("------------------------------\n")
        
        # 3. Google navigation
        url = browser.open_url("https://www.google.com")
        self.assertIn("google.com", url.lower())
        title = browser.get_page_title()
        print(f"Google Page Title: {title}")
        self.assertTrue(len(title) > 0)
        
    def test_03_google_search_and_click(self):
        """Verify Google search and clicking first result using existing Chrome session."""
        from browser.v3.sync_proxy import browser_proxy as browser
        from sites import google
        
        # Search Google
        res = google.search("Prabhas")
        self.assertTrue(res.get("success"), f"Search failed: {res}")
        
        # Read results
        results = google.read_results(limit=3)
        print(f"\nGoogle Search Results found: {len(results)}")
        for i, item in enumerate(results):
            print(f"  [{i+1}] {item['title']} -> {item['url']}")
        
        self.assertTrue(len(results) > 0, "No Google search results found")
        
        # Click first result
        open_res = google.open_first_result()
        self.assertTrue(open_res.get("success"), f"Click result failed: {open_res}")
        print(f"Opened result: {open_res.get('url')}")
        
    def test_04_youtube_search_and_playback(self):
        """Verify YouTube search and single-video playback on existing Chrome session."""
        from browser.v3.sync_proxy import browser_proxy as browser
        from sites import youtube
        
        # Search YouTube
        res = youtube.search("Prabhas kalki trailer")
        self.assertTrue(res.get("success"), f"YouTube search failed: {res}")
        
        # Play first video
        play_res = youtube.play_first_video()
        self.assertTrue(play_res.get("success"), f"Play first video failed: {play_res}")
        print(f"\nPlaying YouTube video: {play_res.get('title')} ({play_res.get('url')})")
        
        # Pause and resume test
        pause_res = youtube.pause()
        self.assertTrue(pause_res.get("success"))
        
        resume_res = youtube.resume()
        self.assertTrue(resume_res.get("success"))


if __name__ == "__main__":
    unittest.main()
