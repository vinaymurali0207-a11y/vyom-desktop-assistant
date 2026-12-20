"""Gemini Developer API adapter for text planning and screen understanding."""

import base64
from collections.abc import Callable
from mimetypes import guess_type
from pathlib import Path
from time import sleep
from typing import Any


class GeminiProvider:
    """Provider adapter with bounded retries and opt-in image understanding."""

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str = "gemini-3.8-flash",
        temperature: float = 0.2,
        max_output_tokens: int = 512,
        timeout_seconds: float = 30.0,
        max_attempts: int = 2,
        retry_delay_seconds: float = 0.5,
        client: Any | None = None,
        sleeper: Callable[[float], None] = sleep,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("A Gemini model ID must be provided.")
        if not 0.0 <= temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0.")
        if isinstance(max_output_tokens, bool) or not isinstance(max_output_tokens, int) or max_output_tokens < 1:
            raise ValueError("max_output_tokens must be a positive integer.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be between 1 and 3.")
        if isinstance(retry_delay_seconds, bool) or not isinstance(retry_delay_seconds, (int, float)) or retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds cannot be negative.")

        if client is None:
            if not isinstance(api_key, str) or not api_key.strip():
                raise ValueError(
                    "GEMINI_API_KEY is missing. Add it to your environment or .env file."
                )
            try:
                from google import genai
            except ImportError as exc:
                raise RuntimeError(
                    "Gemini support is not installed. Run: "
                    "python -m pip install -r requirements-v2.txt"
                ) from exc
            client = genai.Client(api_key=api_key.strip())

        self._client = client
        self.model = model.strip()
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.timeout_seconds = float(timeout_seconds)
        self.max_attempts = max_attempts
        self.retry_delay_seconds = float(retry_delay_seconds)
        self._sleep = sleeper

    @staticmethod
    def _is_retryable(error: Exception) -> bool:
        if isinstance(error, (TimeoutError, ConnectionError)):
            return True
        code = getattr(error, "code", None)
        try:
            status_code = int(code)
        except (TypeError, ValueError):
            return False
        return status_code in {408, 429} or 500 <= status_code <= 599

    def generate(self, prompt: str) -> str:
        """Generate one plan without storing a server-side conversation."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string.")

        arguments = {
            "model": self.model,
            "input": prompt,
            "generation_config": {
                "temperature": self.temperature,
                "max_output_tokens": self.max_output_tokens,
            },
            "timeout": self.timeout_seconds,
            "store": False,
        }

        for attempt in range(1, self.max_attempts + 1):
            try:
                interaction = self._client.interactions.create(**arguments)
                output_text = getattr(interaction, "output_text", None)
                if not isinstance(output_text, str) or not output_text.strip():
                    raise RuntimeError("Gemini returned an empty text response.")
                return output_text.strip()
            except Exception as exc:
                if attempt >= self.max_attempts or not self._is_retryable(exc):
                    raise
                self._sleep(self.retry_delay_seconds * attempt)

        raise RuntimeError("Gemini request failed after all attempts.")

    def analyze_image(self, image_path: str | Path, prompt: str) -> str:
        """Analyze an image via Interactions API without storing the interaction."""

        path = Path(image_path)
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
            raise ValueError("Image-analysis prompt must contain 1 to 4000 characters.")
        if not path.is_file():
            raise FileNotFoundError("Image file does not exist.")
        image_size = path.stat().st_size
        if image_size <= 0:
            raise ValueError("Image file is empty.")
        if image_size > 8 * 1024 * 1024:
            raise ValueError("Image file exceeds the 8 MB analysis limit.")

        mime_type, _ = guess_type(path.name)
        if mime_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise ValueError("Only PNG, JPEG, and WebP images are supported.")

        image_bytes = path.read_bytes()
        encoded_image = base64.b64encode(image_bytes).decode("ascii")
        interaction = self._client.interactions.create(
            model=self.model,
            input=[
                {
                    "type": "image",
                    "mime_type": mime_type,
                    "data": encoded_image,
                },
                {
                    "type": "text",
                    "text": prompt.strip(),
                },
            ],
            timeout=self.timeout_seconds,
            store=False,
        )
        output_text = getattr(interaction, "output_text", None)
        if not isinstance(output_text, str) or not output_text.strip():
            raise RuntimeError("Gemini returned an empty image analysis.")
        return output_text.strip()

    def close(self) -> None:
        """Release the SDK's underlying HTTP resources."""

        close = getattr(self._client, "close", None)
        if callable(close):
            close()

    def __enter__(self) -> "GeminiProvider":
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()
