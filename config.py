import os

from dotenv import load_dotenv

# =========================================
# LOAD ENV
# =========================================

load_dotenv()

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

VOICE = "en-US-AriaNeural"
