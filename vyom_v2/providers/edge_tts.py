"""Microsoft Edge neural TTS adapter with temporary audio cleanup."""

from importlib import import_module
from pathlib import Path
import tempfile
from typing import Any


class SpeechOutputError(RuntimeError):
    """Raised when text-to-speech generation or playback fails."""


class EdgeTTSProvider:
    """Generate an MP3 using edge-tts and play it using playsound3."""

    def __init__(
        self,
        *,
        voice: str = "en-US-EmmaMultilingualNeural",
        communicate_factory: Any | None = None,
        player: Any | None = None,
        temp_dir: str | Path | None = None,
    ) -> None:
        if not isinstance(voice, str) or not voice.strip():
            raise ValueError("voice must be a non-empty string.")

        if communicate_factory is None:
            try:
                edge_tts = import_module("edge_tts")
                communicate_factory = edge_tts.Communicate
            except (ImportError, AttributeError) as exc:
                raise RuntimeError(
                    "Edge TTS is not installed. Run: "
                    "python -m pip install -r requirements-v2.txt"
                ) from exc

        if player is None:
            try:
                playsound3 = import_module("playsound3")
                player = playsound3.playsound
            except (ImportError, AttributeError) as exc:
                raise RuntimeError(
                    "Audio playback is not installed. Run: "
                    "python -m pip install -r requirements-v2.txt"
                ) from exc

        self.voice = voice.strip()
        self._communicate_factory = communicate_factory
        self._player = player
        self.temp_dir = Path(temp_dir) if temp_dir is not None else None

    def speak(self, text: str) -> None:
        if not isinstance(text, str) or not text.strip():
            return

        audio_path: Path | None = None
        try:
            self.temp_dir.mkdir(parents=True, exist_ok=True) if self.temp_dir else None
            with tempfile.NamedTemporaryFile(
                prefix="vyom_tts_",
                suffix=".mp3",
                dir=str(self.temp_dir) if self.temp_dir else None,
                delete=False,
            ) as audio_file:
                audio_path = Path(audio_file.name)

            communicator = self._communicate_factory(text.strip(), self.voice)
            communicator.save_sync(str(audio_path))

            if not audio_path.is_file() or audio_path.stat().st_size == 0:
                raise SpeechOutputError("The TTS provider generated an empty audio file.")

            self._player(str(audio_path), block=True)
        except SpeechOutputError:
            raise
        except Exception as exc:
            raise SpeechOutputError(
                "Text-to-speech failed. Check the network, voice, and audio output device."
            ) from exc
        finally:
            if audio_path is not None:
                try:
                    audio_path.unlink(missing_ok=True)
                except OSError:
                    pass
