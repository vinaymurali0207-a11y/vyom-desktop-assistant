"""Protocols for replaceable audio devices and providers."""

from pathlib import Path
from typing import Protocol


class SpeechRecorder(Protocol):
    def record(self) -> Path:
        """Capture a short audio clip and return its temporary WAV path."""
        ...


class SpeechToTextProvider(Protocol):
    def transcribe(self, audio_path: str | Path) -> str:
        """Convert an audio file into text."""
        ...


class TextToSpeechProvider(Protocol):
    def speak(self, text: str) -> None:
        """Generate and play speech for the given text."""
        ...
