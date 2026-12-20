"""Microphone recording with temporary, mono 16 kHz WAV files."""

from importlib import import_module
import os
from pathlib import Path
import tempfile
from typing import Any


class AudioCaptureError(RuntimeError):
    """Raised when microphone recording cannot be completed."""


class MicrophoneRecorder:
    """Record PCM audio without keeping recordings in the project directory.

    Sarvam's REST speech-to-text endpoint accepts clips up to 30 seconds.
    The recorder enforces that limit and defaults to a 5-second utterance.
    """

    def __init__(
        self,
        *,
        duration_seconds: float = 5.0,
        sample_rate: int = 16000,
        channels: int = 1,
        device: int | str | None = None,
        temp_dir: str | Path | None = None,
        sounddevice_module: Any | None = None,
        soundfile_module: Any | None = None,
    ) -> None:
        if (
            isinstance(duration_seconds, bool)
            or not isinstance(duration_seconds, (int, float))
            or not 0 < duration_seconds <= 30
        ):
            raise ValueError("duration_seconds must be greater than 0 and at most 30.")
        if isinstance(sample_rate, bool) or not isinstance(sample_rate, int) or sample_rate != 16000:
            raise ValueError("sample_rate must be 16000 Hz.")
        if isinstance(channels, bool) or not isinstance(channels, int) or channels != 1:
            raise ValueError("channels must be 1 (mono).")

        self.duration_seconds = float(duration_seconds)
        self.sample_rate = sample_rate
        self.channels = channels
        self.device = device
        self.temp_dir = Path(temp_dir) if temp_dir is not None else None
        self._sounddevice = sounddevice_module
        self._soundfile = soundfile_module

    def record(self) -> Path:
        try:
            sounddevice = self._sounddevice or import_module("sounddevice")
            soundfile = self._soundfile or import_module("soundfile")
        except ImportError as exc:
            raise AudioCaptureError(
                "Audio recording dependencies are missing. Install requirements-v2.txt."
            ) from exc

        temp_path: Path | None = None
        try:
            self.temp_dir.mkdir(parents=True, exist_ok=True) if self.temp_dir else None
            file_descriptor, file_name = tempfile.mkstemp(
                prefix="vyom_input_",
                suffix=".wav",
                dir=str(self.temp_dir) if self.temp_dir else None,
            )
            os.close(file_descriptor)
            temp_path = Path(file_name)

            audio = sounddevice.rec(
                int(self.duration_seconds * self.sample_rate),
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                device=self.device,
            )
            sounddevice.wait()

            soundfile.write(
                str(temp_path),
                audio,
                self.sample_rate,
                format="WAV",
                subtype="PCM_16",
            )

            if not temp_path.is_file() or temp_path.stat().st_size == 0:
                raise AudioCaptureError("The microphone produced an empty recording.")

            return temp_path
        except AudioCaptureError:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            raise
        except Exception as exc:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            raise AudioCaptureError(
                "Microphone recording failed. Check the selected input device and permissions."
            ) from exc
