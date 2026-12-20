"""Orchestrate local parsing, AI planning, memory, and approved execution."""

from dataclasses import dataclass
from threading import RLock
from time import monotonic
from uuid import uuid4

from .action_registry import ActionRegistry
from .brain import AssistantBrain, AssistantPlan, PlanningError
from .command_router import CommandRouter, CommandRoutingError
from .contracts import ActionRequest, ActionResult
from .memory import SQLiteConversationMemory


@dataclass(frozen=True, slots=True)
class AssistantResponse:
    reply: str
    action_result: ActionResult | None = None
    pending_action_id: str | None = None
    pending_action: ActionRequest | None = None

    @property
    def requires_confirmation(self) -> bool:
        return self.pending_action_id is not None


@dataclass(frozen=True, slots=True)
class _PendingAction:
    identifier: str
    request: ActionRequest
    acknowledgement: str
    expires_at: float


class AssistantRuntime:
    """Single-session runtime with one-time, action-bound confirmation."""

    def __init__(
        self,
        *,
        brain: AssistantBrain,
        action_registry: ActionRegistry,
        memory: SQLiteConversationMemory,
        command_router: CommandRouter | None = None,
        session_id: str = "default",
        confirmation_timeout_seconds: float = 60.0,
    ) -> None:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty string.")
        if (
            isinstance(confirmation_timeout_seconds, bool)
            or not isinstance(confirmation_timeout_seconds, (int, float))
            or confirmation_timeout_seconds <= 0
        ):
            raise ValueError("confirmation timeout must be positive.")

        self._brain = brain
        self._registry = action_registry
        self._memory = memory
        self._router = command_router or CommandRouter()
        self._session_id = session_id.strip()
        self._confirmation_timeout = float(confirmation_timeout_seconds)
        self._pending: _PendingAction | None = None
        self._lock = RLock()

    def process_text(self, user_text: str) -> AssistantResponse:
        if not isinstance(user_text, str) or not user_text.strip():
            return AssistantResponse(
                reply="I didn't receive any text.",
                action_result=ActionResult.fail("Empty user input."),
            )

        with self._lock:
            self._expire_pending()
            if self._pending is not None:
                return AssistantResponse(
                    reply="An action is awaiting approval. Approve or cancel it first.",
                    action_result=ActionResult.fail(
                        "A previous action is still pending.",
                        requires_confirmation=True,
                    ),
                    pending_action_id=self._pending.identifier,
                    pending_action=self._pending.request,
                )

            previous_messages = self._memory.recent_messages(
                self._session_id,
                limit=12,
            )
            context = "\n".join(
                f"{message['role']}: {message['content']}"
                for message in previous_messages
            )
            self._memory.add_message(self._session_id, "user", user_text)

            try:
                local_plan = self._router.dispatch(user_text)
            except CommandRoutingError:
                return self._store_failure(
                    "I couldn't safely interpret that desktop command.",
                    "Local command parsing failed.",
                )

            if local_plan is not None:
                plan = AssistantPlan(
                    reply=local_plan.reply.strip(),
                    action=local_plan.action,
                )
            else:
                try:
                    plan = self._brain.plan(user_text, context)
                except PlanningError:
                    return self._store_failure(
                        "I couldn't create a safe action plan. Please try again.",
                        "Planning failed.",
                    )

            if plan.action is None:
                self._memory.add_message(
                    self._session_id,
                    "assistant",
                    plan.reply,
                )
                return AssistantResponse(reply=plan.reply)

            result = self._registry.execute(plan.action)
            if result.data.get("requires_confirmation") is True:
                pending_id = uuid4().hex
                self._pending = _PendingAction(
                    identifier=pending_id,
                    request=plan.action,
                    acknowledgement=plan.reply,
                    expires_at=monotonic() + self._confirmation_timeout,
                )
                pending_reply = f"{plan.reply} I need your approval before doing that."
                self._memory.add_message(
                    self._session_id,
                    "assistant",
                    pending_reply,
                )
                return AssistantResponse(
                    reply=pending_reply,
                    action_result=result,
                    pending_action_id=pending_id,
                    pending_action=plan.action,
                )

            reply = plan.reply if result.success else result.message
            if result.success and isinstance(result.data.get("response_text"), str):
                reply = result.data["response_text"]
            if not self._is_sensitive_output(result):
                self._memory.add_message(self._session_id, "assistant", reply)
            return AssistantResponse(reply=reply, action_result=result)

    def confirm_pending_action(
        self,
        pending_action_id: str,
        *,
        approved: bool,
    ) -> AssistantResponse:
        if not isinstance(pending_action_id, str) or not pending_action_id.strip():
            return AssistantResponse(
                reply="The approval request is invalid.",
                action_result=ActionResult.fail("Invalid approval identifier."),
            )
        if type(approved) is not bool:
            return AssistantResponse(
                reply="Approval must be an explicit yes or no.",
                action_result=ActionResult.fail("Invalid approval value."),
            )

        with self._lock:
            pending = self._pending
            if pending is None or pending.identifier != pending_action_id:
                return AssistantResponse(
                    reply="That approval request is no longer active.",
                    action_result=ActionResult.fail("No matching pending action."),
                )

            self._pending = None

            if monotonic() > pending.expires_at:
                return AssistantResponse(
                    reply="The approval request expired. Please issue the command again.",
                    action_result=ActionResult.fail("Approval expired."),
                )

            if not approved:
                self._memory.add_message(
                    self._session_id,
                    "assistant",
                    "The action was cancelled.",
                )
                return AssistantResponse(
                    reply="The action was cancelled.",
                    action_result=ActionResult.ok("Action cancelled."),
                )

            result = self._registry.execute(pending.request, approved=True)
            reply = pending.acknowledgement if result.success else result.message
            if result.success and isinstance(result.data.get("response_text"), str):
                reply = result.data["response_text"]

            # Memory reset clears its session; sensitive output is returned to
            # the caller but not copied into persistent conversation history.
            if not self._is_sensitive_output(result):
                self._memory.add_message(self._session_id, "assistant", reply)

            return AssistantResponse(reply=reply, action_result=result)

    @staticmethod
    def _is_sensitive_output(result: ActionResult) -> bool:
        return (
            result.success
            and (
                result.data.get("memory_cleared") is True
                or result.data.get("sensitive_output") is True
            )
        )

    def _expire_pending(self) -> None:
        if self._pending is not None and monotonic() > self._pending.expires_at:
            self._pending = None

    def _store_failure(self, reply: str, internal_message: str) -> AssistantResponse:
        self._memory.add_message(self._session_id, "assistant", reply)
        return AssistantResponse(
            reply=reply,
            action_result=ActionResult.fail(internal_message),
        )
