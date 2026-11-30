import asyncio
import unittest
from unittest.mock import patch

import tts
from runtime_debug import assert_synchronous_runtime


class RuntimeArchitectureTests(unittest.TestCase):

    def test_sync_runtime_allows_plain_call_stack(self):
        assert_synchronous_runtime("test")

    def test_sync_runtime_rejects_active_asyncio_loop(self):
        async def probe():
            with self.assertRaises(RuntimeError) as error:
                assert_synchronous_runtime("test")

            self.assertIn(
                "Vyom is configured for a synchronous runtime",
                str(error.exception),
            )

        asyncio.run(probe())

    def test_tts_no_longer_uses_async_tts_stack(self):
        self.assertFalse(hasattr(tts, "asyncio"))
        self.assertFalse(hasattr(tts, "edge_tts"))
        self.assertFalse(hasattr(tts, "pygame"))

    def test_tts_speak_uses_sync_backend(self):
        with (
            patch.object(tts, "_speak_sync") as speak_sync,
            patch.object(tts, "_release_audio_device"),
        ):
            tts.speak("hello")

        speak_sync.assert_called_once_with("hello")


if __name__ == "__main__":
    unittest.main()
