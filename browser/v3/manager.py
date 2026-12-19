"""
Browser Subsystem V3 - Browser Manager

Core orchestrator for the browser subsystem.
Manages Playwright instances, coordinates all subsystems,
and provides the public API for browser operations.
"""

import asyncio
import uuid
from typing import Optional, Dict, Any, List, Callable
from datetime import datetime
from threading import Lock
import threading
import time

from browser.v3.config import BrowserConfig, BrowserMode, default_config
from browser.v3.existing_chrome import ExistingChromeConnector
from browser.v3.window_manager import ChromeWindowManager, ChromeWindowResult
from browser.v3.state import StateManager, BrowserState, BrowserSessionState
from browser.v3.session import BrowserSession
from browser.v3.logger import BrowserLogger, ActionType, LogLevel
from browser.v3.metrics import BrowserMetrics
from browser.v3.health_monitor import BrowserHealthMonitor
from browser.v3.queue import BrowserQueue
from browser.v3.recovery_manager import BrowserRecoveryManager
from browser.v3.selectors import SelectorBuilder, Selector, SelectorType
from browser.v3.lifecycle import (
    BrowserTimeouts,
    Deadline,
    DriverExit,
    Exclusion,
    ExclusionState,
    ReleaseOutcome,
    ReleaseResult,
    ResourceSnapshot,
    ShutdownGeneration,
    ShutdownReport,
    SnapshotReleaseState,
    StatusSnapshot,
    _WorkEntry,
    bounded,
    public_call_marker_matches_current_task,
)
from browser.v3.exceptions import (
    BrowserLaunchError,
    BrowserBusyError,
    BrowserReentrancyError,
    BrowserRestartRequiredError,
    BrowserShutdownIncompleteError,
    OperationTimeoutError,
    QueueTimeoutError,
    BrowserClosedError,
    NavigationTimeoutError,
    SelectorMissingError,
    ElementInvisibleError,
    InvalidStateError,
    HealthCheckFailed,
    ExistingChromeConnectionError,
    ExistingPageUnavailableError,
    UnsupportedChromeVersionError,
    BrowserHealthError,
)


class BrowserManager:
    """
    Core orchestrator for browser subsystem.
    
    Manages:
    - Playwright lifecycle (browser, context, page)
    - State machine transitions
    - Session persistence
    - Health monitoring
    - Queue-based execution
    - Automatic recovery
    - Metrics collection
    - Logging
    """
    
    def __init__(self, config: Optional[BrowserConfig] = None):
        """
        Initialize BrowserManager.
        
        Args:
            config: Browser configuration (uses default if None)
        """
        self._config = config or default_config
        self._lock = Lock()

        # Revision 6d lifecycle coordinator state. The owner loop is bound by
        # the first async public entry, never by synchronous status readers.
        self._owner_loop = None
        self._work_tasks: Dict[str, _WorkEntry] = {}
        self._closing = False
        self._ownership_uncertain = False
        self._uncertain_owners = 0
        self._anonymous_poisons = set()
        self._phase_a_active = False
        self._shutdown_generation: Optional[ShutdownGeneration] = None
        self._shutdown_task: Optional[asyncio.Task] = None
        self._shutdown_done: Optional[asyncio.Future] = None
        self._shutdown_generation_counter = 0
        self._epoch = 0
        self._last_report: Optional[ShutdownReport] = None
        self._quarantine: List[ResourceSnapshot] = []
        self._exclusion = Exclusion(on_uncertain=self._handle_exclusion_uncertain)
        self._quiesced = asyncio.Event()
        self._coord_wake = asyncio.Event()

        # Thread-safe detached status cache. Only plain metadata may cross
        # from the owner loop to synchronous callers.
        self._status_lock = Lock()
        self._status_snapshot = StatusSnapshot({
            "state": BrowserState.NOT_INITIALIZED.value,
            "current_url": "",
            "current_title": "",
            "current_site": "",
            "attachment": {},
            "health": {},
            "queue": {},
            "metrics": {},
            "session": None,
            "logs": [],
            "pages": [],
            "tabs": [],
            "shutdown_report": None,
        })

        # Thread and Loop tracking
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            self._loop = None
        self._thread_id = threading.get_ident()
        
        # Subsystems
        self._state_manager = StateManager()
        self._logger = BrowserLogger(enable_console=self._config.log_actions)
        self._metrics = BrowserMetrics(retention_hours=self._config.metrics_retention_hours)
        self._health_monitor = BrowserHealthMonitor(
            check_interval=self._config.health_check_interval
        )
        self._queue = BrowserQueue(
            max_size=self._config.max_queue_size,
            timeout=self._config.queue_timeout
        )
        self._recovery_manager = BrowserRecoveryManager(
            max_retries=self._config.recovery_retries,
            timeout=self._config.recovery_timeout
        )
        
        # Playwright instances
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._browser_owned = False
        self._external_connection = False
        self._existing_connection = None
        self._attachment_diagnostics: Dict[str, Any] = {}
        self._window_manager = ChromeWindowManager(
            launch_timeout=min(float(self._config.launch_timeout), 15.0)
        )
        self._last_window_result: Optional[ChromeWindowResult] = None
        self._pages: Dict[str, Any] = {}

        # Session
        self._session: Optional[BrowserSession] = None
        self._session_id = str(uuid.uuid4())
        
        # Platform adapters
        self._adapters: Dict[str, Any] = {}
        
        # Setup recovery callbacks
        self._setup_recovery_callbacks()
        
        # Current state tracking
        self._current_url = ""
        self._current_title = ""
        self._current_site = ""
        self._runtime_banner_printed = False
        self._publish_status_snapshot()
        self._print_runtime_banner()

    # =========================================
    # REVISION 6D S2.1 LIFECYCLE PRIMITIVES
    # =========================================

    def _assert_call_context(self, registers: bool) -> None:
        """Bind/check the immutable owner loop before touching asyncio state."""
        loop = asyncio.get_running_loop()
        if self._owner_loop is None:
            self._owner_loop = loop
        elif loop is not self._owner_loop:
            raise BrowserReentrancyError("wrong event loop")

        task = asyncio.current_task()
        if task is None:
            raise BrowserReentrancyError("browser calls require an asyncio task")
        if any(entry.task is task for entry in self._work_tasks.values()):
            raise BrowserReentrancyError("task already owns a registered browser call")
        if registers and not public_call_marker_matches_current_task():
            raise BrowserReentrancyError(
                "public call must run in a dedicated task; use run_public_call()"
            )

    def _assert_not_registered_or_holding_exclusion(self) -> None:
        task = asyncio.current_task()
        if task is not None and any(
            entry.task is task for entry in self._work_tasks.values()
        ):
            raise BrowserReentrancyError(
                "shutdown/join cannot run from a registered browser call"
            )
        owner = self._exclusion.owner()
        if owner is not None and owner.owner_id is task:
            raise BrowserReentrancyError(
                "shutdown/join cannot run while holding the browser exclusion"
            )

    def _set_state(self, new_state: BrowserState, reason: str = "") -> None:
        """Change state and immediately publish its detached status snapshot."""
        self._state_manager.set_state(new_state, reason)
        self._publish_status_snapshot()

    def _try_set_state(
        self,
        new_state: BrowserState,
        allowed_from=None,
        reason: str = "",
    ) -> bool:
        """Guarded state transition with an immediate snapshot publication."""
        changed = self._state_manager.try_set_state(
            new_state,
            allowed_from=allowed_from,
            reason=reason,
        )
        if changed:
            self._publish_status_snapshot()
        return changed

    def _register_entry(self, kind: str, action: str) -> _WorkEntry:
        """Register the current dedicated task as the sole owner entry."""
        task = asyncio.current_task()
        if task is None or not public_call_marker_matches_current_task():
            raise BrowserReentrancyError(
                "public call must run in a dedicated task; use run_public_call()"
            )
        if any(entry.task is task for entry in self._work_tasks.values()):
            raise BrowserReentrancyError("task already owns a browser entry")
        if self._ownership_uncertain:
            raise BrowserRestartRequiredError(
                "Vyom must be restarted: browser ownership is uncertain"
            )
        if self._closing:
            raise HealthCheckFailed("shutting down")

        entry = _WorkEntry(
            entry_id=str(uuid.uuid4()),
            task=task,
            kind=kind,
            action=action,
        )
        self._work_tasks[entry.entry_id] = entry
        self._recompute_quiescence()
        return entry

    async def _acquire_entry(
        self,
        entry: _WorkEntry,
        deadline: Deadline,
    ) -> None:
        """Acquire the single exclusion and record ownership on the entry."""
        entry.phase = "EXCLUSION_WAIT"
        entry.excl_state = ExclusionState.WAITING
        wait = bool(self._config.exclusion_waiting)
        timeout = (
            deadline.sub(self._config.lock_wait_cap, stage="exclusion", minimum=0.0)
            if wait else 0.0
        )
        token = await self._exclusion.acquire(
            entry.entry_id,
            wait=wait,
            timeout=timeout,
        )
        entry.token = token
        entry.excl_state = ExclusionState.HELD
        entry.phase = "HELD"

    def _finalize(self, entry: _WorkEntry) -> str:
        """Idempotently release confirmed ownership and unregister a clean entry."""
        if entry.finalized:
            return "UNCERTAIN" if entry.uncertain else "CLEAN"
        if entry.uncertain:
            entry.phase = "DONE_UNCERTAIN"
            self._recompute_quiescence()
            self._publish_status_snapshot()
            return "UNCERTAIN"

        try:
            children_done = all(child.done() for child in tuple(entry.children))
        except BaseException as error:
            children_done = False
            self._poison(
                "child_not_done_at_finalize", entry, f"child status failed: {error!r}"
            )

        if not children_done:
            self._poison("child_not_done_at_finalize", entry)
            entry.phase = "DONE_UNCERTAIN"
            self._publish_status_snapshot()
            return "UNCERTAIN"

        if entry.excl_state is ExclusionState.HELD and entry.token is not None:
            try:
                release = self._exclusion.release(entry.token)
            except BaseException as error:
                self._poison("lock_ownership_uncertain", entry, repr(error))
                entry.phase = "DONE_UNCERTAIN"
                self._publish_status_snapshot()
                return "UNCERTAIN"
            if release not in {
                ReleaseOutcome.CONFIRMED,
                ReleaseOutcome.CONFIRMED_NOT_HELD,
            }:
                self._poison("lock_ownership_uncertain", entry, str(release))
                entry.phase = "DONE_UNCERTAIN"
                self._publish_status_snapshot()
                return "UNCERTAIN"
            entry.excl_state = ExclusionState.NOT_HELD
            entry.token = None

        try:
            if self._work_tasks.get(entry.entry_id) is entry:
                self._work_tasks.pop(entry.entry_id)
            elif entry.entry_id in self._work_tasks:
                raise RuntimeError("registry entry identity changed during finalization")
        except BaseException as error:
            self._poison("registry_uncertain", entry, repr(error))
            entry.phase = "DONE_UNCERTAIN"
            self._publish_status_snapshot()
            return "UNCERTAIN"

        entry.finalized = True
        entry.phase = "DONE"
        self._recompute_quiescence()
        self._publish_status_snapshot()
        return "CLEAN"

    def _set_reason(self, report: ShutdownReport, reason: str) -> None:
        restart_reasons = {
            "driver_exit_unverified_restart_required",
            "owned_release_failed_restart_required",
            "lock_ownership_uncertain",
            "child_not_done_at_finalize",
            "registry_uncertain",
            "lock_not_acquirable",
            "coordinator_failed",
            "coordinator_cancelled",
            "coordinator_finish_failed_restart_required",
        }
        report.add_reason(reason, restart_required=reason in restart_reasons)

    def _handle_exclusion_uncertain(self, reason: str) -> None:
        self._poison("lock_ownership_uncertain", detail=reason)

    def _poison(
        self,
        reason: str,
        entry: Optional[_WorkEntry] = None,
        detail: Optional[str] = None,
    ) -> None:
        """Fail closed on uncertain ownership; this method never propagates."""
        self._closing = True
        self._ownership_uncertain = True
        if entry is not None:
            if not entry.uncertain:
                if reason in self._anonymous_poisons:
                    self._anonymous_poisons.discard(reason)
                    self._uncertain_owners = max(0, self._uncertain_owners - 1)
                entry.uncertain = True
                self._uncertain_owners += 1
        elif reason not in self._anonymous_poisons:
            self._anonymous_poisons.add(reason)
            self._uncertain_owners += 1

        generation = self._shutdown_generation
        report = (
            generation.report if generation is not None
            else self._last_report
        )
        if report is None:
            report = ShutdownReport(
                epoch=getattr(self, "_epoch", 0),
                generation=self._shutdown_generation_counter,
            )
        try:
            self._set_reason(report, reason)
            if detail:
                report.warnings.append(str(detail))
            report.uncertain_owners = self._uncertain_owners
        except BaseException:
            report.complete = False
            report.in_progress = False
            report.restart_required = True
            report.reason = "coordinator_finish_failed_restart_required"

        try:
            self._state_manager.try_set_state(
                BrowserState.SHUTDOWN,
                allowed_from={
                    BrowserState.NOT_INITIALIZED,
                    BrowserState.STARTING,
                    BrowserState.READY,
                    BrowserState.BUSY,
                    BrowserState.RECOVERING,
                    BrowserState.FAILED,
                },
                reason=f"Poisoned: {reason}",
            )
        except BaseException:
            pass
        try:
            self._exclusion.mark_poisoned()
        except BaseException:
            pass
        try:
            self._recompute_quiescence()
        except BaseException:
            pass
        self._last_report = report
        try:
            self._publish_status_snapshot()
        except BaseException:
            pass
        if (
            generation is not None
            and (self._shutdown_task is None or self._shutdown_task.done())
            and not self._phase_a_active
        ):
            try:
                self._complete_shutdown_future(generation, report)
            except BaseException:
                self._force_complete_restart_required(generation)

    def _recompute_quiescence(self) -> None:
        """The only method allowed to set/clear _quiesced and set _coord_wake."""
        if self._closing and not self._work_tasks and self._uncertain_owners == 0:
            self._quiesced.set()
        else:
            self._quiesced.clear()
        self._coord_wake.set()

    def _publish_progress(self, generation: ShutdownGeneration) -> None:
        if generation.report.restart_required:
            return
        reason = (
            "owner_cleanup_in_progress"
            if self._work_tasks
            else "operation_not_stopped"
        )
        self._set_reason(generation.report, reason)
        generation.report.uncertain_owners = self._uncertain_owners
        self._last_report = generation.report

    async def _coordinator_wait(self) -> None:
        """Coordinator wait helper; the only place allowed to clear _coord_wake."""
        self._coord_wake.clear()
        try:
            await bounded(self._coord_wake.wait(), self._config.recancel_interval)
        except TimeoutError:
            return

    async def _await_quiescence(self, generation: ShutdownGeneration) -> None:
        """Wait for every owner to finalize; no re-cancel loop is enabled in S2.1."""
        while True:
            self._recompute_quiescence()
            if self._uncertain_owners > 0 or self._quiesced.is_set():
                return
            self._publish_progress(generation)
            await self._coordinator_wait()

    def _complete_shutdown_future(
        self,
        generation: ShutdownGeneration,
        report: ShutdownReport,
    ) -> None:
        """Complete the generation-owned future once, without cancelling joiners."""
        self._last_report = report
        if not generation.future.done():
            generation.future.set_result(report)

    def _quarantine_snapshot(
        self,
        generation: ShutdownGeneration,
        snapshot: Optional[ResourceSnapshot],
    ) -> None:
        if snapshot is None or generation.snapshot_release_state is SnapshotReleaseState.CONFIRMED:
            return
        if generation.snapshot is not snapshot:
            generation.snapshot = snapshot
        if not any(item is snapshot for item in self._quarantine):
            self._quarantine.append(snapshot)

    def _detach_resources_locked(self) -> ResourceSnapshot:
        """Synchronously detach the Playwright object graph while exclusion is held."""
        snapshot = ResourceSnapshot(
            playwright=self._playwright,
            browser=self._browser,
            context=self._context,
            page=self._page,
            owned=bool(self._browser_owned),
        )
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._pages = {}
        self._browser_owned = False
        self._external_connection = False
        self._existing_connection = None
        self._attachment_diagnostics = {}
        self._publish_status_snapshot()
        return snapshot

    async def _release_snapshot(self, snapshot: ResourceSnapshot) -> ReleaseResult:
        """S2.1 legacy release body; S3 replaces its exit-evidence policy."""
        driver_exit = DriverExit.NOT_APPLICABLE
        if not snapshot.owned:
            # Existing Chrome is user-owned: stop only the Playwright transport.
            # Never close its page, context, browser, or OS process.
            if snapshot.playwright is not None:
                await snapshot.playwright.stop()
                driver_exit = DriverExit.VERIFIED_BY_STOP
        else:
            if snapshot.page is not None and not snapshot.page.is_closed():
                await snapshot.page.close()
            if snapshot.context is not None and not snapshot.context.is_closed():
                await snapshot.context.close()
            if snapshot.browser is not None and not snapshot.browser.is_closed():
                await snapshot.browser.close()
            if snapshot.playwright is not None:
                await snapshot.playwright.stop()
                driver_exit = DriverExit.VERIFIED_BY_STOP
            if self._session is not None:
                self._session.delete()
                self._session = None
        return ReleaseResult(complete=True, driver_exit=driver_exit)

    def _coordinator_finish(
        self,
        generation: ShutdownGeneration,
        token,
        snapshot: Optional[ResourceSnapshot],
        outcome: Optional[ReleaseResult],
        failure: Optional[str],
    ) -> ShutdownReport:
        """Synchronous, idempotent Phase C. Never releases a token twice."""
        if generation.finish_started:
            return generation.report
        generation.finish_started = True

        token_released = token is None
        if token is not None and not generation.token_release_attempted:
            generation.token_release_attempted = True
            release = self._exclusion.release(token)
            token_released = release in {
                ReleaseOutcome.CONFIRMED,
                ReleaseOutcome.CONFIRMED_NOT_HELD,
            }
            if not token_released:
                self._poison("lock_ownership_uncertain", detail=str(release))

        if failure:
            self._poison(failure, detail=failure)
        self._quarantine_snapshot(generation, snapshot)

        can_complete = (
            token_released
            and outcome is not None
            and outcome.complete
            and not self._ownership_uncertain
            and not generation.report.restart_required
        )
        if can_complete:
            transitioned = self._state_manager.try_set_state(
                BrowserState.NOT_INITIALIZED,
                allowed_from={BrowserState.SHUTDOWN},
                reason="Shutdown complete",
            )
            if not transitioned:
                raise RuntimeError("SHUTDOWN -> NOT_INITIALIZED transition was rejected")
            self._closing = False
            self._recompute_quiescence()
            generation.report.complete = True
            generation.report.in_progress = False
            generation.report.restart_required = False
            generation.report.restart_advised = False
            generation.report.reason = None
            generation.report.uncertain_owners = 0
            generation.report.driver_exit = outcome.driver_exit
        else:
            if not generation.report.restart_required:
                reason = (
                    "owned_release_failed_restart_required"
                    if snapshot is not None and snapshot.owned
                    else "driver_exit_unverified_restart_required"
                    if snapshot is not None
                    else "coordinator_failed"
                )
                self._set_reason(generation.report, reason)
            generation.report.complete = False
            generation.report.in_progress = False
            generation.report.uncertain_owners = self._uncertain_owners
            if outcome is not None:
                generation.report.driver_exit = outcome.driver_exit

        self._last_report = generation.report
        self._publish_status_snapshot()
        self._complete_shutdown_future(generation, generation.report)
        return generation.report

    def _emergency_coordinator_finish(
        self,
        generation: ShutdownGeneration,
        snapshot: Optional[ResourceSnapshot],
        error: BaseException,
    ) -> None:
        """Minimal N-13 emergency path; deliberately avoids ordinary helpers."""
        self._closing = True
        self._ownership_uncertain = True
        self._quarantine_snapshot(generation, snapshot)
        report = generation.report
        report.complete = False
        report.in_progress = False
        report.restart_required = True
        report.restart_advised = False
        report.reason = "coordinator_finish_failed_restart_required"
        report.warnings.append(repr(error))
        try:
            self._exclusion.mark_poisoned()
        except BaseException as poison_error:
            report.warnings.append(repr(poison_error))
        try:
            self._state_manager.try_set_state(
                BrowserState.SHUTDOWN,
                allowed_from={
                    BrowserState.NOT_INITIALIZED,
                    BrowserState.STARTING,
                    BrowserState.READY,
                    BrowserState.BUSY,
                    BrowserState.RECOVERING,
                    BrowserState.FAILED,
                },
                reason="Emergency shutdown poison",
            )
        except BaseException as state_error:
            report.warnings.append(repr(state_error))
        self._last_report = report
        if not generation.future.done():
            generation.future.set_result(report)

    def _force_complete_restart_required(
        self,
        generation: ShutdownGeneration,
    ) -> None:
        """Last-resort primitive: only plain fields and the pre-created Future."""
        self._closing = True
        self._ownership_uncertain = True
        report = generation.report
        report.complete = False
        report.in_progress = False
        report.restart_required = True
        report.restart_advised = False
        report.reason = "coordinator_finish_failed_restart_required"
        self._last_report = report
        if not generation.future.done():
            generation.future.set_result(report)

    async def _coordinator(self, generation: ShutdownGeneration) -> None:
        token = None
        snapshot = None
        outcome = None
        failure = None
        try:
            await self._await_quiescence(generation)
            if not self._ownership_uncertain:
                token = await self._exclusion.acquire(
                    f"coordinator:{generation.generation}",
                    wait=True,
                    timeout=self._config.phase_b_acquire_timeout,
                )
                snapshot = self._detach_resources_locked()
                generation.snapshot = snapshot
                generation.snapshot_release_state = SnapshotReleaseState.UNKNOWN
                outcome = await self._release_snapshot(snapshot)
                if isinstance(outcome, ReleaseResult) and outcome.complete:
                    generation.snapshot_release_state = SnapshotReleaseState.CONFIRMED
        except QueueTimeoutError:
            self._poison("lock_not_acquirable")
        except asyncio.CancelledError:
            failure = "coordinator_cancelled"
            raise
        except BaseException as error:
            failure = "coordinator_failed"
            generation.report.warnings.append(repr(error))
        finally:
            try:
                self._coordinator_finish(
                    generation, token, snapshot, outcome, failure
                )
            except BaseException as finish_error:
                try:
                    self._emergency_coordinator_finish(
                        generation, snapshot, finish_error
                    )
                except BaseException as emergency_error:
                    generation.emergency_detail = repr(emergency_error)
            finally:
                if not generation.future.done():
                    self._force_complete_restart_required(generation)

    async def _join_shutdown(self, deadline: Deadline) -> Optional[ShutdownReport]:
        """Join the current generation without holding the exclusion or an entry."""
        self._assert_call_context(registers=False)
        self._assert_not_registered_or_holding_exclusion()
        generation = self._shutdown_generation
        if generation is None:
            return self._last_report
        if self._shutdown_task is None or self._shutdown_task.done():
            return self._last_report
        try:
            timeout = deadline.sub(
                self._config.shutdown_wait_cap,
                stage="shutdown join",
                minimum=0.0,
            )
            return await bounded(asyncio.shield(generation.future), timeout)
        except TimeoutError:
            return self._last_report

    def _publish_status_snapshot(self) -> int:
        """Publish a complete plain-data snapshot from the owner-loop boundary."""
        state = self._state_manager.get_state().value
        try:
            health = self._health_monitor.get_health_summary()
        except Exception:
            health = {}
        try:
            queue = self._queue.get_statistics()
        except Exception:
            queue = {}
        try:
            metrics = self._metrics.get_all_metrics()
        except Exception:
            metrics = {}
        try:
            session = self._session.to_dict() if self._session and hasattr(self._session, "to_dict") else None
        except Exception:
            session = None
        try:
            logs = [entry.to_dict() for entry in self._logger.get_recent(100)]
        except Exception:
            logs = []
        page_items = []
        raw_pages = getattr(self, "_pages", None) or {}
        if isinstance(raw_pages, dict):
            page_items = list(raw_pages.items())
        if not page_items and self._page is not None:
            page_items = [("current", self._page)]
        pages = []
        for page_id, page in page_items:
            try:
                closed = bool(page.is_closed())
                url = str(page.url or "")
            except Exception:
                closed = True
                url = ""
            pages.append({
                "tab_id": str(page_id),
                "url": url,
                "title": self._current_title if page is self._page else "",
                "is_active": page is self._page,
                "is_closed": closed,
            })
        candidate = {
            "state": state,
            "attachment": dict(self._attachment_diagnostics),
            "health": health,
            "queue": queue,
            "metrics": metrics,
            "session": session,
            "logs": logs,
            "pages": pages,
            "tabs": pages,
            "shutdown_report": self._last_report.to_dict() if self._last_report else None,
        }
        with self._status_lock:
            candidate["current_url"] = self._current_url
            candidate["current_title"] = self._current_title
            candidate["current_site"] = self._current_site
            return self._status_snapshot.publish(candidate)

    def _set_current_page_metadata(self, url: str, title: Optional[str] = None) -> None:
        with self._status_lock:
            self._current_url = str(url or "")
            if title is not None:
                self._current_title = str(title or "")
        self._publish_status_snapshot()

    def _set_current_site(self, site: str) -> None:
        value = str(site or "")
        with self._status_lock:
            self._current_site = value
            self._status_snapshot.update({"current_site": value})

    async def _run_live_reader(self, action: str, reader: Callable[[], Any]):
        """Internal wrapper called only after the public reader checks context."""
        deadline = Deadline.start(
            float(self._config.health_check_timeout) + float(self._config.recovery_timeout)
        )
        entry = self._register_entry("maintenance", action)
        try:
            await self._acquire_entry(entry, deadline)
            result = reader()
            if asyncio.iscoroutine(result):
                return await result
            return result
        finally:
            self._finalize(entry)

    def _setup_recovery_callbacks(self):
        """Setup recovery manager callbacks."""
        self._recovery_manager.set_recovery_callbacks(
            recover_browser=self._recover_browser,
            recover_context=self._recover_context,
            recover_page=self._recover_page,
            restore_session=self._restore_session,
            browser_manager=self,
        )

    def _print_runtime_banner(self):
        """Emit a single startup banner for the production browser runtime."""
        if self._runtime_banner_printed:
            return

        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            self._loop = None
        self._thread_id = threading.get_ident()
        loop_id = id(self._loop) if self._loop else "None"

        if self._config.chrome_user_data:
            user_data_dir = self._config.chrome_user_data
        else:
            import os
            user_data_dir = os.path.join(
                os.environ.get("LOCALAPPDATA", ""),
                "Google",
                "Chrome",
                "User Data",
            )
        profile_label = "Default"
        ownership_label = (
            "EXTERNAL"
            if self._is_existing_mode()
            else "VYOM"
        )
        connection_label = (
            "Chrome Channel"
            if self._config.browser_mode == BrowserMode.EXISTING_AUTO_CONNECT
            else "Manual CDP"
            if self._config.browser_mode == BrowserMode.EXISTING_MANUAL_CDP
            else "Persistent"
        )

        banner_lines = [
            "\n====================================",
            "  Browser Runtime",
            "  Implementation : Browser V3",
            "  Mode : " + self._config.browser_mode.value.upper(),
            "  Connection : " + connection_label,
            "  Browser : " + ("Existing Chrome" if self._config.browser_mode == BrowserMode.EXISTING else "Vyom Browser"),
            "  Ownership : " + ownership_label,
            "  User Data : " + user_data_dir,
            "  Profile : " + profile_label,
            "  Singleton : True",
            "  Thread ID      : " + str(self._thread_id),
            "  Loop ID        : " + str(loop_id),
            "====================================",
        ]

        print("\n".join(banner_lines))
        self._runtime_banner_printed = True

    def _is_existing_mode(self) -> bool:
        return self._config.browser_mode in (
            BrowserMode.EXISTING_AUTO_CONNECT,
            BrowserMode.EXISTING_MANUAL_CDP,
        )

    def _is_auto_connect_mode(self) -> bool:
        return self._config.browser_mode in (
            BrowserMode.EXISTING_AUTO_CONNECT,
            BrowserMode.EXISTING,
        )
    
    # =========================================
    # LIFECYCLE MANAGEMENT
    # =========================================
    
    async def initialize(
        self,
        browser_name: str = "chrome",
        focus_window: bool = False,
    ) -> bool:
        """Register and serialize initialization; the legacy body remains until S4."""
        self._assert_call_context(registers=True)
        deadline = Deadline.start(BrowserTimeouts.for_init(config=self._config))
        entry = self._register_entry("lifecycle", "initialize")
        try:
            await self._acquire_entry(entry, deadline)
            state = self._state_manager.get_state()
            if self._closing or self._ownership_uncertain or state is BrowserState.SHUTDOWN:
                raise BrowserShutdownIncompleteError(
                    "Browser shutdown is in progress or requires restart"
                )
            if state in {BrowserState.NOT_INITIALIZED, BrowserState.FAILED}:
                self._epoch += 1
            result = await self._initialize_legacy(
                browser_name=browser_name,
                focus_window=focus_window,
            )
            return result
        finally:
            self._finalize(entry)

    async def _initialize_legacy(
        self,
        browser_name: str = "chrome",
        focus_window: bool = False,
    ) -> bool:
        """Legacy initialization body retained until the S4 candidate-commit gate."""
        try:
            if self._loop is None:
                self._loop = asyncio.get_running_loop()
            self._thread_id = threading.get_ident()
            self._attachment_diagnostics = {}

            self._state_manager.set_state(BrowserState.STARTING, "Initializing browser")
            if self._config.session_persistence:
                persistence_dir = "browser_sessions"
                self._session = BrowserSession(self._session_id, persistence_dir)

            success = await self._launch_browser(
                browser_name,
                focus_window=focus_window,
            )
            if success:
                if not self._attachment_diagnostics:
                    self._attachment_diagnostics = await self._validate_runtime(
                        stage="initialize",
                        require_non_blank=self._is_existing_mode(),
                    )
                self._state_manager.set_state(BrowserState.READY, "Browser initialized")
                self._logger.log_launch(browser_name, True, 0)
                self._print_runtime_banner()
                self._publish_status_snapshot()
                return True

            self._state_manager.set_state(BrowserState.FAILED, "Browser launch failed")
            raise BrowserLaunchError("Browser initialization failed.")
        except BrowserLaunchError:
            if self._state_manager.get_state() == BrowserState.STARTING:
                self._state_manager.set_state(BrowserState.FAILED, "Browser launch failed")
            self._publish_status_snapshot()
            raise
        except Exception as error:
            if self._state_manager.get_state() is not BrowserState.SHUTDOWN:
                self._state_manager.set_state(
                    BrowserState.FAILED, f"Initialization error: {error}"
                )
            self._logger.log(
                ActionType.LAUNCH,
                f"Initialization failed: {str(error)}",
                level="error",
            )
            self._publish_status_snapshot()
            raise

    async def _launch_browser(
        self,
        browser_name: str,
        focus_window: bool = False,
    ) -> bool:
        """
        Launch browser instance or connect to existing one.
        
        Args:
            browser_name: Browser to launch
            
        Returns:
            True if launch successful
        """
        start_time = time.time()
        
        try:
            # Start Playwright (async)
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            
            # Determine browser type
            browser_type = self._playwright.chromium
            if browser_name == "edge":
                browser_type = self._playwright.chromium  # Edge uses chromium
            
            # Check if we should connect to existing browser or launch persistent one
            if self._config.browser_mode in (
                BrowserMode.DEDICATED,
                BrowserMode.EXISTING_AUTO_CONNECT,
                BrowserMode.EXISTING_MANUAL_CDP,
                BrowserMode.AUTO,
            ):
                return await self._launch_or_connect_persistent(
                    browser_name,
                    browser_type,
                    focus_window=focus_window,
                )
            
            raise BrowserLaunchError("Temporary profiles are disabled in production. Use DEDICATED mode.")
            
            self._browser = await browser_type.launch(**launch_args)
            
            # Create context
            self._context = await self._browser.new_context(
                viewport={"width": self._config.viewport_width, "height": self._config.viewport_height},
                ignore_https_errors=self._config.ignore_https_errors,
                java_script_enabled=self._config.java_script_enabled,
            )
            
            # Create page
            self._page = await self._context.new_page()
            self._page.set_default_timeout(self._config.default_navigation_timeout * 1000)
            
            # Update health monitor
            self._health_monitor.set_components(
                browser=self._browser,
                context=self._context,
                page=self._page,
            )
            
            # Record metrics
            duration_ms = (time.time() - start_time) * 1000
            self._metrics.record_browser_launch(True, duration_ms)
            
            return True
            
        except (ExistingChromeConnectionError, BrowserLaunchError):
            duration_ms = (time.time() - start_time) * 1000
            self._metrics.record_browser_launch(False, duration_ms)
            raise
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            self._metrics.record_browser_launch(False, duration_ms)
            raise BrowserLaunchError(f"Failed to launch browser: {str(e)}")
    
    async def _launch_or_connect_persistent(
        self,
        browser_name: str,
        browser_type,
        focus_window: bool = False,
    ) -> bool:
        """
        Launch Chrome with persistent user profile or connect to existing instance.
        
        Args:
            browser_name: Browser name (chrome, edge)
            browser_type: Playwright browser type
            
        Returns:
            True if successful
        """
        import subprocess

        if self._config.browser_mode in (
            BrowserMode.EXISTING_AUTO_CONNECT,
            BrowserMode.EXISTING_MANUAL_CDP,
        ):
            return await self._connect_existing_browser(browser_name, browser_type)

        if self._config.browser_mode == BrowserMode.AUTO:
            if self._config.allow_dedicated_fallback:
                try:
                    return await self._connect_existing_browser(browser_name, browser_type)
                except ExistingChromeConnectionError as error:
                    self._logger.log(
                        ActionType.LAUNCH,
                        "Existing Chrome auto-connect failed; dedicated fallback is enabled",
                        details={"reason": str(error)},
                        success=False,
                        error=str(error),
                    )
            else:
                return await self._connect_existing_browser(browser_name, browser_type)

        return await self._launch_dedicated_browser(browser_name, browser_type)

    def ensure_chrome_window_on_caller_thread(self) -> Dict[str, Any]:
        """Synchronously discover and foreground Chrome on the caller thread.

        This method intentionally contains no Playwright or asyncio work.  It
        is the window phase of the explicit ``Open Chrome`` contract; callers
        must complete it before dispatching initialization to the manager's
        owning event loop.
        """
        try:
            result = self._window_manager.ensure_ready()
            self._last_window_result = result
            details = result.to_dict()
            details.update(
                {
                    "activation_thread_id": threading.get_ident(),
                    "activation_thread_name": threading.current_thread().name,
                    "activation_executor": "caller_thread",
                }
            )
            self._logger.log(
                ActionType.LAUNCH,
                "Chrome window activation verified" if result.success else "Chrome window activation notice",
                details=details,
                success=result.success,
                error=None if result.success else result.message,
            )
            return details
        except Exception as error:
            self._last_window_result = None
            self._logger.log(
                ActionType.LAUNCH,
                f"Chrome window activation warning: {error}",
                success=False,
                error=str(error),
            )
            return None

    async def ensure_chrome_window(self) -> Dict[str, Any]:
        """Ensure normal Chrome has a verified visible foreground HWND.

        This remains available for non-Open-Chrome diagnostics and legacy
        callers.  The explicit synchronous Open Chrome path uses
        :meth:`ensure_chrome_window_on_caller_thread` instead.
        """
        result = await asyncio.to_thread(self._window_manager.ensure_ready)
        self._last_window_result = result
        details = result.to_dict()
        details.update(
            {
                "manager_thread_id": threading.get_ident(),
                "manager_thread_name": threading.current_thread().name,
                "manager_loop_id": id(asyncio.get_running_loop()),
                "activation_executor": "asyncio.to_thread",
            }
        )
        self._logger.log(
            ActionType.LAUNCH,
            "Chrome window activation verified" if result.success else "Chrome window activation notice",
            details=details,
            success=result.success,
            error=None if result.success else result.message,
        )
        return details

    @property
    def last_window_status(self) -> Optional[Dict[str, Any]]:
        """Return the latest process/HWND activation evidence for diagnostics."""
        return self._last_window_result.to_dict() if self._last_window_result else None

    async def _connect_existing_browser(self, browser_name: str, browser_type) -> bool:
        """Attach to the user's existing Chrome without taking ownership."""
        if browser_name != "chrome":
            raise ExistingChromeConnectionError(
                "Chrome channel auto-connect currently supports Chrome Stable only."
            )

        if self._config.browser_mode == BrowserMode.EXISTING_MANUAL_CDP:
            endpoint = ExistingChromeConnector.validate_manual_endpoint(
                self._config.manual_cdp_endpoint
            )
            connection = None
            connection_details = {
                "connection_strategy": "manual_cdp",
                "endpoint_discovery": "explicit",
                "endpoint": "configured",
                "ownership": "EXTERNAL",
            }
        else:
            connector = ExistingChromeConnector(self._config.chrome_channel)
            try:
                    connection = connector.resolve(
                        require_visible_window=True,
                        window_manager=self._window_manager,
                    )
            except ExistingChromeConnectionError as error:
                self._logger.log(
                    ActionType.LAUNCH,
                    "Existing Chrome CDP discovery failed; user-owned Chrome will not be restarted.",
                    success=False,
                    error=str(error),
                )
                message = str(error)
                if not message.startswith("Stage:"):
                    raise ExistingChromeConnectionError(
                        f"Stage: cdp\n{message}"
                    ) from error
                raise

        endpoint = connection.endpoint
        connection_details = connection.to_log_details()

        endpoints_to_try = [endpoint]
        if "localhost" in endpoint:
            endpoints_to_try.append(endpoint.replace("localhost", "127.0.0.1"))
        elif "127.0.0.1" in endpoint:
            endpoints_to_try.append(endpoint.replace("127.0.0.1", "localhost"))

        self._browser = None
        last_error = None
        for attempt in range(3):
            for ep in endpoints_to_try:
                try:
                    self._logger.log(ActionType.LAUNCH, f"Connecting over CDP to {ep} (attempt {attempt + 1})...")
                    self._browser = await browser_type.connect_over_cdp(
                        ep,
                        timeout=3000,
                    )
                    self._logger.log(ActionType.LAUNCH, "CDP connection established")
                    break
                except Exception as err:
                    last_error = err
            if self._browser:
                break
            await asyncio.sleep(0.5)

        if not self._browser:
            # The connected Chrome is user-owned.  Never terminate it or
            # relaunch it merely because CDP attachment failed: doing so can
            # lose tabs/login state and creates the exact duplicate/fake-
            # success path this subsystem is required to avoid.
            message = (
                "Stage: connect\nCould not connect to the existing Chrome browser "
                f"over CDP: {last_error}."
                if last_error
                else "Stage: connect\nCould not connect to the existing Chrome browser over CDP."
            )
            if last_error:
                raise ExistingChromeConnectionError(message) from last_error
            raise ExistingChromeConnectionError(message)

        if not self._browser:
            raise ExistingChromeConnectionError(
                "Stage: connect\nCould not connect to the existing Chrome browser over CDP."
            )

        try:
            version = self._browser.version or ""
            if self._config.browser_mode == BrowserMode.EXISTING_AUTO_CONNECT:
                major = self._chrome_major_version(version)
                if major is not None and major < 144:
                    raise UnsupportedChromeVersionError(
                        f"Chrome {version} does not support Chrome 144+ auto-connect."
                    )

            self._context = self._select_existing_context(self._browser)
            if not self._context:
                raise ExistingPageUnavailableError(
                    "Could not connect to your existing Chrome: no existing browser context is available."
                )

            self._logger.log(ActionType.LAUNCH, "Selecting existing page...")
            self._page = await self._select_existing_page(self._context)
            self._logger.log(ActionType.LAUNCH, f"Selected page URL: {self._page.url}")
            self._page.set_default_timeout(self._config.default_navigation_timeout * 1000)
            self._pages = {
                f"existing-{index}": page
                for index, page in enumerate(self._context.pages)
                if not page.is_closed()
            }
            self._browser_owned = False
            self._external_connection = True
            self._existing_connection = connection
            self._health_monitor.set_components(
                browser=self._browser,
                context=self._context,
                page=self._page,
            )

            self._logger.log(ActionType.LAUNCH, "Validating runtime...")
            self._attachment_diagnostics = await self._validate_runtime(
                stage="attach",
                require_non_blank=False,
            )
            self._attachment_diagnostics.update(
                {
                    "endpoint": connection_details.get("endpoint"),
                    "host": connection_details.get("host", "localhost"),
                    "port": connection_details.get("port"),
                    "profile_directory": connection_details.get(
                        "profile_directory", "Default"
                    ),
                    "user_data_dir": connection_details.get("user_data_dir"),
                    "profile_verified": (
                        connection_details.get("profile_directory", "Default") == "Default"
                        and bool(connection_details.get("user_data_dir"))
                    ),
                    "browser_connected": True,
                    "runtime_state": "AUTOMATION_READY",
                }
            )
            self._set_current_page_metadata(
                self._attachment_diagnostics.get("page_url", ""),
                self._attachment_diagnostics.get("page_title", ""),
            )
            self._logger.log(
                ActionType.LAUNCH,
                "Attached to existing Chrome",
                details={
                    **(connection_details or {}),
                    **self._attachment_diagnostics,
                    "chrome_version": version,
                    "browser": "existing",
                },
                thread_id=threading.get_ident(),
                loop_id=id(asyncio.get_running_loop()),
            )
            return True
        except ExistingChromeConnectionError as error:
            await self._disconnect_external_browser()
            message = str(error)
            if not message.startswith("Stage:"):
                stage = "page" if "page" in message.lower() else "context"
                raise ExistingChromeConnectionError(
                    f"Stage: {stage}\n{message}"
                ) from error
            raise
        except BrowserHealthError as error:
            self._logger.log(
                ActionType.LAUNCH,
                "Existing Chrome attachment rejected by live validation",
                details={
                    "stage": "attach",
                    "thread_id": threading.get_ident(),
                    "loop_id": id(asyncio.get_running_loop()),
                },
                success=False,
                error=str(error),
                thread_id=threading.get_ident(),
                loop_id=id(asyncio.get_running_loop()),
            )
            await self._disconnect_external_browser()
            raise ExistingChromeConnectionError(
                f"Stage: attach\nCould not connect to your existing Chrome: {error}"
            ) from error
        except Exception as error:
            await self._disconnect_external_browser()
            message = str(error).lower()
            if "permission" in message or "denied" in message:
                raise ExistingChromeConnectionError(
                    "Stage: connect\nCould not connect to your existing Chrome: permission denied."
                ) from error
            raise ExistingChromeConnectionError(
                f"Stage: connect\nCould not connect to your existing Chrome: "
                f"connection unavailable ({error})."
            ) from error

    @staticmethod
    def _chrome_major_version(version: str):
        import re

        try:
            match = re.search(r"(?:Chrome/)?(\d+)", str(version))
            return int(match.group(1)) if match else None
        except (TypeError, ValueError):
            return None

    async def _disconnect_external_browser(self):
        """Disconnect Playwright without closing user-owned Chrome."""
        browser = self._browser
        self._browser = None
        self._context = None
        self._page = None
        self._existing_connection = None
        self._external_connection = False
        self._browser_owned = False
        self._attachment_diagnostics = {}
        # Do not call Browser.close() for an externally owned CDP session:
        # Playwright may send Browser.close over CDP, disrupting the user's
        # remote-debugging session.  Stopping Playwright is the disconnect.
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
        self._playwright = None

    async def _launch_dedicated_browser(self, browser_name: str, browser_type) -> bool:
        """Launch the isolated browser owned by Vyom."""
        import subprocess

        port = self._config.remote_debugging_port
        user_data_dir = self._get_user_data_dir(browser_name)
        
        if not user_data_dir:
            raise BrowserLaunchError(f"User data directory not configured for {browser_name}")
        
        # Kill any existing Chrome on this port to avoid conflicts
        self._kill_chrome_on_port(port)
        
        # Launch Chrome with remote debugging
        chrome_args = [
            self._get_chrome_executable(browser_name),
            f"--remote-debugging-port={port}",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-default-apps",
        ]
        
        if self._config.headless:
            chrome_args.append("--headless=new")
        
        # Launch Chrome process
        try:
            self._chrome_process = subprocess.Popen(
                chrome_args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
            
            # Wait for CDP to be available
            if not await self._wait_for_cdp(port, timeout=10):
                raise BrowserLaunchError(f"Chrome did not start CDP on port {port}")
            
            # Connect via CDP
            self._browser = await browser_type.connect_over_cdp(f"http://localhost:{port}")
            self._browser_owned = True
            self._external_connection = False
            
            # Get existing context or create new one
            if self._browser.contexts:
                self._context = self._browser.contexts[0]
            else:
                self._context = await self._browser.new_context(
                    viewport={"width": self._config.viewport_width, "height": self._config.viewport_height},
                    ignore_https_errors=self._config.ignore_https_errors,
                    java_script_enabled=self._config.java_script_enabled,
                )
            
            # Get or create page
            if self._context.pages:
                self._page = self._context.pages[0]
            else:
                self._page = await self._context.new_page()
            
            # Do not expose about:blank
            if self._page.url == "about:blank":
                # Navigate to a generic blank that is not about:blank? No, just keep it, but we enforce navigation later.
                pass
            
            self._page.set_default_timeout(self._config.default_navigation_timeout * 1000)
            
            # Update health monitor
            self._health_monitor.set_components(
                browser=self._browser,
                context=self._context,
                page=self._page,
            )
            
            self._logger.log(ActionType.NAVIGATE, f"Launched persistent {browser_name} with profile: {user_data_dir}")
            return True
            
        except Exception as e:
            if hasattr(self, '_chrome_process') and self._chrome_process:
                self._chrome_process.terminate()
            raise BrowserLaunchError(f"Failed to launch persistent browser: {str(e)}")
    
    def _get_user_data_dir(self, browser_name: str) -> str:
        """Get user data directory for browser."""
        if self._config.browser_mode == BrowserMode.EXISTING:
            raise BrowserLaunchError("EXISTING mode does not use a user data directory.")

        if browser_name == "chrome" and self._config.chrome_user_data:
            return self._config.chrome_user_data
        elif browser_name == "edge" and self._config.edge_user_data:
            return self._config.edge_user_data
        
        # A missing explicit directory must never silently create a second,
        # logged-out Vyom profile.  Existing-auto-connect remains the normal
        # path and discovers the real Chrome directory through LOCALAPPDATA;
        # dedicated mode must opt into a concrete directory explicitly.
        raise BrowserLaunchError(
            f"No real {browser_name} user-data directory is configured for "
            "DEDICATED mode; refusing the legacy .vyom/VyomProfile fallback."
        )
    
    def _get_chrome_executable(self, browser_name: str) -> str:
        """Get Chrome executable path."""
        import os
        from pathlib import Path
        
        if browser_name == "chrome":
            if os.name == 'nt':  # Windows
                paths = [
                    Path(os.environ.get('PROGRAMFILES', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                    Path(os.environ.get('PROGRAMFILES(X86)', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                    Path(os.environ.get('LOCALAPPDATA', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                ]
            elif os.name == 'posix':
                if os.uname().sysname == 'Darwin':  # macOS
                    paths = [Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')]
                else:  # Linux
                    paths = [
                        Path('/usr/bin/google-chrome'),
                        Path('/usr/bin/chromium-browser'),
                        Path('/usr/bin/chromium'),
                    ]
            
            for path in paths:
                if path.exists():
                    return str(path)
        
        return "chrome"  # Fallback to PATH
    
    def _check_cdp_available(self, port: int) -> bool:
        """Check if Chrome DevTools Protocol is available on port."""
        import socket
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('localhost', port))
            sock.close()
            return result == 0
        except Exception:
            return False

    def _select_existing_context(self, browser):
        """Select an existing usable context from a connected browser."""
        contexts = list(getattr(browser, "contexts", []) or [])
        candidates = []
        for index, context in enumerate(contexts):
            try:
                if hasattr(context, "is_closed") and context.is_closed():
                    continue
                pages = list(getattr(context, "pages", []) or [])
                usable_pages = [page for page in pages if self._is_usable_existing_page(page)]
                if usable_pages:
                    candidates.append((context, usable_pages, index))
            except Exception:
                continue
        if not candidates and contexts:
            for index, context in enumerate(contexts):
                if not (hasattr(context, "is_closed") and context.is_closed()):
                    return context
            return None
        if not candidates:
            return None

        def score(candidate):
            context, pages, index = candidate
            page_score = max(self._existing_page_score(page) for page in pages)
            return page_score, -index

        return max(candidates, key=score)[0]

    async def _select_existing_page(self, context):
        """Select an existing usable page without creating a new tab."""
        pages = [page for page in context.pages if not page.is_closed()]
        usable = [page for page in pages if self._is_usable_existing_page(page)]
        if not usable:
            usable = pages
        if not usable:
            raise ExistingPageUnavailableError(
                "Could not connect to your existing Chrome: no usable existing page is available."
            )

        ordered = sorted(
            enumerate(usable),
            key=lambda item: (self._existing_page_score(item[1]), -item[0]),
            reverse=True,
        )
        failures = []
        for _, page in ordered:
            try:
                await self._probe_page(page, stage="page selection", require_non_blank=False)
                return page
            except Exception as error:
                failures.append(str(error))
        raise ExistingPageUnavailableError(
            "Could not connect to your existing Chrome: existing pages are not usable "
            f"({failures[-1] if failures else 'live page probe failed'})."
        )

    def _existing_page_score(self, page) -> int:
        url = (getattr(page, "url", "") or "").lower()
        value = 0
        if self._current_url and url == self._current_url.lower():
            value += 1000
        if self._current_site and self._current_site.lower() in url:
            value += 500
        if not url.startswith(("chrome-extension://", "devtools://")):
            value += 100
        if not url.startswith("about:"):
            value += 10
        return value

    @staticmethod
    def _is_usable_existing_page(page) -> bool:
        try:
            if page.is_closed():
                return False
            url = (page.url or "").lower()
        except Exception:
            return False
        return not url.startswith(("chrome-extension://", "devtools://"))

    async def _probe_page(self, page, stage: str, require_non_blank: bool = False) -> Dict[str, Any]:
        """Run a real Playwright probe against one page on the owning loop."""
        try:
            if page.is_closed():
                raise BrowserHealthError(f"{stage}: selected page is closed")
            url = page.url
            if require_non_blank and (not url or url == "about:blank"):
                raise BrowserHealthError(f"{stage}: selected page has no usable URL ({url!r})")
            if str(url).lower().startswith(("chrome-extension://", "devtools://")):
                raise BrowserHealthError(f"{stage}: selected page URL is an internal extension page ({url})")
            title = await page.title()
            evaluation = await page.evaluate("() => true")
            if evaluation is not True:
                raise BrowserHealthError(f"{stage}: harmless page evaluation returned {evaluation!r}")
            return {
                "page_url": url,
                "page_title": title,
                "evaluation": True,
                "page_alive": True,
            }
        except BrowserHealthError:
            raise
        except Exception as error:
            raise BrowserHealthError(f"{stage}: live page probe failed: {error}") from error

    async def _validate_runtime(self, stage: str, require_non_blank: bool = True) -> Dict[str, Any]:
        """Validate the complete browser/context/page chain used by operations."""
        if self._browser is None:
            raise BrowserHealthError(f"{stage}: browser connection is missing")
        try:
            if hasattr(self._browser, "is_connected") and not self._browser.is_connected():
                raise BrowserHealthError(f"{stage}: browser connection is disconnected")
            if hasattr(self._browser, "is_closed") and self._browser.is_closed():
                raise BrowserHealthError(f"{stage}: browser connection is closed")
            contexts = list(getattr(self._browser, "contexts", []) or [])
            if not contexts:
                raise BrowserHealthError(f"{stage}: no browser context is accessible")
            if self._context is None or self._context not in contexts:
                raise BrowserHealthError(f"{stage}: selected context is not accessible")
            if hasattr(self._context, "is_closed") and self._context.is_closed():
                raise BrowserHealthError(f"{stage}: selected context is closed")
            pages = list(getattr(self._context, "pages", []) or [])
            if not pages:
                raise BrowserHealthError(f"{stage}: selected context has no pages")
            if self._page is None or self._page not in pages:
                raise BrowserHealthError(f"{stage}: selected page is not in the selected context")
            probe = await self._probe_page(self._page, stage, require_non_blank)
            details = {
                "browser_id": id(self._browser),
                "context_id": id(self._context),
                "page_id": id(self._page),
                "context_count": len(contexts),
                "page_count": len(pages),
                "thread_id": threading.get_ident(),
                "loop_id": id(asyncio.get_running_loop()),
                **probe,
            }
            return details
        except BrowserHealthError:
            raise
        except Exception as error:
            raise BrowserHealthError(f"{stage}: browser runtime validation failed: {error}") from error

    def _safe_page_url(self) -> str:
        try:
            return self._page.url if self._page and not self._page.is_closed() else ""
        except Exception:
            return "<unavailable>"
    
    async def _wait_for_cdp(self, port: int, timeout: int = 10) -> bool:
        """Wait for CDP to become available."""
        import asyncio
        start = time.time()
        while time.time() - start < timeout:
            if self._check_cdp_available(port):
                return True
            await asyncio.sleep(0.5)
        return False
    
    def _kill_chrome_on_port(self, port: int):
        """Kill any Chrome process using the specified port."""
        import psutil
        try:
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    if 'chrome' in proc.info['name'].lower() or 'chromium' in proc.info['name'].lower():
                        cmdline = proc.info['cmdline']
                        if cmdline and f"--remote-debugging-port={port}" in ' '.join(cmdline):
                            proc.terminate()
                            proc.wait(timeout=5)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass
    
    async def shutdown(self) -> bool:
        """Run the Revision 6d Phase A/B/C single-flight shutdown coordinator."""
        self._assert_call_context(registers=False)
        self._assert_not_registered_or_holding_exclusion()
        deadline = Deadline.start(float(self._config.shutdown_wait_cap))

        coordinator_running = (
            self._shutdown_task is not None and not self._shutdown_task.done()
        )
        restart_report = bool(
            self._last_report is not None and self._last_report.restart_required
        )
        state = self._state_manager.get_state()
        completed_condition = bool(
            self._last_report is not None
            and self._last_report.complete
            and self._last_report.epoch == self._epoch
            and state is BrowserState.NOT_INITIALIZED
            and not self._closing
            and not coordinator_running
        )

        if coordinator_running:
            report = await self._join_shutdown(deadline)
            return bool(report and report.complete)
        if self._ownership_uncertain or restart_report:
            return False
        if completed_condition:
            return True

        generation = None
        try:
            # Phase A: this entire block is synchronous and contains no await.
            self._phase_a_active = True
            self._shutdown_generation_counter += 1
            loop = asyncio.get_running_loop()
            report = ShutdownReport(
                complete=False,
                in_progress=True,
                restart_required=False,
                epoch=self._epoch,
                generation=self._shutdown_generation_counter,
                reason="owner_cleanup_in_progress",
            )
            generation = ShutdownGeneration(
                generation=self._shutdown_generation_counter,
                report=report,
                future=loop.create_future(),
            )
            self._shutdown_generation = generation
            self._shutdown_done = generation.future
            self._last_report = report

            self._state_manager.try_set_state(
                BrowserState.SHUTDOWN,
                allowed_from={
                    BrowserState.NOT_INITIALIZED,
                    BrowserState.STARTING,
                    BrowserState.READY,
                    BrowserState.BUSY,
                    BrowserState.RECOVERING,
                    BrowserState.FAILED,
                },
                reason="Shutting down",
            )
            self._closing = True
            entries = list(self._work_tasks.values())
            for entry in entries:
                if entry.uncertain:
                    continue
                if entry.task.done():
                    self._poison(
                        "registry_uncertain", entry, "orphan_entry"
                    )
                    continue
                entry.task.cancel()
                entry.cancel_count += 1

            self._recompute_quiescence()
            self._publish_status_snapshot()
            self._shutdown_task = loop.create_task(
                self._coordinator(generation),
                name=f"browser-v3-shutdown-{generation.generation}",
            )
            self._phase_a_active = False
        except BaseException as error:
            self._phase_a_active = False
            self._poison("coordinator_failed", detail=repr(error))
            if generation is not None and not generation.future.done():
                self._complete_shutdown_future(generation, generation.report)
            return False

        report = await self._join_shutdown(deadline)
        return bool(report and report.complete)

    # =========================================
    # QUEUE EXECUTION
    # =========================================
    
    async def _execute_through_queue(
        self,
        action: str,
        func: Callable,
        *args,
        **kwargs
    ) -> Any:
        """Run one dedicated public verb under the single browser exclusion."""
        self._assert_call_context(registers=True)
        budget = BrowserTimeouts.for_verb(action, kwargs, config=self._config)
        deadline = Deadline.start(budget)
        entry = self._register_entry("operation", action)
        try:
            await self._acquire_entry(entry, deadline)
            try:
                task_id = await self._queue.enqueue(action, func, args, kwargs)
            except Exception as error:
                self._log_queue_event("ERROR", action, error=error)
                raise

            self._log_queue_event("ENQUEUE", action, task_id=task_id)
            item = await self._queue.dequeue()
            if item is None:
                error = RuntimeError(f"Failed to execute queued task: {task_id}")
                self._log_queue_event("ERROR", action, task_id=task_id, error=error)
                raise error

            self._log_queue_event("EXECUTE", action, task_id=item.task_id)
            try:
                if action != "shutdown":
                    await self._ensure_healthy_locked()
                if asyncio.iscoroutinefunction(item.func):
                    result = await item.func(*item.args, **item.kwargs)
                else:
                    result = item.func(*item.args, **item.kwargs)
                self._queue.complete_task(success=True)
                self._log_queue_event(
                    "COMPLETE",
                    action,
                    task_id=item.task_id,
                    result_type=type(result).__name__,
                )
                return result
            except BaseException as error:
                try:
                    self._queue.complete_task(success=False)
                except BaseException:
                    pass
                if not isinstance(error, asyncio.CancelledError):
                    self._log_queue_event(
                        "ERROR",
                        action,
                        task_id=item.task_id,
                        error=error,
                    )
                raise
        finally:
            self._finalize(entry)

    def _log_queue_event(self, event, action, task_id=None, result_type=None, error=None):
        """Log queue lifecycle without exposing page content or typed text."""
        details = {
            "event": event,
            "operation": action,
            "task_id": task_id,
            "thread_id": threading.get_ident(),
            "loop_id": id(asyncio.get_running_loop()),
            "queue": self._queue.get_statistics(),
        }
        if result_type:
            details["result_type"] = result_type
        self._logger.log(
            ActionType.QUEUE,
            f"{event} {action}",
            level=LogLevel.ERROR if error else LogLevel.INFO,
            details=details,
            success=error is None,
            error=str(error) if error else None,
        )
        self._publish_status_snapshot()
    
    # =========================================
    # HEALTH CHECKS
    # =========================================
    
    async def ensure_healthy(self) -> bool:
        """Public read-only maintenance call protected by the browser exclusion."""
        self._assert_call_context(registers=True)
        deadline = Deadline.start(
            float(self._config.health_check_timeout) + float(self._config.recovery_timeout)
        )
        entry = self._register_entry("maintenance", "ensure_healthy")
        try:
            await self._acquire_entry(entry, deadline)
            return await self._ensure_healthy_locked()
        finally:
            self._finalize(entry)

    async def _ensure_healthy_locked(self) -> bool:
        """
        Ensure browser is healthy before operation.
        
        For persistent sessions, also checks CDP connection.
        
        Returns:
            True if healthy or recovery succeeded
        """
        if not self._state_manager.is_healthy():
            raise HealthCheckFailed(
                f"Browser health check failed: state is {self._state_manager.get_state().value}"
            )
        
        # Run health check
        health_results = await self._health_monitor.check_all_async()
        
        # A channel attach is validated through the live browser/context/page;
        # do not treat a listening port as proof of a healthy connection.
        if (
            not self._external_connection
            and (self._config.persistent_session or self._config.connect_to_existing)
        ):
            cdp_status = self._health_monitor.check_cdp_connection(self._config.remote_debugging_port)
            health_results["cdp"] = cdp_status
        
        if all(status.healthy for status in health_results.values()):
            self._logger.log(
                ActionType.WAIT,
                "Browser health check passed",
                details={
                    "browser_id": id(self._browser) if self._browser else None,
                    "context_id": id(self._context) if self._context else None,
                    "page_id": id(self._page) if self._page else None,
                    "page_url": self._safe_page_url(),
                    "thread_id": threading.get_ident(),
                    "loop_id": id(asyncio.get_running_loop()),
                },
            )
            return True
        
        # Attempt recovery (async)
        for component, status in health_results.items():
            if not status.healthy:
                try:
                    recovery_result = await self._recovery_manager.recover_from_error(
                        Exception(status.message),
                    )
                    if recovery_result.success:
                        post_recovery = await self._health_monitor.check_all_async()
                        if all(item.healthy for item in post_recovery.values()):
                            self._logger.log(
                                ActionType.RECOVERY,
                                "Browser health recovery passed",
                                details={
                                    "component": component,
                                    "browser_id": id(self._browser) if self._browser else None,
                                    "context_id": id(self._context) if self._context else None,
                                    "page_id": id(self._page) if self._page else None,
                                    "page_url": self._safe_page_url(),
                                    "thread_id": threading.get_ident(),
                                    "loop_id": id(asyncio.get_running_loop()),
                                },
                            )
                            return True
                except Exception:
                    pass
        
        raise HealthCheckFailed("Browser health check failed and recovery unsuccessful")
    
    # =========================================
    # NAVIGATION
    # =========================================
    
    async def navigate(self, url: str) -> bool:
        """
        Navigate to a URL.
        
        Args:
            url: URL to navigate to
            
        Returns:
            True if navigation successful
        """
        return await self._execute_through_queue(
            "navigate",
            self._navigate_impl,
            url,
        )
    
    async def _navigate_impl(self, url: str) -> bool:
        """Internal implementation of navigate."""
        # Check page exists
        if self._page is None:
            raise NavigationTimeoutError("Page not initialized")
        
        await self._ensure_healthy_locked()
        
        # Check for shutdown state
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return False
        
        start_time = time.time()
        
        try:
            self._state_manager.set_state(BrowserState.BUSY, "Navigating")
            
            try:
                await self._page.goto(
                    url,
                    wait_until=self._config.wait_until,
                    timeout=self._config.navigation_timeout * 1000,
                )
            except Exception as goto_err:
                if "Timeout" in str(goto_err) and self._config.wait_until == "networkidle":
                    await self._page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=self._config.navigation_timeout * 1000,
                    )
                else:
                    raise goto_err
            
            actual_url = (self._page.url or "").strip()
            if not actual_url or actual_url == "about:blank":
                raise NavigationTimeoutError(
                    f"Stage: navigate\nNavigation completed without a usable URL for {url}."
                )
            page_title = await self._page.title()
            self._set_current_page_metadata(actual_url, page_title)
            
            duration_ms = (time.time() - start_time) * 1000
            self._metrics.record_navigation(True, duration_ms)
            self._logger.log_navigate(url, True, duration_ms)
            self._logger.log(
                ActionType.NAVIGATE,
                "Navigation completed on selected page",
                details={
                    "browser_id": id(self._browser) if self._browser else None,
                    "context_id": id(self._context) if self._context else None,
                    "page_id": id(self._page) if self._page else None,
                    "page_url": self._safe_page_url(),
                    "thread_id": threading.get_ident(),
                    "loop_id": id(asyncio.get_running_loop()),
                },
            )
            
            self._state_manager.set_state(BrowserState.READY, "Navigation complete")
            return True
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            self._metrics.record_navigation(False, duration_ms)
            self._logger.log_navigate(url, False, duration_ms, str(e))
            self._logger.log(
                ActionType.NAVIGATE,
                "Navigation failed on selected page",
                details={
                    "browser_id": id(self._browser) if self._browser else None,
                    "context_id": id(self._context) if self._context else None,
                    "page_id": id(self._page) if self._page else None,
                    "page_url": self._safe_page_url(),
                    "thread_id": threading.get_ident(),
                    "loop_id": id(asyncio.get_running_loop()),
                },
                success=False,
                error=str(e),
            )
            
            # Attempt recovery (async)
            async def retry_action():
                return await self._navigate_impl(url)
            
            try:
                recovery_result = await self._recovery_manager.recover_from_error(
                    e,
                    retry_action,
                )
            except Exception:
                recovery_result = type('RecoveryResult', (), {'success': False})()
            
            # Only set state if not already shutdown
            if self._state_manager.get_state() != BrowserState.SHUTDOWN:
                self._state_manager.set_state(BrowserState.READY, "Navigation failed")
            
            if recovery_result.success:
                return True
            
            message = str(e)
            if message.startswith("Stage:"):
                raise NavigationTimeoutError(message) from e
            raise NavigationTimeoutError(f"Stage: navigate\nNavigation failed: {message}") from e
    
    async def reload(self) -> bool:
        """Reload current page."""
        return await self._execute_through_queue(
            "reload",
            self._reload_impl,
        )
    
    async def _reload_impl(self) -> bool:
        """Internal implementation of reload."""
        return await self._navigate_impl(self._current_url)
    
    async def go_back(self) -> bool:
        """Go back in history."""
        return await self._execute_through_queue(
            "go_back",
            self._go_back_impl,
        )
    
    async def _go_back_impl(self) -> bool:
        """Internal implementation of go_back."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return False
        try:
            await self._page.go_back()
            self._set_current_page_metadata(self._page.url)
            return True
        except Exception:
            return False
    
    async def go_forward(self) -> bool:
        """Go forward in history."""
        return await self._execute_through_queue(
            "go_forward",
            self._go_forward_impl,
        )
    
    async def _go_forward_impl(self) -> bool:
        """Internal implementation of go_forward."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return False
        try:
            await self._page.go_forward()
            self._set_current_page_metadata(self._page.url)
            return True
        except Exception:
            return False
    
    # =========================================
    # ELEMENT INTERACTIONS
    # =========================================
    
    async def click(self, selector: str, timeout: Optional[int] = None, index: Optional[int] = None, locator_steps=None) -> bool:
        """
        Click an element.
        
        Args:
            selector: Element selector
            timeout: Override timeout
            
        Returns:
            True if click successful
        """
        return await self._execute_through_queue(
            "click",
            self._click_impl,
            selector,
            timeout,
            index,
            locator_steps,
        )
    
    async def _click_impl(self, selector: str, timeout: Optional[int] = None, index: Optional[int] = None, locator_steps=None) -> bool:
        """Internal implementation of click."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return False
        
        timeout = timeout or self._config.click_timeout
        start_time = time.time()
        
        try:
            self._state_manager.set_state(BrowserState.BUSY, "Clicking")
            
            element = await self._wait_for_locator(
                selector, timeout, state="visible", index=index, locator_steps=locator_steps
            )
            
            await element.click(timeout=timeout * 1000)
            
            duration_ms = (time.time() - start_time) * 1000
            self._logger.log_click(selector, True, duration_ms)
            
            self._state_manager.set_state(BrowserState.READY, "Click complete")
            return True
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            self._logger.log_click(selector, False, duration_ms, str(e))
            
            if self._state_manager.get_state() != BrowserState.SHUTDOWN:
                self._state_manager.set_state(BrowserState.READY, "Click failed")
            raise SelectorMissingError(
                f"Stage: click\nElement not found or not clickable: {selector}"
            ) from e
    
    async def type_text(self, selector: str, text: str, timeout: Optional[int] = None, index: Optional[int] = None, locator_steps=None) -> bool:
        """
        Type text into an element.
        
        Args:
            selector: Element selector
            text: Text to type
            timeout: Override timeout
            
        Returns:
            True if typing successful
        """
        return await self._execute_through_queue(
            "type_text",
            self._type_text_impl,
            selector,
            text,
            timeout,
            index,
            locator_steps,
        )
    
    async def _type_text_impl(self, selector: str, text: str, timeout: Optional[int] = None, index: Optional[int] = None, locator_steps=None) -> bool:
        """Internal implementation of type_text."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return False
        
        timeout = timeout or self._config.typing_timeout
        start_time = time.time()
        
        try:
            self._state_manager.set_state(BrowserState.BUSY, "Typing")
            
            element = await self._wait_for_locator(
                selector, timeout, state="visible", index=index, locator_steps=locator_steps
            )
            
            await element.fill(text)
            
            duration_ms = (time.time() - start_time) * 1000
            self._logger.log_type(selector, text, True, duration_ms)
            
            self._state_manager.set_state(BrowserState.READY, "Typing complete")
            return True
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            self._logger.log_type(selector, text, False, duration_ms, str(e))
            
            if self._state_manager.get_state() != BrowserState.SHUTDOWN:
                self._state_manager.set_state(BrowserState.READY, "Typing failed")
            raise TypingFailedError(f"Stage: type\nFailed to type text: {str(e)}") from e
    
    async def get_text(self, selector: str, index: Optional[int] = None, locator_steps=None) -> str:
        """
        Get text content of an element.
        
        Args:
            selector: Element selector
            
        Returns:
            Text content
        """
        return await self._execute_through_queue(
            "get_text",
            self._get_text_impl,
            selector,
            index,
            locator_steps,
        )
    
    async def _get_text_impl(self, selector: str, index: Optional[int] = None, locator_steps=None) -> str:
        """Internal implementation of get_text."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return ""
        
        try:
            element = await self._wait_for_locator(
                selector,
                self._config.element_timeout,
                index=index,
                locator_steps=locator_steps,
            )
            return await element.inner_text()
        except Exception as error:
            raise SelectorMissingError(
                f"Stage: selector\nElement not found: {selector}"
            ) from error
    
    async def get_attribute(self, selector: str, attribute: str, index: Optional[int] = None, locator_steps=None) -> str:
        """
        Get attribute value of an element.
        
        Args:
            selector: Element selector
            attribute: Attribute name
            
        Returns:
            Attribute value
        """
        return await self._execute_through_queue(
            "get_attribute",
            self._get_attribute_impl,
            selector,
            attribute,
            index,
            locator_steps,
        )
    
    async def _get_attribute_impl(self, selector: str, attribute: str, index: Optional[int] = None, locator_steps=None) -> str:
        """Internal implementation of get_attribute."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return ""
        
        try:
            element = await self._wait_for_locator(
                selector,
                self._config.element_timeout,
                index=index,
                locator_steps=locator_steps,
            )
            return await element.get_attribute(attribute)
        except Exception as error:
            raise SelectorMissingError(
                f"Stage: selector\nElement not found: {selector}"
            ) from error

    def _build_locator(self, selector: str, index: Optional[int] = None, locator_steps=None):
        """Build a fresh Playwright Locator on the manager-owned page."""
        if locator_steps:
            first_selector, first_index = locator_steps[0]
            locator = self._page.locator(first_selector)
            if first_index is not None:
                locator = locator.nth(first_index)
            for nested_selector, nested_index in locator_steps[1:]:
                locator = locator.locator(nested_selector)
                if nested_index is not None:
                    locator = locator.nth(nested_index)
            return locator

        locator = self._page.locator(selector)
        return locator.nth(index) if index is not None else locator

    async def _wait_for_locator(self, selector, timeout, state="attached", index=None, locator_steps=None):
        locator = self._build_locator(selector, index=index, locator_steps=locator_steps)
        await locator.wait_for(state=state, timeout=timeout * 1000)
        return locator

    async def count_locator(self, selector: str, index: Optional[int] = None, locator_steps=None) -> int:
        return await self._execute_through_queue(
            "count_locator",
            self._count_locator_impl,
            selector,
            index,
            locator_steps,
        )

    async def _count_locator_impl(self, selector, index=None, locator_steps=None):
        await self._ensure_healthy_locked()
        locator = self._build_locator(selector, index=index, locator_steps=locator_steps)
        return await locator.count()

    async def wait_locator(self, selector: str, state="visible", timeout=None, locator_steps=None) -> bool:
        return await self._execute_through_queue(
            "wait_locator",
            self._wait_locator_impl,
            selector,
            state,
            timeout,
            locator_steps,
        )

    async def _wait_locator_impl(self, selector, state="visible", timeout=None, locator_steps=None):
        await self._ensure_healthy_locked()
        await self._wait_for_locator(
            selector,
            timeout or self._config.element_timeout,
            state=state,
            locator_steps=locator_steps,
        )
        return True

    async def locator_inner_html(self, selector: str, locator_steps=None) -> str:
        return await self._execute_through_queue(
            "inner_html",
            self._locator_inner_html_impl,
            selector,
            locator_steps,
        )

    async def _locator_inner_html_impl(self, selector, locator_steps=None):
        await self._ensure_healthy_locked()
        locator = await self._wait_for_locator(
            selector,
            self._config.element_timeout,
            locator_steps=locator_steps,
        )
        return await locator.evaluate("element => element.innerHTML")
    
    # =========================================
    # KEYBOARD & JAVASCRIPT
    # =========================================

    async def press_key(self, key: str, selector: Optional[str] = None, locator_steps=None) -> bool:
        """
        Press a keyboard key, optionally focused on an element.

        Args:
            key: Key to press (e.g. 'Enter', 'k', 'Escape')
            selector: Optional CSS selector to focus before pressing

        Returns:
            True if successful
        """
        return await self._execute_through_queue(
            "press_key",
            self._press_key_impl,
            key,
            selector,
            locator_steps,
        )

    async def _press_key_impl(self, key: str, selector: Optional[str] = None, locator_steps=None) -> bool:
        """Internal implementation of press_key."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return False
        try:
            if selector:
                element = await self._wait_for_locator(
                    selector,
                    self._config.element_timeout,
                    state="visible",
                    locator_steps=locator_steps,
                )
                await element.press(key)
            else:
                await self._page.keyboard.press(key)
            return True
        except Exception as e:
            self._logger.log(ActionType.CLICK, f"press_key failed: {e}", level="warning")
            raise SelectorMissingError(f"Stage: selector\nPress failed: {e}") from e

    async def execute_javascript(self, script: str, arg=None) -> Any:
        """
        Execute JavaScript on the current page.

        Args:
            script: JavaScript expression or arrow-function string
            arg: Optional argument to pass to the script

        Returns:
            Result of the script
        """
        return await self._execute_through_queue(
            "execute_javascript",
            self._execute_javascript_impl,
            script,
            arg,
        )

    async def take_screenshot(self, path: str) -> str:
        """Capture the selected page on the manager's owning event loop."""
        return await self._execute_through_queue(
            "screenshot",
            self._take_screenshot_impl,
            path,
        )

    async def _take_screenshot_impl(self, path: str) -> str:
        await self._ensure_healthy_locked()
        if not self._page or self._page.is_closed():
            raise BrowserHealthError("screenshot: selected page is closed")
        await self._page.screenshot(path=path, full_page=True)
        return path

    async def page_is_closed(self) -> bool:
        """Live page probe, protected as a read-only maintenance scope."""
        self._assert_call_context(registers=True)
        return await self._run_live_reader(
            "page_is_closed",
            lambda: self._page is None or self._page.is_closed(),
        )

    async def page_content(self) -> str:
        return await self._execute_through_queue("page_content", self._page_content_impl)

    async def _page_content_impl(self) -> str:
        await self._ensure_healthy_locked()
        if not self._page or self._page.is_closed():
            return ""
        return await self._page.content()

    async def page_evaluate(self, expression: str, arg=None):
        return await self.execute_javascript(expression, arg)

    async def page_wait_for_load_state(self, state="load", timeout=None) -> bool:
        return await self._execute_through_queue(
            "wait_page", self._page_wait_for_load_state_impl, state, timeout
        )

    async def _page_wait_for_load_state_impl(self, state="load", timeout=None):
        await self._ensure_healthy_locked()
        if not self._page or self._page.is_closed():
            raise BrowserHealthError("Stage: wait_page\nNo active page is available.")
        options = {} if timeout is None else {"timeout": timeout}
        await self._page.wait_for_load_state(state, **options)
        return True

    async def query_selector(self, selector: str):
        elements = await self.query_selector_all(selector)
        return elements[0] if elements else None

    async def query_selector_all(self, selector: str):
        return await self._execute_through_queue(
            "query_selector_all", self._query_selector_all_impl, selector
        )

    async def _query_selector_all_impl(self, selector):
        await self._ensure_healthy_locked()
        locator = self._page.locator(selector)
        count = await locator.count()
        return [_ManagerElementProxy(self, selector, index) for index in range(count)]

    async def page_url(self) -> str:
        """Live URL probe, protected as a read-only maintenance scope."""
        self._assert_call_context(registers=True)
        return await self._run_live_reader(
            "page_url",
            lambda: "" if self._page is None or self._page.is_closed() else self._page.url,
        )

    async def browser_is_connected(self) -> bool:
        """Live connection probe, protected as a read-only maintenance scope."""
        self._assert_call_context(registers=True)
        def read_connection():
            if not self._browser:
                return False
            if hasattr(self._browser, "is_closed") and self._browser.is_closed():
                return False
            return not hasattr(self._browser, "is_connected") or self._browser.is_connected()
        return await self._run_live_reader("browser_is_connected", read_connection)

    async def capture_runtime_snapshot(self) -> Dict[str, Any]:
        """Capture live runtime evidence under a read-only maintenance scope."""
        self._assert_call_context(registers=True)
        async def capture():
            probe = await self._validate_runtime(
                stage="runtime report",
                require_non_blank=self._is_existing_mode(),
            )
            return {
                **probe,
                "browser_connected": self._browser is not None
                and (not hasattr(self._browser, "is_connected") or self._browser.is_connected()),
                "external_connection": self._external_connection,
                "browser_owned": self._browser_owned,
                "state": self._state_manager.get_state().value,
            }
        return await self._run_live_reader("capture_runtime_snapshot", capture)

    async def _execute_javascript_impl(self, script: str, arg=None) -> Any:
        """Internal implementation of execute_javascript."""
        await self._ensure_healthy_locked()
        if self._state_manager.get_state() == BrowserState.SHUTDOWN:
            return None
        try:
            if arg is not None:
                return await self._page.evaluate(script, arg)
            return await self._page.evaluate(script)
        except Exception as e:
            self._logger.log(ActionType.NAVIGATE, f"execute_javascript failed: {e}", level="warning")
            return None

    def _find_chrome_executable(self) -> Optional[str]:
        """Locate the Chrome executable on disk."""
        import os
        chrome_paths = [
            r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
            r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
            r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
        for path in chrome_paths:
            expanded = os.path.expandvars(path)
            if os.path.isfile(expanded):
                return expanded
        return None

    # =========================================
    # RECOVERY CALLBACKS
    # =========================================
    
    async def _recover_browser(self) -> bool:
        """Recover browser instance."""
        try:
            if self._external_connection:
                self._logger.log(
                    ActionType.RECOVERY,
                    "Rediscovering existing Chrome channel",
                    details={
                        "ownership": "EXTERNAL",
                        "thread_id": threading.get_ident(),
                        "loop_id": id(asyncio.get_running_loop()),
                    },
                )
                try:
                    self._attachment_diagnostics = await self._validate_runtime(
                        stage="recovery health check",
                        require_non_blank=False,
                    )
                    return True
                except Exception:
                    return await self._reconnect_existing_browser()

            if self._browser and not self._browser.is_closed():
                return bool(
                    await self._validate_runtime(
                        stage="recovery health check",
                        require_non_blank=False,
                    )
                )
            
            # Re-launch browser
            self._logger.log(ActionType.RECOVERY, "Attempting to re-launch browser")
            success = await self.initialize()
            if success and self._current_url:
                await self.navigate(self._current_url)
            return success
        except Exception:
            return False
    
    async def _recover_context(self) -> bool:
        """Recover browser context."""
        try:
            if self._external_connection:
                return await self._reconnect_existing_browser()

            if self._context and not self._context.is_closed():
                return bool(
                    await self._validate_runtime(
                        stage="context recovery",
                        require_non_blank=False,
                    )
                )
            
            if self._browser:
                self._context = await self._browser.new_context()
                self._page = await self._context.new_page()
                self._health_monitor.set_components(
                    browser=self._browser,
                    context=self._context,
                    page=self._page,
                )
                await self._validate_runtime(
                    stage="page recovery",
                    require_non_blank=True,
                )
                return True
            return False
        except Exception:
            return False
    
    async def _recover_page(self) -> bool:
        """Recover page instance."""
        try:
            if self._external_connection and self._context:
                self._page = await self._select_existing_page(self._context)
                self._health_monitor.set_components(
                    browser=self._browser,
                    context=self._context,
                    page=self._page,
                )
                self._attachment_diagnostics = await self._validate_runtime(
                    stage="page recovery",
                    require_non_blank=True,
                )
                return True

            if self._page and not self._page.is_closed():
                await self._validate_runtime(
                    stage="page recovery",
                    require_non_blank=False,
                )
                return True
            
            if self._context:
                self._page = await self._context.new_page()
                self._health_monitor.set_components(
                    browser=self._browser,
                    context=self._context,
                    page=self._page,
                )
                
                # Restore URL if we had one
                if self._current_url:
                    # Recovery is normally invoked while the failing browser
                    # operation owns the queue.  Calling public navigate()
                    # here would enqueue behind ourselves and deadlock.
                    await self._page.goto(
                        self._current_url,
                        wait_until=self._config.wait_until,
                        timeout=self._config.navigation_timeout * 1000,
                    )
                    page_title = await self._page.title()
                    self._set_current_page_metadata(self._page.url, page_title)
                await self._validate_runtime(
                    stage="page recovery",
                    require_non_blank=bool(self._current_url),
                )
                
                return True
            return False
        except Exception:
            return False

    async def _reconnect_existing_browser(self) -> bool:
        """Reconnect to external Chrome without launching or creating state."""
        if not self._external_connection:
            return False

        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass

        from playwright.async_api import async_playwright

        self._browser = None
        self._context = None
        self._page = None
        self._pages = {}
        self._playwright = await async_playwright().start()
        return await self._connect_existing_browser(
            "chrome",
            self._playwright.chromium,
        )
    
    def _restore_session(self) -> bool:
        """Restore session data."""
        try:
            if self._session and self._context:
                # Restore cookies
                cookies = self._session.cookies
                for cookie in cookies:
                    self._context.add_cookies([cookie])
                return True
            return False
        except Exception:
            return False
    
    # =========================================
    # PUBLIC API PROPERTIES
    # =========================================
    
    @property
    def current_url(self) -> str:
        """Return the last published URL snapshot."""
        return self._status_snapshot.copy("current_url") or ""

    @property
    def current_title(self) -> str:
        """Return the last published title snapshot."""
        return self._status_snapshot.copy("current_title") or ""

    @property
    def current_site(self) -> str:
        """Return the last published site snapshot."""
        return self._status_snapshot.copy("current_site") or ""
    
    def set_current_site(self, site: str):
        """Synchronously update detached current-site metadata."""
        self._set_current_site(site)

    @property
    def is_ready(self) -> bool:
        """Check if browser is ready."""
        return self._state_manager.is_ready()
    
    @property
    def is_idle(self) -> bool:
        """Check if browser is idle."""
        return self._state_manager.is_idle()
    
    # =========================================
    # PUBLIC PROPERTY ACCESSORS
    # =========================================
    
    @property
    def browser(self):
        """Get browser instance."""
        return self._browser
    
    @property
    def context(self):
        """Get browser context."""
        return self._context
    
    @property
    def page(self):
        """Get a safe page facade; raw Playwright pages stay manager-owned."""
        return _ManagerPageProxy(self)
    
    @property
    def state(self) -> BrowserState:
        """Return a detached state value, not the mutable StateManager."""
        return self._state_manager.get_state()
    
    @property
    def queue(self):
        """Get execution queue."""
        return self._queue
    
    @property
    def recovery(self):
        """Get recovery manager."""
        return self._recovery_manager
    
    @property
    def logger(self):
        """Get logger."""
        return self._logger
    
    @property
    def metrics(self):
        """Get metrics."""
        return self._metrics
    
    @property
    def health_monitor(self):
        """Get health monitor."""
        return self._health_monitor
    
    @property
    def session(self):
        """Get session."""
        return self._session
    
    @property
    def pages(self):
        """Return detached page metadata; never expose live Playwright Page objects."""
        return self._status_snapshot.copy("pages") or []

    @property
    def tabs(self):
        """Return detached tab metadata."""
        return self._status_snapshot.copy("tabs") or []

    # =========================================
    # TAB MANAGEMENT
    # =========================================
    
    async def open_new_tab(self) -> str:
        """
        Open a new tab.
        
        Returns:
            Tab ID
        """
        return await self._execute_through_queue(
            "open_new_tab",
            self._open_new_tab_impl,
        )
    
    async def _open_new_tab_impl(self) -> str:
        """Internal implementation of open_new_tab."""
        if not self._context:
            raise InvalidStateError("Browser context not initialized")
        
        new_page = await self._context.new_page()
        tab_id = str(uuid.uuid4())
        
        if not hasattr(self, '_pages'):
            self._pages = {}
        
        self._pages[tab_id] = new_page
        self._page = new_page  # Set as current page
        
        self._logger.log(ActionType.NAVIGATE, f"Opened new tab: {tab_id}")
        return tab_id
    
    async def close_tab(self, tab_id: str) -> bool:
        """
        Close a tab.
        
        Args:
            tab_id: Tab ID to close
            
        Returns:
            True if closed successfully
        """
        return await self._execute_through_queue(
            "close_tab",
            self._close_tab_impl,
            tab_id,
        )
    
    async def _close_tab_impl(self, tab_id: str) -> bool:
        """Internal implementation of close_tab."""
        if not hasattr(self, '_pages') or tab_id not in self._pages:
            return False
        
        page = self._pages[tab_id]
        if not page.is_closed():
            await page.close()
        
        del self._pages[tab_id]
        
        # Set current page to first available. Closing the last tab is an
        # explicit user action; never create an implicit about:blank tab.
        if self._pages:
            self._page = list(self._pages.values())[0]
        else:
            self._page = None
        
        self._logger.log(ActionType.NAVIGATE, f"Closed tab: {tab_id}")
        return True
    
    async def switch_tab(self, tab_id: str) -> bool:
        """
        Switch to a tab.
        
        Args:
            tab_id: Tab ID to switch to
            
        Returns:
            True if switched successfully
        """
        return await self._execute_through_queue(
            "switch_tab",
            self._switch_tab_impl,
            tab_id,
        )
    
    async def _switch_tab_impl(self, tab_id: str) -> bool:
        """Internal implementation of switch_tab."""
        if not hasattr(self, '_pages') or tab_id not in self._pages:
            return False
        
        self._page = self._pages[tab_id]
        self._logger.log(ActionType.NAVIGATE, f"Switched to tab: {tab_id}")
        return True
    
    # =========================================
    # WINDOW MANAGEMENT
    # =========================================
    
    async def minimize_window(self) -> bool:
        """
        Minimize the browser window.
        
        Returns:
            True if successful
        """
        return await self._execute_through_queue(
            "minimize_window",
            self._minimize_window_impl,
        )
    
    async def _minimize_window_impl(self) -> bool:
        """Internal implementation of minimize_window."""
        if self._is_existing_mode():
            result = await asyncio.to_thread(self._window_manager.minimize_existing)
            self._last_window_result = result
            self._logger.log(
                ActionType.NAVIGATE,
                result.message,
                details=result.to_dict(),
                success=result.success,
                error=None if result.success else result.message,
            )
            return result.success
        try:
            if self._page and hasattr(self._page, 'evaluate'):
                # Use JavaScript to minimize window
                await self._page.evaluate("() => { window.minimize(); }")
                self._logger.log(ActionType.NAVIGATE, "Window minimized")
                return True
            return False
        except Exception as e:
            self._logger.log(ActionType.NAVIGATE, f"Failed to minimize window: {str(e)}", level="warning")
            return False
    
    async def restore_window(self) -> bool:
        """
        Restore (maximize) the browser window.
        
        Returns:
            True if successful
        """
        return await self._execute_through_queue(
            "restore_window",
            self._restore_window_impl,
        )
    
    async def _restore_window_impl(self) -> bool:
        """Internal implementation of restore_window."""
        if self._is_existing_mode():
            result = await asyncio.to_thread(self._window_manager.restore_existing)
            self._last_window_result = result
            self._logger.log(
                ActionType.NAVIGATE,
                result.message,
                details=result.to_dict(),
                success=result.success,
                error=None if result.success else result.message,
            )
            return result.success
        try:
            if self._page and hasattr(self._page, 'evaluate'):
                # Use JavaScript to restore window
                await self._page.evaluate("() => { window.focus(); if (window.restore) window.restore(); }")
                self._logger.log(ActionType.NAVIGATE, "Window restored")
                return True
            return False
        except Exception as e:
            self._logger.log(ActionType.NAVIGATE, f"Failed to restore window: {str(e)}", level="warning")
            return False
    
    # =========================================
    # NAVIGATION HELPERS
    # =========================================
    
    async def refresh_page(self) -> bool:
        """
        Refresh current page.
        
        Returns:
            True if successful
        """
        return await self._execute_through_queue(
            "refresh_page",
            self._refresh_page_impl,
        )
    
    async def _refresh_page_impl(self) -> bool:
        """Internal implementation of refresh_page."""
        if not self._page or self._page.is_closed():
            raise BrowserHealthError("Stage: page\nNo active page is available to refresh.")
        
        await self._page.reload()
        self._logger.log(ActionType.NAVIGATE, "Refreshed page")
        return True
    
    # =========================================
    # METRICS AND STATUS
    # =========================================
    
    def get_status(self) -> Dict[str, Any]:
        """Return a defensive detached status snapshot; safe without a running loop."""
        return self._status_snapshot.copy()

    def get_shutdown_report(self) -> Optional[Dict[str, Any]]:
        """Return a detached copy of the most recently published shutdown report."""
        return self._status_snapshot.copy("shutdown_report")

    def get_metrics(self) -> Dict[str, Any]:
        """Return the last published metrics snapshot."""
        return self._status_snapshot.copy("metrics") or {}

    def get_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return detached log dictionaries from the last published snapshot."""
        logs = self._status_snapshot.copy("logs") or []
        return logs[-max(0, int(limit)):] if limit else []


# Playwright-safe facades used by platform adapters.  They retain selectors,
# never raw Page/Locator objects, and dispatch every operation back through
# BrowserManager's queue.
class _ManagerPageProxy:
    def __init__(self, manager):
        self._manager = manager

    @property
    def url(self):
        return self._manager.current_url

    async def is_closed(self):
        return await self._manager.page_is_closed()

    async def content(self):
        return await self._manager.page_content()

    async def evaluate(self, expression, arg=None):
        return await self._manager.page_evaluate(expression, arg)

    async def wait_for_load_state(self, state="load", timeout=None):
        return await self._manager.page_wait_for_load_state(state, timeout)

    async def query_selector(self, selector):
        return await self._manager.query_selector(selector)

    async def query_selector_all(self, selector):
        return await self._manager.query_selector_all(selector)


class _ManagerElementProxy:
    def __init__(self, manager, selector, index):
        self._manager = manager
        self._selector = selector
        self._index = index

    async def inner_text(self):
        return await self._manager.get_text(self._selector, index=self._index)

    async def get_attribute(self, name):
        return await self._manager.get_attribute(
            self._selector, name, index=self._index
        )


# Global instance
_browser_manager: Optional[BrowserManager] = None


def get_browser_manager(config: Optional[BrowserConfig] = None) -> BrowserManager:
    """Get or create global browser manager instance."""
    global _browser_manager
    if _browser_manager is None:
        _browser_manager = BrowserManager(config)
    return _browser_manager
