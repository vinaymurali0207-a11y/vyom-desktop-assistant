"""Audio pipeline and adapter tests use fakes, never real hardware or APIs."""

from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from vyom_v2.audio.pipeline import VoiceInput, VoiceInputError
from vyom_v2.audio.recorder import AudioCaptureError, MicrophoneRecorder
from vyom_v2.providers.edge_tts import EdgeTTSProvider, SpeechOutputError
from vyom_v2.providers.sarvam import SarvamSTTProvider, SpeechRecognitionError


class FakeSoundDevice:
    def __init__(self) -> None:
        self.record_arguments = None
        self.wait_called = False

    def rec(self, frames, **kwargs):
        self.record_arguments = (frames, kwargs)
        return "fake-audio-data"

    def wait(self) -> None:
        self.wait_called = True


class FakeSoundFile:
    def __init__(self) -> None:
        self.write_arguments = None

    def write(self, path, audio, samplerate, **kwargs) -> None:
        self.write_arguments = (path, audio, samplerate, kwargs)
        Path(path).write_bytes(b"fake-wav")


class RecorderTests(unittest.TestCase):
    def test_records_16khz_mono_pcm_wav(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sounddevice = FakeSoundDevice()
            soundfile = FakeSoundFile()
            recorder = MicrophoneRecorder(
                duration_seconds=2,
                temp_dir=folder,
                sounddevice_module=sounddevice,
                soundfile_module=soundfile,
            )

            audio_path = recorder.record()
            self.addCleanup(audio_path.unlink, missing_ok=True)

            self.assertTrue(audio_path.is_file())
            self.assertEqual(sounddevice.record_arguments[0], 32000)
            self.assertEqual(sounddevice.record_arguments[1]["samplerate"], 16000)
            self.assertEqual(sounddevice.record_arguments[1]["channels"], 1)
            self.assertTrue(sounddevice.wait_called)
            self.assertEqual(soundfile.write_arguments[2], 16000)
            self.assertEqual(soundfile.write_arguments[3]["subtype"], "PCM_16")

    def test_rejects_recording_over_sarvam_rest_duration_limit(self) -> None:
        with self.assertRaises(ValueError):
            MicrophoneRecorder(duration_seconds=31)

    def test_removes_partial_file_when_recording_fails(self) -> None:
        class BrokenSoundDevice(FakeSoundDevice):
            def rec(self, frames, **kwargs):
                raise RuntimeError("device busy")

        with tempfile.TemporaryDirectory() as folder:
            recorder = MicrophoneRecorder(
                temp_dir=folder,
                sounddevice_module=BrokenSoundDevice(),
                soundfile_module=FakeSoundFile(),
            )
            with self.assertRaises(AudioCaptureError):
                recorder.record()
            self.assertEqual(list(Path(folder).iterdir()), [])


class FakeSarvamSTT:
    def __init__(self, transcript="  Open Chrome  ", error=None) -> None:
        self.transcript = transcript
        self.error = error
        self.arguments = None
        self.file_was_open_during_call = False
        self.speech_to_text = SimpleNamespace(transcribe=self.transcribe)

    def transcribe(self, **kwargs):
        self.arguments = kwargs
        self.file_was_open_during_call = not kwargs["file"].closed
        if self.error is not None:
            raise self.error
        return SimpleNamespace(transcript=self.transcript)


class SarvamTests(unittest.TestCase):
    def test_transcribes_file_and_closes_it_after_request(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recording.wav"
            path.write_bytes(b"wav-data")
            client = FakeSarvamSTT()
            provider = SarvamSTTProvider(
                api_key=None,
                client=client,
                language_code="en-IN",
                keyterms=["Vyom", "Sarvam AI"],
            )

            transcript = provider.transcribe(path)

            self.assertEqual(transcript, "Open Chrome")
            self.assertTrue(client.file_was_open_during_call)
            self.assertTrue(client.arguments["file"].closed)
            self.assertEqual(client.arguments["model"], "saaras:v4")
            self.assertEqual(client.arguments["language_code"], "en-IN")
            self.assertEqual(client.arguments["keyterms"], ["Vyom", "Sarvam AI"])

    def test_empty_and_missing_audio_are_rejected(self) -> None:
        provider = SarvamSTTProvider(api_key=None, client=FakeSarvamSTT())
        with tempfile.TemporaryDirectory() as folder:
            empty_path = Path(folder) / "empty.wav"
            empty_path.write_bytes(b"")
            with self.assertRaises(SpeechRecognitionError):
                provider.transcribe(empty_path)
            with self.assertRaises(SpeechRecognitionError):
                provider.transcribe(Path(folder) / "missing.wav")

    def test_provider_error_is_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audio.wav"
            path.write_bytes(b"audio")
            provider = SarvamSTTProvider(
                api_key=None,
                client=FakeSarvamSTT(error=RuntimeError("private api detail")),
            )
            with self.assertRaisesRegex(SpeechRecognitionError, "Sarvam speech recognition failed"):
                provider.transcribe(path)

    def test_requires_key_without_injected_client_and_validates_keyterms(self) -> None:
        with self.assertRaisesRegex(ValueError, "SARVAM_API_KEY"):
            SarvamSTTProvider(api_key=None)
        with self.assertRaises(ValueError):
            SarvamSTTProvider(api_key=None, client=FakeSarvamSTT(), keyterms=["x" * 65])


class FakeCommunicator:
    def __init__(self, text, voice) -> None:
        self.text = text
        self.voice = voice
        self.output_path = None

    def save_sync(self, path) -> None:
        self.output_path = Path(path)
        self.output_path.write_bytes(b"fake-mp3")


class EdgeTTSTests(unittest.TestCase):
    def test_speaks_using_configured_voice_and_removes_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            communicators = []
            played = []

            def factory(text, voice):
                communicator = FakeCommunicator(text, voice)
                communicators.append(communicator)
                return communicator

            def player(path, *, block):
                played.append((path, block, Path(path).exists()))

            provider = EdgeTTSProvider(
                voice="en-US-TestNeural",
                communicate_factory=factory,
                player=player,
                temp_dir=folder,
            )
            provider.speak("Hello Vinay")

            self.assertEqual(communicators[0].text, "Hello Vinay")
            self.assertEqual(communicators[0].voice, "en-US-TestNeural")
            self.assertEqual(played[0][1:], (True, True))
            self.assertFalse(Path(played[0][0]).exists())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_speech_file_is_removed_when_playback_fails(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            def factory(text, voice):
                return FakeCommunicator(text, voice)

            def broken_player(path, *, block):
                raise RuntimeError("playback error")

            provider = EdgeTTSProvider(
                communicate_factory=factory,
                player=broken_player,
                temp_dir=folder,
            )
            with self.assertRaises(SpeechOutputError):
                provider.speak("Hello")
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_empty_text_does_not_call_provider(self) -> None:
        provider = EdgeTTSProvider(
            communicate_factory=lambda *_: self.fail("should not synthesize"),
            player=lambda *_args, **_kwargs: self.fail("should not play"),
        )
        provider.speak(" ")


class VoiceInputTests(unittest.TestCase):
    def test_voice_input_cleans_up_audio_after_success(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.wav"
            path.write_bytes(b"audio")

            class Recorder:
                def record(self):
                    return path

            class STT:
                def transcribe(self, audio_path):
                    self.asserted_path = Path(audio_path)
                    return "  hello world  "

            voice_input = VoiceInput(Recorder(), STT())
            self.assertEqual(voice_input.listen(), "hello world")
            self.assertFalse(path.exists())

    def test_voice_input_cleans_up_audio_after_stt_failure(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.wav"
            path.write_bytes(b"audio")

            class Recorder:
                def record(self):
                    return path

            class STT:
                def transcribe(self, audio_path):
                    raise RuntimeError("provider unavailable")

            voice_input = VoiceInput(Recorder(), STT())
            with self.assertRaises(VoiceInputError):
                voice_input.listen()
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
