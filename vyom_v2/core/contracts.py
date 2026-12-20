"""Small, dependency-free contracts shared by Vyom V2 modules."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ActionRequest:
    """A structured request to execute one registered action."""

    name: str
    value: str = ""
    request_id: str | None = None


@dataclass(frozen=True, slots=True)
class ActionResult:
    """The result of a command or desktop action."""

    success: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def ok(cls, message: str, **data: Any) -> "ActionResult":
        return cls(success=True, message=message, data=data)

    @classmethod
    def fail(cls, message: str, **data: Any) -> "ActionResult":
        return cls(success=False, message=message, data=data)


@dataclass(frozen=True, slots=True)
class CommandPlan:
    """A deterministic command parse result; it does not execute the action."""

    action: ActionRequest
    reply: str
