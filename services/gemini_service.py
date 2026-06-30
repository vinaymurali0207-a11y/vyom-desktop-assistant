from google import genai
import json

from config import GEMINI_API_KEY

# =========================================
# GEMINI CLIENT
# =========================================

client = genai.Client(
    api_key=GEMINI_API_KEY
)

# =========================================
# MODELS (Priority Order)
# =========================================

MODELS = [

    "gemini-3.1-flash-lite",

    "gemini-2.5-flash",

    "gemini-2.5-flash-lite",

    "gemini-3-flash",

    "gemini-3.5-flash"

]

# =========================================
# NORMAL CHAT RESPONSE
# =========================================

def generate_response(prompt):

    last_error = None

    for model in MODELS:

        try:

            print(f"\nTrying model: {model}")

            response = client.models.generate_content(
                model=model,
                contents=prompt
            )

            print(f"Using model: {model}")

            return response.text

        except Exception as e:

            print(f"{model} failed.")
            print(e)

            last_error = e

    raise last_error


# =========================================
# JSON PLANNER RESPONSE
# =========================================

def generate_json_response(prompt):

    last_error = None

    for model in MODELS:

        try:

            print(f"\nTrying planner model: {model}")

            response = client.models.generate_content(
                model=model,
                contents=prompt
            )

            print(f"Planner using model: {model}")

            text = response.text.strip()

            # Remove markdown fences if Gemini adds them
            text = (
                text.replace("```json", "")
                    .replace("```", "")
                    .strip()
            )

            # Validate JSON
            json.loads(text)

            return text

        except Exception as e:

            print(f"{model} planner failed.")
            print(e)

            last_error = e

    raise last_error