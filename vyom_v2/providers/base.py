"""Provider contracts; concrete SDKs stay outside the core package."""

from typing import Protocol


class TextGenerationProvider(Protocol):
    """Minimal synchronous interface required by the planning layer."""

    def generate(self, prompt: str) -> str:
        """Return generated plain text, without provider-specific response objects."""
        ...
