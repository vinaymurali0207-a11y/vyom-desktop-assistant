import asyncio
import os
import threading
import time
import uuid

os.environ.setdefault(
    "PYGAME_HIDE_SUPPORT_PROMPT",
    "1"
)

import edge_tts
import pygame

from config import (
    TTS_RELEASE_DELAY_MS,
    VOICE,
)

# =========================================
# TTS STATE
# =========================================

_TTS_LOCK = threading.Lock()
_TTS_BUSY = threading.Event()


def wait_for_tts_idle(timeout=15.0):

    deadline = time.time() + timeout

    while True:

        busy = _TTS_BUSY.is_set()

        try:

            mixer_busy = (
                pygame.mixer.get_init()
                and pygame.mixer.music.get_busy()
            )

        except Exception:

            mixer_busy = False

        if not busy and not mixer_busy:

            return

        if time.time() >= deadline:

            try:

                if pygame.mixer.get_init():

                    pygame.mixer.music.stop()

            except Exception:

                pass

            _TTS_BUSY.clear()

            return

        time.sleep(0.05)


def _release_audio_device():

    try:

        if pygame.mixer.get_init():

            try:

                pygame.mixer.music.stop()

            except Exception:

                pass

            try:

                pygame.mixer.music.unload()

            except Exception:

                pass

            pygame.mixer.quit()

    except Exception:

        pass

    if TTS_RELEASE_DELAY_MS > 0:

        time.sleep(
            TTS_RELEASE_DELAY_MS / 1000.0
        )

# =========================================
# SPEAK ASYNC
# =========================================

async def speak_async(text):

    if not text:

        return

    output_file = f"{uuid.uuid4()}.mp3"

    with _TTS_LOCK:

        _TTS_BUSY.set()

        try:

            start = time.time()

            communicate = edge_tts.Communicate(
                text,
                VOICE
            )

            await communicate.save(
                output_file
            )

            await asyncio.sleep(0.1)

            pygame.mixer.init()

            pygame.mixer.music.load(
                output_file
            )

            pygame.mixer.music.play()

            while pygame.mixer.music.get_busy():

                await asyncio.sleep(0.1)

            end = time.time()

            print(
                f"\nTTS Time: "
                f"{end - start:.2f} sec\n"
            )

        except Exception as exc:

            print(
                "\nTTS Error:\n"
            )

            print(exc)

        finally:

            _release_audio_device()
            _TTS_BUSY.clear()

            try:

                if os.path.exists(
                    output_file
                ):

                    os.remove(
                        output_file
                    )

            except Exception:

                pass

# =========================================
# SPEAK
# =========================================

def speak(text):

    asyncio.run(
        speak_async(text)
    )
