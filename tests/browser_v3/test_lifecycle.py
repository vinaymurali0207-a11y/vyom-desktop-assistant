"""S1 tests for additive Browser V3 lifecycle primitives."""
import asyncio
import math
import threading
import unittest

from browser.v3.exceptions import (
    BrowserBusyError,
    BrowserConfigError,
    BrowserReentrancyError,
    BrowserRestartRequiredError,
    BrowserShutdownIncompleteError,
    CleanupChildCancelledError,
    OperationTimeoutError,
    QueueTimeoutError,
)
from browser.v3.lifecycle import (
    BrowserTimeouts,
    Deadline,
    DriverExit,
    Exclusion,
    ExclusionToken,
    OperationContext,
    ReleaseOutcome,
    ReleaseResult,
    ResourceSnapshot,
    ShutdownReport,
    SnapshotReleaseState,
    StatusSnapshot,
    _WorkEntry,
    bounded,
    public_call_marker_matches_current_task,
    run_public_call,
)


class TestDeadline(unittest.TestCase):
    def test_uses_one_absolute_monotonic_deadline(self):
        now = [100.0]
        deadline = Deadline.start(10.0, clock=lambda: now[0])
        self.assertEqual(deadline.remaining, 10.0)
        self.assertEqual(deadline.sub(3.0), 3.0)
        now[0] += 8.75
        self.assertAlmostEqual(deadline.remaining, 1.25)
        self.assertAlmostEqual(deadline.sub(), 1.25)
        now[0] += 1.0
        with self.assertRaises(OperationTimeoutError):
            deadline.sub(stage="browser action")

    def test_deadline_rejects_invalid_budgets(self):
        for value in (-1, math.inf, math.nan, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Deadline.start(value)

    def test_cleanup_budget_preserves_floor(self):
        now = [0.0]
        deadline = Deadline.start(2.0, clock=lambda: now[0])
        now[0] = 2.0
        self.assertEqual(deadline.cleanup_budget(5.0), 5.0)


class TestOperationContext(unittest.TestCase):
    def test_retry_budget_is_per_operation(self):
        context = OperationContext("navigate", Deadline.start(30), max_retries=1)
        self.assertTrue(context.can_retry())
        self.assertEqual(context.record_failure_recovery(), 1)
        self.assertEqual(context.attempt, 2)
        self.assertFalse(context.can_retry())
        with self.assertRaises(OperationTimeoutError):
            context.record_failure_recovery()


class TestBounded(unittest.IsolatedAsyncioTestCase):
    async def test_returns_completed_result(self):
        self.assertEqual(await bounded(asyncio.sleep(0, result=42), 1), 42)

    async def test_timeout_cancels_child(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def child():
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise

        with self.assertRaises(TimeoutError):
            await bounded(child(), 0.01, cancel_grace=0.2)
        self.assertTrue(started.is_set())
        self.assertTrue(cancelled.is_set())

    async def test_result_completed_during_cancel_grace_is_not_lost(self):
        started = asyncio.Event()

        async def child():
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return "completed during grace"

        result = await bounded(child(), 0.01, cancel_grace=0.2)
        self.assertTrue(started.is_set())
        self.assertEqual(result, "completed during grace")

    async def test_exception_completed_during_cancel_grace_propagates(self):
        async def child():
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise RuntimeError("cleanup raced timeout")

        with self.assertRaisesRegex(RuntimeError, "cleanup raced timeout"):
            await bounded(child(), 0.01, cancel_grace=0.2)

    async def test_caller_cancellation_wins(self):
        started = asyncio.Event()
        child_cancelled = asyncio.Event()

        async def child():
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                child_cancelled.set()
                raise

        owner = asyncio.create_task(bounded(child(), 60, cancel_grace=0.2))
        await started.wait()
        owner.cancel()
        with self.assertLogs("browser.v3.lifecycle", level="WARNING") as captured:
            with self.assertRaises(asyncio.CancelledError):
                await owner
        self.assertTrue(child_cancelled.is_set())
        self.assertTrue(any("bounded_discarded_result" in line for line in captured.output))

    async def test_caller_cancellation_wins_even_if_child_finishes_during_grace(self):
        started = asyncio.Event()

        async def child():
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return "discarded side effect result"

        owner = asyncio.create_task(bounded(child(), 60, cancel_grace=0.2))
        await started.wait()
        owner.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await owner


class TestExclusion(unittest.IsolatedAsyncioTestCase):
    async def test_immediate_acquire_and_release(self):
        exclusion = Exclusion()
        token = await exclusion.acquire("owner", wait=False, timeout=0)
        self.assertIs(exclusion.owner(), token)
        self.assertEqual(exclusion.release(token), ReleaseOutcome.CONFIRMED)
        self.assertIsNone(exclusion.owner())
        self.assertEqual(exclusion.release(token), ReleaseOutcome.CONFIRMED_NOT_HELD)

    async def test_fail_fast_when_held_or_waiters_exist(self):
        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        with self.assertRaises(BrowserBusyError):
            await exclusion.acquire("second", wait=False, timeout=0)
        exclusion.release(owner)

    async def test_same_owner_reentrancy_is_rejected(self):
        exclusion = Exclusion()
        token = await exclusion.acquire("same", wait=False, timeout=0)
        with self.assertRaises(BrowserReentrancyError):
            await exclusion.acquire("same", wait=True, timeout=1)
        exclusion.release(token)

    async def test_fifo_handoff(self):
        exclusion = Exclusion()
        first = await exclusion.acquire("first", wait=False, timeout=0)
        order = []

        async def waiter(name):
            token = await exclusion.acquire(name, wait=True, timeout=1)
            order.append(name)
            await asyncio.sleep(0)
            return token

        second_task = asyncio.create_task(waiter("second"))
        await asyncio.sleep(0)
        third_task = asyncio.create_task(waiter("third"))
        await asyncio.sleep(0)
        self.assertEqual(exclusion.waiting_count(), 2)
        exclusion.release(first)
        second = await second_task
        self.assertEqual(exclusion.owner(), second)
        exclusion.release(second)
        third = await third_task
        self.assertEqual(order, ["second", "third"])
        self.assertEqual(exclusion.owner(), third)
        exclusion.release(third)

    async def test_wait_timeout_removes_waiter(self):
        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        with self.assertRaises(QueueTimeoutError):
            await exclusion.acquire("waiter", wait=True, timeout=0.01)
        self.assertEqual(exclusion.waiting_count(), 0)
        exclusion.release(owner)

    async def test_grant_at_timeout_boundary_is_not_lost(self):
        from unittest.mock import patch

        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        original_wait = asyncio.wait
        released = False

        async def wait_then_grant(futures, *, timeout=None, return_when=asyncio.ALL_COMPLETED):
            nonlocal released
            done, pending = await original_wait(
                futures, timeout=timeout, return_when=return_when
            )
            if not released and timeout is not None and not done:
                released = True
                exclusion.release(owner)
            return done, pending

        with patch("asyncio.wait", new=wait_then_grant):
            granted = await exclusion.acquire("waiter", wait=True, timeout=0.01)
        self.assertTrue(released)
        self.assertEqual(granted.owner_id, "waiter")
        self.assertIs(exclusion.owner(), granted)
        exclusion.release(granted)

    async def test_wait_cancellation_removes_waiter(self):
        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        waiter = asyncio.create_task(exclusion.acquire("waiter", wait=True, timeout=60))
        await asyncio.sleep(0)
        waiter.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiter
        self.assertEqual(exclusion.waiting_count(), 0)
        self.assertIs(exclusion.owner(), owner)
        exclusion.release(owner)

    async def test_cancel_racing_with_grant_returns_ownership(self):
        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        waiter = asyncio.create_task(exclusion.acquire("waiter", wait=True, timeout=60))
        await asyncio.sleep(0)
        exclusion.release(owner)  # grants to waiter, but it has not resumed yet
        waiter.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiter
        self.assertIsNone(exclusion.owner())
        self.assertEqual(exclusion.waiting_count(), 0)

    async def test_poison_fails_waiters_and_rejects_new_acquires(self):
        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        waiter = asyncio.create_task(exclusion.acquire("waiter", wait=True, timeout=60))
        await asyncio.sleep(0)
        exclusion.mark_poisoned()
        with self.assertRaises(BrowserRestartRequiredError):
            await waiter
        with self.assertRaises(BrowserRestartRequiredError):
            await exclusion.acquire("late", wait=True, timeout=1)
        self.assertEqual(exclusion.release(owner), ReleaseOutcome.CONFIRMED)
        self.assertIsNone(exclusion.owner())

    async def test_invalid_release_poisons_without_releasing_actual_owner(self):
        exclusion = Exclusion()
        owner = await exclusion.acquire("owner", wait=False, timeout=0)
        outcome = exclusion.release(ExclusionToken("not-owner", 999))
        self.assertEqual(outcome, ReleaseOutcome.UNCERTAIN)
        self.assertTrue(exclusion.poisoned)
        self.assertIs(exclusion.owner(), owner)

    async def test_wrong_event_loop_is_rejected(self):
        exclusion = Exclusion()
        await exclusion.acquire("owner", wait=False, timeout=0)

        def foreign_loop_call():
            async def attempt():
                await exclusion.acquire("foreign", wait=False, timeout=0)
            return asyncio.run(attempt())

        with self.assertRaises(BrowserReentrancyError):
            await asyncio.to_thread(foreign_loop_call)


class TestDedicatedPublicCall(unittest.IsolatedAsyncioTestCase):
    async def test_call_runs_in_marked_child_task(self):
        async def public_method():
            self.assertTrue(public_call_marker_matches_current_task())
            return 7
        self.assertEqual(await run_public_call(public_method()), 7)

    async def test_child_shutdown_cancellation_maps_to_typed_error(self):
        started = asyncio.Event()

        async def public_method():
            started.set()
            await asyncio.Event().wait()

        owner = asyncio.create_task(run_public_call(public_method()))
        await started.wait()
        children = [task for task in asyncio.all_tasks() if task is not owner and task.get_name() == "browser-v3-public-call"]
        self.assertEqual(len(children), 1)
        children[0].cancel()
        with self.assertRaises(BrowserShutdownIncompleteError):
            await owner

    async def test_parent_cancellation_is_not_remapped(self):
        started = asyncio.Event()

        async def public_method():
            started.set()
            await asyncio.Event().wait()

        owner = asyncio.create_task(run_public_call(public_method()))
        await started.wait()
        owner.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await owner


class TestDetachedSnapshots(unittest.TestCase):
    def test_snapshot_is_deeply_detached_and_defensive(self):
        source = {"state": "ready", "nested": {"items": [1, 2]}}
        snapshot = StatusSnapshot(source)
        source["nested"]["items"].append(3)
        first = snapshot.copy()
        self.assertEqual(first["nested"]["items"], [1, 2])
        first["nested"]["items"].append(4)
        self.assertEqual(snapshot.copy("nested")["items"], [1, 2])

    def test_snapshot_revision_and_timestamp_advance(self):
        snapshot = StatusSnapshot({"state": "initial"})
        first_revision = snapshot.revision
        first_time = snapshot.captured_at
        second_revision = snapshot.publish({"state": "ready"})
        self.assertEqual(second_revision, first_revision + 1)
        self.assertGreaterEqual(snapshot.revision, 2)
        self.assertIsNotNone(first_time)
        self.assertIsNotNone(snapshot.captured_at)
        self.assertEqual(snapshot.copy()["snapshot_revision"], 2)

    def test_snapshot_rejects_live_and_non_plain_objects(self):
        snapshot = StatusSnapshot()
        loop = asyncio.new_event_loop()
        future = loop.create_future()
        try:
            with self.assertRaises(TypeError):
                snapshot.publish({"task": future})
        finally:
            future.cancel()
            loop.close()

    def test_snapshot_can_be_read_from_foreign_thread_without_event_loop(self):
        snapshot = StatusSnapshot({"state": "ready", "pages": [{"url": "https://example.com"}]})
        values = []
        errors = []

        def reader():
            try:
                values.append(snapshot.copy())
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=reader)
        thread.start()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors)
        self.assertEqual(values[0]["state"], "ready")


class TestLifecycleDataContracts(unittest.TestCase):
    def test_release_result_cannot_claim_complete_with_unverified_driver(self):
        with self.assertRaises(ValueError):
            ReleaseResult(complete=True, driver_exit=DriverExit.UNVERIFIED)
        result = ReleaseResult(complete=True)
        self.assertTrue(result.complete)

    def test_resource_snapshot_is_detached_resource_holder(self):
        snapshot = ResourceSnapshot(owned=False, identity=(123, 10.5))
        self.assertFalse(snapshot.owned)
        self.assertEqual(snapshot.identity, (123, 10.5))
        self.assertIsInstance(snapshot.detached_at.isoformat(), str)
        self.assertEqual(SnapshotReleaseState.NOT_DETACHED.value, "not_detached")

    def test_shutdown_report_restart_reason_is_sticky(self):
        report = ShutdownReport(reason="operation_not_stopped")
        report.add_reason("coordinator_failed", restart_required=True)
        report.add_reason("later_progress")
        self.assertTrue(report.restart_required)
        self.assertFalse(report.in_progress)
        self.assertEqual(report.reason, "coordinator_failed")
        self.assertIn("later_progress", report.additional_reasons)
        self.assertEqual(report.to_dict()["driver_exit"], "not_applicable")


class TestBrowserTimeouts(unittest.TestCase):
    def test_timeout_derivations_match_revision_6d_defaults(self):
        from browser.v3.config import BrowserConfig
        config = BrowserConfig()
        derived = config.validate_timeouts()
        self.assertEqual(derived["effective_lock_wait"], 0)
        self.assertEqual(derived["init_request"], 80)
        self.assertEqual(derived["init_proxy"], 85)
        self.assertEqual(derived["shutdown_wait"], 50)
        self.assertEqual(derived["close_browser_proxy"], 55)
        self.assertEqual(BrowserTimeouts.for_verb("navigate", config=config), 140)
        self.assertEqual(BrowserTimeouts.for_verb("click", config=config), 100)
        self.assertEqual(BrowserTimeouts.for_verb("page_wait_for_load_state", config=config), 110)
        self.assertEqual(BrowserTimeouts.for_init(config=config), 80)
        self.assertEqual(BrowserTimeouts.proxy_for_init(config=config), 85)

        self.assertEqual(BrowserTimeouts.attempt_for_verb("navigate", config=config), 35)
        self.assertEqual(BrowserTimeouts.attempt_for_verb("click", config=config), 15)
        self.assertEqual(BrowserTimeouts.attempt_for_verb("wait_page", config=config), 20)

    def test_waiting_mode_adds_only_configured_lock_wait(self):
        from browser.v3.config import BrowserConfig
        config = BrowserConfig(exclusion_waiting=True)
        self.assertEqual(config.validate_timeouts()["effective_lock_wait"], 30)
        self.assertEqual(BrowserTimeouts.for_verb("navigate", config=config), 170)

    def test_invalid_timeout_hierarchy_is_rejected(self):
        from browser.v3.config import BrowserConfig
        with self.assertRaises(BrowserConfigError):
            BrowserConfig(proxy_margin=2).validate_timeouts()
        with self.assertRaises(BrowserConfigError):
            BrowserConfig(driver_exit_hard_cap=10).validate_timeouts()
        with self.assertRaises(BrowserConfigError):
            BrowserConfig(exclusion_waiting=True, lock_wait_cap=0).validate_timeouts()

    def test_unknown_action_fails_closed(self):
        with self.assertRaises(ValueError):
            BrowserTimeouts.for_verb("mystery_action")


if __name__ == "__main__":
    unittest.main()
