import unittest
from unittest.mock import patch

from core import action_executor
from core import action_router
from memory import clear_memory, recall, remember


class ActionRouterTests(unittest.TestCase):

    def setUp(self):

        clear_memory()

    def test_search_uses_current_app_when_no_explicit_target(self):

        remember("current_app", "youtube")

        with patch.object(action_router, "search_youtube") as search_youtube:
            search_youtube.return_value = {
                "success": True,
                "message": "Searching YouTube for Interstellar.",
            }

            result = action_router.route_action("search", "Interstellar")

        search_youtube.assert_called_once_with("Interstellar")
        self.assertTrue(result["success"])
        self.assertEqual(result["app"], "youtube")
        self.assertEqual(result["query"], "Interstellar")

    def test_explicit_search_target_overrides_current_app(self):

        remember("current_app", "spotify")

        with patch.object(action_router, "search_youtube") as search_youtube:
            search_youtube.return_value = {
                "success": True,
                "message": "Searching YouTube for Interstellar.",
            }

            result = action_router.route_action(
                "search",
                "Interstellar on YouTube",
            )

        search_youtube.assert_called_once_with("Interstellar")
        self.assertTrue(result["success"])
        self.assertNotIn("opened_app", result)
        self.assertEqual(result["app"], "youtube")

    def test_search_falls_back_to_google_from_unsupported_context(self):

        remember("current_app", "notepad")

        with patch.object(action_router, "search_google") as search_google:
            search_google.return_value = {
                "success": True,
                "message": "Searching for Python.",
            }

            result = action_router.route_action("search", "Python")

        search_google.assert_called_once_with("Python")
        self.assertEqual(result["app"], "google")

    def test_play_on_youtube_searches_then_plays_first_video(self):

        remember("current_app", "youtube")

        with patch.object(action_router.media_controller, "play_media") as play_media:
            play_media.return_value = {
                "success": True,
                "message": "Playing Believer on YouTube.",
                "app": "youtube",
                "action": "play",
            }

            result = action_router.route_action("play", "Believer")

        play_media.assert_called_once_with("Believer", target_app="youtube")
        self.assertTrue(result["success"])
        self.assertEqual(result["app"], "youtube")
        self.assertEqual(result["action"], "play")

    def test_play_on_spotify_uses_existing_song_player(self):

        remember("current_app", "spotify")

        with patch.object(action_router.media_controller, "play_media") as play_media:
            play_media.return_value = {
                "success": True,
                "message": "Playing Believer on Spotify.",
                "app": "spotify",
                "action": "play",
            }

            result = action_router.route_action("play", "Believer")

        play_media.assert_called_once_with("Believer", target_app="spotify")
        self.assertTrue(result["success"])
        self.assertEqual(result["app"], "spotify")

    def test_chatgpt_and_claude_searches_use_app_specific_urls(self):

        cases = (
            ("chatgpt", "GPT-5", "https://chatgpt.com/?q=GPT-5"),
            ("claude", "MCP", "https://claude.ai/new?q=MCP"),
        )

        for app, query, expected_url in cases:

            with self.subTest(app=app):
                clear_memory()
                remember("current_app", app)

                with patch.object(action_router, "open_url") as open_url:
                    open_url.return_value = True

                    result = action_router.route_action("search", query)

                open_url.assert_called_once_with(expected_url, app)
                self.assertTrue(result["success"])
                self.assertEqual(result["app"], app)
                self.assertEqual(result["url"], expected_url)

    def test_media_controls_route_through_current_app_overrides(self):

        remember("current_app", "youtube")

        with patch.object(action_router.youtube_site, "fullscreen") as fullscreen:
            fullscreen.return_value = {
                "success": True,
                "message": "Entered YouTube fullscreen.",
                "site": "youtube",
            }

            result = action_router.route_action("fullscreen_media", "")

        fullscreen.assert_called_once_with()
        self.assertTrue(result["success"])
        self.assertEqual(result["app"], "youtube")


class ActionExecutorRouterIntegrationTests(unittest.TestCase):

    def setUp(self):

        clear_memory()

    def test_legacy_open_then_routed_steps_execute_one_destination(self):

        plan = {
            "intent": "multi_action",
            "steps": [
                {
                    "intent": "open",
                    "value": "youtube",
                },
                {
                    "intent": "search",
                    "value": "Interstellar",
                },
                {
                    "intent": "play_first_video",
                    "value": "",
                },
            ],
        }

        with (
            patch.object(action_executor, "open_app") as open_app,
            patch.object(action_router, "search_youtube") as search_youtube,
            patch.object(action_router, "play_first_video") as play_first,
        ):
            open_app.return_value = {
                "success": True,
                "message": "Opened youtube.",
            }
            search_youtube.return_value = {
                "success": True,
                "message": "Searching YouTube for Interstellar.",
            }
            play_first.return_value = {
                "success": True,
                "message": "Playing the first YouTube video.",
            }

            result = action_executor.execute_plan(plan)

        open_app.assert_not_called()
        search_youtube.assert_called_once_with("Interstellar")
        play_first.assert_called_once_with()
        self.assertTrue(result["success"])
        self.assertEqual(recall("current_app"), "youtube")
        self.assertEqual(recall("last_search"), "Interstellar")
        self.assertEqual(recall("current_video"), "Interstellar")

    def test_collapsed_open_step_overrides_stale_current_app(self):

        remember("current_app", "chatgpt")

        plan = {
            "intent": "multi_action",
            "steps": [
                {
                    "intent": "open",
                    "value": "chrome",
                },
                {
                    "intent": "search",
                    "value": "OpenAI",
                },
            ],
        }

        with (
            patch.object(action_executor, "open_app") as open_app,
            patch.object(action_router, "search_google") as search_google,
        ):
            search_google.return_value = {
                "success": True,
                "message": "Searching for OpenAI.",
            }

            result = action_executor.execute_plan(plan)

        open_app.assert_not_called()
        search_google.assert_called_once_with("OpenAI")
        self.assertTrue(result["success"])
        self.assertEqual(recall("current_app"), "chrome")
        self.assertEqual(recall("last_search"), "OpenAI")


if __name__ == "__main__":
    unittest.main()
