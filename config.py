import os

from dotenv import load_dotenv

# =========================================
# LOAD ENV
# =========================================

load_dotenv()

# =========================================
# HELPERS
# =========================================

def _env_int(name, default):

    value = os.getenv(
        name,
        str(default)
    )

    try:

        return int(value)

    except (TypeError, ValueError):

        print(
            f"Invalid integer for {name}: {value}. "
            f"Using {default}."
        )

        return int(default)

# =========================================
# API KEYS
# =========================================

GEMINI_API_KEY = os.getenv(
    "GEMINI_API_KEY"
)

SARVAM_API_KEY = os.getenv(
    "SARVAM_API_KEY"
)

# =========================================
# TTS SETTINGS
# =========================================

VOICE = os.getenv(
    "VOICE",
    "en-US-AriaNeural"
)

TTS_RELEASE_DELAY_MS = _env_int(
    "TTS_RELEASE_DELAY_MS",
    250
)

# =========================================
# MICROPHONE SETTINGS
# =========================================

MICROPHONE_DEVICE_INDEX = _env_int(
    "MICROPHONE_DEVICE_INDEX",
    -1
)

MICROPHONE_MIN_PEAK = _env_int(
    "MICROPHONE_MIN_PEAK",
    50
)

RECORDING_START_DELAY_MS = _env_int(
    "RECORDING_START_DELAY_MS",
    300
)

RECORDING_FLUSH_DELAY_MS = _env_int(
    "RECORDING_FLUSH_DELAY_MS",
    200
)
