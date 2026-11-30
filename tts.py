import re
import threading
import time

try:
    import pythoncom
    import win32com.client
except ImportError:
    pythoncom = None
    win32com = None

from config import (
    TTS_RELEASE_DELAY_MS,
    VOICE,
)
from runtime_debug import (
    log_runtime_checkpoint,
)


# =========================================
# TTS STATE
# =========================================

_TTS_LOCK = threading.Lock()
_TTS_BUSY = threading.Event()
_VOICE_WARNING_PRINTED = False


def _log_tts_warning(message, error):
    print(f"TTS Warning: {message}: {error}")


def wait_for_tts_idle(timeout=15.0):
    deadline = time.time() + timeout

    while _TTS_BUSY.is_set():
        if time.time() >= deadline:
            _TTS_BUSY.clear()
            return

        time.sleep(0.05)


def _release_audio_device():
    if TTS_RELEASE_DELAY_MS > 0:
        time.sleep(
            TTS_RELEASE_DELAY_MS / 1000.0
        )


def _normalize_voice_text(value):
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def _configured_voice_candidates():
    raw_voice = str(VOICE or "").strip()

    if not raw_voice:
        return []

    candidates = [
        _normalize_voice_text(raw_voice),
    ]
    parts = [
        part
        for part in re.split(r"[-_\s]+", raw_voice)
        if part
    ]

    if len(parts) >= 2 and len(parts[0]) == 2 and len(parts[1]) == 2:
        candidates.append(_normalize_voice_text("-".join(parts[:2])))

    if len(parts) >= 3:
        voice_name = re.sub(r"neural$", "", parts[2], flags=re.IGNORECASE)
        candidates.append(_normalize_voice_text(parts[2]))
        candidates.append(_normalize_voice_text(voice_name))

    return [
        candidate
        for candidate in dict.fromkeys(candidates)
        if candidate
    ]


def _select_configured_voice(speaker):
    global _VOICE_WARNING_PRINTED

    candidates = _configured_voice_candidates()

    if not candidates:
        return

    try:
        voices = speaker.GetVoices()

        for index in range(voices.Count):
            voice = voices.Item(index)
            haystack = _normalize_voice_text(
                f"{voice.GetDescription()} {voice.Id}"
            )

            if any(candidate in haystack for candidate in candidates):
                speaker.Voice = voice
                return

    except Exception as error:
        _log_tts_warning("voice selection failed", error)
        return

    if not _VOICE_WARNING_PRINTED:
        print(
            "TTS Warning: configured VOICE was not found in Windows SAPI; "
            "using the default system voice."
        )
        _VOICE_WARNING_PRINTED = True


def _initialize_com():
    if pythoncom is None:
        return False

    try:
        pythoncom.CoInitialize()
        return True
    except Exception as error:
        _log_tts_warning("COM initialization failed", error)
        return False


def _create_speaker():
    if win32com is None:
        raise RuntimeError(
            "Windows SAPI TTS requires pywin32. Install pywin32 or run Vyom "
            "on Windows with pywin32 available."
        )

    return win32com.client.Dispatch("SAPI.SpVoice")


def _speak_sync(text):
    started_at = time.time()
    com_initialized = _initialize_com()
    speaker = None

    try:
        speaker = _create_speaker()
        _select_configured_voice(speaker)
        speaker.Speak(str(text))

        ended_at = time.time()
        print(
            f"\nTTS Time: "
            f"{ended_at - started_at:.2f} sec\n"
        )

    finally:
        speaker = None

        if com_initialized and pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception as error:
                _log_tts_warning("COM cleanup failed", error)


# =========================================
# SPEAK
# =========================================

def speak(text):
    log_runtime_checkpoint("Entering TTS", include_stack=True)

    if not text:
        return

    with _TTS_LOCK:
        _TTS_BUSY.set()

        try:
            _speak_sync(text)

        except Exception as exc:
            print(
                "\nTTS Error:\n"
            )
            print(exc)

        finally:
            _release_audio_device()
            _TTS_BUSY.clear()
