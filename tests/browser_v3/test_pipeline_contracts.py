import asyncio
import unittest
from unittest.mock import AsyncMock

from browser.v3.config import BrowserConfig, BrowserMode
from browser.v3.exceptions import BrowserLaunchError
from browser.v3.manager import BrowserManager
from browser.v3.recovery_manager import BrowserRecoveryManager
from core.action_executor import _user_facing_failure


class BrowserPipelineContractTests(unittest.TestCase):
    def test_queue_records_complete_lifecycle(self):
        manager = BrowserManager(BrowserConfig(log_actions=False))
        manager.ensure_healthy = AsyncMock(return_value=True)

        async def operation():
            return {"success": True}

        result = asyncio.run(manager._execute_through_queue("contract_test", operation))

        self.assertEqual(result, {"success": True})
        queue_events = [
            entry.to_dict()
            for entry in manager.logger.get_recent(10)
            if entry.action.value == "queue"
        ]
        self.assertEqual(
            [entry["details"]["event"] for entry in queue_events],
            ["ENQUEUE", "EXECUTE", "COMPLETE"],
        )
        self.assertEqual(queue_events[-1]["details"]["result_type"], "dict")

    def test_dedicated_mode_refuses_legacy_temporary_profile(self):
        manager = BrowserManager(
            BrowserConfig(
                browser_mode=BrowserMode.DEDICATED,
                log_actions=False,
            )
        )

        with self.assertRaisesRegex(BrowserLaunchError, r"VyomProfile"):
            manager._get_user_data_dir("chrome")

    def test_stage_aware_browser_error_is_not_masked(self):
        message = "Stage: cdp\nChrome is visible, but CDP is unavailable."
        self.assertEqual(_user_facing_failure("open_browser", message), message)

    def test_recovery_classifies_and_runs_async_callback(self):
        recovery = BrowserRecoveryManager()
        calls = []

        async def recover_browser():
            calls.append("browser")
            return True

        recovery.set_recovery_callbacks(recover_browser=recover_browser)
        result = asyncio.run(recovery.recover_from_error(Exception("Browser closed")))

        self.assertTrue(result.success)
        self.assertEqual(result.component, "browser")
        self.assertEqual(calls, ["browser"])


if __name__ == "__main__":
    unittest.main()
