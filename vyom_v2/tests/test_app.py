"""Composition and console loop tests with injected fake components."""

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
        app = type("App", (), {
            "runtime": runtime,
            "voice_input": FakeVoiceInput(),
            "speech_output": speech,
            "close": lambda self: setattr(self, "closed", True),
        })()

        answers = iter(["", "yes"])
        prompts = []
        printed = []
        original_input = __builtins__["input"] if isinstance(__builtins__, dict) else __builtins__.input
        original_print = __builtins__["print"] if isinstance(__builtins__, dict) else __builtins__.print

        def fake_input(prompt=""):
            prompts.append(prompt)
            return next(answers)

        def fake_print(*args, **kwargs):
            printed.append(" ".join(str(arg) for arg in args))

        import builtins
        builtins.input = fake_input
        builtins.print = fake_print
        try:
            run_console(app)
        finally:
            builtins.input = original_input
            builtins.print = original_print

        self.assertEqual(runtime.confirmed, [("one-time-id", True)])
        self.assertEqual(speech.spoken, ["Approved action completed."])
        self.assertTrue(app.closed)
        self.assertTrue(any("type_text" in line for line in printed))


if __name__ == "__main__":
    unittest.main()
