"""S2.1 synchronous proxy owner-loop reentrancy contract."""
import asyncio
import unittest
from unittest.mock import patch

from browser.v3.exceptions import BrowserReentrancyError
from browser.v3 import sync_proxy


class TestSyncProxyOwnerLoop(unittest.IsolatedAsyncioTestCase):
    async def test_sync_proxy_fails_fast_and_closes_coro_on_owner_loop(self):
        coroutine = asyncio.sleep(0)
        with patch.object(
            sync_proxy,
            "_get_background_loop",
            return_value=asyncio.get_running_loop(),
        ):
            with self.assertRaisesRegex(
                BrowserReentrancyError,
                "owner event loop",
            ):
                sync_proxy._run_async(coroutine)

        self.assertIsNone(coroutine.cr_frame)


if __name__ == "__main__":
    unittest.main()
