"""Gemini Developer API adapter using Google's Interactions API."""

from typing import Any


class GeminiProvider:
    """Implement the provider protocol without leaking SDK types into the core."""

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str = "gemini-3.8-flash",
        temperature: float = 0.2,
        max_output_tokens: int = 512,
        client: Any | None = None,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("A Gemini model ID must be provided.")
        if not 0.0 <= temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0.")
        if isinstance(max_output_tokens, bool) or max_output_tokens < 1:
            raise ValueError("max_output_tokens must be a positive integer.")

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

    def generate(self, prompt: str) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string.")

        interaction = self._client.interactions.create(
            model=self.model,
            input=prompt,
            generation_config={
                "temperature": self.temperature,
                "max_output_tokens": self.max_output_tokens,
            },
        )
        output_text = getattr(interaction, "output_text", None)
        if not isinstance(output_text, str) or not output_text.strip():
            raise RuntimeError("Gemini returned an empty text response.")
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
