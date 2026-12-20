"""Glue between microphone recording and speech recognition."""

from pathlib import Path

from .base import SpeechRecorder, SpeechToTextProvider


class VoiceInputError(RuntimeError):
    """Raised when a complete record-and-transcribe cycle fails."""


class VoiceInput:
    """Record, transcribe, and always remove the temporary audio file."""

    def __init__(
        self,
        recorder: SpeechRecorder,
        speech_to_text: SpeechToTextProvider,
    ) -> None:
        if not callable(getattr(recorder, "record", None)):
            raise TypeError("recorder must implement record().")
        if not callable(getattr(speech_to_text, "transcribe", None)):
            raise TypeError("speech_to_text must implement transcribe().")
        self._recorder = recorder
        self._speech_to_text = speech_to_text

    def listen(self) -> str:
        audio_path: Path | None = None
        try:
            audio_path = Path(self._recorder.record())
            if not audio_path.is_file() or audio_path.stat().st_size == 0:
                raise VoiceInputError("The recorder did not produce a valid audio file.")

            transcript = self._speech_to_text.transcribe(audio_path)
            if not isinstance(transcript, str):
                raise VoiceInputError("Speech recognition returned an invalid response.")
            return transcript.strip()
        except VoiceInputError:
            raise
        except Exception as exc:
            raise VoiceInputError(
                "Voice input failed. Check the microphone and speech-recognition service."
            ) from exc
        finally:
            if audio_path is not None:
                try:
                    audio_path.unlink(missing_ok=True)
                except OSError:
                    # Cleanup failure should not overwrite the primary error.
                    pass
