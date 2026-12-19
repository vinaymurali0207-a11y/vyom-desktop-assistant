"""S2.1 synchronous proxy owner-loop reentrancy contract."""
import asyncio
import unittest
from unittest.mock import patch

from browser.v3.exceptions import BrowserReentrancyError
from browser.v3 import sync_proxy


class TestSyncPageMetadata(unittest.TestCase):
    def test_page_url_uses_detached_snapshot_not_live_reader(self):
        class ManagerStub:
            current_url = "https://snapshot.example"

            async def page_url(self):
                raise AssertionError("sync page.url must not probe Playwright")

        page = sync_proxy._PageProxy(ManagerStub())
        self.assertEqual(page.url, "https://snapshot.example")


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
