import asyncio
import edge_tts
from playsound import playsound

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
        # SMALL BUFFER
        # =================================

        await asyncio.sleep(0.02)

        # =================================
        # PLAY AUDIO
        # =================================

        playsound(output_file)

        # =================================
        # TIMER END
        # =================================

        end = time.time()

        print(
            f"\nTTS Time: "
            f"{end - start:.2f} sec\n"
        )

    except Exception as e:

        print("\nTTS Error:\n")

        print(e)

    finally:

        # =================================
        # DELETE TEMP FILE
        # =================================

        try:

            if os.path.exists(output_file):

                os.remove(output_file)

        except:

            pass

# =========================================
# SPEAK
# =========================================

def speak(text):

    asyncio.run(
        speak_async(text)
    )