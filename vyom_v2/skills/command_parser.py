"""Parse supported desktop phrases into plans without executing them."""

from vyom_v2.core.contracts import ActionRequest, CommandPlan


class DesktopCommandParser:
    """Deterministic parser for the small, allowlisted V2 desktop command set."""

    def __call__(self, original_text: str) -> CommandPlan | None:
        if not isinstance(original_text, str):
            return None

        text = original_text.lstrip()
        command = text.strip()
        lowered = command.casefold()

        if lowered.startswith("type "):
            value = text[5:]
            if not value:
                return None
            return self._plan("type_text", value, "I can type that text.")

        if lowered.startswith("search for "):
            query = text[len("search for "):].strip()
            if query:
                return self._plan("search_web", query, f"I can search for {query}.")

        if lowered.startswith("search "):
            query = text[len("search "):].strip()
            if query:
                return self._plan("search_web", query, f"I can search for {query}.")

        if lowered.startswith("open "):
            target = command[5:].strip().casefold()
            if target in {"chrome", "vscode", "notepad", "calculator"}:
                return self._plan("open_app", target, f"I can open {target}.")
            if target in {"google", "youtube"}:
                return self._plan("open_website", target, f"I can open {target}.")

        exact_commands = {
            "press enter": ("press_enter", "", "I can press Enter."),
            "hit enter": ("press_enter", "", "I can press Enter."),
            "enter": ("press_enter", "", "I can press Enter."),
            "clear text": ("clear_text", "", "I can clear the selected text."),
            "clear everything": ("clear_text", "", "I can clear the selected text."),
            "delete everything": ("clear_text", "", "I can clear the selected text."),
            "delete all": ("clear_text", "", "I can clear the selected text."),
            "delete": ("delete_character", "", "I can delete the previous character."),
            "backspace": ("delete_character", "", "I can delete the previous character."),
            "select all": ("select_all", "", "I can select all text."),
            "copy": ("copy_selected", "", "I can copy the selection."),
            "copy selected": ("copy_selected", "", "I can copy the selection."),
            "copy selection": ("copy_selected", "", "I can copy the selection."),
            "copy everything": ("copy_all", "", "I can copy everything."),
            "copy all": ("copy_all", "", "I can copy everything."),
            "paste": ("paste_clipboard", "", "I can paste the clipboard."),
            "what did you copy": ("read_clipboard", "", "I can read the clipboard."),
            "what is copied": ("read_clipboard", "", "I can read the clipboard."),
            "read clipboard": ("read_clipboard", "", "I can read the clipboard."),
            "screenshot": ("take_screenshot", "", "I can take a screenshot."),
            "take screenshot": ("take_screenshot", "", "I can take a screenshot."),
            "take a screenshot": ("take_screenshot", "", "I can take a screenshot."),
            "describe my screen": ("analyze_screen", "current screen", "I can analyze the current screen."),
            "describe screen": ("analyze_screen", "current screen", "I can analyze the current screen."),
            "what is on my screen": ("analyze_screen", "current screen", "I can analyze the current screen."),
            "what's on my screen": ("analyze_screen", "current screen", "I can analyze the current screen."),
            "analyze my screen": ("analyze_screen", "current screen", "I can analyze the current screen."),
            "new tab": ("new_tab", "", "I can open a new tab."),
            "new window": ("new_window", "", "I can open a new window."),
            "switch window": ("switch_window", "", "I can switch windows."),
            "switch to another window": ("switch_window", "", "I can switch windows."),
            "close window": ("close_window", "", "I can close the active window."),
            "close": ("close_window", "", "I can close the active window."),
            "minimize": ("minimize_window", "", "I can minimize the active window."),
            "maximize": ("maximize_window", "", "I can maximize the active window."),
            "clear memory": ("clear_memory", "", "I can clear stored conversation history."),
            "forget conversation": ("clear_memory", "", "I can clear stored conversation history."),
            "reset conversation": ("clear_memory", "", "I can clear stored conversation history."),
        }
        match = exact_commands.get(lowered)
        if match:
            action, value, reply = match
            return self._plan(action, value, reply)

        return None

    @staticmethod
    def _plan(action: str, value: str, reply: str) -> CommandPlan:
        return CommandPlan(action=ActionRequest(name=action, value=value), reply=reply)
