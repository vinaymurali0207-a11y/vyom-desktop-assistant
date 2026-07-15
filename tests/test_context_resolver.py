import os
import unittest

from core.context_resolver import resolve_plan, resolve_step
from core.folders import FOLDERS


class ContextResolverTests(unittest.TestCase):

    def setUp(self):

        self.memory = {
            "current_app": "chrome",
            "last_app": "firefox",
            "current_folder": "downloads",
            "last_file": "downloads/notes.txt",
            "last_created_file": "downloads/main.py",
            "last_created_folder": "downloads/AI Notes",
            "current_song": "Believer",
            "current_video": "Python tutorial",
            "last_search": "ChatGPT",
            "current_url": "https://www.google.com/search?q=ChatGPT",
            "last_command": "create_folder",
        }

    def test_compact_rename_gets_target(self):

        step = {
            "intent": "rename",
            "value": "Semester 5",
        }

        self.assertEqual(
            resolve_step(step, self.memory),
            {
                "intent": "rename",
                "target": "downloads/AI Notes",
                "value": "Semester 5",
            },
        )

    def test_planner_rename_source_is_resolved(self):

        step = {
            "intent": "rename",
            "value": {
                "source": "it",
                "destination": "Semester 5",
            },
        }

        resolved = resolve_step(step, self.memory)

        self.assertEqual(
            resolved["value"]["source"],
            "downloads/AI Notes",
        )

    def test_open_it_uses_last_created_folder(self):

        resolved = resolve_step(
            {
                "intent": "open",
                "value": "it",
            },
            self.memory,
        )

        self.assertEqual(resolved["intent"], "open_folder")
        self.assertEqual(resolved["value"], "downloads/AI Notes")

    def test_create_uses_current_folder(self):

        resolved = resolve_step(
            {
                "intent": "create_folder",
                "value": "AI Notes",
            },
            self.memory,
        )

        self.assertEqual(
            resolved["value"],
            os.path.normpath(
                os.path.join(FOLDERS["downloads"], "AI Notes")
            ),
        )

    def test_explicit_references_use_their_memory_slots(self):

        cases = (
            ("close_app", "current app", "chrome"),
            ("bring_to_front", "previous app", "firefox"),
            ("run_file", "previous file", "downloads/notes.txt"),
            ("delete", "previous folder", "downloads/AI Notes"),
            ("pause_media", "it", "Believer"),
        )

        for intent, value, expected in cases:

            with self.subTest(intent=intent, value=value):
                resolved = resolve_step(
                    {
                        "intent": intent,
                        "value": value,
                    },
                    self.memory,
                )
                self.assertEqual(resolved["value"], expected)

    def test_first_result_uses_current_url(self):

        resolved = resolve_step(
            {
                "intent": "open_first_result",
                "value": "",
            },
            self.memory,
        )

        self.assertEqual(
            resolved["target"],
            self.memory["current_url"],
        )

    def test_single_action_plan_is_supported_without_mutating_input(self):

        plan = {
            "intent": "delete",
            "value": "previous folder",
        }

        resolved = resolve_plan(plan, self.memory)

        self.assertEqual(resolved["value"], "downloads/AI Notes")
        self.assertEqual(plan["value"], "previous folder")


if __name__ == "__main__":
    unittest.main()
