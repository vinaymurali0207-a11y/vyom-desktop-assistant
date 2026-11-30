import io
import contextlib
import unittest
import asyncio
import threading
from browser.v3.manager import BrowserManager, get_browser_manager
from browser.v3.config import BrowserConfig, BrowserMode
import browser.v3.manager as browser_manager_module

class RuntimeAuditTests(unittest.TestCase):
    def test_browser_manager_emits_runtime_banner_on_creation(self):
        browser_manager_module._browser_manager = None
        config = BrowserConfig(browser_mode=BrowserMode.DEDICATED, headless=True, log_actions=False)
        stream = io.StringIO()

        with contextlib.redirect_stdout(stream):
            manager = get_browser_manager(config)

        output = stream.getvalue()
        self.assertIn("Browser Runtime", output)
        self.assertIn("Implementation : Browser V3", output)
        self.assertIn("Mode : DEDICATED", output)
        self.assertIn("Singleton : True", output)
        self.assertIs(manager, get_browser_manager(config))

    def test_browser_manager_singleton_is_reused(self):
        browser_manager_module._browser_manager = None
        config = BrowserConfig(browser_mode=BrowserMode.DEDICATED, headless=True, log_actions=False)
        manager_a = get_browser_manager(config)
        manager_b = get_browser_manager(config)
        self.assertIs(manager_a, manager_b)

    def test_controller_raises_in_production(self):
        import os
        from browser.controller import BrowserController

        os.environ.pop("VYOM_ALLOW_V2_BROWSER", None)
        with self.assertRaises(RuntimeError):
            BrowserController()
