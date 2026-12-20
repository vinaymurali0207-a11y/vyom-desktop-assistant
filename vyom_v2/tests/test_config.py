"""Tests for environment-backed V2 settings."""

import os
from pathlib import Path
import unittest
from unittest.mock import patch

from vyom_v2.config import Settings


class SettingsTests(unittest.TestCase):
    def test_model_can_be_configured_and_default_is_current(self) -> None:
        with patch.dict(
            os.environ,
            {"LOCALAPPDATA": "C:/Temp/AppData/Local"},
            clear=True,
        ):
            settings = Settings.from_environment()

        self.assertEqual(settings.gemini_model, "gemini-3.8-flash")
        self.assertIsNone(settings.gemini_api_key)
        self.assertEqual(
            settings.database_path,
            Path("C:/Temp/AppData/Local") / "Vyom" / "data" / "conversation.sqlite3",
        )

    def test_api_key_model_and_database_path_are_environment_backed(self) -> None:
        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "  test-key  ",
                "VYOM_GEMINI_MODEL": "gemini-custom",
                "VYOM_DB_PATH": "C:/Temp/vyom-test.sqlite3",
            },
            clear=True,
        ):
            settings = Settings.from_environment()

        self.assertEqual(settings.gemini_api_key, "test-key")
        self.assertEqual(settings.gemini_model, "gemini-custom")
        self.assertEqual(settings.database_path, Path("C:/Temp/vyom-test.sqlite3"))


if __name__ == "__main__":
    unittest.main()
