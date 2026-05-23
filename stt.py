import sounddevice as sd
import soundfile as sf
import requests

from config import SARVAM_API_KEY

# =========================================
# RECORD AUDIO
# =========================================

def record_audio():

    fs = 16000

    seconds = 5

    print("\nSpeak now...\n")

    audio = sd.rec(
        int(seconds * fs),
        samplerate=fs,
        channels=1,
        dtype='float32'
    )

    sd.wait()

    sf.write(
        "input.wav",
        audio,
        fs
    )

    print("\nRecording complete.\n")

# =========================================
# SPEECH TO TEXT
# =========================================

def speech_to_text():

    url = "https://api.sarvam.ai/speech-to-text"

    headers = {
        "api-subscription-key":
        SARVAM_API_KEY
    }

    files = {
        "file": (
            "input.wav",
            open("input.wav", "rb"),
            "audio/wav"
        )
    }

    data = {
        "language_code": "en-IN"
    }

    try:

        print("\nSending audio to Sarvam...\n")

        response = requests.post(
            url,
            headers=headers,
            files=files,
            data=data,
            timeout=12
        )

        result = response.json()

        transcript = result.get(
            "transcript",
            ""
        )

        return transcript

    except requests.exceptions.Timeout:

        print("\nSarvam timeout.\n")

        return ""

    except Exception as e:

        print("\nSTT Error:\n")

        print(e)

        return ""