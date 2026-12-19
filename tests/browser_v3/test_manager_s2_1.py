"""Deterministic fake-based tests for Browser V3 S2.1 lifecycle wiring."""
import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from browser.v3.config import BrowserConfig
from browser.v3.exceptions import (
    BrowserBusyError,
    BrowserReentrancyError,
    BrowserRestartRequiredError,
    BrowserShutdownIncompleteError,
)
from browser.v3.lifecycle import (
    Deadline,
    ExclusionState,
    ReleaseOutcome,
    ReleaseResult,
    ResourceSnapshot,
    ShutdownGeneration,
    ShutdownReport,
    SnapshotReleaseState,
    run_public_call,
)
from browser.v3.manager import BrowserManager
from browser.v3.state import BrowserState


class FakeQueue:
    """Minimal owner-loop queue; no real Playwright or worker threads."""

    def __init__(self):
        self.item = None
        self.processing = False
        self.completed = 0
        self.failed = 0

    async def enqueue(self, action, func, args=(), kwargs=None, priority=0):
        self.item = SimpleNamespace(
            task_id="fake-task-1",
            action=action,
            func=func,
            args=args,
            kwargs=kwargs or {},
        )
        return self.item.task_id

    async def dequeue(self, timeout=None):
        self.processing = True
        return self.item

    def complete_task(self, success=True):
        self.processing = False
        self.completed += 1
        if not success:
            self.failed += 1

    def get_statistics(self):
        return {
            "queue_length": 0,
            "max_size": 10,
            "is_processing": self.processing,
            "current_task": self.item.action if self.item else None,
            "total_enqueued": 1 if self.item else 0,
            "total_processed": self.completed,
            "total_failed": self.failed,
            "success_rate": 1.0,
            "pending_count": 0,
        }


class FakePage:
    def __init__(self, url="https://example.com"):
        self.url = url
        self.closed = False
        self.reads = 0

    def is_closed(self):
        self.reads += 1
        return self.closed


class TestManagerS21(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.manager = BrowserManager(BrowserConfig(log_actions=False))

    async def _call(self, coroutine):
        return await run_public_call(coroutine)

    async def test_initialize_registers_and_finalizes_legacy_attempt(self):
        manager = self.manager
        manager._initialize_legacy = AsyncMock(return_value=True)
        result = await self._call(manager.initialize())
        self.assertTrue(result)
        manager._initialize_legacy.assert_awaited_once()
        self.assertEqual(manager._epoch, 1)
        self.assertEqual(manager._work_tasks, {})
        self.assertIsNone(manager._exclusion.owner())

    async def test_execute_through_queue_registers_one_owner_and_releases(self):
        manager = self.manager
        manager._queue = FakeQueue()
        manager._ensure_healthy_locked = AsyncMock(return_value=True)

        async def operation(value):
            return value * 2

        result = await self._call(
            manager._execute_through_queue("get_text", operation, 21)
        )
        self.assertEqual(result, 42)
        self.assertEqual(manager._work_tasks, {})
        self.assertIsNone(manager._exclusion.owner())
        self.assertEqual(manager._queue.completed, 1)
        self.assertEqual(manager._queue.failed, 0)

    async def test_concurrent_operation_fails_fast_without_waiting_mode(self):
        manager = self.manager
        manager._queue = FakeQueue()
        manager._ensure_healthy_locked = AsyncMock(return_value=True)
        started = asyncio.Event()
        release = asyncio.Event()

        async def slow_operation():
            started.set()
            await release.wait()
            return True

        first = asyncio.create_task(
            self._call(manager._execute_through_queue("navigate", slow_operation))
        )
        await asyncio.wait_for(started.wait(), timeout=3)
        with self.assertRaises(BrowserBusyError):
            await self._call(
                manager._execute_through_queue("get_text", lambda: "second")
            )
        release.set()
        self.assertTrue(await first)
        self.assertEqual(manager._work_tasks, {})
        self.assertIsNone(manager._exclusion.owner())

    async def test_shutdown_cancels_only_the_registered_operation_and_joins(self):
        manager = self.manager
        manager._queue = FakeQueue()
        manager._ensure_healthy_locked = AsyncMock(return_value=True)
        started = asyncio.Event()

        async def cancellable_operation():
            started.set()
            await asyncio.Event().wait()

        operation = asyncio.create_task(
            self._call(
                manager._execute_through_queue("navigate", cancellable_operation)
            )
        )
        await asyncio.wait_for(started.wait(), timeout=3)
        shutdown = asyncio.create_task(self._call(manager.shutdown()))
        shutdown_result = await asyncio.wait_for(shutdown, timeout=5)
        self.assertTrue(
            shutdown_result,
            f"shutdown report={manager._last_report.to_dict() if manager._last_report else None}; "
            f"warnings={manager._last_report.warnings if manager._last_report else None}",
        )
        with self.assertRaises(BrowserShutdownIncompleteError):
            await asyncio.wait_for(operation, timeout=3)
        await asyncio.sleep(0)
        self.assertTrue(manager._last_report.complete)
        self.assertEqual(manager._state_manager.get_state(), BrowserState.NOT_INITIALIZED)
        self.assertEqual(manager._work_tasks, {})
        self.assertIsNone(manager._exclusion.owner())
        self.assertFalse(manager._phase_a_active)

    async def test_first_shutdown_before_initialization_completes_epoch_zero(self):
        manager = self.manager
        result = await self._call(manager.shutdown())
        self.assertTrue(
            result,
            f"shutdown report={manager._last_report.to_dict() if manager._last_report else None}; "
            f"state={manager._state_manager.get_state().value}; "
            f"warnings={manager._last_report.warnings if manager._last_report else None}",
        )
        self.assertEqual(manager._last_report.epoch, 0)
        self.assertTrue(manager._last_report.complete)
        self.assertEqual(manager._state_manager.get_state(), BrowserState.NOT_INITIALIZED)

    async def test_new_init_epoch_invalidates_previous_completed_shutdown_report(self):
        manager = self.manager
        manager._initialize_legacy = AsyncMock(return_value=True)

        self.assertTrue(await self._call(manager.shutdown()))
        first_generation = manager._shutdown_generation.generation
        self.assertEqual(manager._last_report.epoch, 0)

        self.assertTrue(await self._call(manager.initialize()))
        self.assertEqual(manager._epoch, 1)
        self.assertTrue(await self._call(manager.shutdown()))
        self.assertGreater(manager._shutdown_generation.generation, first_generation)
        self.assertEqual(manager._last_report.epoch, 1)

    async def test_ready_noop_init_does_not_advance_epoch(self):
        manager = self.manager
        manager._state_manager.set_state(BrowserState.STARTING, "test")
        manager._state_manager.set_state(BrowserState.READY, "test")
        manager._initialize_legacy = AsyncMock(return_value=True)

        self.assertTrue(await self._call(manager.initialize()))
        self.assertEqual(manager._epoch, 0)

    async def test_poison_without_coordinator_completes_pending_future(self):
        manager = self.manager
        loop = asyncio.get_running_loop()
        report = ShutdownReport(epoch=0, generation=4)
        generation = ShutdownGeneration(4, report, loop.create_future())
        manager._shutdown_generation = generation
        manager._shutdown_done = generation.future
        manager._phase_a_active = False
        manager._shutdown_task = None

        manager._poison("coordinator_failed", detail="injected Phase A failure")

        self.assertTrue(generation.future.done())
        self.assertTrue(generation.report.restart_required)
        self.assertEqual(generation.report.reason, "coordinator_failed")
        self.assertIs(generation.future.result(), generation.report)

    async def test_poison_during_phase_a_defers_future_completion(self):
        manager = self.manager
        loop = asyncio.get_running_loop()
        generation = ShutdownGeneration(
            5, ShutdownReport(generation=5), loop.create_future()
        )
        manager._shutdown_generation = generation
        manager._shutdown_done = generation.future
        manager._phase_a_active = True
        manager._shutdown_task = None

        manager._poison("coordinator_failed", detail="phase A still active")

        self.assertFalse(generation.future.done())
        self.assertTrue(generation.report.restart_required)
        manager._phase_a_active = False

    async def test_phase_a_exception_poisons_and_completes_precreated_future(self):
        manager = self.manager

        def fail_recompute():
            raise RuntimeError("injected Phase A recompute failure")

        manager._recompute_quiescence = fail_recompute
        result = await self._call(manager.shutdown())

        self.assertFalse(result)
        self.assertIsNotNone(manager._shutdown_generation)
        self.assertTrue(manager._shutdown_generation.future.done())
        self.assertTrue(manager._last_report.restart_required)
        self.assertFalse(manager._phase_a_active)
        self.assertTrue(manager._closing)
        self.assertTrue(manager._ownership_uncertain)

    async def test_shutdown_after_poison_without_generation_starts_nothing(self):
        manager = self.manager
        manager._poison("coordinator_failed")
        generation_count = manager._shutdown_generation_counter

        self.assertFalse(await self._call(manager.shutdown()))
        self.assertEqual(manager._shutdown_generation_counter, generation_count)

    async def test_shutdown_with_zero_owners_completes_from_not_init_ready_and_failed(self):
        for target in (
            BrowserState.NOT_INITIALIZED,
            BrowserState.READY,
            BrowserState.FAILED,
        ):
            with self.subTest(state=target):
                manager = BrowserManager(BrowserConfig(log_actions=False))
                if target is BrowserState.READY:
                    manager._state_manager.set_state(BrowserState.STARTING, "test")
                    manager._state_manager.set_state(BrowserState.READY, "test")
                elif target is BrowserState.FAILED:
                    manager._state_manager.set_state(BrowserState.STARTING, "test")
                    manager._state_manager.set_state(BrowserState.FAILED, "test")

                self.assertTrue(await self._call(manager.shutdown()))
                self.assertTrue(manager._last_report.complete)
                self.assertEqual(manager._state_manager.get_state(), BrowserState.NOT_INITIALIZED)
                self.assertEqual(manager._work_tasks, {})
                self.assertIsNone(manager._exclusion.owner())
                self.assertTrue(manager._shutdown_generation.future.done())

    async def test_ghost_exclusion_owner_poisoned_without_detach_or_release(self):
        manager = self.manager
        manager._config.phase_b_acquire_timeout = 0.01
        ghost = await manager._exclusion.acquire(
            "unregistered-ghost", wait=False, timeout=0
        )
        manager._browser = object()
        manager._context = object()
        manager._page = object()
        manager._playwright = object()

        result = await self._call(manager.shutdown())

        self.assertFalse(result)
        self.assertTrue(manager._shutdown_generation.future.done())
        self.assertTrue(manager._last_report.restart_required)
        self.assertEqual(manager._last_report.reason, "lock_not_acquirable")
        self.assertEqual(manager._state_manager.get_state(), BrowserState.SHUTDOWN)
        self.assertTrue(manager._closing)
        self.assertTrue(manager._ownership_uncertain)
        self.assertIs(manager._exclusion.owner(), ghost)
        self.assertIsNotNone(manager._browser)
        self.assertIsNotNone(manager._context)
        self.assertIsNotNone(manager._page)
        self.assertEqual(manager._quarantine, [])

        # Restore a valid timeout hierarchy before proving the restart gate.
        manager._config.phase_b_acquire_timeout = 5.0
        with self.assertRaises(BrowserRestartRequiredError):
            await self._call(manager.initialize())
        self.assertEqual(
            manager._exclusion.release(ghost),
            ReleaseOutcome.CONFIRMED,
        )

    async def test_stale_quiesced_signal_cannot_skip_registered_owner_cleanup(self):
        manager = self.manager
        entered = asyncio.Event()
        cleanup_entered = asyncio.Event()
        allow_cleanup = asyncio.Event()
        release_called = asyncio.Event()

        async def owner_call():
            manager._assert_call_context(registers=True)
            entry = manager._register_entry("operation", "gated-owner")
            try:
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    cleanup_entered.set()
                    await allow_cleanup.wait()
                    raise
            finally:
                manager._finalize(entry)

        async def observed_release(snapshot):
            release_called.set()
            return ReleaseResult(complete=True)

        manager._release_snapshot = observed_release
        owner = asyncio.create_task(self._call(owner_call()))
        await asyncio.wait_for(entered.wait(), timeout=2)
        manager._quiesced.set()  # stale signal from an earlier generation
        shutdown = asyncio.create_task(self._call(manager.shutdown()))
        await asyncio.wait_for(cleanup_entered.wait(), timeout=2)

        self.assertFalse(manager._quiesced.is_set())
        self.assertFalse(manager._shutdown_generation.future.done())
        self.assertFalse(release_called.is_set())

        allow_cleanup.set()
        with self.assertRaises(BrowserShutdownIncompleteError):
            await asyncio.wait_for(owner, timeout=2)
        self.assertTrue(await asyncio.wait_for(shutdown, timeout=3))
        self.assertTrue(release_called.is_set())
        self.assertEqual(manager._work_tasks, {})
        self.assertTrue(manager._last_report.complete)

    async def test_done_but_registered_owner_is_poisoned_as_orphan(self):
        manager = self.manager

        async def register_orphan():
            manager._assert_call_context(registers=True)
            return manager._register_entry("operation", "orphan")

        entry = await self._call(register_orphan())
        self.assertTrue(entry.task.done())
        self.assertIn(entry.entry_id, manager._work_tasks)

        result = await self._call(manager.shutdown())

        self.assertFalse(result)
        self.assertTrue(entry.uncertain)
        self.assertIn(entry.entry_id, manager._work_tasks)
        self.assertEqual(manager._last_report.reason, "registry_uncertain")
        self.assertTrue(manager._last_report.restart_required)
        self.assertTrue(manager._shutdown_generation.future.done())

    async def test_shutdown_single_flight_joiners_share_one_generation(self):
        manager = self.manager
        started = asyncio.Event()
        finish = asyncio.Event()

        async def delayed_release(snapshot):
            started.set()
            await finish.wait()
            return ReleaseResult(complete=True)

        manager._release_snapshot = delayed_release
        first = asyncio.create_task(self._call(manager.shutdown()))
        try:
            await asyncio.wait_for(started.wait(), timeout=3)
        except TimeoutError:
            self.fail(
                "coordinator did not reach _release_snapshot; "
                f"report={manager._last_report.to_dict() if manager._last_report else None}; "
                f"state={manager._state_manager.get_state().value}; "
                f"closing={manager._closing}; ownership_uncertain={manager._ownership_uncertain}; "
                f"warnings={manager._last_report.warnings if manager._last_report else None}"
            )
        generation = manager._shutdown_generation.generation
        second = asyncio.create_task(self._call(manager.shutdown()))
        await asyncio.sleep(0)
        finish.set()
        self.assertTrue(await asyncio.wait_for(first, timeout=5))
        self.assertTrue(await asyncio.wait_for(second, timeout=5))
        self.assertEqual(manager._shutdown_generation.generation, generation)
        self.assertTrue(manager._last_report.complete)

    async def test_public_ensure_healthy_uses_maintenance_entry(self):
        manager = self.manager
        manager._ensure_healthy_locked = AsyncMock(return_value=True)
        self.assertTrue(await self._call(manager.ensure_healthy()))
        manager._ensure_healthy_locked.assert_awaited_once()
        self.assertEqual(manager._work_tasks, {})
        self.assertIsNone(manager._exclusion.owner())

    async def test_live_reader_uses_maintenance_exclusion(self):
        manager = self.manager
        page = FakePage()
        manager._page = page
        result = await self._call(manager.page_is_closed())
        self.assertFalse(result)
        self.assertGreater(page.reads, 0)
        self.assertEqual(manager._work_tasks, {})
        self.assertIsNone(manager._exclusion.owner())

    async def test_live_reader_wrong_loop_fails_before_touching_page(self):
        manager = self.manager
        page = FakePage()
        manager._page = page
        manager._owner_loop = asyncio.get_running_loop()

        def invoke_from_foreign_loop():
            return asyncio.run(manager.page_is_closed())

        with self.assertRaises(BrowserReentrancyError):
            await asyncio.to_thread(invoke_from_foreign_loop)
        self.assertEqual(page.reads, 0)
        self.assertEqual(manager._work_tasks, {})

    async def test_direct_unmarked_registering_call_is_rejected(self):
        manager = self.manager
        with self.assertRaises(BrowserReentrancyError):
            await manager._execute_through_queue("get_text", lambda: "no")
        self.assertEqual(manager._work_tasks, {})

    async def test_second_registration_by_same_public_task_is_rejected(self):
        manager = self.manager

        async def nested():
            manager._assert_call_context(registers=True)
            entry = manager._register_entry("operation", "outer")
            try:
                with self.assertRaises(BrowserReentrancyError):
                    await manager._execute_through_queue("get_text", lambda: "inner")
            finally:
                manager._finalize(entry)

        await self._call(nested())
        self.assertEqual(manager._work_tasks, {})

    async def test_join_cannot_be_called_from_registered_entry(self):
        manager = self.manager

        async def nested():
            manager._assert_call_context(registers=True)
            entry = manager._register_entry("operation", "outer")
            try:
                with self.assertRaises(BrowserReentrancyError):
                    await manager._join_shutdown(Deadline.start(10))
            finally:
                manager._finalize(entry)

        await self._call(nested())

    async def test_poison_is_sticky_and_refuses_new_registration(self):
        manager = self.manager
        manager._poison("coordinator_failed", detail="injected")
        self.assertTrue(manager._closing)
        self.assertTrue(manager._ownership_uncertain)
        self.assertTrue(manager._last_report.restart_required)

        async def register():
            manager._assert_call_context(registers=True)
            manager._register_entry("operation", "blocked")

        with self.assertRaises(BrowserRestartRequiredError):
            await self._call(register())

    async def test_uncertain_finalization_retains_registry_and_exclusion_owner(self):
        manager = self.manager

        async def register_and_finalize():
            manager._assert_call_context(registers=True)
            entry = manager._register_entry("operation", "injected-release-failure")
            await manager._acquire_entry(entry, Deadline.start(10))
            manager._exclusion.release = lambda token: ReleaseOutcome.UNCERTAIN
            result = manager._finalize(entry)
            return entry, result

        entry, result = await self._call(register_and_finalize())
        self.assertEqual(result, "UNCERTAIN")
        self.assertTrue(entry.uncertain)
        self.assertEqual(entry.phase, "DONE_UNCERTAIN")
        self.assertIn(entry.entry_id, manager._work_tasks)
        self.assertTrue(manager._ownership_uncertain)
        self.assertTrue(manager._exclusion.poisoned)

    async def test_coordinator_finish_is_idempotent_and_releases_token_once(self):
        manager = self.manager
        loop = asyncio.get_running_loop()
        manager._state_manager.set_state(BrowserState.SHUTDOWN, "test shutdown")
        manager._closing = True
        generation = ShutdownGeneration(
            6, ShutdownReport(generation=6), loop.create_future()
        )
        manager._shutdown_generation = generation
        manager._shutdown_done = generation.future
        token = await manager._exclusion.acquire(
            "coordinator-test", wait=False, timeout=0
        )
        release_count = 0
        original_release = manager._exclusion.release

        def counted_release(current_token):
            nonlocal release_count
            release_count += 1
            return original_release(current_token)

        manager._exclusion.release = counted_release
        outcome = ReleaseResult(complete=True)
        first = manager._coordinator_finish(generation, token, None, outcome, None)
        second = manager._coordinator_finish(generation, token, None, outcome, None)

        self.assertIs(first, second)
        self.assertEqual(release_count, 1)
        self.assertTrue(first.complete)
        self.assertTrue(generation.future.done())
        self.assertFalse(manager._closing)

    async def test_emergency_finish_quarantines_snapshot_and_completes_future(self):
        manager = self.manager
        loop = asyncio.get_running_loop()
        report = ShutdownReport(epoch=0, generation=1)
        generation = ShutdownGeneration(1, report, loop.create_future())
        manager._shutdown_generation = generation
        manager._shutdown_done = generation.future
        snapshot = ResourceSnapshot(owned=True, identity=(123, 1.0))

        manager._emergency_coordinator_finish(
            generation, snapshot, RuntimeError("injected finish failure")
        )
        self.assertTrue(generation.future.done())
        self.assertTrue(report.restart_required)
        self.assertFalse(report.complete)
        self.assertTrue(manager._closing)
        self.assertTrue(manager._ownership_uncertain)
        self.assertTrue(any(item is snapshot for item in manager._quarantine))
        self.assertEqual(report.reason, "coordinator_finish_failed_restart_required")

    async def test_force_completion_uses_no_state_or_exclusion_helpers(self):
        manager = self.manager
        loop = asyncio.get_running_loop()
        generation = ShutdownGeneration(
            2, ShutdownReport(generation=2), loop.create_future()
        )
        manager._shutdown_generation = generation
        manager._state_manager.try_set_state = lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("state helper must not be called")
        )
        manager._exclusion.mark_poisoned = lambda: (_ for _ in ()).throw(
            AssertionError("exclusion helper must not be called")
        )

        manager._force_complete_restart_required(generation)
        self.assertTrue(generation.future.done())
        self.assertTrue(generation.report.restart_required)
        self.assertTrue(manager._closing)
        self.assertTrue(manager._ownership_uncertain)


class TestManagerDetachedStatus(unittest.TestCase):
    def setUp(self):
        self.manager = BrowserManager(BrowserConfig(log_actions=False))

    def test_state_property_is_a_detached_enum_not_mutable_manager(self):
        self.assertIsInstance(self.manager.state, BrowserState)
        self.assertFalse(hasattr(self.manager.state, "set_state"))
        self.assertEqual(self.manager.state, BrowserState.NOT_INITIALIZED)

    def test_shutdown_report_getter_returns_defensive_snapshot(self):
        self.manager._last_report = ShutdownReport(
            complete=False, in_progress=True, epoch=2, generation=7
        )
        self.manager._publish_status_snapshot()
        report = self.manager.get_shutdown_report()
        self.assertEqual(report["generation"], 7)
        report["generation"] = 99
        self.assertEqual(self.manager.get_shutdown_report()["generation"], 7)

    def test_status_getters_work_without_a_running_loop_on_foreign_thread(self):
        self.manager._set_current_page_metadata("https://example.com", "Example")
        self.manager.set_current_site("Example site")
        values = []
        errors = []

        def read():
            try:
                values.append(self.manager.get_status())
                values.append(self.manager.current_url)
                values.append(self.manager.current_title)
                values.append(self.manager.current_site)
                values.append(self.manager.get_metrics())
                values.append(self.manager.get_logs())
            except BaseException as error:
                errors.append(error)

        thread = threading.Thread(target=read)
        thread.start()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(values[1], "https://example.com")
        self.assertEqual(values[2], "Example")
        self.assertEqual(values[3], "Example site")

    def test_get_status_does_not_read_queue_or_logger_from_caller_thread(self):
        self.manager._publish_status_snapshot()
        self.manager._queue.get_statistics = lambda: (_ for _ in ()).throw(
            AssertionError("queue must not be read by synchronous getter")
        )
        self.manager._logger.get_recent = lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("logger must not be read by synchronous getter")
        )
        result = self.manager.get_status()
        self.assertIn("queue", result)
        self.assertIn("logs", result)

    def test_set_current_site_publishes_atomically_from_foreign_thread(self):
        thread = threading.Thread(
            target=self.manager.set_current_site,
            args=("cross-thread site",),
        )
        thread.start()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.manager.current_site, "cross-thread site")
        self.assertEqual(
            self.manager.get_status()["current_site"],
            "cross-thread site",
        )

    def test_pages_and_tabs_are_detached_metadata(self):
        page = FakePage("https://tab.example")
        self.manager._page = page
        self.manager._pages = {"tab-1": page}
        self.manager._publish_status_snapshot()
        pages = self.manager.pages
        tabs = self.manager.tabs
        self.assertEqual(pages[0]["tab_id"], "tab-1")
        self.assertTrue(pages[0]["is_active"])
        self.assertEqual(tabs[0]["url"], "https://tab.example")
        self.assertIsNot(pages[0], page)
        pages[0]["url"] = "mutated"
        self.assertEqual(self.manager.pages[0]["url"], "https://tab.example")


if __name__ == "__main__":
    unittest.main()
