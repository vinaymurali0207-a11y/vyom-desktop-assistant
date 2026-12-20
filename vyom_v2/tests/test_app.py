"""Composition and console loop tests with injected fake components."""

import builtins
from unittest.mock import patch
import unittest

from vyom_v2.app import run_console
from vyom_v2.core import ActionRequest, ActionResult, AssistantResponse


class FakeRuntime:
    def __init__(self):
        self.received = []
        self.confirmed = []

    def process_text(self, text):
        self.received.append(text)
        return AssistantResponse(
            reply="I need approval.",
            action_result=ActionResult.fail("Approval needed", requires_confirmation=True),
            pending_action_id="one-time-id",
            pending_action=ActionRequest("type_text", "Hello Vinay!"),
        )

    def confirm_pending_action(self, pending_id, *, approved):
        self.confirmed.append((pending_id, approved))
        return AssistantResponse(reply="Approved action completed." if approved else "Cancelled.")


class FakeVoiceInput:
    def listen(self):
        return "type Hello Vinay!"


class FakeSpeechOutput:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)


class ConsoleTests(unittest.TestCase):
    def test_console_displays_exact_action_and_asks_before_execution(self):
        runtime = FakeRuntime()
        speech = FakeSpeechOutput()
        closed = []
        app = type("App", (), {
            "runtime": runtime,
            "voice_input": FakeVoiceInput(),
            "speech_output": speech,
            "close": lambda self: closed.append(True),
        })()

        with patch("builtins.input", side_effect=["", "yes", "q"]), patch("builtins.print"):
            run_console(app)

        self.assertEqual(runtime.confirmed, [("one-time-id", True)])
        self.assertEqual(speech.spoken, ["Approved action completed."])
        self.assertEqual(closed, [True])
        self.assertEqual(runtime.received, ["type Hello Vinay!"])


if __name__ == "__main__":
    unittest.main()
