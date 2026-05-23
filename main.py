from stt import (
    record_audio,
    speech_to_text
)

from tts import speak

from router import (
    handle_local_commands
)

from brain import get_reply

from actions import (
    execute_action
)

# =========================================
# MAIN LOOP
# =========================================

if __name__ == "__main__":

    print("\nVyom Voice Assistant Ready.\n")

    while True:

        input(
            "Press Enter to speak..."
        )

        # =================================
        # RECORD AUDIO
        # =================================

        record_audio()

        # =================================
        # SPEECH TO TEXT
        # =================================

        text = speech_to_text()

        print(f"\nYou: {text}\n")

        # =================================
        # EMPTY INPUT
        # =================================

        if not text.strip():

            continue

        # =================================
        # LOWERCASE
        # =================================

        text = text.lower().strip()

        # =================================
        # STOP COMMAND
        # =================================

        if "stop" in text:

            reply = "Goodbye."

            print(f"\nVyom: {reply}\n")

            speak(reply)

            break

        try:

            # =================================
            # LOCAL COMMANDS FIRST
            # =================================

            local_result = (
                handle_local_commands(
                    text
                )
            )

            # =================================
            # LOCAL COMMAND SUCCESS
            # =================================

            if local_result["success"]:

                local_reply = (
                    local_result["reply"]
                )

                print(
                    f"\nVyom: "
                    f"{local_reply}\n"
                )

                speak(local_reply)

                continue

            # =================================
            # GEMINI RESPONSE
            # =================================

            result = get_reply(text)

            action = (
                result["action"]
            )

            value = (
                result["value"]
            )

            reply = (
                result["reply"]
            )

            print(
                f"\nVyom: {reply}\n"
            )

            # =================================
            # EXECUTE ACTION
            # =================================

            execute_action(
                action,
                value
            )

            # =================================
            # CLEAN RESPONSE
            # =================================

            clean_reply = (
                reply
                .replace("\n", " ")
                .replace("*", "")
                .replace("#", "")
            )

            # =================================
            # SPEAK RESPONSE
            # =================================

            speak(clean_reply)

        except Exception as e:

            print("\nERROR:\n")

            print(e)