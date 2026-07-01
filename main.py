from stt import speech_to_text

from tts import speak

from brain import ask_gemini

from router import (
    handle_local_commands
)

# =========================================
# MAIN LOOP
# =========================================

print(
    "\nVyom Voice Assistant Ready.\n"
)

while True:

    try:

        input(
            "Press Enter to speak...\n"
        )

        # =================================
        # SPEECH TO TEXT
        # =================================

        text = speech_to_text()

        if not text:

            continue

        print(
            f"\nYou: {text}\n"
        )

        lower_text = (
            text.lower().strip()
        )

        #  =================================
        # EXIT COMMAND
        # =================================

        if (
            "stop" in lower_text
            or
            "bye" in lower_text
            or
            "goodbye" in lower_text
        ):

            print(
                "\nVyom: Goodbye.\n"
            )

            speak(
                "Goodbye."
            )

            break

        # =================================
        # LOCAL COMMANDS
        # =================================

        local_result = (
            handle_local_commands(
                text
            )
        )

        if (
            local_result["success"]
            or local_result.get("message")
        ):

            print(
                f"\nVyom: "
                f"{local_result['message']}\n"
            )

            speak(
                local_result["message"]
            )

            continue

        # =================================
        # GEMINI FALLBACK
        # =================================

        print(
            "\nSending to Gemini...\n"
        )

        ai_result = ask_gemini(
            text
        )

        reply = ai_result.get(
            "reply",
            "I could not understand."
        )

        print(
            f"\nVyom: {reply}\n"
        )

        speak(reply)

    except Exception as e:

        print(
            "\nERROR:\n"
        )

        print(e)
