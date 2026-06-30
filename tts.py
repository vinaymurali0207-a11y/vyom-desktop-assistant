import asyncio
import edge_tts
import pygame

import uuid
import os
import time

from config import VOICE

# =========================================
# SPEAK ASYNC
# =========================================

async def speak_async(text):

    output_file = f"{uuid.uuid4()}.mp3"

    try:

        # =================================
        # TIMER START
        # =================================

        start = time.time()

        # =================================
        # GENERATE TTS
        # =================================

        communicate = edge_tts.Communicate(
            text,
            VOICE
        )

        await communicate.save(
            output_file
        )

        # =================================
        # BUFFER
        # =================================

        await asyncio.sleep(0.1)

        # =================================
        # PLAY AUDIO
        # =================================

        pygame.mixer.init()

        pygame.mixer.music.load(
            output_file
        )

        pygame.mixer.music.play()

        while pygame.mixer.music.get_busy():

            await asyncio.sleep(0.1)

        pygame.mixer.quit()

        # =================================
        # TIMER END
        # =================================

        end = time.time()

        print(
            f"\nTTS Time: "
            f"{end - start:.2f} sec\n"
        )

    except Exception as e:

        print(
            "\nTTS Error:\n"
        )

        print(e)

    finally:

        try:

            if os.path.exists(
                output_file
            ):

                os.remove(
                    output_file
                )

        except:

            pass

# =========================================
# SPEAK
# =========================================

def speak(text):

    asyncio.run(
        speak_async(text)
    )