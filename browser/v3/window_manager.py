"""Windows window management for the user's normal Chrome session.

Process discovery and window activation are deliberately kept separate from
the Playwright/CDP connection.  A Chrome process can be alive while its
browser window is minimized, hidden, or merely flashing in the taskbar.
"""

from dataclasses import asdict, dataclass, field, replace
import ctypes
from ctypes import wintypes
import logging
import os
from pathlib import Path
import subprocess
import threading
import time
from typing import Iterable, List, Optional


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChromeWindowInfo:
    pid: int
    hwnd: int
    title: str
    visible: bool
    minimized: bool
    maximized: bool
    foreground: bool = False
    class_name: str = ""
    rectangle: tuple = (0, 0, 0, 0)

    def to_dict(self):
        data = asdict(self)
        data["hwnd"] = f"0x{self.hwnd:x}"
        return data


@dataclass(frozen=True)
class ChromeWindowResult:
    success: bool
    message: str
    window: Optional[ChromeWindowInfo] = None
    foreground_before: int = 0
    foreground_after: int = 0
    set_foreground_requested: bool = False
    foreground_verified: bool = False
    process_count_before: int = 0
    process_count_after: int = 0
    launched: bool = False
    error: str = ""
    profile_used: str = "Default"
    user_data_dir: str = ""
    executable: str = ""
    profile_verified: bool = False
    activation_result: dict = field(default_factory=dict)
    activation_context: dict = field(default_factory=dict)

    def to_dict(self):
        data = asdict(self)
        if self.window:
            data["window"] = self.window.to_dict()
            data.update(
                {
                    "chrome_pid": self.window.pid,
                    "hwnd": self.window.hwnd,
                    "window_title": self.window.title,
                    "window_class": self.window.class_name,
                    "visible": self.window.visible,
                    "minimized": self.window.minimized,
                    "rectangle": self.window.rectangle,
                }
            )
        data["foreground_before"] = f"0x{self.foreground_before:x}"
        data["foreground_after"] = f"0x{self.foreground_after:x}"
        data["activation_verified"] = self.foreground_verified
        return data


class ChromeWindowManager:
    """Find, restore, activate, and verify a normal Chrome browser window."""

    _WINDOW_CLASSES = {"Chrome_WidgetWin_1", "Chrome_WidgetWin_0"}
    _PROCESS_NAMES = {"chrome.exe", "chrome"}
    _SW_RESTORE = 9
    _SW_SHOW = 5
    _SW_MINIMIZE = 6
    _GA_ROOT = 2
    _GW_OWNER = 4

    def __init__(self, launch_timeout: float = 10.0):
        self.launch_timeout = launch_timeout
        self._user32 = None
        self._configure_user32()

    def _configure_user32(self):
        if os.name != "nt":
            return
        try:
            self._user32 = ctypes.WinDLL("user32", use_last_error=True)
            self._user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p), ctypes.c_void_p]
            self._user32.EnumWindows.restype = ctypes.c_bool
            self._user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            self._user32.GetWindowThreadProcessId.restype = ctypes.c_ulong
            self._user32.IsWindow.argtypes = [ctypes.c_void_p]
            self._user32.IsWindow.restype = ctypes.c_bool
            self._user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
            self._user32.IsWindowVisible.restype = ctypes.c_bool
            self._user32.IsIconic.argtypes = [ctypes.c_void_p]
            self._user32.IsIconic.restype = ctypes.c_bool
            self._user32.IsZoomed.argtypes = [ctypes.c_void_p]
            self._user32.IsZoomed.restype = ctypes.c_bool
            self._user32.GetForegroundWindow.restype = ctypes.c_void_p
            self._user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
            self._user32.GetWindowRect.restype = ctypes.c_bool
            self._user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            self._user32.GetWindow.restype = ctypes.c_void_p
            self._user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            self._user32.GetAncestor.restype = ctypes.c_void_p
            self._user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
            self._user32.GetWindowTextLengthW.restype = ctypes.c_int
            self._user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
            self._user32.GetWindowTextW.restype = ctypes.c_int
            self._user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
            self._user32.GetClassNameW.restype = ctypes.c_int
            self._user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._user32.ShowWindow.restype = ctypes.c_bool
            self._user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
            self._user32.BringWindowToTop.restype = ctypes.c_bool
            self._user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
            self._user32.SetForegroundWindow.restype = ctypes.c_bool
            self._user32.GetThreadDesktop.argtypes = [ctypes.c_ulong]
            self._user32.GetThreadDesktop.restype = ctypes.c_void_p
            self._user32.GetProcessWindowStation.restype = ctypes.c_void_p
            self._user32.GetUserObjectInformationW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.POINTER(ctypes.c_uint),
            ]
            self._user32.GetUserObjectInformationW.restype = ctypes.c_bool
            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._kernel32.GetCurrentProcessId.restype = ctypes.c_ulong
            self._kernel32.GetCurrentThreadId.restype = ctypes.c_ulong
            self._kernel32.ProcessIdToSessionId.argtypes = [
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
            ]
            self._kernel32.ProcessIdToSessionId.restype = ctypes.c_bool
        except (AttributeError, OSError):
            self._user32 = None
            self._kernel32 = None

    @property
    def supported(self) -> bool:
        return self._user32 is not None

    @staticmethod
    def _format_hwnd(hwnd: int) -> str:
        return f"0x{int(hwnd or 0):x}"

    def _log(self, message: str):
        logger.info("[WINDOW] %s", message)

    def _log_structured(self, event: str, **details):
        """Emit one activation record with stable diagnostic field names."""
        logger.info("[WINDOW] %s %s", event, details)

    def find_chrome_pids(self) -> List[int]:
        """Return PIDs for the installed Stable Chrome browser process.

        A process named ``chrome.exe`` is not sufficient evidence: Chrome's
        renderer/GPU processes use the same image name, and another Chromium
        installation may be running at the same time.  Window acquisition is
        restricted to the requested Stable executable and to the real Default
        user-data directory.
        """
        try:
            import psutil
        except ImportError:
            return []

        pids = []
        for process in psutil.process_iter(["name", "exe", "cmdline"]):
            try:
                name = (process.info.get("name") or "").lower()
                executable = Path(process.info.get("exe") or "").name.lower()
                if name in self._PROCESS_NAMES or executable in self._PROCESS_NAMES:
                    expected_executable = os.path.normcase(
                        os.path.normpath(self._normal_chrome_executable())
                    )
                    actual_executable = os.path.normcase(
                        os.path.normpath(str(process.info.get("exe") or ""))
                    )
                    if not actual_executable or actual_executable != expected_executable:
                        continue

                    # An explicit non-Default profile or a different user
                    # data directory is never eligible for the Open Chrome
                    # contract.  No switches means Chrome's normal default
                    # profile semantics and is accepted.
                    _profile, expected_user_data = self._normal_profile_details()
                    for argument in process.info.get("cmdline") or []:
                        value = str(argument)
                        lowered = value.lower()
                        if lowered.startswith("--profile-directory="):
                            if value.split("=", 1)[1].strip().lower() != "default":
                                raise ValueError("Chrome is using a non-Default profile")
                        if lowered.startswith("--user-data-dir=") and expected_user_data:
                            actual_user_data = os.path.normcase(
                                os.path.normpath(value.split("=", 1)[1].strip().strip('"'))
                            )
                            if actual_user_data != os.path.normcase(
                                os.path.normpath(expected_user_data)
                            ):
                                raise ValueError("Chrome is using a different user-data directory")

                    # Chrome's renderer/GPU/utility processes also have the
                    # chrome.exe image.  The browser process is the one that
                    # owns the top-level browser HWND and normally has no
                    # --type=... switch.  Keep the fallback for restricted
                    # process inspection, then let HWND/PID association prove
                    # the actual window below.
                    cmdline = process.info.get("cmdline") or []
                    if any(
                        str(argument).lower().startswith("--type=")
                        for argument in cmdline
                    ):
                        continue
                    pids.append(int(process.pid))
            except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess, ValueError):
                continue
        return sorted(set(pids))

    def _window_text(self, hwnd: int) -> str:
        length = int(self._user32.GetWindowTextLengthW(hwnd))
        buffer = ctypes.create_unicode_buffer(max(length + 1, 1))
        self._user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value

    def _window_class(self, hwnd: int) -> str:
        buffer = ctypes.create_unicode_buffer(256)
        self._user32.GetClassNameW(hwnd, buffer, len(buffer))
        return buffer.value

    def _window_pid(self, hwnd: int) -> int:
        pid = ctypes.c_ulong(0)
        self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def _window_thread_id(self, hwnd: int) -> int:
        """Return the owning GUI thread for an HWND."""
        return int(self._user32.GetWindowThreadProcessId(hwnd, None) or 0)

    def _user_object_name(self, handle: int) -> str:
        if not handle:
            return ""
        required = ctypes.c_uint(0)
        buffer = ctypes.create_unicode_buffer(256)
        if self._user32.GetUserObjectInformationW(
            handle,
            2,  # UOI_NAME
            buffer,
            ctypes.sizeof(buffer),
            ctypes.byref(required),
        ):
            return buffer.value
        return ""

    def _session_id(self, pid: int) -> int:
        if not pid or self._kernel32 is None:
            return 0
        session = ctypes.c_ulong(0)
        if self._kernel32.ProcessIdToSessionId(pid, ctypes.byref(session)):
            return int(session.value)
        return 0

    def _activation_context(
        self,
        target_hwnd: int,
        foreground_before: int = 0,
        foreground_after: int = 0,
    ) -> dict:
        """Capture the Win32 execution context used for foreground changes."""
        python_pid = os.getpid()
        python_thread_id = threading.get_ident()
        current_process_id = int(
            self._kernel32.GetCurrentProcessId()
        ) if self._kernel32 is not None else 0
        current_thread_id = int(
            self._kernel32.GetCurrentThreadId()
        ) if self._kernel32 is not None else 0
        target_pid = self._window_pid(target_hwnd) if target_hwnd else 0
        target_thread_id = self._window_thread_id(target_hwnd) if target_hwnd else 0
        foreground_before_thread_id = (
            self._window_thread_id(foreground_before) if foreground_before else 0
        )
        foreground_after_thread_id = (
            self._window_thread_id(foreground_after) if foreground_after else 0
        )

        current_desktop_handle = (
            self._user32.GetThreadDesktop(current_thread_id)
            if current_thread_id
            else 0
        )
        target_desktop_handle = (
            self._user32.GetThreadDesktop(target_thread_id)
            if target_thread_id
            else 0
        )
        foreground_desktop_handle = (
            self._user32.GetThreadDesktop(foreground_after_thread_id)
            if foreground_after_thread_id
            else 0
        )
        station_handle = self._user32.GetProcessWindowStation()

        return {
            "python_pid": python_pid,
            "python_thread_id": python_thread_id,
            "python_thread_name": threading.current_thread().name,
            "current_process_id": current_process_id,
            "current_thread_id": current_thread_id,
            "target_pid": target_pid,
            "target_thread_id": target_thread_id,
            "target_session_id": self._session_id(target_pid),
            "foreground_before": self._format_hwnd(foreground_before),
            "foreground_before_thread_id": foreground_before_thread_id,
            "foreground_before_session_id": self._session_id(
                self._window_pid(foreground_before) if foreground_before else 0
            ),
            "foreground_after": self._format_hwnd(foreground_after),
            "foreground_after_thread_id": foreground_after_thread_id,
            "foreground_after_session_id": self._session_id(
                self._window_pid(foreground_after) if foreground_after else 0
            ),
            "window_station": self._user_object_name(station_handle),
            "current_desktop": self._user_object_name(current_desktop_handle),
            "target_desktop": self._user_object_name(target_desktop_handle),
            "foreground_after_desktop": self._user_object_name(
                foreground_desktop_handle
            ),
        }

    def _window_rect(self, hwnd: int):
        rectangle = wintypes.RECT()
        if not self._user32.GetWindowRect(hwnd, ctypes.byref(rectangle)):
            return (0, 0, 0, 0)
        return (
            int(rectangle.left),
            int(rectangle.top),
            int(rectangle.right),
            int(rectangle.bottom),
        )

    @staticmethod
    def _valid_rectangle(rectangle) -> bool:
        return (
            isinstance(rectangle, tuple)
            and len(rectangle) == 4
            and rectangle[2] > rectangle[0]
            and rectangle[3] > rectangle[1]
        )

    def _inspect_window(
        self,
        hwnd: int,
        expected_pids: Optional[Iterable[int]] = None,
    ) -> Optional[ChromeWindowInfo]:
        """Return a live top-level Chrome HWND snapshot, or ``None``."""
        hwnd = int(hwnd or 0)
        if not hwnd or not bool(self._user32.IsWindow(hwnd)):
            return None

        pid = self._window_pid(hwnd)
        pid_set = {int(value) for value in expected_pids} if expected_pids is not None else None
        if pid_set is not None and pid not in pid_set:
            return None

        root = int(self._user32.GetAncestor(hwnd, self._GA_ROOT) or 0)
        owner = int(self._user32.GetWindow(hwnd, self._GW_OWNER) or 0)
        class_name = self._window_class(hwnd)
        if root != hwnd or owner or class_name not in self._WINDOW_CLASSES:
            return None

        title = self._window_text(hwnd)
        if title.lower().startswith("devtools") or "developer tools" in title.lower():
            return None

        rectangle = self._window_rect(hwnd)
        return ChromeWindowInfo(
            pid=pid,
            hwnd=hwnd,
            title=title,
            visible=bool(self._user32.IsWindowVisible(hwnd)),
            minimized=bool(self._user32.IsIconic(hwnd)),
            maximized=bool(self._user32.IsZoomed(hwnd)),
            foreground=hwnd == int(self._user32.GetForegroundWindow() or 0),
            class_name=class_name,
            rectangle=rectangle,
        )

    def enumerate_chrome_windows(self, pids: Iterable[int]) -> List[ChromeWindowInfo]:
        """Enumerate top-level Chrome browser HWNDs belonging to the PIDs."""
        if not self.supported:
            return []
        pid_set = {int(pid) for pid in pids}
        foreground = int(self._user32.GetForegroundWindow() or 0)
        windows = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def callback(hwnd, _extra):
            window = self._inspect_window(hwnd, pid_set)
            if window and window.visible and self._valid_rectangle(window.rectangle):
                # Use the foreground captured for this enumeration pass so
                # selection is internally consistent if focus changes during
                # EnumWindows.
                windows.append(replace(window, foreground=window.hwnd == foreground))
            return True

        self._user32.EnumWindows(callback, None)
        return windows

    def find_verified_existing_window(
        self, pids: Optional[Iterable[int]] = None
    ) -> Optional[ChromeWindowInfo]:
        """Find a visible, restored Chrome HWND on the current desktop/session."""
        if not self.supported:
            return None
        process_ids = list(pids) if pids is not None else self.find_chrome_pids()
        windows = [
            window
            for window in self.enumerate_chrome_windows(process_ids)
            if window.visible
            and not window.minimized
            and self._valid_rectangle(window.rectangle)
        ]
        if not windows:
            return None

        eligible = self._windows_on_current_desktop(windows)
        return self._select_window(eligible)

    def _windows_on_current_desktop(
        self, windows: Iterable[ChromeWindowInfo]
    ) -> List[ChromeWindowInfo]:
        """Keep HWNDs in this process's session and interactive desktop."""
        current = self._activation_context(0)
        current_session = self._session_id(os.getpid())
        eligible = []
        for window in windows:
            target_context = self._activation_context(window.hwnd)
            if self._session_id(window.pid) != current_session:
                continue
            if target_context["target_session_id"] != current_session:
                continue
            if (
                current["current_desktop"]
                and target_context["target_desktop"] != current["current_desktop"]
            ):
                continue
            eligible.append(window)
        return eligible

    def _select_window(self, windows: List[ChromeWindowInfo]) -> Optional[ChromeWindowInfo]:
        visible = [
            window
            for window in windows
            if window.visible
        ]
        if not visible:
            return None
        # EnumWindows is top-to-bottom z-order.  The sort preserves that order
        # after applying the explicit foreground and minimized priorities.
        return max(
            enumerate(visible),
            key=lambda item: (
                item[1].foreground,
                not item[1].minimized,
                bool(item[1].title.strip()),
                -item[0],
            ),
        )[1]

    def _launch_normal_chrome(self):
        executable = Path(self._normal_chrome_executable())
        if not executable.is_file():
            raise FileNotFoundError(f"Normal Chrome was not found at {executable}")

        profile_used, user_data_dir = self._normal_profile_details()
        user_data_path = Path(user_data_dir)
        profile_path = user_data_path / profile_used
        if profile_used != "Default" or not user_data_path.is_dir() or not profile_path.is_dir():
            raise FileNotFoundError(
                "Chrome's existing Default profile was not found at "
                f"{profile_path}"
            )

        # This is the user's real profile, never a temporary or Vyom profile.
        # Do not force a CDP port here. Chrome 136+ ignores remote-debugging
        # switches for the default data directory; Chrome 144+ uses its
        # permission-mediated chrome://inspect/#remote-debugging flow. The
        # connector validates the resulting dynamic DevToolsActivePort endpoint.
        command = [
            str(executable),
            f"--user-data-dir={user_data_dir}",
            "--profile-directory=Default",
        ]
        startupinfo = None
        creationflags = 0
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = self._SW_SHOW
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        return subprocess.Popen(
            command,
            startupinfo=startupinfo,
            creationflags=creationflags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )

    def _close_and_relaunch_chrome(self):
        """Refuse the legacy destructive recovery path.

        Existing Chrome is user-owned. Keeping this compatibility method
        explicit prevents old callers from silently terminating the user's
        tabs and profile while forcing CDP attachment.
        """
        raise RuntimeError(
            "Refusing to close and relaunch user-owned Chrome during recovery."
        )

    @staticmethod
    def _normal_profile_details():
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        user_data_dir = str(
            Path(local_app_data) / "Google" / "Chrome" / "User Data"
        ) if local_app_data else ""
        return "Default", user_data_dir

    @staticmethod
    def _normal_chrome_executable() -> str:
        return r"C:\Program Files\Google\Chrome\Application\chrome.exe"

    def _wait_for_window(self, timeout: Optional[float] = None):
        deadline = time.monotonic() + (self.launch_timeout if timeout is None else timeout)
        while time.monotonic() < deadline:
            pids = self.find_chrome_pids()
            selected = self._select_window(
                self._windows_on_current_desktop(
                    self.enumerate_chrome_windows(pids)
                )
            )
            if selected:
                return selected, pids
            time.sleep(0.05)
        pids = self.find_chrome_pids()
        # Keep minimized windows in the result so activate_window() can
        # restore them.  find_verified_existing_window intentionally excludes
        # minimized HWNDs because it is a visibility/readiness classifier.
        return self._select_window(
            self._windows_on_current_desktop(self.enumerate_chrome_windows(pids))
        ), pids

    def activate_window(self, window: ChromeWindowInfo) -> ChromeWindowResult:
        """Restore and activate HWND, then verify GetForegroundWindow()."""
        if not self.supported:
            return ChromeWindowResult(False, "Windows window activation is unavailable.", window=window)

        live_window = self._inspect_window(window.hwnd, {window.pid})
        if not live_window:
            self._log_structured(
                "chrome_window_activation",
                chrome_pid=window.pid,
                hwnd=self._format_hwnd(window.hwnd),
                window_title=window.title,
                window_class=window.class_name,
                visible=False,
                minimized=window.minimized,
                rectangle=window.rectangle,
                foreground_before=self._format_hwnd(0),
                foreground_after=self._format_hwnd(0),
                activation_result={"status": "invalid_or_stale_hwnd"},
                activation_verified=False,
            )
            return ChromeWindowResult(
                False,
                "Chrome's browser HWND is stale or no longer belongs to the Chrome browser process.",
                window=window,
                error="invalid or stale HWND",
            )

        window = live_window
        foreground_before = int(self._user32.GetForegroundWindow() or 0)
        context_before = self._activation_context(
            window.hwnd,
            foreground_before=foreground_before,
        )
        self._log(f"Chrome PID={window.pid}")
        self._log(f"HWND={self._format_hwnd(window.hwnd)} Title={window.title!r}")
        self._log(f"Visible={window.visible} Minimized={window.minimized} Foreground={window.foreground}")
        self._log(f"Foreground before={self._format_hwnd(foreground_before)} Target={self._format_hwnd(window.hwnd)}")
        self._log_structured(
            "chrome_window_activation_context_before",
            target_hwnd=self._format_hwnd(window.hwnd),
            **context_before,
        )

        activation_result = {}
        activation_context = context_before
        try:
            # This is intentionally the same synchronous sequence verified on
            # the user's machine.  Return values are diagnostic only; the
            # foreground HWND below is the success criterion.
            activation_result["show_window"] = bool(
                self._user32.ShowWindow(window.hwnd, self._SW_RESTORE)
            )
            activation_result["show_window_last_error"] = ctypes.get_last_error()
            activation_result["bring_window_to_top"] = bool(
                self._user32.BringWindowToTop(window.hwnd)
            )
            activation_result["bring_window_to_top_last_error"] = ctypes.get_last_error()
            activation_result["set_foreground_window"] = bool(
                self._user32.SetForegroundWindow(window.hwnd)
            )
            activation_result["set_foreground_window_last_error"] = ctypes.get_last_error()
            foreground_after = int(self._user32.GetForegroundWindow() or 0)
            activation_result["get_foreground_window_last_error"] = ctypes.get_last_error()
            activation_context = self._activation_context(
                window.hwnd,
                foreground_before=foreground_before,
                foreground_after=foreground_after,
            )

            final_window = self._inspect_window(window.hwnd, {window.pid}) or window
            rectangle = final_window.rectangle
            is_restored_and_visible = (
                bool(self._user32.IsWindow(window.hwnd))
                and final_window.visible
                and not final_window.minimized
                and self._valid_rectangle(rectangle)
            )
            verified = foreground_after == window.hwnd and is_restored_and_visible
            activation_result["verified"] = verified
            self._log(f"Foreground after={self._format_hwnd(foreground_after)}")
            self._log(f"Rectangle={rectangle}")
            self._log(f"Foreground activation={'SUCCESS' if verified else 'FAILED'}")
            self._log_structured(
                "chrome_window_activation",
                chrome_pid=final_window.pid,
                hwnd=self._format_hwnd(final_window.hwnd),
                window_title=final_window.title,
                window_class=final_window.class_name,
                visible=final_window.visible,
                minimized=final_window.minimized,
                rectangle=final_window.rectangle,
                foreground_before=self._format_hwnd(foreground_before),
                foreground_after=self._format_hwnd(foreground_after),
                target_thread_id=activation_context["target_thread_id"],
                foreground_before_thread_id=activation_context[
                    "foreground_before_thread_id"
                ],
                foreground_after_thread_id=activation_context[
                    "foreground_after_thread_id"
                ],
                python_pid=activation_context["python_pid"],
                python_thread_id=activation_context["python_thread_id"],
                python_thread_name=activation_context["python_thread_name"],
                current_process_id=activation_context["current_process_id"],
                current_thread_id=activation_context["current_thread_id"],
                window_station=activation_context["window_station"],
                current_desktop=activation_context["current_desktop"],
                target_desktop=activation_context["target_desktop"],
                activation_result=activation_result,
                activation_verified=verified,
            )
            if not verified:
                return ChromeWindowResult(
                    False,
                    "Chrome is running, but Windows did not allow the window to come to the foreground.",
                    window=final_window,
                    foreground_before=foreground_before,
                    foreground_after=foreground_after,
                    set_foreground_requested=activation_result.get(
                        "set_foreground_window", False
                    ),
                    foreground_verified=False,
                    error=(
                        "foreground HWND mismatch"
                        if foreground_after != window.hwnd
                        else "Chrome window is not visible/restored with valid dimensions"
                    ),
                    activation_result=activation_result,
                    activation_context=activation_context,
                )
            return ChromeWindowResult(
                True,
                "Chrome is ready.",
                window=final_window,
                foreground_before=foreground_before,
                foreground_after=foreground_after,
                set_foreground_requested=activation_result["set_foreground_window"],
                foreground_verified=True,
                activation_result=activation_result,
                activation_context=activation_context,
            )
        except Exception as error:
            foreground_after = int(self._user32.GetForegroundWindow() or 0)
            activation_context = self._activation_context(
                window.hwnd,
                foreground_before=foreground_before,
                foreground_after=foreground_after,
            )
            activation_result["error"] = str(error)
            self._log_structured(
                "chrome_window_activation",
                chrome_pid=window.pid,
                hwnd=self._format_hwnd(window.hwnd),
                window_title=window.title,
                window_class=window.class_name,
                visible=window.visible,
                minimized=window.minimized,
                rectangle=window.rectangle,
                foreground_before=self._format_hwnd(foreground_before),
                foreground_after=self._format_hwnd(foreground_after),
                target_thread_id=activation_context["target_thread_id"],
                foreground_before_thread_id=activation_context[
                    "foreground_before_thread_id"
                ],
                foreground_after_thread_id=activation_context[
                    "foreground_after_thread_id"
                ],
                python_pid=activation_context["python_pid"],
                python_thread_id=activation_context["python_thread_id"],
                python_thread_name=activation_context["python_thread_name"],
                current_process_id=activation_context["current_process_id"],
                current_thread_id=activation_context["current_thread_id"],
                window_station=activation_context["window_station"],
                current_desktop=activation_context["current_desktop"],
                target_desktop=activation_context["target_desktop"],
                activation_result=activation_result,
                activation_verified=False,
            )
            return ChromeWindowResult(
                False,
                "Chrome is running, but Windows did not allow the window to come to the foreground.",
                window=window,
                foreground_before=foreground_before,
                foreground_after=foreground_after,
                error=str(error),
                activation_result=activation_result,
                activation_context=activation_context,
            )

    def minimize_existing(self) -> ChromeWindowResult:
        """Minimize the selected existing Chrome browser HWND."""
        if not self.supported:
            return ChromeWindowResult(False, "Windows window management is unavailable.")
        pids = self.find_chrome_pids()
        window = self.find_verified_existing_window(pids)
        if not window:
            return ChromeWindowResult(
                False,
                "Chrome is running, but its browser window could not be found.",
                process_count_before=len(pids),
                process_count_after=len(pids),
            )
        foreground_before = int(self._user32.GetForegroundWindow() or 0)
        self._user32.ShowWindow(window.hwnd, self._SW_MINIMIZE)
        minimized = bool(self._user32.IsIconic(window.hwnd))
        foreground_after = int(self._user32.GetForegroundWindow() or 0)
        self._log(
            f"Chrome PID={window.pid} HWND={self._format_hwnd(window.hwnd)} "
            f"Minimized={minimized} Foreground before={self._format_hwnd(foreground_before)} "
            f"after={self._format_hwnd(foreground_after)}"
        )
        return ChromeWindowResult(
            minimized,
            "Chrome window minimized." if minimized else "Chrome window could not be minimized.",
            window=window,
            foreground_before=foreground_before,
            foreground_after=foreground_after,
            process_count_before=len(pids),
            process_count_after=len(pids),
        )

    def restore_existing(self) -> ChromeWindowResult:
        """Restore and foreground an existing Chrome browser without launching."""
        if not self.supported:
            return ChromeWindowResult(False, "Windows window management is unavailable.")
        pids = self.find_chrome_pids()
        window = self.find_verified_existing_window(pids)
        if not window:
            return ChromeWindowResult(
                False,
                "Chrome is running, but its browser window could not be found.",
                process_count_before=len(pids),
                process_count_after=len(pids),
            )
        result = self.activate_window(window)
        return replace(
            result,
            process_count_before=len(pids),
            process_count_after=len(pids),
        )

    def ensure_ready(self) -> ChromeWindowResult:
        """Reuse Chrome or launch normal Chrome, then prove the window is ready."""
        profile_used, user_data_dir = self._normal_profile_details()
        if not self.supported:
            return ChromeWindowResult(
                False,
                "Windows window activation is unavailable.",
                profile_used=profile_used,
                user_data_dir=user_data_dir,
                executable=self._normal_chrome_executable(),
                profile_verified=profile_used == "Default" and bool(user_data_dir),
            )

        before_pids = self.find_chrome_pids()
        before = len(before_pids)
        launched = False
        # This zero-time probe handles both a normal visible window and a
        # minimized window.  A Chrome browser process without an HWND is not
        # accepted as the browser, even when it is alive.
        window, pids = self._wait_for_window(timeout=0.0)
        if not window:
            try:
                # This is also the recovery path for Chrome's background
                # singleton (for example --no-startup-window).  Starting the
                # real executable with the same real profile sends Chrome its
                # normal single-instance "open a window" request.  It neither
                # terminates the existing user process nor creates a second
                # user-data directory/profile.
                self._launch_normal_chrome()
                launched = True
            except Exception as error:
                return ChromeWindowResult(
                    False,
                    f"Could not launch normal Chrome: {error}",
                    process_count_before=before,
                    process_count_after=len(self.find_chrome_pids()),
                    launched=True,
                    error=str(error),
                    profile_used=profile_used,
                    user_data_dir=user_data_dir,
                    executable=self._normal_chrome_executable(),
                    profile_verified=profile_used == "Default" and bool(user_data_dir),
                )

        if launched:
            window, pids = self._wait_for_window()
        after = len(pids)
        if not window:
            message = (
                "Chrome was launched, but its browser window could not be found."
                if launched
                else "Chrome is running, but its browser window could not be found."
            )
            return ChromeWindowResult(
                False,
                (
                    "Chrome is running without a visible browser window "
                    "(BACKGROUND_CHROME_NO_WINDOW)."
                    if pids
                    else message
                ),
                process_count_before=before,
                process_count_after=after,
                launched=launched,
                profile_used=profile_used,
                user_data_dir=user_data_dir,
                executable=self._normal_chrome_executable(),
                profile_verified=profile_used == "Default" and bool(user_data_dir),
            )

        result = self.activate_window(window)
        return replace(
            result,
            process_count_before=before,
            process_count_after=after,
            launched=launched,
            profile_used=profile_used,
            user_data_dir=user_data_dir,
            executable=self._normal_chrome_executable(),
            profile_verified=profile_used == "Default" and bool(user_data_dir),
        )
