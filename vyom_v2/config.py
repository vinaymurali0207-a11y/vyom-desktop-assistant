"""Environment-backed configuration for Vyom V2."""

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    gemini_api_key: str | None
    gemini_model: str
    sarvam_api_key: str | None
    stt_language_code: str
    tts_voice: str
    recording_duration_seconds: float
    database_path: Path

    @classmethod
    def from_environment(cls) -> "Settings":
        """Load .env when python-dotenv is installed, then read process env."""

        try:
            from dotenv import load_dotenv
        except ImportError:
            load_dotenv = None

        if load_dotenv is not None:
            load_dotenv()

        gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        sarvam_key = os.getenv("SARVAM_API_KEY")
        model = os.getenv("VYOM_GEMINI_MODEL", "gemini-3.8-flash").strip()
        language = os.getenv("VYOM_STT_LANGUAGE", "en-IN").strip()
        voice = os.getenv("VYOM_TTS_VOICE", "en-US-EmmaMultilingualNeural").strip()
        try:
            recording_seconds = float(os.getenv("VYOM_RECORD_SECONDS", "5"))
        except ValueError as exc:
            raise ValueError("VYOM_RECORD_SECONDS must be a number.") from exc

        configured_path = os.getenv("VYOM_DB_PATH")
        if configured_path and configured_path.strip():
            database_path = Path(configured_path).expanduser()
        else:
            local_app_data = os.getenv("LOCALAPPDATA")
            if local_app_data:
                data_root = Path(local_app_data) / "Vyom"
            elif os.name == "nt":
                profile = os.getenv("USERPROFILE")
                home = Path(profile) if profile else Path.cwd()
                data_root = home / "AppData" / "Local" / "Vyom"
            else:
                home_value = os.getenv("HOME")
                home = Path(home_value) if home_value else Path.cwd()
                data_root = home / ".local" / "share" / "Vyom"
            database_path = data_root / "data" / "conversation.sqlite3"

        if not model:
            raise ValueError("VYOM_GEMINI_MODEL cannot be empty.")
        if not language:
            raise ValueError("VYOM_STT_LANGUAGE cannot be empty.")
        if not voice:
            raise ValueError("VYOM_TTS_VOICE cannot be empty.")
        if not 0 < recording_seconds <= 30:
            raise ValueError("VYOM_RECORD_SECONDS must be greater than 0 and at most 30.")

        return cls(
            gemini_api_key=gemini_key.strip() if gemini_key and gemini_key.strip() else None,
            gemini_model=model,
            sarvam_api_key=sarvam_key.strip() if sarvam_key and sarvam_key.strip() else None,
            stt_language_code=language,
            tts_voice=voice,
            recording_duration_seconds=recording_seconds,
            database_path=database_path,
        )
