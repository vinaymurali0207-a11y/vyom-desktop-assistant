"""Deterministic command parsing, separate from model planning and execution."""

from collections.abc import Callable, Iterable

from .contracts import CommandPlan


CommandHandler = Callable[[str], CommandPlan | None]


class CommandRoutingError(RuntimeError):
    """Raised when a local command parser fails or violates its contract."""


class CommandRouter:
    """Try command parsers in order and return a plan, never execute it.

    Parsers receive the original text. They must not lowercase the complete
    input because that corrupts case-sensitive content such as dictated text.
    The returned action is executed later through ActionRegistry.
    """

    def __init__(self, handlers: Iterable[CommandHandler] = ()) -> None:
        self._handlers = tuple(handlers)
        if any(not callable(handler) for handler in self._handlers):
            raise TypeError("Every command handler must be callable.")

    def dispatch(self, original_text: str) -> CommandPlan | None:
        if not isinstance(original_text, str) or not original_text.strip():
            return None

        for handler in self._handlers:
            try:
                result = handler(original_text)
            except Exception as exc:
                raise CommandRoutingError("A local command parser failed.") from exc

            if result is None:
                continue
            if not isinstance(result, CommandPlan):
                raise CommandRoutingError(
                    "A local command parser returned an invalid plan."
                )
            if not isinstance(result.action.name, str) or not result.action.name.strip():
                raise CommandRoutingError("A local command plan has no action name.")
            if not isinstance(result.action.value, str):
                raise CommandRoutingError("A local command value must be text.")
            if not isinstance(result.reply, str) or not result.reply.strip():
                raise CommandRoutingError("A local command plan has no reply.")
            return result

        return None
