import unittest
from unittest.mock import MagicMock, patch

from core.media_controller import MediaController
from sites.media_platforms import (
    YouTubePlatform,
    SpotifyPlatform,
    NetflixPlatform,
    PrimeVideoPlatform,
    DisneyPlusPlatform,
    JioHotstarPlatform,
    get_platform_adapter,
)


class MediaControllerTests(unittest.TestCase):

    def setUp(self):
        self.mock_browser = MagicMock()
        self.controller = MediaController(browser_instance=self.mock_browser)

    def test_platform_detection(self):
        cases = [
            ("Play Believer", "", "spotify"),
            ("Play Believer on YouTube", "", "youtube"),
            ("Play Believer on Spotify", "", "spotify"),
            ("Play Avengers trailer", "", "youtube"),
            ("Play Interstellar soundtrack", "", "spotify"),
            ("Play Python tutorial", "", "youtube"),
            ("Play Mr. Bean episode", "", "youtube"),
            ("Play relaxing music", "", "spotify"),
            ("Play Lo-fi beats", "", "spotify"),
            ("Play TED Talk about AI", "", "spotify"),
            ("Play Stranger Things on Netflix", "", "netflix"),
            ("Play The Boys on Prime Video", "", "primevideo"),
            ("Play Mandalorian on Disney+", "", "disney"),
            ("Play IPL match on JioHotstar", "", "jiohotstar"),
            ("Play Stranger Things", "netflix", "netflix"),
        ]

        for query, explicit_target, expected_platform in cases:
            with self.subTest(query=query, target=explicit_target):
                detected = self.controller.detect_platform(query, target_app=explicit_target)
                self.assertEqual(detected, expected_platform)

    def test_clean_query(self):
        self.assertEqual(self.controller.clean_query("Play Believer on YouTube", "youtube"), "Play Believer")
        self.assertEqual(self.controller.clean_query("Play Believer on Spotify", "spotify"), "Play Believer")
        self.assertEqual(self.controller.clean_query("Play Stranger Things on Netflix", "netflix"), "Play Stranger Things")

    def test_ad_and_promoted_filtering(self):
        youtube_adapter = YouTubePlatform()
        self.assertTrue(youtube_adapter.is_ad_or_promoted("Sponsored Video", "https://www.youtube.com/watch?v=123", "Ad content"))
        self.assertTrue(youtube_adapter.is_ad_or_promoted("Video title", "https://www.youtube.com/pagead/clk", "Normal content"))
        self.assertFalse(youtube_adapter.is_ad_or_promoted("Believer Official Video", "https://www.youtube.com/watch?v=7wtfhZwyrYY", "Imagine Dragons"))

    def test_unavailable_filtering(self):
        youtube_adapter = YouTubePlatform()
        self.assertTrue(youtube_adapter.is_unavailable("[Deleted video]", "https://www.youtube.com/watch?v=123", ""))
        self.assertTrue(youtube_adapter.is_unavailable("[Private video]", "https://www.youtube.com/watch?v=456", ""))
        self.assertFalse(youtube_adapter.is_unavailable("Believer", "https://www.youtube.com/watch?v=789", ""))

    def test_play_media_successful_flow(self):
        mock_page = MagicMock()
        mock_page.content.return_value = "<html><body>Player</body></html>"
        mock_page.url = "https://www.youtube.com/watch?v=123"
        self.mock_browser.page = mock_page

        mock_locator = MagicMock()
        mock_locator.count.return_value = 1

        mock_item1 = MagicMock()
        mock_item1.get_attribute.side_effect = lambda attr: "Believer Official Video" if attr == "title" else "/watch?v=123" if attr == "href" else ""
        mock_item1.inner_text.return_value = "Believer Official Video"

        mock_locator.nth.return_value = mock_item1
        self.mock_browser.find_all.return_value = mock_locator
        self.mock_browser.wait_element.return_value = True

        with patch.object(self.controller, "verify_playing", return_value=True):
            result = self.controller.play_media("Believer on YouTube")

        self.assertTrue(result["success"])
        self.assertEqual(result["platform"], "YouTube")
        self.assertIn("Playing Believer", result["message"])

    def test_play_media_fallback_to_second_result_on_failure(self):
        mock_page = MagicMock()
        self.mock_browser.page = mock_page

        mock_locator = MagicMock()
        mock_locator.count.return_value = 2

        # Item 1 is an Ad
        mock_item1 = MagicMock()
        mock_item1.get_attribute.side_effect = lambda attr: "Sponsored Ad Video" if attr == "title" else "/pagead/clk" if attr == "href" else ""
        mock_item1.inner_text.return_value = "Sponsored Ad"

        # Item 2 is valid media
        mock_item2 = MagicMock()
        mock_item2.get_attribute.side_effect = lambda attr: "Believer Track" if attr == "title" else "/watch?v=456" if attr == "href" else ""
        mock_item2.inner_text.return_value = "Believer Track"

        mock_locator.nth.side_effect = lambda idx: mock_item1 if idx == 0 else mock_item2
        self.mock_browser.find_all.return_value = mock_locator
        self.mock_browser.wait_element.return_value = True

        with patch.object(self.controller, "verify_playing", return_value=True):
            result = self.controller.play_media("Believer on YouTube")

        self.assertTrue(result["success"])
        self.assertEqual(result["title"], "Believer Track")

    def test_playback_failure_does_not_open_multiple_videos(self):
        mock_page = MagicMock()
        self.mock_browser.page = mock_page
        mock_locator = MagicMock()
        mock_locator.count.return_value = 3
        items = []
        for index in range(3):
            item = MagicMock()
            item.get_attribute.side_effect = lambda attr, i=index: (
                f"Believer result {i}" if attr == "title" else f"/watch?v={i}"
            )
            item.inner_text.return_value = f"Believer result {index}"
            items.append(item)
        mock_locator.nth.side_effect = lambda idx: items[idx]
        self.mock_browser.find_all.return_value = mock_locator
        self.mock_browser.wait_element.return_value = True

        with patch.object(self.controller, "verify_playing", return_value=False):
            result = self.controller.play_media("Believer on YouTube")

        self.assertFalse(result["success"])
        opened_urls = [call.args[0] for call in self.mock_browser.open_url.call_args_list]
        self.assertEqual(sum("/watch?" in str(url) for url in opened_urls), 1)

    def test_error_reporting_browser_unavailable(self):
        self.mock_browser.launch_browser.side_effect = RuntimeError("Browser engine error")
        result = self.controller.play_media("Believer on YouTube")

        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "Could not connect to the browser.")

    def test_error_reporting_no_results(self):
        mock_locator = MagicMock()
        mock_locator.count.return_value = 0
        self.mock_browser.find_all.return_value = mock_locator
        self.mock_browser.wait_element.side_effect = Exception("Timeout waiting for element")

        result = self.controller.play_media("NonexistentQueryxyz123 on YouTube")

        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "No search results found.")

    def test_error_reporting_login_required(self):
        mock_page = MagicMock()
        mock_page.content.return_value = "<html><body>Sign in to continue. Log in required</body></html>"
        mock_page.url = "https://accounts.google.com/signin"
        self.mock_browser.page = mock_page

        mock_locator = MagicMock()
        mock_locator.count.return_value = 1
        mock_item = MagicMock()
        mock_item.get_attribute.side_effect = lambda attr: "Private Video" if attr == "title" else "/watch?v=123"
        mock_item.inner_text.return_value = "Private Video"
        mock_locator.nth.return_value = mock_item
        self.mock_browser.find_all.return_value = mock_locator

        with patch.object(self.controller, "verify_playing", return_value=False):
            result = self.controller.play_media("Restricted Video on YouTube")

        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "Login required.")

    def test_error_reporting_age_restricted(self):
        mock_page = MagicMock()
        mock_page.content.return_value = "<html><body>Sign in to confirm your age. Age-restricted video</body></html>"
        mock_page.url = "https://www.youtube.com/watch?v=123"
        self.mock_browser.page = mock_page

        mock_locator = MagicMock()
        mock_locator.count.return_value = 1
        mock_item = MagicMock()
        mock_item.get_attribute.side_effect = lambda attr: "Age Restricted Video" if attr == "title" else "/watch?v=123"
        mock_item.inner_text.return_value = "Age Restricted Video"
        mock_locator.nth.return_value = mock_item
        self.mock_browser.find_all.return_value = mock_locator

        with patch.object(self.controller, "verify_playing", return_value=False):
            result = self.controller.play_media("Mature Content on YouTube")

        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "Age restricted.")


if __name__ == "__main__":
    unittest.main()
