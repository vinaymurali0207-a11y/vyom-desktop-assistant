import asyncio
import threading
import unittest
from unittest.mock import AsyncMock, patch

import router
from browser.v3.config import BrowserConfig
from browser.v3.manager import BrowserManager
from browser.v3.sync_proxy import _get_background_loop, _run_async, browser_proxy
from browser.v3.window_manager import ChromeWindowInfo


class _ThreadSensitiveUser32:
    """Small Win32 double that models the observed thread-sensitive focus."""

    def __init__(self, activation_thread_id):
        self.activation_thread_id = activation_thread_id
        self.foreground = 111
        self.calls = []

    def IsWindow(self, hwnd):
        return int(hwnd) == 722028

    def GetWindowThreadProcessId(self, hwnd, pid_pointer):
        if pid_pointer is not None:
            pid_pointer._obj.value = 13524
        return 77

    def GetAncestor(self, hwnd, _kind):
        return hwnd

    def GetWindow(self, _hwnd, _kind):
        return 0

    def GetClassNameW(self, _hwnd, buffer, _length):
        buffer.value = "Chrome_WidgetWin_1"
        return len(buffer.value)

    def GetWindowTextLengthW(self, _hwnd):
        return len("Google Chrome")

    def GetWindowTextW(self, _hwnd, buffer, _length):
        buffer.value = "Google Chrome"
        return len(buffer.value)

    def IsWindowVisible(self, _hwnd):
        return True

    def IsIconic(self, _hwnd):
        return False

    def IsZoomed(self, _hwnd):
        return False

    def GetForegroundWindow(self):
        return self.foreground

    def GetWindowRect(self, _hwnd, rect_pointer):
        rect = rect_pointer._obj
        rect.left, rect.top, rect.right, rect.bottom = 10, 20, 1010, 820
        return True

    def GetThreadDesktop(self, _thread_id):
        return 1

    def GetProcessWindowStation(self):
        return 2

    def GetUserObjectInformationW(self, handle, _kind, buffer, _length, _required):
        buffer.value = "Default" if handle == 1 else "WinSta0"
        return True

    def ShowWindow(self, hwnd, command):
        self.calls.append(("ShowWindow", int(hwnd), command, threading.get_ident()))
        return False

    def BringWindowToTop(self, hwnd):
        self.calls.append(("BringWindowToTop", int(hwnd), threading.get_ident()))
        return True

    def SetForegroundWindow(self, hwnd):
        self.calls.append(("SetForegroundWindow", int(hwnd), threading.get_ident()))
        # Windows accepts the call, but the old background execution context
        # does not actually change the foreground HWND.
        if threading.get_ident() == self.activation_thread_id:
            self.foreground = int(hwnd)
        return True


def _chrome_window():
    return ChromeWindowInfo(
        pid=13524,
        hwnd=722028,
        title="Google Chrome",
        visible=True,
        minimized=False,
        maximized=False,
        class_name="Chrome_WidgetWin_1",
        rectangle=(10, 20, 1010, 820),
    )


class ForegroundExecutionContextTests(unittest.TestCase):
    def test_direct_activation_succeeds_but_old_background_path_reproduces_failure(self):
        caller_thread_id = threading.get_ident()
        manager = BrowserManager(BrowserConfig(log_actions=False))
        fake_user32 = _ThreadSensitiveUser32(caller_thread_id)
        manager._window_manager._user32 = fake_user32
        manager._window_manager._kernel32 = None
        window = _chrome_window()

        direct = manager._window_manager.activate_window(window)
        self.assertTrue(direct.success)
        self.assertTrue(direct.foreground_verified)
        self.assertEqual(direct.foreground_after, window.hwnd)

        # Reproduce the old BrowserManager async path: the manager loop calls
        # asyncio.to_thread(), so Win32 activation runs on a worker thread.
        fake_user32.foreground = 111
        with patch.object(
            manager._window_manager,
            "ensure_ready",
            side_effect=lambda: manager._window_manager.activate_window(window),
        ):
            old_path = _run_async(manager.ensure_chrome_window())

        self.assertFalse(old_path["success"])
        self.assertFalse(old_path["foreground_verified"])
        self.assertEqual(old_path["activation_executor"], "asyncio.to_thread")
        set_foreground_threads = [
            call[2]
            for call in fake_user32.calls
            if call[0] == "SetForegroundWindow"
        ]
        self.assertIn(caller_thread_id, set_foreground_threads)
        self.assertTrue(any(thread_id != caller_thread_id for thread_id in set_foreground_threads))

    def test_open_chrome_activates_on_caller_then_runs_manager_phase_on_its_loop(self):
        caller_thread_id = threading.get_ident()
        manager = BrowserManager(BrowserConfig(log_actions=False))
        fake_user32 = _ThreadSensitiveUser32(caller_thread_id)
        manager._window_manager._user32 = fake_user32
        manager._window_manager._kernel32 = None
        window = _chrome_window()
        phase = {}

        def ensure_ready_on_caller():
            return manager._window_manager.activate_window(window)

        async def initialize_on_manager_loop(*, focus_window=False, **_kwargs):
            phase["thread_id"] = threading.get_ident()
            phase["loop_id"] = id(asyncio.get_running_loop())
            phase["focus_window"] = focus_window
            manager._loop = asyncio.get_running_loop()
            manager._thread_id = threading.get_ident()
            return True

        real_caller_activation = manager.ensure_chrome_window_on_caller_thread

        def caller_activation():
            phase["window_status"] = real_caller_activation()
            return phase["window_status"]

        with patch.object(
            manager._window_manager,
            "ensure_ready",
            side_effect=ensure_ready_on_caller,
        ), patch.object(
            manager,
            "ensure_chrome_window_on_caller_thread",
            side_effect=caller_activation,
        ) as activate, patch.object(
            manager,
            "initialize",
            side_effect=initialize_on_manager_loop,
        ) as initialize, patch(
            "browser.v3.manager.get_browser_manager",
            return_value=manager,
        ):
            success = browser_proxy.launch_browser("chrome", focus_window=True)

        self.assertTrue(success)
        activate.assert_called_once_with()
        initialize.assert_awaited_once_with(focus_window=False)
        window_status = phase["window_status"]
        self.assertEqual(window_status["activation_executor"], "caller_thread")
        self.assertEqual(window_status["hwnd"], window.hwnd)
        self.assertTrue(window_status["foreground_verified"])
        self.assertEqual(
            window_status["activation_thread_id"], caller_thread_id
        )

        # The explicit Open Chrome window phase is caller-thread work; the
        # following manager/Playwright phase remains on the dedicated loop.
        self.assertNotEqual(phase["thread_id"], caller_thread_id)
        self.assertEqual(phase["loop_id"], id(_get_background_loop()))
        self.assertFalse(phase["focus_window"])

    def test_open_chrome_window_failure_stops_before_manager_initialization(self):
        manager = BrowserManager(BrowserConfig(log_actions=False))
        manager._window_manager._user32 = _ThreadSensitiveUser32(-1)
        manager._window_manager._kernel32 = None
        window = _chrome_window()

        with patch.object(
            manager._window_manager,
            "ensure_ready",
            return_value=manager._window_manager.activate_window(window),
        ), patch.object(manager, "initialize", new_callable=AsyncMock) as initialize, patch(
            "browser.v3.manager.get_browser_manager",
            return_value=manager,
        ):
            with self.assertRaisesRegex(RuntimeError, r"Stage: window"):
                browser_proxy.launch_browser("chrome", focus_window=True)

        initialize.assert_not_awaited()

    def test_router_keeps_explicit_open_chrome_on_control_thread(self):
        caller_thread_id = threading.get_ident()
        manager = BrowserManager(BrowserConfig(log_actions=False))
        fake_user32 = _ThreadSensitiveUser32(caller_thread_id)
        manager._window_manager._user32 = fake_user32
        manager._window_manager._kernel32 = None
        window = _chrome_window()
        phase = {}

        async def initialize_on_manager_loop(*, focus_window=False, **_kwargs):
            phase["thread_id"] = threading.get_ident()
            phase["loop_id"] = id(asyncio.get_running_loop())
            phase["focus_window"] = focus_window
            return True

        plan = {"steps": [{"intent": "open", "value": "chrome"}]}
        with patch.object(
            router,
            "create_plan",
            new=AsyncMock(return_value=plan),
        ), patch.object(
            router.asyncio,
            "to_thread",
            side_effect=AssertionError("Open Chrome must not use asyncio.to_thread"),
        ) as to_thread, patch.object(
            manager._window_manager,
            "ensure_ready",
            side_effect=lambda: manager._window_manager.activate_window(window),
        ), patch.object(
            manager,
            "initialize",
            side_effect=initialize_on_manager_loop,
        ), patch(
            "browser.v3.manager.get_browser_manager",
            return_value=manager,
        ), patch(
            "actions.browser.get_browser_manager",
            return_value=manager,
        ):
            result = asyncio.run(router.handle_local_commands_async("Open Chrome"))

        self.assertTrue(result["success"], result)
        to_thread.assert_not_called()
        status = manager.last_window_status
        self.assertTrue(status["foreground_verified"])
        self.assertNotEqual(phase["thread_id"], caller_thread_id)
        self.assertEqual(phase["loop_id"], id(_get_background_loop()))
        self.assertFalse(phase["focus_window"])
        set_foreground_threads = [
            call[2]
            for call in fake_user32.calls
            if call[0] == "SetForegroundWindow"
        ]
        self.assertEqual(set_foreground_threads, [caller_thread_id])


if __name__ == "__main__":
    unittest.main()
