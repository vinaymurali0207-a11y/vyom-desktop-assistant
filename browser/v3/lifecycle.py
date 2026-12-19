"""
Browser V3 lifecycle primitives.

This module is deliberately additive in S1. It defines the concurrency,
deadline, reporting, and detached-snapshot building blocks without wiring
them into BrowserManager. All asyncio primitives are owned by one event loop;
Exclusion is not thread-safe.
"""
from __future__ import annotations

import asyncio
import contextvars
import copy
import logging
import math
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from threading import Lock
from typing import Any, Awaitable, Callable, Deque, Dict, Hashable, Optional

from browser.v3.exceptions import (
    BrowserBusyError,
    BrowserReentrancyError,
    BrowserRestartRequiredError,
    BrowserShutdownIncompleteError,
    CleanupChildCancelledError,
    OperationTimeoutError,
    QueueTimeoutError,
)

_logger = logging.getLogger(__name__)


class ReleaseOutcome(str, Enum):
    """Proof returned by an Exclusion release attempt."""

    CONFIRMED = "confirmed"
    CONFIRMED_NOT_HELD = "confirmed_not_held"
    UNCERTAIN = "uncertain"


class ExclusionState(str, Enum):
    """Ownership state stored on a work entry."""

    NOT_HELD = "not_held"
    WAITING = "waiting"
    HELD = "held"
    UNCERTAIN = "uncertain"


class DriverExit(str, Enum):
    NOT_APPLICABLE = "not_applicable"
    VERIFIED_BY_STOP = "verified_by_stop"
    VERIFIED_DEAD_BY_LIVENESS = "verified_dead_by_liveness"
    PENDING = "pending"
    UNVERIFIED = "unverified"


class SnapshotReleaseState(str, Enum):
    NOT_DETACHED = "not_detached"
    UNKNOWN = "unknown"
    CONFIRMED = "confirmed"


@dataclass
class Deadline:
    """An absolute monotonic deadline shared by every stage of one request."""

    end_time: float
    _clock: Callable[[], float] = field(default=time.monotonic, repr=False, compare=False)

    @classmethod
    def start(cls, budget: float, *, clock: Callable[[], float] = time.monotonic) -> "Deadline":
        budget = cls._finite_non_negative(budget, "budget")
        if budget <= 0:
            raise OperationTimeoutError("Request has no time budget", stage="request")
        return cls(clock() + budget, clock)

    @staticmethod
    def _finite_non_negative(value: float, name: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a finite non-negative number")
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite non-negative number")
        return value

    @property
    def remaining(self) -> float:
        return max(0.0, self.end_time - self._clock())

    def sub(self, cap: Optional[float] = None, *, stage: str = "stage", minimum: float = 0.5) -> float:
        """Return a stage timeout bounded by the remaining request budget."""
        minimum = self._finite_non_negative(minimum, "minimum")
        remaining = self.remaining
        if cap is None:
            budget = remaining
        else:
            budget = min(remaining, self._finite_non_negative(cap, "cap"))
        if budget < minimum:
            raise OperationTimeoutError(
                f"Insufficient request budget for {stage}: {budget:.3f}s remains",
                stage=stage,
            )
        return budget

    def cleanup_budget(self, cleanup_floor: float = 5.0) -> float:
        """Return the remaining budget with the explicitly reserved cleanup floor.

        Callers must include this floor in the proxy margin when deriving their
        external wait timeout. This is the sole sanctioned deadline overrun.
        """
        floor = self._finite_non_negative(cleanup_floor, "cleanup_floor")
        return max(self.remaining, floor)


@dataclass
class OperationContext:
    """Per-operation retry and deadline state shared by attempts in one operation."""

    action: str
    deadline: Deadline
    max_retries: int = 1
    attempt: int = 1
    failure_recoveries: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def can_retry(self) -> bool:
        return self.failure_recoveries < self.max_retries

    def record_failure_recovery(self) -> int:
        if not self.can_retry():
            raise OperationTimeoutError("Operation recovery budget exhausted", stage="recovery")
        self.failure_recoveries += 1
        self.attempt += 1
        return self.failure_recoveries


@dataclass
class _WorkEntry:
    """Registry record containing every value required by finalization."""

    entry_id: str
    task: asyncio.Task
    kind: str
    action: str
    phase: str = "REGISTERED"
    token: Optional["ExclusionToken"] = None
    excl_state: ExclusionState = ExclusionState.NOT_HELD
    timer: Optional[asyncio.Handle] = None
    ctx_token: Any = None
    children: set[asyncio.Task] = field(default_factory=set)
    absorbing: bool = False
    uncertain: bool = False
    cancel_count: int = 0
    finalized: bool = False
    timer_cancel_requests: int = 0
    timer_fired: bool = False

    def __post_init__(self) -> None:
        if self.kind not in {"operation", "lifecycle", "maintenance"}:
            raise ValueError("kind must be operation, lifecycle, or maintenance")
        if not self.entry_id:
            raise ValueError("entry_id must be non-empty")
        if not isinstance(self.task, asyncio.Task):
            raise TypeError("task must be an asyncio.Task")


@dataclass
class ExclusionToken:
    """Unique, single-use ownership token issued by Exclusion."""

    owner_id: Hashable
    sequence: int
    _released: bool = field(default=False, repr=False, compare=False)


@dataclass
class _Waiter:
    owner_id: Hashable
    future: asyncio.Future
    sequence: int


class Exclusion:
    """Single-loop FIFO mutual exclusion primitive; intentionally not thread-safe."""

    def __init__(self, *, on_uncertain: Optional[Callable[[str], None]] = None) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._owner: Optional[ExclusionToken] = None
        self._waiters: Deque[_Waiter] = deque()
        self._sequence = 0
        self._poisoned = False
        self._on_uncertain = on_uncertain

    @property
    def poisoned(self) -> bool:
        return self._poisoned

    def _check_loop(self) -> asyncio.AbstractEventLoop:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError as exc:
            raise BrowserReentrancyError("Exclusion must be used on its owning event loop") from exc
        if self._loop is None:
            self._loop = loop
        elif loop is not self._loop:
            raise BrowserReentrancyError("wrong event loop")
        return loop

    def _new_token(self, owner_id: Hashable) -> ExclusionToken:
        self._sequence += 1
        return ExclusionToken(owner_id=owner_id, sequence=self._sequence)

    def _notify_uncertain(self, reason: str) -> None:
        self._poisoned = True
        self.mark_poisoned()
        if self._on_uncertain is not None:
            try:
                self._on_uncertain(reason)
            except BaseException:
                _logger.exception("Exclusion uncertainty callback failed")

    async def acquire(
        self,
        owner_id: Hashable,
        *,
        wait: bool,
        timeout: Optional[float],
    ) -> ExclusionToken:
        """Acquire immediately or wait in FIFO order within a bounded timeout."""
        loop = self._check_loop()
        if self._poisoned:
            raise BrowserRestartRequiredError("Exclusion is poisoned; restart Vyom")
        if self._owner is not None and self._owner.owner_id == owner_id:
            raise BrowserReentrancyError("owner already holds the exclusion")

        if self._owner is None and not self._waiters:
            token = self._new_token(owner_id)
            self._owner = token
            return token

        if not wait:
            raise BrowserBusyError("Browser exclusion is held or has queued waiters")
        if timeout is not None:
            timeout = Deadline._finite_non_negative(timeout, "timeout")

        future = loop.create_future()
        waiter = _Waiter(owner_id=owner_id, future=future, sequence=self._sequence + 1)
        self._waiters.append(waiter)
        try:
            if timeout is None:
                return await future
            return await bounded(future, timeout)
        except asyncio.CancelledError:
            self._remove_waiter(waiter)
            # A grant can win the race against caller cancellation. In that
            # case the cancelled caller must give the token back before exit.
            if future.done() and not future.cancelled():
                try:
                    granted = future.result()
                except BaseException:
                    pass
                else:
                    outcome = self.release(granted)
                    if outcome is ReleaseOutcome.UNCERTAIN:
                        self._notify_uncertain("cancelled_waiter_could_not_return_grant")
            raise
        except TimeoutError as exc:
            self._remove_waiter(waiter)
            raise QueueTimeoutError("Timed out waiting for browser exclusion") from exc
        except BaseException:
            self._remove_waiter(waiter)
            raise

    def _remove_waiter(self, waiter: _Waiter) -> None:
        try:
            self._waiters.remove(waiter)
        except ValueError:
            pass

    def release(self, token: ExclusionToken) -> ReleaseOutcome:
        """Release exactly the supplied token and hand off to the oldest live waiter."""
        self._check_loop()
        if not isinstance(token, ExclusionToken):
            self._notify_uncertain("invalid_release_token")
            return ReleaseOutcome.UNCERTAIN
        if token._released:
            return ReleaseOutcome.CONFIRMED_NOT_HELD
        if self._owner is not token:
            self._notify_uncertain("release_token_does_not_match_owner")
            return ReleaseOutcome.UNCERTAIN

        token._released = True
        self._owner = None
        if self._poisoned:
            return ReleaseOutcome.CONFIRMED

        while self._waiters:
            waiter = self._waiters.popleft()
            if waiter.future.cancelled() or waiter.future.done():
                continue
            granted = self._new_token(waiter.owner_id)
            self._owner = granted
            try:
                waiter.future.set_result(granted)
            except BaseException:
                # A waiter future that cannot accept its grant is a broken
                # ownership handoff. Retain the owner and fail closed.
                self._notify_uncertain("waiter_grant_publication_failed")
                return ReleaseOutcome.UNCERTAIN
            break
        return ReleaseOutcome.CONFIRMED

    def mark_poisoned(self) -> None:
        """Reject new owners and fail every queued waiter immediately."""
        self._check_loop()
        self._poisoned = True
        while self._waiters:
            waiter = self._waiters.popleft()
            if not waiter.future.done():
                waiter.future.set_exception(
                    BrowserRestartRequiredError("Exclusion was poisoned; restart Vyom")
                )

    def owner(self) -> Optional[ExclusionToken]:
        self._check_loop()
        return self._owner

    def waiting_count(self) -> int:
        self._check_loop()
        return sum(1 for waiter in self._waiters if not waiter.future.done())


def _consume_detached_task(task: asyncio.Future) -> None:
    """Retrieve a detached task exception to avoid an unobserved-task warning."""
    if task.cancelled():
        return
    try:
        error = task.exception()
    except BaseException:
        return
    if error is not None:
        _logger.warning("bounded_child_finished_after_caller_exit: %r", error)
    else:
        _logger.warning("bounded_discarded_result_after_caller_exit")


async def bounded(
    awaitable: Awaitable[Any],
    timeout: float,
    cancel_grace: float = 1.0,
) -> Any:
    """Wait without wait_for; preserve a result that completes during cancel grace.

    Caller cancellation always wins. On timeout, the child is cancelled and
    given a finite grace period; a result/exception completed in that race is
    observed and returned/raised rather than discarded.
    """
    timeout = Deadline._finite_non_negative(timeout, "timeout")
    cancel_grace = Deadline._finite_non_negative(cancel_grace, "cancel_grace")
    task = asyncio.ensure_future(awaitable)
    try:
        done, _ = await asyncio.wait({task}, timeout=timeout)
    except BaseException:
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=cancel_grace)
        if task in done and not task.cancelled():
            try:
                task.result()
            except BaseException:
                pass
            else:
                _logger.warning("bounded_discarded_result")
        elif not task.done():
            task.add_done_callback(_consume_detached_task)
        raise

    if task in done:
        return task.result()

    task.cancel()
    done, _ = await asyncio.wait({task}, timeout=cancel_grace)
    if task in done and not task.cancelled():
        return task.result()
    if not task.done():
        task.add_done_callback(_consume_detached_task)
    raise TimeoutError("Bounded wait expired")


_public_call_marker: contextvars.ContextVar[Optional[asyncio.Task]] = contextvars.ContextVar(
    "browser_v3_public_call_marker", default=None
)


async def run_public_call(awaitable: Awaitable[Any]) -> Any:
    """Run one registering public call in a dedicated marked child task."""
    if not hasattr(awaitable, "__await__"):
        raise TypeError("run_public_call expects an awaitable")
    parent = asyncio.current_task()

    async def invoke() -> Any:
        task = asyncio.current_task()
        marker_token = _public_call_marker.set(task)
        try:
            return await awaitable
        finally:
            _public_call_marker.reset(marker_token)

    child = asyncio.create_task(invoke(), name="browser-v3-public-call")
    try:
        return await child
    except asyncio.CancelledError as exc:
        if (
            child.cancelled()
            and child.cancelling() > 0
            and parent is not None
            and parent.cancelling() == 0
        ):
            raise BrowserShutdownIncompleteError(
                "cancelled by shutdown"
            ) from exc
        raise


def public_call_marker_matches_current_task() -> bool:
    """Internal/testing helper for the S2.1 public-call context guard."""
    return _public_call_marker.get() is asyncio.current_task()


@dataclass
class ResourceSnapshot:
    """Detached references to resources during teardown; never published to callers."""

    playwright: Any = None
    browser: Any = None
    context: Any = None
    page: Any = None
    owned: bool = False
    stop_task: Optional[asyncio.Task] = None
    stop_started_at: Optional[float] = None
    identity: Optional[tuple[int, float]] = None
    detached_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ReleaseResult:
    """Evidence describing whether a detached resource snapshot is fully released."""

    complete: bool
    driver_exit: DriverExit = DriverExit.NOT_APPLICABLE
    warnings: list[str] = field(default_factory=list)
    error: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.driver_exit, DriverExit):
            self.driver_exit = DriverExit(self.driver_exit)
        if self.complete and self.driver_exit in {DriverExit.PENDING, DriverExit.UNVERIFIED}:
            raise ValueError("A complete release cannot have pending or unverified driver exit")


@dataclass
class ShutdownReport:
    """Plain-data report; restart_required is sticky for a generation."""

    complete: bool = False
    in_progress: bool = True
    restart_required: bool = False
    restart_advised: bool = False
    epoch: int = 0
    generation: int = 0
    reason: Optional[str] = None
    additional_reasons: list[str] = field(default_factory=list)
    stragglers: list[str] = field(default_factory=list)
    uncertain_owners: int = 0
    driver_exit: DriverExit = DriverExit.NOT_APPLICABLE
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.driver_exit, DriverExit):
            self.driver_exit = DriverExit(self.driver_exit)
        if self.complete and (self.in_progress or self.restart_required):
            raise ValueError("A complete report cannot be in progress or restart-required")
        if self.restart_required and self.in_progress:
            raise ValueError("A restart-required report is terminal, not in progress")

    def add_reason(self, reason: str, *, restart_required: bool = False) -> None:
        """Apply Revision 6d reason precedence without replacing a sticky failure."""
        if not reason:
            raise ValueError("reason must be non-empty")
        if self.restart_required:
            if reason != self.reason and reason not in self.additional_reasons:
                self.additional_reasons.append(reason)
            return
        if restart_required:
            if self.reason and self.reason != reason and self.reason not in self.additional_reasons:
                self.additional_reasons.append(self.reason)
            self.reason = reason
            self.restart_required = True
            self.complete = False
            self.in_progress = False
            return
        if self.reason is None or not self.in_progress:
            self.reason = reason
        elif reason != self.reason and reason not in self.additional_reasons:
            self.additional_reasons.append(reason)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "complete": self.complete,
            "in_progress": self.in_progress,
            "restart_required": self.restart_required,
            "restart_advised": self.restart_advised,
            "epoch": self.epoch,
            "generation": self.generation,
            "reason": self.reason,
            "additional_reasons": list(self.additional_reasons),
            "stragglers": list(self.stragglers),
            "uncertain_owners": self.uncertain_owners,
            "driver_exit": self.driver_exit.value,
            "warnings": list(self.warnings),
        }


@dataclass
class ShutdownGeneration:
    """Pre-created coordinator generation state used by fail-closed shutdown."""

    generation: int
    report: ShutdownReport
    future: asyncio.Future
    finish_started: bool = False
    token_release_attempted: bool = False
    snapshot_release_state: SnapshotReleaseState = SnapshotReleaseState.NOT_DETACHED
    emergency_detail: Optional[str] = None
    snapshot: Optional[ResourceSnapshot] = None


class StatusSnapshot:
    """Thread-safe, detached and defensively copied status snapshot container."""

    def __init__(self, initial: Optional[Dict[str, Any]] = None) -> None:
        self._lock = Lock()
        self._revision = 0
        self._data: Dict[str, Any] = {}
        if initial is not None:
            self.publish(initial)

    @staticmethod
    def _detach(value: Any, path: str = "snapshot") -> Any:
        if isinstance(value, Enum):
            return StatusSnapshot._detach(value.value, path)
        if value is None or isinstance(value, (str, bool, int, float)):
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"{path} contains a non-finite number")
            return value
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, dict):
            if not all(isinstance(key, str) for key in value):
                raise TypeError(f"{path} dictionary keys must be strings")
            return {key: StatusSnapshot._detach(item, f"{path}.{key}") for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [StatusSnapshot._detach(item, f"{path}[{index}]") for index, item in enumerate(value)]
        raise TypeError(f"{path} contains unsupported live/mutable object: {type(value).__name__}")

    def publish(self, candidate: Dict[str, Any]) -> int:
        if not isinstance(candidate, dict):
            raise TypeError("snapshot candidate must be a dictionary")
        detached = self._detach(candidate)
        captured_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            revision = self._revision + 1
            detached["captured_at"] = captured_at
            detached["snapshot_revision"] = revision
            self._data = detached
            self._revision = revision
            return revision

    def copy(self, key: Optional[str] = None) -> Any:
        with self._lock:
            if key is None:
                return copy.deepcopy(self._data)
            return copy.deepcopy(self._data.get(key))

    def update(self, changes: Dict[str, Any]) -> int:
        """Atomically merge detached scalar/container changes into the snapshot."""
        if not isinstance(changes, dict):
            raise TypeError("snapshot changes must be a dictionary")
        detached = self._detach(changes)
        with self._lock:
            merged = dict(self._data)
            merged.update(detached)
            revision = self._revision + 1
            merged["captured_at"] = datetime.now(timezone.utc).isoformat()
            merged["snapshot_revision"] = revision
            self._data = merged
            self._revision = revision
            return revision

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    @property
    def captured_at(self) -> Optional[str]:
        with self._lock:
            value = self._data.get("captured_at")
            return value if isinstance(value, str) else None




class BrowserTimeouts:
    """Revision 6d timeout derivation for lifecycle and operation entry points."""

    _NAVIGATION_ACTIONS = {
        "navigate", "go_back", "go_forward", "refresh_page", "reload", "open_new_tab"
    }
    _WAIT_ACTIONS = {"wait_page", "page_wait_for_load_state"}
    _CLICK_TYPE_ACTIONS = {
        "click", "type_text", "press_key", "wait_locator", "count_locator",
        "get_attribute", "get_text", "inner_html", "query_selector_all",
        "execute_javascript", "page_content", "screenshot", "close_tab",
        "switch_tab", "minimize_window", "restore_window",
    }

    @staticmethod
    def _config(config=None):
        if config is not None:
            return config
        from browser.v3.config import default_config
        return default_config

    @classmethod
    def _effective_lock_wait(cls, config) -> float:
        return float(config.lock_wait_cap) if config.exclusion_waiting else 0.0

    @classmethod
    def for_verb(cls, action: str, kwargs=None, *, config=None) -> float:
        """Return D_req(action) = lock wait + D_op(action) + cleanup reserve.

        The current 23-verb surface is grouped into the three timeout families
        in Revision 6d §10. Unknown verbs fail closed instead of receiving an
        arbitrary request deadline.
        """
        if not isinstance(action, str) or not action:
            raise ValueError("action must be a non-empty string")
        cfg = cls._config(config)
        cfg.validate_timeouts()
        action = action.strip().lower()
        if action in cls._NAVIGATION_ACTIONS:
            operation_budget = float(cfg.navigate_operation_timeout)
        elif action in cls._WAIT_ACTIONS:
            operation_budget = float(cfg.load_state_operation_timeout)
        elif action in cls._CLICK_TYPE_ACTIONS:
            operation_budget = float(cfg.click_type_operation_timeout)
        else:
            raise ValueError(f"No Revision 6d timeout mapping for browser action: {action}")
        return cls._effective_lock_wait(cfg) + operation_budget + float(cfg.cleanup_reserve)

    @classmethod
    def for_init(cls, *, config=None) -> float:
        """Return D_init_req = lock wait + init work + C_init."""
        cfg = cls._config(config)
        cfg.validate_timeouts()
        init_cleanup = float(cfg.driver_stop_wait) + float(cfg.release_step_timeout)
        return cls._effective_lock_wait(cfg) + float(cfg.init_operation_timeout) + init_cleanup

    @classmethod
    def attempt_for_verb(cls, action: str, *, config=None) -> float:
        """Return A_v: per-attempt action timeout from Revision 6d §10."""
        cfg = cls._config(config)
        cfg.validate_timeouts()
        action = action.strip().lower()
        if action in cls._NAVIGATION_ACTIONS:
            return float(cfg.navigate_attempt_timeout)
        if action in cls._WAIT_ACTIONS:
            return float(cfg.load_state_attempt_timeout)
        if action in cls._CLICK_TYPE_ACTIONS:
            return float(cfg.click_type_attempt_timeout)
        raise ValueError(f"No Revision 6d attempt timeout mapping for browser action: {action}")

    @classmethod
    def proxy_for_verb(cls, action: str, kwargs=None, *, config=None) -> float:
        cfg = cls._config(config)
        return cls.for_verb(action, kwargs, config=cfg) + float(cfg.proxy_margin)

    @classmethod
    def proxy_for_init(cls, *, config=None) -> float:
        cfg = cls._config(config)
        return cls.for_init(config=cfg) + float(cfg.proxy_margin)

