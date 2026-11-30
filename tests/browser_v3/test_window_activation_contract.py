import unittest

from browser.v3.window_manager import ChromeWindowInfo, ChromeWindowManager


class _FakeUser32:
    def __init__(self):
        self.foreground = 111
        self.iconic = False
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
        return len("Step-by-step explanation request - Google Chrome")

    def GetWindowTextW(self, _hwnd, buffer, _length):
        buffer.value = "Step-by-step explanation request - Google Chrome"
        return len(buffer.value)

    def IsWindowVisible(self, _hwnd):
        return True

    def IsIconic(self, _hwnd):
        return self.iconic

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
        self.calls.append(("ShowWindow", int(hwnd), command))
        self.iconic = False
        return False

    def BringWindowToTop(self, hwnd):
        self.calls.append(("BringWindowToTop", int(hwnd)))
        return True

    def SetForegroundWindow(self, hwnd):
        self.calls.append(("SetForegroundWindow", int(hwnd)))
        self.foreground = int(hwnd)
        return True


class WindowActivationContractTests(unittest.TestCase):
    def test_activation_uses_real_hwnd_sequence_and_verifies_foreground(self):
        manager = ChromeWindowManager()
        fake_user32 = _FakeUser32()
        manager._user32 = fake_user32
        window = ChromeWindowInfo(
            pid=13524,
            hwnd=722028,
            title="Step-by-step explanation request - Google Chrome",
            visible=True,
            minimized=False,
            maximized=False,
            class_name="Chrome_WidgetWin_1",
            rectangle=(10, 20, 1010, 820),
        )

        result = manager.activate_window(window)

        self.assertTrue(result.success)
        self.assertTrue(result.foreground_verified)
        self.assertEqual(result.foreground_after, 722028)
        self.assertEqual(
            fake_user32.calls,
            [
                ("ShowWindow", 722028, 9),
                ("BringWindowToTop", 722028),
                ("SetForegroundWindow", 722028),
            ],
        )
        details = result.to_dict()
        self.assertEqual(details["chrome_pid"], 13524)
        self.assertEqual(details["hwnd"], 722028)
        self.assertEqual(details["window_title"], window.title)
        self.assertEqual(details["window_class"], "Chrome_WidgetWin_1")
        self.assertTrue(details["activation_verified"])


if __name__ == "__main__":
    unittest.main()
