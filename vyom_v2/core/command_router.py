"""Deterministic local-command routing, separate from the AI provider."""

from collections.abc import Callable, Iterable

from .contracts import ActionResult


CommandHandler = Callable[[str], ActionResult | None]


class CommandRouter:
    """Try local handlers in order; None means 'not my command'.

    Handlers receive the original text. They must not lowercase the complete
    input because that corrupts case-sensitive content such as dictated text.
    """

    def __init__(self, handlers: Iterable[CommandHandler] = ()) -> None:
        self._handlers = tuple(handlers)
        if any(not callable(handler) for handler in self._handlers):
            raise TypeError("Every command handler must be callable.")

    def dispatch(self, original_text: str) -> ActionResult:
        if not isinstance(original_text, str) or not original_text.strip():
            return ActionResult.fail("No command text was provided.")

        for handler in self._handlers:
            try:
                result = handler(original_text)
            except Exception as exc:
                return ActionResult.fail(
                    "Local command failed.",
                    error_type=type(exc).__name__,
                )

            if result is None:
                continue
            if not isinstance(result, ActionResult):
                return ActionResult.fail("Command handler returned an invalid result.")
            return result

        return ActionResult.fail("No local command matched.", handled=False)
