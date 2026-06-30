import sounddevice as sd
from scipy.io.wavfile import write
import requests

from config import (
    SARVAM_API_KEY
)

# =========================================
# RECORD SETTINGS
# =========================================

DURATION = 5

SAMPLERATE = 16000

# =========================================
# SPEECH TO TEXT
# =========================================

def speech_to_text():

    try:

        print(
            "\nSpeak now...\n"
        )

        # =================================
        # RECORD AUDIO
        # =================================

        recording = sd.rec(

            int(
                DURATION * SAMPLERATE
            ),

            samplerate=SAMPLERATE,

            channels=1,

            dtype="int16"

        )

        sd.wait()

        # =================================
        # SAVE AUDIO
        # =================================

        write(

            "input.wav",

            SAMPLERATE,

            recording

        )

        print(
            "\nRecording complete.\n"
        )

        print(
            "\nSending audio to Sarvam...\n"
        )

        # =================================
        # API REQUEST
        # =================================

        url = (
            "https://api.sarvam.ai"
            "/speech-to-text"
        )

        headers = {

            "api-subscription-key":
            SARVAM_API_KEY

        }

        files = {

    "file": (

        "input.wav",

        open(
            "input.wav",
            "rb"
        ),

        "audio/wav"

    )

}

        data = {

            "language_code":
            "en-IN"

        }

        # =================================
        # SEND REQUEST
        # =================================

        response = requests.post(

            url,

            headers=headers,

            files=files,

            data=data,

            timeout=60

        )

        # =================================
        # DEBUG STATUS
        # =================================

        print(
            "\nSTATUS CODE:\n"
        )

        print(
            response.status_code
        )

        # =================================
        # DEBUG RESPONSE
        # =================================

        result = response.json()

        print(
            "\nSARVAM RESPONSE:\n"
        )

        print(result)

        # =================================
        # GET TRANSCRIPT
        # =================================

        text = result.get(
            "transcript",
            ""
        )

        return text.strip()

    except Exception as e:

        print(e)

        return ""