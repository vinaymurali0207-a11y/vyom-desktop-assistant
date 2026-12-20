"""Allowlisted action execution with explicit confirmation gates."""

from dataclasses import dataclass
import re
from typing import Callable

from .contracts import ActionRequest, ActionResult


ActionHandler = Callable[[str], ActionResult]
ActionValidator = Callable[[str], bool]


@dataclass(frozen=True, slots=True)
class ActionDefinition:
    handler: ActionHandler
    requires_confirmation: bool = False
    validator: ActionValidator | None = None


class ActionRegistry:
    """Register known actions and reject unknown or unapproved requests.

    Actions with side effects should be registered with
    requires_confirmation=True. A caller must then obtain explicit user
    approval and pass approved=True for that single execution.
    """

    def __init__(self) -> None:
        self._actions: dict[str, ActionDefinition] = {}

    @staticmethod
    def _normalize_name(name: str) -> str:
        if not isinstance(name, str):
            raise TypeError("Action name must be a string.")
        normalized = name.strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", normalized):
            raise ValueError("Invalid action name.")
        return normalized

    def register(
        self,
        name: str,
        handler: ActionHandler,
        *,
        requires_confirmation: bool = False,
        validator: ActionValidator | None = None,
    ) -> None:
        normalized = self._normalize_name(name)
        if normalized in self._actions:
            raise ValueError(f"Action already registered: {normalized}")
        if not callable(handler):
            raise TypeError("Action handler must be callable.")
        if validator is not None and not callable(validator):
            raise TypeError("Action validator must be callable.")
        self._actions[normalized] = ActionDefinition(
            handler=handler,
            requires_confirmation=requires_confirmation,
            validator=validator,
        )

    def registered_actions(self) -> tuple[str, ...]:
        return tuple(sorted(self._actions))

    def execute(
        self,
        request: ActionRequest,
        *,
        approved: bool = False,
    ) -> ActionResult:
        """Execute one registered action, failing closed on every bad input."""

        try:
            name = self._normalize_name(request.name)
        except (AttributeError, TypeError, ValueError):
            return ActionResult.fail("Invalid action request.")

        if not isinstance(request.value, str):
            return ActionResult.fail("Action value must be text.")

        definition = self._actions.get(name)
        if definition is None:
            return ActionResult.fail(
                "Action is not allowed.",
                action=name,
            )

        if definition.requires_confirmation and approved is not True:
            return ActionResult.fail(
                "This action requires explicit user confirmation.",
                action=name,
                requires_confirmation=True,
            )

        if definition.validator is not None:
            try:
                valid = definition.validator(request.value)
            except Exception:
                return ActionResult.fail("Action validation failed.", action=name)
            if valid is not True:
                return ActionResult.fail("Action input was rejected.", action=name)

        try:
            result = definition.handler(request.value)
        except Exception as exc:
            return ActionResult.fail(
                "Action execution failed.",
                action=name,
                error_type=type(exc).__name__,
            )

        if not isinstance(result, ActionResult):
            return ActionResult.fail(
                "Action handler returned an invalid result.",
                action=name,
            )
        return result
