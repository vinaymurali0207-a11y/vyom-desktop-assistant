import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import action_executor, action_router
from core.command_validation import (
    is_casual_utterance,
    is_explicit_search_request,
)
from core.llm_planner import create_plan
from memory import clear_memory


class PlannerValidationTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    def test_casual_utterances_never_call_planner_model(self):
        casual = (
            "Okay", "Hello", "Thanks", "Yes", "No", "Hmm",
            "Good morning", "Good night", "Bye",
        )

        with patch("core.llm_planner.generate_json_response") as generate:
            for text in casual:
                with self.subTest(text=text):
                    self.assertEqual(create_plan(text)["steps"], [])

            generate.assert_not_called()

    def test_search_requires_explicit_search_language(self):
        generated = json.dumps({
            "intent": "multi_action",
            "steps": [{"intent": "search", "value": "OpenAI", "confidence": 1}],
        })

        with patch("core.llm_planner.generate_json_response", return_value=generated):
            plan = create_plan("I was talking about OpenAI")

        self.assertEqual(plan["steps"], [])
        self.assertFalse(is_explicit_search_request("I was talking about OpenAI"))

    def test_explicit_search_is_preserved_with_confidence(self):
        generated = json.dumps({
            "intent": "multi_action",
            "steps": [{"intent": "search", "value": "OpenAI", "confidence": 0.9}],
        })

        with patch("core.llm_planner.generate_json_response", return_value=generated):
            plan = create_plan("Search for OpenAI")

        self.assertEqual(plan["steps"][0]["intent"], "search")
        self.assertGreaterEqual(plan["steps"][0]["confidence"], 0.75)

    def test_invalid_model_action_is_low_confidence(self):
        generated = json.dumps({
            "intent": "multi_action",
            "steps": [{"intent": "open", "value": "vyom", "confidence": 0.99}],
        })

        with patch("core.llm_planner.generate_json_response", return_value=generated):
            plan = create_plan("Unclear microphone noise")

        self.assertEqual(plan["steps"][0]["confidence"], 0.0)
        with patch.object(action_executor, "open_app") as open_app:
            result = action_executor.execute_plan(plan)

        open_app.assert_not_called()
        self.assertEqual(result["message"], "I didn't understand. Could you repeat that?")

    def test_confidence_gate_validates_all_steps_before_execution(self):
        plan = {
            "intent": "multi_action",
            "steps": [
                {"intent": "open", "value": "notepad", "confidence": 0.95},
                {"intent": "open", "value": "calculator", "confidence": 0.2},
            ],
        }

        with patch.object(action_executor, "open_app") as open_app:
            result = action_executor.execute_plan(plan)

        open_app.assert_not_called()
        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "I didn't understand. Could you repeat that?")

    def test_router_rejects_casual_search_query(self):
        with patch.object(action_router, "search_google") as search_google:
            result = action_router.route_action("search", "Okay")

        search_google.assert_not_called()
        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "I didn't understand. Could you repeat that?")

    def test_brightness_intents_dispatch_to_distinct_executor_paths(self):
        with patch.object(action_executor, "_adjust_brightness") as adjust, \
             patch.object(action_executor, "_set_brightness") as set_brightness:
            adjust.return_value = {"success": True, "message": "Brightness changed."}
            set_brightness.return_value = {"success": True, "message": "Brightness set."}

            up = action_executor.execute_plan({
                "steps": [{"intent": "brightness_up", "confidence": 0.9}],
            })
            down = action_executor.execute_plan({
                "steps": [{"intent": "brightness_down", "confidence": 0.9}],
            })
            absolute = action_executor.execute_plan({
                "steps": [{"intent": "set_brightness", "value": "50%", "confidence": 0.9}],
            })

        adjust.assert_any_call(10)
        adjust.assert_any_call(-10)
        set_brightness.assert_called_once_with("50%")
        self.assertTrue(up["success"])
        self.assertTrue(down["success"])
        self.assertTrue(absolute["success"])

    def test_explicit_search_validation_keywords(self):
        # Implicit search from ambiguous noun must be rejected
        self.assertFalse(is_explicit_search_request("Salaar"))
        self.assertFalse(is_explicit_search_request("I was talking about OpenAI"))

        # Explicit search commands with required verbs/keywords must NEVER be rejected
        self.assertTrue(is_explicit_search_request("Search Salaar"))
        self.assertTrue(is_explicit_search_request("Search for Salaar"))
        self.assertTrue(is_explicit_search_request("Google Kala"))
        self.assertTrue(is_explicit_search_request("Open Chrome and search Kala"))
        self.assertTrue(is_explicit_search_request("Look up Salaar"))
        self.assertTrue(is_explicit_search_request("Find Salaar"))
        self.assertTrue(is_explicit_search_request("Browse Salaar"))

    def test_app_fuzzy_matching_audit(self):
        from core.app_manager import resolve_app_match, open_app

        mock_index = {
            "control panel": {"type": "shortcut", "path": "C:\\Windows\\System32\\control.exe"},
            "studio": {"type": "shortcut", "path": "C:\\Program Files\\Studio\\studio.exe"},
            "chrome": {"type": "shortcut", "path": "C:\\Program Files\\Google\\Chrome\\chrome.exe"},
            "windows terminal": {"type": "shortcut", "path": "C:\\Program Files\\Terminal\\wt.exe"},
        }

        # 1. Chrome Control Panel -> do NOT match Control Panel automatically, return LOW_CONFIDENCE clarification
        app, display_name, status = resolve_app_match("Chrome Control Panel", app_index=mock_index)
        self.assertIsNone(app)
        self.assertEqual(status, "LOW_CONFIDENCE")
        self.assertEqual(display_name, "Control Panel")

        with patch("core.app_manager.get_app_index", return_value=mock_index):
            res = open_app("Chrome Control Panel")
            self.assertFalse(res["success"])
            self.assertEqual(res.get("status"), "CLARIFICATION")
            self.assertEqual(res["message"], "Did you mean Control Panel?")

        # 2. Visual Studio -> do NOT match Studio
        app, display_name, status = resolve_app_match("Visual Studio", app_index=mock_index)
        self.assertIsNone(app)
        self.assertNotEqual(status, "EXACT")
        self.assertNotEqual(status, "HIGH_CONFIDENCE")

        # 3. Google Chrome -> match Chrome
        app, display_name, status = resolve_app_match("Google Chrome", app_index=mock_index)
        self.assertEqual(status, "EXACT")
        self.assertEqual(app["path"], "C:\\Program Files\\Google\\Chrome\\chrome.exe")

        # 4. Windows Terminal -> match Windows Terminal
        app, display_name, status = resolve_app_match("Windows Terminal", app_index=mock_index)
        self.assertEqual(status, "EXACT")
        self.assertEqual(app["path"], "C:\\Program Files\\Terminal\\wt.exe")


if __name__ == "__main__":
    unittest.main()

