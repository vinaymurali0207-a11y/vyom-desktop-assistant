import os
import warnings

# Suppress the FutureWarning (package still works fine)
warnings.filterwarnings("ignore", category=FutureWarning)

import google.generativeai as genai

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
# GEMINI CONFIG
# =========================================

genai.configure(
    api_key=GEMINI_API_KEY
)

# =========================================
# LOAD MODELS ONCE
# =========================================

MODELS = [

    genai.GenerativeModel(
        "gemini-3.1-flash-lite"
    ),

    genai.GenerativeModel(
        "gemini-2.5-flash-lite"
    ),

    genai.GenerativeModel(
        "gemini-3-flash"
    )

]

# =========================================
# VOICE
# =========================================

VOICE = "en-US-EmmaMultilingualNeural"

# =========================================
# MEMORY
# =========================================

MAX_HISTORY = 2