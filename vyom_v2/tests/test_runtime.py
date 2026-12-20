"""Runtime tests use fake brains and actions; no desktop side effects occur."""

from pathlib import Path
import tempfile
import unittest

from vyom_v2.core import (
    ActionRegistry,
    ActionRequest,
    ActionResult,
    AssistantPlan,
    AssistantRuntime,
    CommandPlan,
    CommandRouter,
    SQLiteConversationMemory,
)


class FakeBrain:
    def __init__(self, plan: AssistantPlan) -> None:
        self.plan_result = plan
        self.calls: list[tuple[str, str]] = []

    def plan(self, user_text: str, context: str = "") -> AssistantPlan:
        self.calls.append((user_text, context))
        return self.plan_result


class RuntimeTests(unittest.TestCase):
    def build_runtime(
        self,
        plan: AssistantPlan,
        *,
        requires_confirmation: bool = False,
        command_router: CommandRouter | None = None,
    ):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        memory = SQLiteConversationMemory(Path(temp_dir.name) / "memory.sqlite3")
        registry = ActionRegistry()
        calls: list[str] = []
        registry.register(
            "open_app",
            lambda value: calls.append(value) or ActionResult.ok("Opened."),
            requires_confirmation=requires_confirmation,
        )
        registry.register(
            "type_text",
            lambda value: calls.append(value) or ActionResult.ok("Typed."),
            requires_confirmation=True,
        )

        def clear_memory(_: str) -> ActionResult:
            memory.clear_session("runtime-test")
            return ActionResult.ok(
                "Memory cleared.",
                memory_cleared=True,
                response_text="Conversation memory cleared.",
            )

        registry.register(
            "clear_memory",
            clear_memory,
            requires_confirmation=True,
        )
        registry.register(
            "read_clipboard",
            lambda _: ActionResult.ok(
                "Clipboard read.",
                response_text="The clipboard contains: secret-value",
                sensitive_output=True,
            ),
            requires_confirmation=True,
        )
        registry.register(
            "analyze_screen",
            lambda _: ActionResult.ok(
                "Screen analyzed.",
                response_text="The screen shows private account details.",
                sensitive_output=True,
            ),
            requires_confirmation=True,
        )
        brain = FakeBrain(plan)
        runtime = AssistantRuntime(
            brain=brain,
            action_registry=registry,
            memory=memory,
            command_router=command_router,
            session_id="runtime-test",
        )
        return runtime, registry, memory, brain, calls

    def test_normal_conversation_uses_brain_and_persists_turns(self) -> None:
        runtime, _, memory, brain, _ = self.build_runtime(
            AssistantPlan(reply="Hello there.")
        )
        response = runtime.process_text("hello")

        self.assertEqual(response.reply, "Hello there.")
        self.assertIsNone(response.action_result)
        self.assertEqual(brain.calls[0][0], "hello")
        messages = memory.recent_messages("runtime-test")
        self.assertEqual([item["role"] for item in messages], ["user", "assistant"])

    def test_ai_action_runs_only_through_registry(self) -> None:
        runtime, _, _, _, calls = self.build_runtime(
            AssistantPlan(
                reply="Opening Chrome.",
                action=ActionRequest("open_app", "chrome"),
            )
        )
        response = runtime.process_text("open chrome")

        self.assertTrue(response.action_result.success)
        self.assertEqual(calls, ["chrome"])

    def test_confirmation_is_bound_to_exact_pending_action_and_one_time(self) -> None:
        runtime, _, _, _, calls = self.build_runtime(
            AssistantPlan(
                reply="Typing the requested text.",
                action=ActionRequest("type_text", "Keep This Case!"),
            )
        )
        pending = runtime.process_text("type Keep This Case!")

        self.assertTrue(pending.requires_confirmation)
        self.assertEqual(calls, [])
        self.assertIsNotNone(pending.pending_action_id)

        rejected_id = runtime.confirm_pending_action(
            "wrong-id",
            approved=True,
        )
        self.assertFalse(rejected_id.action_result.success)
        self.assertEqual(calls, [])

        approved = runtime.confirm_pending_action(
            pending.pending_action_id,
            approved=True,
        )
        self.assertTrue(approved.action_result.success)
        self.assertEqual(calls, ["Keep This Case!"])

        replay = runtime.confirm_pending_action(
            pending.pending_action_id,
            approved=True,
        )
        self.assertFalse(replay.action_result.success)
        self.assertEqual(calls, ["Keep This Case!"])

    def test_user_can_cancel_pending_action(self) -> None:
        runtime, _, _, _, calls = self.build_runtime(
            AssistantPlan(
                reply="Typing.",
                action=ActionRequest("type_text", "Do not type"),
            )
        )
        pending = runtime.process_text("type something")
        cancelled = runtime.confirm_pending_action(
            pending.pending_action_id,
            approved=False,
        )

        self.assertEqual(cancelled.reply, "The action was cancelled.")
        self.assertEqual(calls, [])

    def test_pending_approval_blocks_new_requests(self) -> None:
        runtime, _, _, brain, calls = self.build_runtime(
            AssistantPlan(
                reply="Typing.",
                action=ActionRequest("type_text", "Pending text"),
            )
        )
        pending = runtime.process_text("type this")
        blocked = runtime.process_text("open chrome")

        self.assertEqual(blocked.pending_action_id, pending.pending_action_id)
        self.assertEqual(blocked.pending_action, ActionRequest("type_text", "Pending text"))
        self.assertIn("awaiting approval", blocked.reply)
        self.assertEqual(len(brain.calls), 1)
        self.assertEqual(calls, [])

    def test_local_command_parser_also_uses_action_registry(self) -> None:
        local_router = CommandRouter(
            [
                lambda text: CommandPlan(
                    action=ActionRequest("open_app", "chrome"),
                    reply=f"Local command received: {text}",
                )
            ]
        )
        runtime, _, _, brain, calls = self.build_runtime(
            AssistantPlan(reply="The brain should not run."),
            command_router=local_router,
        )
        response = runtime.process_text("Open Chrome")

        self.assertEqual(response.reply, "Local command received: Open Chrome")
        self.assertEqual(calls, ["chrome"])
        self.assertEqual(brain.calls, [])

    def test_approved_memory_reset_leaves_session_empty(self) -> None:
        runtime, _, memory, _, _ = self.build_runtime(
            AssistantPlan(
                reply="I can clear stored conversation history.",
                action=ActionRequest("clear_memory", ""),
            )
        )
        memory.add_message("runtime-test", "user", "old conversation")

        pending = runtime.process_text("clear memory")
        self.assertTrue(pending.requires_confirmation)
        self.assertGreater(len(memory.recent_messages("runtime-test")), 0)

        result = runtime.confirm_pending_action(
            pending.pending_action_id,
            approved=True,
        )

        self.assertEqual(result.reply, "Conversation memory cleared.")
        self.assertTrue(result.action_result.data["memory_cleared"])
        self.assertEqual(memory.recent_messages("runtime-test"), [])

    def test_clipboard_content_is_returned_but_not_persisted(self) -> None:
        runtime, _, memory, _, _ = self.build_runtime(
            AssistantPlan(
                reply="I can read the clipboard.",
                action=ActionRequest("read_clipboard", ""),
            )
        )
        pending = runtime.process_text("read clipboard")
        result = runtime.confirm_pending_action(
            pending.pending_action_id,
            approved=True,
        )

        self.assertIn("secret-value", result.reply)
        persisted = "\n".join(item["content"] for item in memory.recent_messages("runtime-test"))
        self.assertNotIn("secret-value", persisted)

    def test_screen_description_is_returned_but_not_persisted(self) -> None:
        runtime, _, memory, _, _ = self.build_runtime(
            AssistantPlan(
                reply="I can analyze the screen.",
                action=ActionRequest("analyze_screen", "current screen"),
            )
        )
        pending = runtime.process_text("describe my screen")
        result = runtime.confirm_pending_action(
            pending.pending_action_id,
            approved=True,
        )

        self.assertIn("private account details", result.reply)
        persisted = "\n".join(item["content"] for item in memory.recent_messages("runtime-test"))
        self.assertNotIn("private account details", persisted)


if __name__ == "__main__":
    unittest.main()
