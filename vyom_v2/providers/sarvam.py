"""Sarvam Saaras v4 speech-to-text adapter."""

from pathlib import Path
from typing import Any, Sequence


class SpeechRecognitionError(RuntimeError):
    """Raised when audio cannot be transcribed safely."""


class SarvamSTTProvider:
    """Transcribe short WAV clips using the official Sarvam Python SDK."""

    def __init__(
        self,
        *,
        api_key: str | None,
        language_code: str = "en-IN",
        model: str = "saaras:v4",
        mode: str = "transcribe",
        keyterms: Sequence[str] = (),
        client: Any | None = None,
    ) -> None:
        if not isinstance(language_code, str) or not language_code.strip():
            raise ValueError("language_code must be a non-empty string.")
        if not isinstance(model, str) or model.strip() != "saaras:v4":
            raise ValueError("Vyom V2 currently supports the Sarvam model saaras:v4.")
        if mode not in {"transcribe", "translate"}:
            raise ValueError("mode must be 'transcribe' or 'translate'.")

        normalized_keyterms = tuple(keyterms)
        if len(normalized_keyterms) > 50:
            raise ValueError("At most 50 keyterms are supported.")
        if any(not isinstance(term, str) or not term.strip() or len(term) > 64 for term in normalized_keyterms):
            raise ValueError("Each keyterm must contain 1 to 64 characters.")
        if len(set(normalized_keyterms)) != len(normalized_keyterms):
            raise ValueError("Keyterms must be distinct.")

        if client is None:
            if not isinstance(api_key, str) or not api_key.strip():
                raise ValueError(
                    "SARVAM_API_KEY is missing. Add it to your environment or .env file."
                )
            try:
                from sarvamai import SarvamAI
            except ImportError as exc:
                raise RuntimeError(
                    "Sarvam support is not installed. Run: "
                    "python -m pip install -r requirements-v2.txt"
                ) from exc
            client = SarvamAI(api_subscription_key=api_key.strip())

        self._client = client
        self.language_code = language_code.strip()
        self.model = model.strip()
        self.mode = mode
        self.keyterms = normalized_keyterms

    def transcribe(self, audio_path: str | Path) -> str:
        path = Path(audio_path)
        if not path.is_file():
            raise SpeechRecognitionError("The audio file does not exist.")
        if path.stat().st_size == 0:
            raise SpeechRecognitionError("The audio file is empty.")

        try:
            with path.open("rb") as audio_file:
                arguments: dict[str, Any] = {
                    "file": audio_file,
                    "model": self.model,
                    "mode": self.mode,
                    "language_code": self.language_code,
                }
                if self.keyterms:
                    arguments["keyterms"] = list(self.keyterms)

                response = self._client.speech_to_text.transcribe(**arguments)

            transcript = (
                response.get("transcript")
                if isinstance(response, dict)
                else getattr(response, "transcript", None)
            )
        except Exception as exc:
            # Avoid surfacing provider internals, request headers, or credentials.
            raise SpeechRecognitionError(
                "Sarvam speech recognition failed. Check the API key, network, and audio format."
            ) from exc

        if not isinstance(transcript, str) or not transcript.strip():
            raise SpeechRecognitionError("Sarvam returned an empty transcript.")
        return transcript.strip()
