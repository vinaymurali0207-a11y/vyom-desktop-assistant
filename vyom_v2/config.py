"""Environment-backed configuration for Vyom V2."""

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    gemini_api_key: str | None
    gemini_model: str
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

        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        model = os.getenv("VYOM_GEMINI_MODEL", "gemini-3.8-flash").strip()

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

        return cls(
            gemini_api_key=api_key.strip() if api_key and api_key.strip() else None,
            gemini_model=model,
            database_path=database_path,
        )
