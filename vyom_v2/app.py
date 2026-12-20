"""Composition root for the Vyom V2 voice assistant."""

from dataclasses import dataclass
from typing import Callable

from vyom_v2.audio import MicrophoneRecorder, VoiceInput
from vyom_v2.audio.pipeline import VoiceInputError
from vyom_v2.config import Settings
from vyom_v2.core import (
    ActionRegistry,
    AssistantBrain,
    AssistantRuntime,
    CommandRouter,
    SQLiteConversationMemory,
)
from vyom_v2.core.contracts import ActionResult
from vyom_v2.providers.edge_tts import EdgeTTSProvider
from vyom_v2.providers.gemini import GeminiProvider
from vyom_v2.providers.sarvam import SarvamSTTProvider
from vyom_v2.skills.apps import ALLOWED_APPS, AppLauncher
from vyom_v2.skills.browser import WEBSITES, BrowserSkill
from vyom_v2.skills.clipboard import ClipboardSkill
from vyom_v2.skills.command_parser import DesktopCommandParser
from vyom_v2.skills.screenshot import ScreenshotSkill
from vyom_v2.skills.typing import TypingSkill
from vyom_v2.skills.vision import ScreenVisionSkill
from vyom_v2.skills.windows import WindowSkill


@dataclass(slots=True)
class VyomApplication:
    runtime: AssistantRuntime
    voice_input: VoiceInput
    speech_output: EdgeTTSProvider
    close_provider: Callable[[], None]

    def close(self) -> None:
        self.close_provider()


def build_application(settings: Settings | None = None) -> VyomApplication:
    """Construct all providers, memory, skills, and the assistant runtime."""

    settings = settings or Settings.from_environment()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to .env before starting Vyom.")
    if not settings.sarvam_api_key:
        raise RuntimeError("SARVAM_API_KEY is missing. Add it to .env before starting Vyom.")

    gemini = GeminiProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
    )
    try:
        sarvam = SarvamSTTProvider(
            api_key=settings.sarvam_api_key,
            language_code=settings.stt_language_code,
        )
        speech_output = EdgeTTSProvider(voice=settings.tts_voice)

        app_launcher = AppLauncher()
        browser = BrowserSkill()
        typing = TypingSkill()
        clipboard = ClipboardSkill()
        windows = WindowSkill()
        screenshots = ScreenshotSkill()
        vision = ScreenVisionSkill(gemini)
        memory = SQLiteConversationMemory(settings.database_path)

        registry = ActionRegistry()
        registry.register(
            "open_app",
            app_launcher.open,
            validator=lambda value: isinstance(value, str) and value.strip().casefold() in ALLOWED_APPS,
        )
        registry.register(
            "open_website",
            browser.open_website,
            requires_confirmation=True,
            validator=lambda value: isinstance(value, str) and value.strip().casefold() in WEBSITES,
        )
        registry.register(
            "search_web",
            browser.search_web,
            requires_confirmation=True,
            validator=lambda value: isinstance(value, str) and 0 < len(value.strip()) <= 500,
        )
        registry.register("type_text", typing.type_text, requires_confirmation=True)
        registry.register("press_enter", typing.press_enter)
        registry.register("clear_text", typing.clear_text, requires_confirmation=True)
        registry.register("delete_character", typing.delete_character, requires_confirmation=True)
        registry.register("select_all", typing.select_all)
        registry.register("copy_selected", clipboard.copy_selected)
        registry.register("copy_all", clipboard.copy_all, requires_confirmation=True)
        registry.register("paste_clipboard", clipboard.paste, requires_confirmation=True)
        registry.register("read_clipboard", clipboard.read, requires_confirmation=True)
        registry.register("take_screenshot", screenshots.take_screenshot, requires_confirmation=True)
        registry.register(
            "analyze_screen",
            vision.analyze_current_screen,
            requires_confirmation=True,
            validator=lambda value: value.strip().casefold() == "current screen",
        )
        registry.register("new_tab", windows.new_tab)
        registry.register("new_window", windows.new_window)
        registry.register("switch_window", windows.switch_window)
        registry.register("close_window", windows.close_window, requires_confirmation=True)

        def clear_memory(_: str) -> ActionResult:
            try:
                memory.clear_session("default")
            except Exception:
                return ActionResult.fail("Could not clear conversation memory.")
            return ActionResult.ok(
                "Conversation memory cleared.",
                memory_cleared=True,
                response_text="Conversation memory cleared. Your next request starts a fresh history.",
            )

        registry.register("clear_memory", clear_memory, requires_confirmation=True)
        registry.register("minimize_window", windows.minimize_window)
        registry.register("maximize_window", windows.maximize_window)

        brain = AssistantBrain(gemini, registry)
        command_router = CommandRouter([DesktopCommandParser()])
        runtime = AssistantRuntime(
            brain=brain,
            action_registry=registry,
            memory=memory,
            command_router=command_router,
        )
        voice_input = VoiceInput(
            MicrophoneRecorder(duration_seconds=settings.recording_duration_seconds),
            sarvam,
        )
        return VyomApplication(
            runtime=runtime,
            voice_input=voice_input,
            speech_output=speech_output,
            close_provider=gemini.close,
        )
    except Exception:
        gemini.close()
        raise


def run_console(application: VyomApplication) -> None:
    """Run an explicit push-to-talk and approval loop in the terminal."""

    print("\nVyom V2 is ready.")
    print("Press Enter to record a short command, or type q to quit.\n")

    try:
        while True:
            try:
                start = input("Enter to speak / q to quit: ").strip().casefold()
            except (EOFError, KeyboardInterrupt):
                break

            if start in {"q", "quit", "exit"}:
                break

            try:
                transcript = application.voice_input.listen()
            except VoiceInputError as exc:
                print(f"Voice input error: {exc}")
                continue

            if not transcript:
                print("Vyom: I didn't catch that. Try again.")
                continue

            print(f"\nYou: {transcript}")

            if transcript.strip().casefold() in {
                "stop vyom",
                "exit vyom",
                "quit vyom",
                "shutdown vyom",
            }:
                print("Vyom: Goodbye.")
                break

            response = application.runtime.process_text(transcript)

            if response.requires_confirmation and response.pending_action is not None:
                request = response.pending_action
                print(f"Vyom: {response.reply}")
                print(f"Proposed action: {request.name} | value: {request.value!r}")
                if request.name == "analyze_screen":
                    print("Privacy notice: a temporary screenshot will be sent to Gemini for analysis, then deleted.")
                try:
                    approval = input("Approve this exact action? [y/N]: ").strip().casefold()
                except (EOFError, KeyboardInterrupt):
                    approval = "no"
                final_response = application.runtime.confirm_pending_action(
                    response.pending_action_id or "",
                    approved=approval in {"y", "yes"},
                )
                reply = final_response.reply
            else:
                reply = response.reply

            if not response.requires_confirmation and response.action_result:
                reply = str(response.action_result.data.get("response_text", reply))

            print(f"Vyom: {reply}\n")
            try:
                application.speech_output.speak(reply)
            except Exception as exc:
                print(f"Speech output error: {exc}")
    finally:
        application.close()


def main() -> None:
    try:
        application = build_application()
    except Exception as exc:
        print(f"Could not start Vyom V2: {exc}")
        return
    run_console(application)
