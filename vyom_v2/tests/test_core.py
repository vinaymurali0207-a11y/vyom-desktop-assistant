"""Unit tests for V2 core primitives; no microphone or API key required."""

from pathlib import Path
import tempfile
import unittest

from vyom_v2.core import (
    ActionRegistry,
    ActionRequest,
    ActionResult,
    CommandPlan,
    CommandRouter,
    CommandRoutingError,
    SQLiteConversationMemory,
)


class ActionRegistryTests(unittest.TestCase):
    def test_unknown_action_is_rejected(self) -> None:
        registry = ActionRegistry()
        result = registry.execute(ActionRequest("launch_shell"))
        self.assertFalse(result.success)
        self.assertEqual(result.message, "Action is not allowed.")

    def test_confirmation_gate_prevents_execution(self) -> None:
        calls: list[str] = []
        registry = ActionRegistry()
        registry.register(
            "type_text",
            lambda value: calls.append(value) or ActionResult.ok("Typed."),
            requires_confirmation=True,
        )

        blocked = registry.execute(ActionRequest("type_text", "Hello"))
        self.assertFalse(blocked.success)
        self.assertTrue(blocked.data["requires_confirmation"])
        self.assertEqual(calls, [])

        approved = registry.execute(
            ActionRequest("type_text", "Hello"),
            approved=True,
        )
        self.assertTrue(approved.success)
        self.assertEqual(calls, ["Hello"])

    def test_input_validator_can_reject(self) -> None:
        registry = ActionRegistry()
        registry.register(
            "open_app",
            lambda value: ActionResult.ok("Opened."),
            validator=lambda value: value in {"chrome", "notepad"},
        )
        result = registry.execute(ActionRequest("open_app", "unknown-app"))
        self.assertFalse(result.success)
        self.assertEqual(result.message, "Action input was rejected.")

    def test_handler_exception_becomes_failure_result(self) -> None:
        def broken_handler(_: str) -> ActionResult:
            raise RuntimeError("internal details")

        registry = ActionRegistry()
        registry.register("test", broken_handler)
        result = registry.execute(ActionRequest("test"))
        self.assertFalse(result.success)
        self.assertEqual(result.data["error_type"], "RuntimeError")
        self.assertNotIn("internal details", result.message)


class CommandRouterTests(unittest.TestCase):
    def test_original_text_is_preserved_and_plan_is_not_executed(self) -> None:
        received: list[str] = []

        def handler(text: str) -> CommandPlan:
            received.append(text)
            return CommandPlan(
                action=ActionRequest("type_text", "Hello Vinay!"),
                reply="Typing your text.",
            )

        router = CommandRouter([handler])
        original = "type Hello Vinay!"
        plan = router.dispatch(original)

        self.assertEqual(received, [original])
        self.assertIsInstance(plan, CommandPlan)
        self.assertEqual(plan.action.value, "Hello Vinay!")

    def test_router_continues_after_no_match(self) -> None:
        calls: list[str] = []
        router = CommandRouter(
            [
                lambda _: None,
                lambda text: calls.append(text) or CommandPlan(
                    action=ActionRequest("open_app", "chrome"),
                    reply="Opening Chrome.",
                ),
                lambda _: CommandPlan(
                    action=ActionRequest("open_app", "notepad"),
                    reply="Opening Notepad.",
                ),
            ]
        )
        plan = router.dispatch("open chrome")
        self.assertIsNotNone(plan)
        self.assertEqual(calls, ["open chrome"])
        self.assertEqual(plan.action.value, "chrome")

    def test_handler_failure_does_not_fall_through_to_another_handler(self) -> None:
        def broken(_: str):
            raise RuntimeError("internal detail")

        router = CommandRouter([broken, lambda _: None])
        with self.assertRaises(CommandRoutingError):
            router.dispatch("do something")


class SQLiteConversationMemoryTests(unittest.TestCase):
    def test_memory_persists_and_enforces_history_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "data" / "memory.sqlite3"
            memory = SQLiteConversationMemory(database, max_messages=2)
            memory.add_message("session-a", "user", "first")
            memory.add_message("session-a", "assistant", "second")
            memory.add_message("session-a", "user", "third")

            reopened = SQLiteConversationMemory(database, max_messages=2)
            messages = reopened.recent_messages("session-a")

            self.assertEqual([message["content"] for message in messages], ["second", "third"])
            self.assertEqual([message["role"] for message in messages], ["assistant", "user"])

    def test_sessions_are_isolated_and_can_be_cleared(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            memory = SQLiteConversationMemory(Path(temp_dir) / "memory.sqlite3")
            memory.add_message("session-a", "user", "private to A")
            memory.add_message("session-b", "user", "private to B")
            memory.clear_session("session-a")

            self.assertEqual(memory.recent_messages("session-a"), [])
            self.assertEqual(
                memory.recent_messages("session-b")[0]["content"],
                "private to B",
            )

    def test_invalid_history_limit_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(ValueError):
                SQLiteConversationMemory(Path(temp_dir) / "memory.sqlite3", max_messages=0)


if __name__ == "__main__":
    unittest.main()
