"""Gemini adapter tests use fake clients; they do not call Google services."""

import base64
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from vyom_v2.providers.gemini import GeminiProvider


class FakeInteractions:
    def __init__(self, output_text: str) -> None:
        self.output_text = output_text
        self.arguments = None
        self.errors = []

    def create(self, **kwargs):
        self.arguments = kwargs
        if self.errors:
            error = self.errors.pop(0)
            raise error
        return SimpleNamespace(output_text=self.output_text)


class FakeClient:
    def __init__(self, output_text: str = '{"action":"none","value":"","reply":"Hi"}') -> None:
        self.interactions = FakeInteractions(output_text)
        self.closed = False

    def close(self) -> None:
        self.closed = True


class ApiError(Exception):
    def __init__(self, code):
        super().__init__("synthetic API error")
        self.code = code


class GeminiProviderTests(unittest.TestCase):
    def test_uses_interactions_api_without_server_side_storage(self) -> None:
        client = FakeClient("  generated plan  ")
        provider = GeminiProvider(
            api_key=None,
            model="gemini-test-model",
            temperature=0.1,
            max_output_tokens=256,
            timeout_seconds=17,
            client=client,
        )

        result = provider.generate("Return a plan.")

        self.assertEqual(result, "generated plan")
        self.assertEqual(client.interactions.arguments["model"], "gemini-test-model")
        self.assertEqual(client.interactions.arguments["input"], "Return a plan.")
        self.assertEqual(
            client.interactions.arguments["generation_config"],
            {"temperature": 0.1, "max_output_tokens": 256},
        )
        self.assertEqual(client.interactions.arguments["timeout"], 17)
        self.assertIs(client.interactions.arguments["store"], False)

    def test_retries_transient_server_error_once(self) -> None:
        client = FakeClient("recovered plan")
        client.interactions.errors = [ApiError(503)]
        sleeps = []
        provider = GeminiProvider(
            api_key=None,
            client=client,
            sleeper=sleeps.append,
            retry_delay_seconds=0.25,
        )

        result = provider.generate("Retry safely.")

        self.assertEqual(result, "recovered plan")
        self.assertEqual(sleeps, [0.25])

    def test_does_not_retry_authentication_or_validation_errors(self) -> None:
        client = FakeClient("unused")
        client.interactions.errors = [ApiError(401)]
        sleeps = []
        provider = GeminiProvider(
            api_key=None,
            client=client,
            sleeper=sleeps.append,
        )

        with self.assertRaises(ApiError):
            provider.generate("Do not retry.")
        self.assertEqual(sleeps, [])

    def test_image_analysis_uses_interactions_and_disables_storage(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "screen.png"
            image_bytes = b"png-bytes"
            path.write_bytes(image_bytes)
            client = FakeClient("A visible desktop.")
            provider = GeminiProvider(
                api_key=None,
                client=client,
                timeout_seconds=17,
            )

            result = provider.analyze_image(path, "Describe this screen.")

            self.assertEqual(result, "A visible desktop.")
            arguments = client.interactions.arguments
            self.assertEqual(arguments["model"], "gemini-3.8-flash")
            self.assertEqual(arguments["timeout"], 17)
            self.assertIs(arguments["store"], False)
            self.assertEqual(
                arguments["input"],
                [
                    {
                        "type": "image",
                        "mime_type": "image/png",
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    },
                    {"type": "text", "text": "Describe this screen."},
                ],
            )

    def test_image_analysis_rejects_unsupported_file_types(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "secret.txt"
            path.write_text("not an image")
            provider = GeminiProvider(api_key=None, client=FakeClient())
            with self.assertRaises(ValueError):
                provider.analyze_image(path, "Describe it.")

    def test_empty_response_is_reported(self) -> None:
        provider = GeminiProvider(api_key=None, client=FakeClient(" "))
        with self.assertRaises(RuntimeError):
            provider.generate("Say hello.")

    def test_missing_key_is_reported_before_sdk_import(self) -> None:
        with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY is missing"):
            GeminiProvider(api_key=None)

    def test_close_releases_client(self) -> None:
        client = FakeClient()
        provider = GeminiProvider(api_key=None, client=client)
        provider.close()
        self.assertTrue(client.closed)

    def test_invalid_generation_settings_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            GeminiProvider(api_key=None, client=FakeClient(), temperature=2.1)
        with self.assertRaises(ValueError):
            GeminiProvider(api_key=None, client=FakeClient(), max_output_tokens=0)
        with self.assertRaises(ValueError):
            GeminiProvider(api_key=None, client=FakeClient(), timeout_seconds=0)
        with self.assertRaises(ValueError):
            GeminiProvider(api_key=None, client=FakeClient(), max_attempts=4)


if __name__ == "__main__":
    unittest.main()
