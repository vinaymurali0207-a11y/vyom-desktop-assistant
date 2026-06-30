import re

from services.gemini_service import generate_response
from memory import session_memory

# =========================================
# PERSON PATTERNS
# =========================================

PERSON_PATTERNS = [

    r"who is (.+)",
    r"tell me about (.+)",

]

# =========================================
# ASK GEMINI
# =========================================

def ask_gemini(text):

    try:

        # =========================================
        # SIMPLE PERSON MEMORY
        # =========================================

        lower_text = text.lower()

        for pattern in PERSON_PATTERNS:

            match = re.match(pattern, lower_text)

            if match:

                person = (
                    match.group(1)
                    .strip()
                    .replace("?", "")
                    .replace(".", "")
                )

                if person not in [
                    "his",
                    "him",
                    "he",
                    "her",
                    "she",
                    "their",
                    "them",
                    "on his",
                    "on her"
                ]:

                    session_memory["last_person"] = person
                    session_memory["last_topic"] = person

                    print("\nPERSON SAVED:\n")
                    print(person)

                break

        # =========================================
        # Resolve follow-up questions
        # =========================================

        if session_memory["last_person"]:

            replacements = {
                " his ": f" {session_memory['last_person']} ",
                " him ": f" {session_memory['last_person']} ",
                " he ": f" {session_memory['last_person']} ",
                " her ": f" {session_memory['last_person']} ",
                " she ": f" {session_memory['last_person']} ",
                " their ": f" {session_memory['last_person']} ",
                " them ": f" {session_memory['last_person']} ",
            }

            temp = " " + text.lower() + " "

            for old, new in replacements.items():
                temp = temp.replace(old, new)

            text = temp.strip()

            print("\nResolved Query:\n")
            print(text)

        # =========================================
        # SYSTEM PROMPT
        # =========================================

        system_prompt = f"""
You are V.Y.O.M, Vinay's personal desktop assistant.

Always refer to yourself as Vyom.

Your creator is Vinay.

Never say you are Google Gemini.

Never introduce yourself as an AI model unless asked.

Always answer as Vyom.

Current Session Memory

Last Person:
{session_memory["last_person"]}

Last Search:
{session_memory["last_search"]}

Last Topic:
{session_memory["last_topic"]}

User:

{text}
"""

        # =========================================
        # GEMINI
        # =========================================

        reply = generate_response(system_prompt)

        return {

            "action": "none",

            "value": "",

            "reply": reply

        }

    except Exception as e:

        print(e)

        return {

            "action": "none",

            "value": "",

            "reply": "Something went wrong."

        }