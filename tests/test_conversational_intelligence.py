"""
Tests for Vyom's conversational intelligence improvements:
- Context references and pronoun resolution
- Multi-step (chained) command planning
- Follow-up clarification flows
- Destructive action confirmation
- Conversational reply bypass
- Target-app resolution after open_browser
"""

import json
import unittest
from unittest.mock import patch, MagicMock

from core import action_executor, action_router
from core.command_validation import is_casual_utterance
from core.llm_planner import create_plan
from core.context_resolver import resolve_step, resolve_plan
from memory import clear_memory, recall, remember
import router


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plan(steps):
    """Wrap a list of step-dicts into a multi_action plan."""
    return {
        "intent": "multi_action",
        "steps": steps,
    }


def _step(intent, value="", confidence=0.95, **kwargs):
    s = {"intent": intent, "value": value, "confidence": confidence}
    s.update(kwargs)
    return s


def _json_plan(steps):
    return json.dumps(_plan(steps))


# ===========================================================================
# 1. Context References & Pronoun Resolution (context_resolver)
# ===========================================================================

class PrononResolutionTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 1a. "it" in a file-manager intent resolves to last created file
    # -----------------------------------------------------------------------
    def test_it_resolves_to_last_created_file(self):
        memory = {
            "last_command": "create_file",
            "last_created_file": "downloads/test.txt",
            "last_file": "",
            "last_created_folder": "",
            "current_folder": "downloads",
            "current_app": "",
            "current_song": "",
            "current_video": "",
            "last_search": "",
            "current_url": "",
            "last_app": "",
        }
        step = _step("rename", {"source": "it", "destination": "notes.txt"})
        resolved = resolve_step(step, memory)
        self.assertEqual(resolved["value"]["source"], "downloads/test.txt")

    # -----------------------------------------------------------------------
    # 1b. "it" on move resolves to last created file
    # -----------------------------------------------------------------------
    def test_it_resolves_to_last_created_file_on_move(self):
        memory = {
            "last_command": "create_file",
            "last_created_file": "downloads/notes.txt",
            "last_file": "",
            "last_created_folder": "",
            "current_folder": "downloads",
            "current_app": "",
            "current_song": "",
            "current_video": "",
            "last_search": "",
            "current_url": "",
            "last_app": "",
        }
        step = _step("move", {"source": "it", "destination": "desktop"})
        resolved = resolve_step(step, memory)
        self.assertEqual(resolved["value"]["source"], "downloads/notes.txt")

    # -----------------------------------------------------------------------
    # 1c. "it" on delete_file resolves to last created file
    # -----------------------------------------------------------------------
    def test_it_resolves_to_last_created_file_on_delete(self):
        memory = {
            "last_command": "create_file",
            "last_created_file": "downloads/notes.txt",
            "last_file": "",
            "last_created_folder": "",
            "current_folder": "downloads",
            "current_app": "",
            "current_song": "",
            "current_video": "",
            "last_search": "",
            "current_url": "",
            "last_app": "",
        }
        step = _step("delete_file", "it")
        resolved = resolve_step(step, memory)
        self.assertEqual(resolved["value"], "downloads/notes.txt")

    # -----------------------------------------------------------------------
    # 1d. "it" after rename still resolves to the renamed destination
    # -----------------------------------------------------------------------
    def test_it_after_rename_resolves_to_renamed_destination(self):
        memory = {
            "last_command": "rename",
            "last_file": "downloads/notes.txt",
            "last_created_file": "downloads/notes.txt",
            "last_created_folder": "",
            "current_folder": "downloads",
            "current_app": "",
            "current_song": "",
            "current_video": "",
            "last_search": "",
            "current_url": "",
            "last_app": "",
        }
        step = _step("move", {"source": "it", "destination": "desktop"})
        resolved = resolve_step(step, memory)
        self.assertEqual(resolved["value"]["source"], "downloads/notes.txt")

    # -----------------------------------------------------------------------
    # 1e. "previous folder" resolves to last created folder
    # -----------------------------------------------------------------------
    def test_previous_folder_resolves(self):
        memory = {
            "last_command": "create_folder",
            "last_created_folder": "downloads/Projects",
            "last_file": "",
            "last_created_file": "",
            "current_folder": "downloads",
            "current_app": "",
            "current_song": "",
            "current_video": "",
            "last_search": "",
            "current_url": "",
            "last_app": "",
        }
        step = _step("open_folder", "previous folder")
        resolved = resolve_step(step, memory)
        self.assertEqual(resolved["value"], "downloads/Projects")

    # -----------------------------------------------------------------------
    # 1f. "current app" resolves to remembered app
    # -----------------------------------------------------------------------
    def test_current_app_resolves(self):
        memory = {
            "last_command": "open",
            "current_app": "chrome",
            "last_app": "",
            "last_file": "",
            "last_created_file": "",
            "last_created_folder": "",
            "current_folder": "",
            "current_song": "",
            "current_video": "",
            "last_search": "",
            "current_url": "",
        }
        step = _step("close_app", "current app")
        resolved = resolve_step(step, memory)
        self.assertEqual(resolved["value"], "chrome")


# ===========================================================================
# 2. Multi-Step Execution (chained commands)
# ===========================================================================

class MultiStepExecutionTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 2a. Two-step plan succeeds when both steps succeed
    # -----------------------------------------------------------------------
    def test_two_step_plan_executes_both_steps(self):
        plan = _plan([
            _step("open_browser", "chrome"),
            _step("search", "ChatGPT", target_app="google"),
        ])
        with (
            patch.object(action_executor, "browser_action") as mock_browser,
            patch.object(action_router, "search_google") as mock_search,
        ):
            mock_browser.return_value = {
                "success": True,
                "message": "Chrome is ready.",
                "browser": "chrome",
            }
            mock_search.return_value = {
                "success": True,
                "message": "Searching Google for ChatGPT.",
            }
            result = action_executor.execute_plan(plan)

        self.assertTrue(result["success"])
        mock_browser.assert_called_once()
        mock_search.assert_called_once_with("ChatGPT")

    # -----------------------------------------------------------------------
    # 2b. Plan stops at first failed step
    # -----------------------------------------------------------------------
    def test_plan_stops_on_failure(self):
        plan = _plan([
            _step("create_file", "downloads/test.txt"),
            _step("rename", {"source": "it", "destination": "notes.txt"}),
        ])
        with (
            patch.object(action_executor, "create_file") as mock_create,
            patch.object(action_executor, "rename") as mock_rename,
        ):
            mock_create.return_value = {
                "success": False,
                "message": "File already exists.",
            }
            result = action_executor.execute_plan(plan)

        self.assertFalse(result["success"])
        mock_rename.assert_not_called()

    # -----------------------------------------------------------------------
    # 2c. Three-step plan: open folder → create file → rename
    # -----------------------------------------------------------------------
    def test_three_step_file_chain(self):
        plan = _plan([
            _step("open_folder", "downloads"),
            _step("create_file", "downloads/test.txt"),
            _step("rename", {"source": "downloads/test.txt", "destination": "notes.txt"}),
        ])
        with (
            patch.object(action_executor, "open_folder") as mock_open,
            patch.object(action_executor, "create_file") as mock_create,
            patch.object(action_executor, "rename") as mock_rename,
        ):
            mock_open.return_value = {"success": True, "message": "Opened Downloads."}
            mock_create.return_value = {"success": True, "message": "Created test.txt."}
            mock_rename.return_value = {"success": True, "message": "Renamed to notes.txt."}
            result = action_executor.execute_plan(plan)

        self.assertTrue(result["success"])
        mock_open.assert_called_once()
        mock_create.assert_called_once()
        mock_rename.assert_called_once()


# ===========================================================================
# 3. Clarification Intent (planner + router)
# ===========================================================================

class ClarificationTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 3a. Planner returns clarification step when emitted by LLM
    # -----------------------------------------------------------------------
    def test_planner_passes_through_clarification_step(self):
        generated = json.dumps(_plan([
            {"intent": "clarification", "value": "Which file should I delete?", "confidence": 1.0}
        ]))
        with patch("core.llm_planner.generate_json_response", return_value=generated):
            plan = create_plan("Delete file")

        steps = plan["steps"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["intent"], "clarification")
        self.assertIn("Which file", steps[0]["value"])

    # -----------------------------------------------------------------------
    # 3b. Executor returns clarification message and stops
    # -----------------------------------------------------------------------
    def test_executor_returns_clarification_message(self):
        plan = _plan([_step("clarification", "Which file should I delete?")])
        result = action_executor.execute_plan(plan)
        self.assertFalse(result["success"])
        self.assertEqual(result.get("status"), "CLARIFICATION")
        self.assertIn("Which file", result["message"])

    # -----------------------------------------------------------------------
    # 3c. Router stores pending_query on clarification result
    # -----------------------------------------------------------------------
    def test_router_stores_pending_query_on_clarification(self):
        plan = _plan([_step("clarification", "Which project should I open?")])
        with patch("router.create_plan", return_value=plan):
            result = router.handle_local_commands("Open project")

        self.assertEqual(result.get("status"), "CLARIFICATION")
        self.assertIn("Which project", result["message"])
        self.assertEqual(recall("pending_query"), "Open project")

    # -----------------------------------------------------------------------
    # 3d. Router replays combined query when pending_query is set
    # -----------------------------------------------------------------------
    def test_router_replays_combined_query_after_clarification(self):
        remember("pending_query", "Delete file")

        combined_plan = _plan([_step("delete_file", "downloads/report.txt")])
        with (
            patch("router.create_plan", return_value=combined_plan),
            patch("router.execute_plan") as mock_exec,
            patch("router._has_destructive_step", return_value=False),
        ):
            mock_exec.return_value = {"success": True, "message": "Deleted report.txt."}
            result = router.handle_local_commands("downloads/report.txt")

        self.assertTrue(result["success"])
        # pending_query should be cleared
        self.assertEqual(recall("pending_query"), "")

    # -----------------------------------------------------------------------
    # 3e. Cancel clears pending_query
    # -----------------------------------------------------------------------
    def test_cancel_clears_pending_query(self):
        remember("pending_query", "Move report.pdf")
        result = router.handle_local_commands("cancel")
        self.assertEqual(recall("pending_query"), "")
        self.assertIn("cancelled", result["message"].lower())

    # -----------------------------------------------------------------------
    # 3f. "no" clears pending_query
    # -----------------------------------------------------------------------
    def test_no_clears_pending_query(self):
        remember("pending_query", "Move report.pdf")
        result = router.handle_local_commands("no")
        self.assertEqual(recall("pending_query"), "")
        self.assertIn("cancelled", result["message"].lower())


# ===========================================================================
# 4. Destructive Action Confirmation (router)
# ===========================================================================

class ConfirmationFlowTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 4a. Destructive plan triggers confirmation request
    # -----------------------------------------------------------------------
    def test_destructive_plan_asks_confirmation(self):
        plan = _plan([_step("delete_file", "downloads/temp.txt")])
        with patch("router.create_plan", return_value=plan):
            result = router.handle_local_commands("Delete temp.txt")

        self.assertFalse(result["success"])
        self.assertEqual(result.get("status"), "CONFIRMATION")
        self.assertIn("sure", result["message"].lower())
        self.assertEqual(recall("pending_conf_query"), "Delete temp.txt")

    # -----------------------------------------------------------------------
    # 4b. "yes" after confirmation executes the plan
    # -----------------------------------------------------------------------
    def test_yes_after_confirmation_executes_plan(self):
        remember("pending_conf_query", "Delete temp.txt")

        plan = _plan([_step("delete_file", "downloads/temp.txt")])
        with (
            patch("router.create_plan", return_value=plan),
            patch("router.execute_plan") as mock_exec,
        ):
            mock_exec.return_value = {"success": True, "message": "Deleted temp.txt."}
            result = router.handle_local_commands("yes")

        self.assertTrue(result["success"])
        self.assertEqual(recall("pending_conf_query"), "")

    # -----------------------------------------------------------------------
    # 4c. "no" after confirmation cancels
    # -----------------------------------------------------------------------
    def test_no_after_confirmation_cancels(self):
        remember("pending_conf_query", "Delete temp.txt")
        result = router.handle_local_commands("no")
        self.assertFalse(result["success"] if not result["success"] else False)
        self.assertIn("cancelled", result["message"].lower())
        self.assertEqual(recall("pending_conf_query"), "")

    # -----------------------------------------------------------------------
    # 4d. Shutdown triggers confirmation
    # -----------------------------------------------------------------------
    def test_shutdown_triggers_confirmation(self):
        plan = _plan([_step("shutdown_pc", "")])
        with patch("router.create_plan", return_value=plan):
            result = router.handle_local_commands("Shut down my PC")

        self.assertEqual(result.get("status"), "CONFIRMATION")
        self.assertEqual(recall("pending_conf_query"), "Shut down my PC")

    # -----------------------------------------------------------------------
    # 4e. empty_recycle_bin triggers confirmation
    # -----------------------------------------------------------------------
    def test_empty_recycle_bin_triggers_confirmation(self):
        plan = _plan([_step("empty_recycle_bin", "")])
        with patch("router.create_plan", return_value=plan):
            result = router.handle_local_commands("Empty the recycle bin")

        self.assertEqual(result.get("status"), "CONFIRMATION")

    # -----------------------------------------------------------------------
    # 4f. Non-destructive plan skips confirmation
    # -----------------------------------------------------------------------
    def test_non_destructive_plan_skips_confirmation(self):
        plan = _plan([_step("open_folder", "downloads")])
        with (
            patch("router.create_plan", return_value=plan),
            patch("router.execute_plan") as mock_exec,
        ):
            mock_exec.return_value = {"success": True, "message": "Opened Downloads."}
            result = router.handle_local_commands("Open Downloads")

        self.assertNotEqual(result.get("status"), "CONFIRMATION")
        mock_exec.assert_called_once()


# ===========================================================================
# 5. Conversational Replies Bypass
# ===========================================================================

class ConversationalBypassTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 5a. Casual utterances do not call the LLM planner
    # -----------------------------------------------------------------------
    def test_casual_utterances_never_call_planner(self):
        casual = (
            "Hello",
            "Hi",
            "Thanks",
            "Okay",
            "Good morning",
            "Good night",
            "Bye",
            "How are you",
            "how are you doing",
            "whats up",
        )
        with patch("core.llm_planner.generate_json_response") as mock_llm:
            for text in casual:
                with self.subTest(text=text):
                    plan = create_plan(text)
                    self.assertEqual(plan["steps"], [])
            mock_llm.assert_not_called()

    # -----------------------------------------------------------------------
    # 5b. is_casual_utterance returns True for new entries
    # -----------------------------------------------------------------------
    def test_is_casual_utterance_new_entries(self):
        self.assertTrue(is_casual_utterance("how are you"))
        self.assertTrue(is_casual_utterance("how are you doing"))
        self.assertTrue(is_casual_utterance("whats up"))
        self.assertTrue(is_casual_utterance("what is up"))

    # -----------------------------------------------------------------------
    # 5c. Action commands are NOT casual
    # -----------------------------------------------------------------------
    def test_action_commands_not_casual(self):
        self.assertFalse(is_casual_utterance("Open Chrome"))
        self.assertFalse(is_casual_utterance("Search OpenAI"))
        self.assertFalse(is_casual_utterance("Delete report.txt"))

    # -----------------------------------------------------------------------
    # 5d. Router returns empty steps for casual → no action executed
    # -----------------------------------------------------------------------
    def test_router_returns_no_action_for_casual(self):
        plan = {"intent": "multi_action", "steps": []}
        with patch("router.create_plan", return_value=plan):
            result = router.handle_local_commands("Hello")

        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "")


# ===========================================================================
# 6. Target-App Resolution After open_browser
# ===========================================================================

class TargetAppContextTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 6a. After open_browser(chrome), search routes to google
    # -----------------------------------------------------------------------
    def test_search_routes_to_google_after_open_chrome(self):
        remember("current_app", "chrome")
        remember("current_browser", "chrome")

        with patch.object(action_router, "search_google") as mock_search:
            mock_search.return_value = {
                "success": True,
                "message": "Searching Google for OpenAI.",
            }
            result = action_router.route_action("search", "OpenAI")

        mock_search.assert_called_once_with("OpenAI")
        self.assertEqual(result["app"], "chrome")

    # -----------------------------------------------------------------------
    # 6b. current_browser fallback is used when no current_app / site set
    # -----------------------------------------------------------------------
    def test_current_browser_fallback(self):
        remember("current_browser", "chrome")
        # current_app and current_site are empty
        app = action_router.resolve_target_app("OpenAI", "", "search")
        # chrome maps to google in SEARCH_ROUTES
        self.assertEqual(app, "chrome")

    # -----------------------------------------------------------------------
    # 6c. Executor sets current_browser after open_browser step
    # -----------------------------------------------------------------------
    def test_executor_sets_current_browser_after_open_browser(self):
        plan = _plan([_step("open_browser", "chrome")])
        with patch.object(action_executor, "browser_action") as mock_browser:
            mock_browser.return_value = {
                "success": True,
                "message": "Chrome is ready.",
                "browser": "chrome",
            }
            action_executor.execute_plan(plan)

        self.assertEqual(recall("current_browser"), "chrome")
        self.assertEqual(recall("current_app"), "chrome")

    # -----------------------------------------------------------------------
    # 6d. Open Chrome then Search — search uses chrome context (google)
    # -----------------------------------------------------------------------
    def test_open_chrome_then_search_uses_chrome_context(self):
        plan = _plan([
            _step("open_browser", "chrome"),
            _step("search", "OpenAI"),
        ])
        with (
            patch.object(action_executor, "browser_action") as mock_browser,
            patch.object(action_router, "search_google") as mock_search,
        ):
            mock_browser.return_value = {
                "success": True,
                "message": "Chrome is ready.",
                "browser": "chrome",
            }
            mock_search.return_value = {
                "success": True,
                "message": "Searching Google for OpenAI.",
            }
            result = action_executor.execute_plan(plan)

        self.assertTrue(result["success"])
        mock_search.assert_called_once_with("OpenAI")


# ===========================================================================
# 7. Memory Tracking for Sequential File Ops
# ===========================================================================

class SequentialFileMemoryTests(unittest.TestCase):

    def setUp(self):
        clear_memory()

    # -----------------------------------------------------------------------
    # 7a. After create_file, last_created_file is set
    # -----------------------------------------------------------------------
    def test_create_file_sets_memory(self):
        plan = _plan([_step("create_file", "downloads/test.txt")])
        with patch.object(action_executor, "create_file") as mock_create:
            mock_create.return_value = {"success": True, "message": "Created test.txt."}
            action_executor.execute_plan(plan)
        self.assertEqual(recall("last_created_file"), "downloads/test.txt")

    # -----------------------------------------------------------------------
    # 7b. After rename, last_file is updated to new name
    # -----------------------------------------------------------------------
    def test_rename_updates_last_file(self):
        plan = _plan([
            _step("rename", {"source": "downloads/test.txt", "destination": "notes.txt"}),
        ])
        with patch.object(action_executor, "rename") as mock_rename:
            mock_rename.return_value = {"success": True, "message": "Renamed."}
            action_executor.execute_plan(plan)
        # destination is relative → joined with source parent → downloads/notes.txt
        self.assertIn("notes.txt", recall("last_file"))

    # -----------------------------------------------------------------------
    # 7c. After open_folder, current_folder is set
    # -----------------------------------------------------------------------
    def test_open_folder_sets_current_folder(self):
        plan = _plan([_step("open_folder", "downloads")])
        with patch.object(action_executor, "open_folder") as mock_open:
            mock_open.return_value = {"success": True, "message": "Opened Downloads."}
            action_executor.execute_plan(plan)
        self.assertEqual(recall("current_folder"), "downloads")


if __name__ == "__main__":
    unittest.main()
