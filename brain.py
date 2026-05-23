import time
import json

from config import MODELS

from memory import (
    add_message,
    get_memory_context
)

# =========================================
# GET AI REPLY
# =========================================

def get_reply(user_text):

    # =====================================
    # STORE USER MESSAGE
    # =====================================

    add_message(
        "User",
        user_text
    )

    # =====================================
    # MEMORY CONTEXT
    # =====================================

    memory_context = get_memory_context()

    # =====================================
    # JSON PROMPT
    # =====================================

    prompt = f"""
    You are Vyom, an AI assistant.

    You must ALWAYS reply ONLY in valid JSON.

    Supported actions:
    - open_app
    - search_google
    - type_text
    - none

    JSON format:

    {{
      "action": "action_name",
      "value": "action value",
      "reply": "short natural reply"
    }}

    Examples:

    User: open chrome

    {{
      "action": "open_app",
      "value": "chrome",
      "reply": "Opening Chrome."
    }}

    User: search python tutorials

    {{
      "action": "search_google",
      "value": "python tutorials",
      "reply": "Searching Python tutorials."
    }}

    User: hello

    {{
      "action": "none",
      "value": "",
      "reply": "Hello."
    }}

    Conversation:
    {memory_context}

    User:
    {user_text}
    """

    # =====================================
    # TRY MODELS
    # =====================================

    for model in MODELS:

        try:

            print("\nSending to Gemini...\n")

            start = time.time()

            response = model.generate_content(
                prompt
            )

            end = time.time()

            print(
                f"\nGemini Time: "
                f"{end - start:.2f} sec\n"
            )

            raw_reply = response.text.strip()

            print(
                f"\nRAW AI:\n{raw_reply}\n"
            )

            # =================================
            # PARSE JSON
            # =================================

            data = json.loads(
                raw_reply
            )

            reply = data.get(
                "reply",
                ""
            )

            action = data.get(
                "action",
                "none"
            )

            value = data.get(
                "value",
                ""
            )

            # =================================
            # STORE AI REPLY
            # =================================

            add_message(
                "Vyom",
                reply
            )

            return {

                "reply": reply,
                "action": action,
                "value": value

            }

        except Exception as e:

            print("\nGemini Error:\n")

            print(e)

            continue

    return {

        "reply":
        "AI services are unavailable.",

        "action":
        "none",

        "value":
        ""

    }