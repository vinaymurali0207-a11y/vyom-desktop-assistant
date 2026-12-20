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
        self.assertIsNone(settings.sarvam_api_key)
        self.assertEqual(settings.stt_language_code, "en-IN")
        self.assertEqual(settings.recording_duration_seconds, 5.0)
        self.assertEqual(
            settings.database_path,
            Path("C:/Temp/AppData/Local") / "Vyom" / "data" / "conversation.sqlite3",
        )

    def test_api_keys_model_audio_and_database_are_environment_backed(self) -> None:
        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "  test-gemini-key  ",
                "SARVAM_API_KEY": " test-sarvam-key ",
                "VYOM_GEMINI_MODEL": "gemini-custom",
                "VYOM_STT_LANGUAGE": "te-IN",
                "VYOM_TTS_VOICE": "en-US-TestNeural",
                "VYOM_RECORD_SECONDS": "3.5",
                "VYOM_DB_PATH": "C:/Temp/vyom-test.sqlite3",
            },
            clear=True,
        ):
            settings = Settings.from_environment()

        self.assertEqual(settings.gemini_api_key, "test-gemini-key")
        self.assertEqual(settings.sarvam_api_key, "test-sarvam-key")
        self.assertEqual(settings.gemini_model, "gemini-custom")
        self.assertEqual(settings.stt_language_code, "te-IN")
        self.assertEqual(settings.tts_voice, "en-US-TestNeural")
        self.assertEqual(settings.recording_duration_seconds, 3.5)
        self.assertEqual(settings.database_path, Path("C:/Temp/vyom-test.sqlite3"))

    def test_recording_duration_outside_sarvam_limit_is_rejected(self) -> None:
        for duration in ("0", "30.1", "-1", "invalid"):
            with self.subTest(duration=duration):
                with patch.dict(os.environ, {"VYOM_RECORD_SECONDS": duration}, clear=True):
                    with self.assertRaises(ValueError):
                        Settings.from_environment()


if __name__ == "__main__":
    unittest.main()
