"""Controlled Chrome foreground experiments in Vyom's Python environment.

This probe changes only foreground focus for the duration of each experiment.
It performs no sleeps, retries, input hacks, AttachThreadInput calls, profile
changes, CDP work, process termination, or Chrome launches.
"""

import argparse
import asyncio
import ctypes
from datetime import datetime, timezone
import json
import os
import socket
import subprocess
import sys
import threading
from urllib import request as urllib_request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser.v3.window_manager import ChromeWindowManager


_GA_ROOT = 2
_GW_OWNER = 4


def _pid_thread(user32, hwnd):
    pid = ctypes.c_ulong(0)
    thread_id = int(user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or 0)
    return int(pid.value), thread_id, ctypes.get_last_error()


def _valid_rect(manager, hwnd):
    rectangle = manager._window_rect(hwnd)
    return rectangle, manager._valid_rectangle(rectangle)


def _enumerate_non_chrome_windows(manager, chrome_pid):
    """Find visible same-desktop top-level windows suitable for the setup."""
    user32 = manager._user32
    current_context = manager._activation_context(0)
    current_desktop = current_context["current_desktop"]
    current_session = manager._session_id(os.getpid())
    foreground = int(user32.GetForegroundWindow() or 0)
    windows = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _extra):
        hwnd = int(hwnd or 0)
        if not hwnd or not bool(user32.IsWindow(hwnd)):
            return True
        pid, thread_id, _ = _pid_thread(user32, hwnd)
        if pid in {chrome_pid, os.getpid()}:
            return True
        if int(user32.GetAncestor(hwnd, _GA_ROOT) or 0) != hwnd:
            return True
        if int(user32.GetWindow(hwnd, _GW_OWNER) or 0):
            return True
        class_name = manager._window_class(hwnd)
        title = manager._window_text(hwnd)
        rectangle, valid_rectangle = _valid_rect(manager, hwnd)
        if not bool(user32.IsWindowVisible(hwnd)) or not valid_rectangle:
            return True

        context = manager._activation_context(hwnd)
        if (
            context["target_desktop"] != current_desktop
            or context["target_session_id"] != current_session
        ):
            return True

        windows.append(
            {
                "hwnd": hwnd,
                "pid": pid,
                "thread_id": thread_id,
                "title": title,
                "class_name": class_name,
                "visible": True,
                "minimized": bool(user32.IsIconic(hwnd)),
                "rectangle": rectangle,
                "foreground": hwnd == foreground,
                "desktop": context["target_desktop"],
                "session": context["target_session_id"],
            }
        )
        return True

    user32.EnumWindows(callback, None)
    return windows


def _choose_non_chrome_window(windows):
    if not windows:
        return None
    return max(
        enumerate(windows),
        key=lambda item: (
            "settings" in item[1]["title"].lower(),
            item[1]["foreground"],
            not item[1]["minimized"],
            bool(item[1]["title"].strip()),
            -item[0],
        ),
    )[1]


def _verify_manual_baseline(manager, chrome_window, candidate, label):
    """Verify a user-established non-Chrome foreground without changing it."""
    user32 = manager._user32
    foreground = int(user32.GetForegroundWindow() or 0)
    foreground_error = ctypes.get_last_error()
    foreground_pid, foreground_thread, thread_error = _pid_thread(
        user32, foreground
    ) if foreground else (0, 0, ctypes.get_last_error())

    is_window = bool(foreground and user32.IsWindow(foreground))
    is_visible = bool(is_window and user32.IsWindowVisible(foreground))
    is_root = bool(
        is_window
        and int(user32.GetAncestor(foreground, _GA_ROOT) or 0) == foreground
    )
    has_owner = bool(
        is_window and int(user32.GetWindow(foreground, _GW_OWNER) or 0)
    )
    class_name = manager._window_class(foreground) if is_window else ""
    title = manager._window_text(foreground) if is_window else ""
    rectangle, valid_rectangle = (
        _valid_rect(manager, foreground) if is_window else ((0, 0, 0, 0), False)
    )
    context = manager._activation_context(
        foreground,
        foreground_before=foreground,
        foreground_after=foreground,
    ) if is_window else manager._activation_context(0)

    verified = bool(
        is_window
        and is_visible
        and is_root
        and not has_owner
        and foreground != chrome_window.hwnd
        and foreground_pid != chrome_window.pid
        and valid_rectangle
        and context["target_session_id"] == candidate["session"]
        and context["target_desktop"] == candidate["desktop"]
    )
    record = {
        "label": label,
        "python_pid": os.getpid(),
        "python_thread_id": threading.get_ident(),
        "python_thread_name": threading.current_thread().name,
        "chrome_hwnd": f"0x{chrome_window.hwnd:x}",
        "selected_candidate_hwnd": f"0x{candidate['hwnd']:x}",
        "foreground": f"0x{foreground:x}",
        "foreground_pid": foreground_pid,
        "foreground_is_chrome": foreground_pid == chrome_window.pid,
        "foreground_thread": foreground_thread,
        "foreground_get_window_last_error": foreground_error,
        "foreground_get_window_thread_pid_last_error": thread_error,
        "foreground_title": title,
        "foreground_class": class_name,
        "foreground_visible": is_visible,
        "foreground_top_level": is_root and not has_owner,
        "foreground_rectangle": rectangle,
        "session": context["target_session_id"],
        "window_station": context["window_station"],
        "desktop": context["target_desktop"],
        "verified": verified,
    }
    print(record)
    if not verified:
        print("BASELINE_SETUP_FAILED")
    return record


def _prepare_manual_baseline(manager, chrome_window, candidate, label):
    print(
        "Click ANY real non-Chrome application window (for example VS Code, "
        "Settings, PowerShell, Explorer), then press Enter."
    )
    print(
        f"Chrome target HWND: 0x{chrome_window.hwnd:x}; "
        "the foreground PID must differ from the Chrome PID."
    )
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        print("BASELINE_SETUP_FAILED")
        return False
    return _verify_manual_baseline(
        manager,
        chrome_window,
        candidate,
        label,
    )["verified"]


def _activate_direct_once(manager, window, label):
    """Run the direct A activation sequence from the current thread."""
    user32 = manager._user32
    foreground_before = int(user32.GetForegroundWindow() or 0)
    before_pid, foreground_before_thread, before_error = _pid_thread(
        user32, foreground_before
    ) if foreground_before else (0, 0, ctypes.get_last_error())
    target_pid, target_thread, target_error = _pid_thread(user32, window.hwnd)

    show_window = bool(user32.ShowWindow(window.hwnd, 9))
    show_error = ctypes.get_last_error()
    bring_to_top = bool(user32.BringWindowToTop(window.hwnd))
    bring_error = ctypes.get_last_error()
    set_foreground = bool(user32.SetForegroundWindow(window.hwnd))
    set_error = ctypes.get_last_error()
    foreground_after = int(user32.GetForegroundWindow() or 0)
    after_pid, foreground_after_thread, after_error = _pid_thread(
        user32, foreground_after
    ) if foreground_after else (0, 0, ctypes.get_last_error())

    context = manager._activation_context(
        window.hwnd,
        foreground_before=foreground_before,
        foreground_after=foreground_after,
    )
    record = {
        "label": label,
        "python_pid": os.getpid(),
        "python_thread_id": threading.get_ident(),
        "python_thread_name": threading.current_thread().name,
        "current_process_id": context["current_process_id"],
        "current_win32_thread_id": context["current_thread_id"],
        "target_pid": target_pid,
        "target_hwnd": f"0x{window.hwnd:x}",
        "target_thread": target_thread,
        "target_get_window_thread_pid_last_error": target_error,
        "foreground_before": f"0x{foreground_before:x}",
        "foreground_before_pid": before_pid,
        "foreground_before_thread": foreground_before_thread,
        "foreground_before_get_window_thread_pid_last_error": before_error,
        "show_window": show_window,
        "show_window_last_error": show_error,
        "bring_window_to_top": bring_to_top,
        "bring_window_to_top_last_error": bring_error,
        "set_foreground_window": set_foreground,
        "set_foreground_window_last_error": set_error,
        "foreground_after": f"0x{foreground_after:x}",
        "foreground_after_pid": after_pid,
        "foreground_after_thread": foreground_after_thread,
        "foreground_after_get_window_thread_pid_last_error": after_error,
        "verified": foreground_after == window.hwnd,
        "session": context["target_session_id"],
        "window_station": context["window_station"],
        "desktop": context["target_desktop"],
    }
    print(record)
    return record


def _enumerate_chrome_pids():
    """Return the PIDs of the Chrome image currently running."""
    try:
        import psutil
    except ImportError:
        return []

    pids = []
    for process in psutil.process_iter(["name", "exe"]):
        try:
            name = (process.info.get("name") or "").lower()
            executable = Path(process.info.get("exe") or "").name.lower()
            if name == "chrome.exe" or executable == "chrome.exe":
                pids.append(int(process.pid))
        except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess, ValueError):
            continue
    return sorted(set(pids))


def _process_exists(pid):
    """Return a point-in-time process existence result for raw diagnostics."""
    try:
        import psutil
    except ImportError:
        return False
    try:
        process = psutil.Process(pid)
        return bool(process.is_running())
    except psutil.AccessDenied:
        return True
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return False


def _python_process_main_window(pid):
    """Use pywin32 when available to expose a Python process-level view."""
    result = {
        "api": "pywin32",
        "available": False,
        "main_window_handle": None,
        "main_window_title": "",
        "error": "",
    }
    try:
        import win32gui
        import win32process
    except ImportError as error:
        result.update(
            {
                "api": "unavailable",
                "error": f"pywin32 unavailable: {error}",
            }
        )
        return result

    result["available"] = True
    matches = []

    def callback(hwnd, _extra):
        try:
            thread_id, owner_pid = win32process.GetWindowThreadProcessId(hwnd)
            if (
                owner_pid == pid
                and win32gui.IsWindow(hwnd)
                and win32gui.IsWindowVisible(hwnd)
                and not win32gui.IsIconic(hwnd)
                and not win32gui.GetWindow(hwnd, _GW_OWNER)
            ):
                matches.append((int(hwnd), int(thread_id)))
        except win32gui.error:
            return True
        return True

    try:
        win32gui.EnumWindows(callback, None)
    except win32gui.error as error:
        result["error"] = str(error)
        return result

    if matches:
        hwnd, thread_id = matches[0]
        result["main_window_handle"] = f"0x{hwnd:x}"
        result["main_window_title"] = win32gui.GetWindowText(hwnd)
        result["main_window_thread_id"] = thread_id
    return result


def _raw_window_record(manager, hwnd, chrome_pids):
    """Capture one unfiltered EnumWindows record and its candidate decision."""
    user32 = manager._user32
    hwnd = int(hwnd or 0)
    is_window = bool(hwnd and user32.IsWindow(hwnd))
    owning_pid, thread_id, thread_error = _pid_thread(user32, hwnd)

    try:
        title = manager._window_text(hwnd)
    except (AttributeError, OSError):
        title = ""
    try:
        class_name = manager._window_class(hwnd)
    except (AttributeError, OSError):
        class_name = ""

    is_visible = bool(is_window and user32.IsWindowVisible(hwnd))
    is_minimized = bool(is_window and user32.IsIconic(hwnd))
    rectangle = manager._window_rect(hwnd)
    valid_rectangle = manager._valid_rectangle(rectangle)
    root_hwnd = int(user32.GetAncestor(hwnd, _GA_ROOT) or 0) if hwnd else 0
    owner_hwnd = int(user32.GetWindow(hwnd, _GW_OWNER) or 0) if hwnd else 0
    top_level = bool(is_window and root_hwnd == hwnd and not owner_hwnd)
    chrome_owner = owning_pid in chrome_pids
    owning_process_exists = _process_exists(owning_pid) if owning_pid else False

    try:
        context = manager._activation_context(hwnd) if is_window else {}
    except (AttributeError, OSError):
        context = {}

    reasons = []
    if not chrome_owner:
        reasons.append("owning_pid_not_chrome")
    if not owning_process_exists:
        reasons.append("owning_process_not_found")
    if not is_window:
        reasons.append("IsWindow_false")
    if not is_visible:
        reasons.append("IsWindowVisible_false")
    if is_minimized:
        reasons.append("IsIconic_true")
    if not valid_rectangle:
        reasons.append("invalid_rectangle")
    if not top_level:
        reasons.append("not_unowned_root_window")
    if class_name not in manager._WINDOW_CLASSES:
        reasons.append("class_not_chrome")

    return {
        "hwnd": f"0x{hwnd:x}",
        "hwnd_int": hwnd,
        "owning_pid": owning_pid,
        "owning_pid_is_chrome": chrome_owner,
        "owning_process_exists": owning_process_exists,
        "thread_id": thread_id,
        "get_window_thread_process_id_last_error": thread_error,
        "title": title,
        "class_name": class_name,
        "IsWindow": is_window,
        "IsWindowVisible": is_visible,
        "IsIconic": is_minimized,
        "GetWindowRect": rectangle,
        "valid_rectangle": valid_rectangle,
        "root_hwnd": f"0x{root_hwnd:x}",
        "owner_hwnd": f"0x{owner_hwnd:x}",
        "top_level_unowned": top_level,
        "session_id": manager._session_id(owning_pid) if owning_pid else 0,
        "desktop": context.get("target_desktop", ""),
        "candidate": not reasons,
        "decision": "candidate" if not reasons else "rejected",
        "rejection_reasons": reasons,
        "is_window_after_enum": None,
        "transient_disappeared": None,
    }


def _raw_discovery(manager):
    """Print complete raw EnumWindows data without Chrome/title filtering."""
    user32 = manager._user32
    chrome_pids = _enumerate_chrome_pids()
    process_records = []
    for pid in chrome_pids:
        process_records.append(
            {
                "pid": pid,
                "process_exists": _process_exists(pid),
                "python_process_api": _python_process_main_window(pid),
            }
        )
    for process_record in process_records:
        print("RAW_PROCESS", process_record)

    raw_records = []
    callback_errors = []
    enumwindows_return = None
    enumwindows_last_error = None
    if user32 is not None:
        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def callback(hwnd, _extra):
            try:
                raw_records.append(
                    _raw_window_record(manager, hwnd, set(chrome_pids))
                )
            except Exception as error:
                callback_errors.append(
                    {"hwnd": f"0x{int(hwnd or 0):x}", "error": repr(error)}
                )
            return True

        ctypes.set_last_error(0)
        enumwindows_return = bool(user32.EnumWindows(callback, None))
        enumwindows_last_error = ctypes.get_last_error()

    for record in raw_records:
        hwnd = record["hwnd_int"]
        record["is_window_after_enum"] = bool(hwnd and user32.IsWindow(hwnd))
        record["transient_disappeared"] = bool(
            record["IsWindow"] and not record["is_window_after_enum"]
        )
        if record["transient_disappeared"]:
            record["candidate"] = False
            record["decision"] = "rejected"
            record["rejection_reasons"].append("disappeared_after_enumeration")
        del record["hwnd_int"]
        print("RAW_HWND", record)
        if (
            record["owning_pid_is_chrome"]
            and record["IsWindow"]
            and record["IsWindowVisible"]
            and not record["IsIconic"]
            and record["valid_rectangle"]
        ):
            print(
                "RAW_CHROME_HWND_FOUND",
                {
                    "hwnd": record["hwnd"],
                    "owning_pid": record["owning_pid"],
                    "title": record["title"],
                    "class_name": record["class_name"],
                    "candidate": record["candidate"],
                    "rejection_reasons": record["rejection_reasons"],
                },
            )

    print(
        "RAW_DISCOVERY_SUMMARY",
        {
            "chrome_pids": chrome_pids,
            "chrome_processes": process_records,
            "enumwindows_return": enumwindows_return,
            "enumwindows_last_error": enumwindows_last_error,
            "enumwindows_callback_errors": callback_errors,
            "enumwindows_record_count": len(raw_records),
            "chrome_owned_record_count": sum(
                record["owning_pid_is_chrome"] for record in raw_records
            ),
            "candidate_count": sum(record["candidate"] for record in raw_records),
            "transient_disappeared_count": sum(
                record["transient_disappeared"] for record in raw_records
            ),
        },
    )
    return 0


def _thread_creation_time(thread_id):
    """Return a thread creation timestamp when Windows permits access."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenThread.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
    kernel32.OpenThread.restype = ctypes.c_void_p
    kernel32.GetThreadTimes.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_ulonglong),
        ctypes.POINTER(ctypes.c_ulonglong),
        ctypes.POINTER(ctypes.c_ulonglong),
        ctypes.POINTER(ctypes.c_ulonglong),
    ]
    kernel32.GetThreadTimes.restype = ctypes.c_bool
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool

    handle = kernel32.OpenThread(0x0040, False, int(thread_id))
    if not handle:
        return {
            "available": False,
            "creation_time": None,
            "error": ctypes.get_last_error(),
        }

    creation = ctypes.c_ulonglong(0)
    exit_time = ctypes.c_ulonglong(0)
    kernel_time = ctypes.c_ulonglong(0)
    user_time = ctypes.c_ulonglong(0)
    try:
        ok = bool(
            kernel32.GetThreadTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exit_time),
                ctypes.byref(kernel_time),
                ctypes.byref(user_time),
            )
        )
        if not ok:
            return {
                "available": False,
                "creation_time": None,
                "error": ctypes.get_last_error(),
            }
        windows_epoch_seconds = 11644473600
        creation_seconds = creation.value / 10000000 - windows_epoch_seconds
        return {
            "available": True,
            "creation_time": datetime.fromtimestamp(
                creation_seconds, timezone.utc
            ).isoformat(),
            "error": 0,
        }
    finally:
        kernel32.CloseHandle(handle)


def _classify_chrome_process(command_line):
    """Classify Chrome's browser process and common subprocess types."""
    type_value = ""
    for argument in command_line:
        if str(argument).lower().startswith("--type="):
            type_value = str(argument).split("=", 1)[1].lower()
            break

    if not type_value:
        return "browser process"
    if type_value == "renderer":
        return "renderer"
    if type_value == "gpu-process":
        return "GPU"
    if type_value == "utility":
        return "utility"
    if type_value == "crashpad-handler":
        return "crash handler"
    return "other subprocess"


def _relevant_chrome_flags(command_line):
    prefixes = (
        "--type=",
        "--headless",
        "--remote-debugging",
        "--user-data-dir",
        "--profile-directory",
        "--app=",
        "--no-startup-window",
    )
    return [
        str(argument)
        for argument in command_line
        if str(argument).lower().startswith(prefixes)
    ]


def _chrome_window_views(manager):
    """Collect unfiltered top-level HWND views for chrome-state reporting."""
    user32 = manager._user32
    windows = []
    enumwindows_return = None
    enumwindows_last_error = None
    if user32 is None:
        return windows, enumwindows_return, enumwindows_last_error

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _extra):
        hwnd = int(hwnd or 0)
        if not hwnd:
            return True
        is_window = bool(user32.IsWindow(hwnd))
        owning_pid, thread_id, thread_error = _pid_thread(user32, hwnd)
        rectangle = manager._window_rect(hwnd)
        windows.append(
            {
                "hwnd": hwnd,
                "owning_pid": owning_pid,
                "thread_id": thread_id,
                "thread_id_error": thread_error,
                "title": manager._window_text(hwnd),
                "class_name": manager._window_class(hwnd),
                "is_window": is_window,
                "visible": bool(is_window and user32.IsWindowVisible(hwnd)),
                "minimized": bool(is_window and user32.IsIconic(hwnd)),
                "rectangle": rectangle,
                "valid_rectangle": manager._valid_rectangle(rectangle),
                "owner_hwnd": int(user32.GetWindow(hwnd, _GW_OWNER) or 0),
            }
        )
        return True

    ctypes.set_last_error(0)
    enumwindows_return = bool(user32.EnumWindows(callback, None))
    enumwindows_last_error = ctypes.get_last_error()
    return windows, enumwindows_return, enumwindows_last_error


def _chrome_state(manager):
    """Report Chrome process identity, command lines, threads, and tree."""
    try:
        import psutil
    except ImportError as error:
        print("CHROME_STATE_ERROR", {"error": f"psutil unavailable: {error}"})
        return 2

    chrome_pids = _enumerate_chrome_pids()
    windows, enum_result, enum_error = _chrome_window_views(manager)
    window_by_pid = {}
    for window in windows:
        if (
            window["visible"]
            and not window["minimized"]
            and window["valid_rectangle"]
            and not window["owner_hwnd"]
        ):
            window_by_pid.setdefault(window["owning_pid"], []).append(window)

    snapshots = []
    for pid in chrome_pids:
        try:
            process = psutil.Process(pid)
            with process.oneshot():
                parent_pid = process.ppid()
                command_line = process.cmdline()
                executable_path = process.exe()
                creation_date = datetime.fromtimestamp(
                    process.create_time(), timezone.utc
                ).isoformat()
                thread_list = process.threads()
                process_name = process.name()
        except psutil.AccessDenied as error:
            snapshot = {
                "pid": pid,
                "process_exists": True,
                "metadata_access": "denied",
                "error": repr(error),
                "process_kind": "unknown",
                "parent_pid": None,
                "main_window_handle": "0x0",
                "main_window_title": "",
                "relevant_flags": [],
                "threads_count": None,
                "thread_ids": [],
                "threads": [],
            }
            snapshots.append(snapshot)
            print("CHROME_PROCESS", snapshot)
            continue
        except (psutil.NoSuchProcess, psutil.ZombieProcess, OSError) as error:
            print(
                "CHROME_PROCESS",
                {
                    "pid": pid,
                    "process_exists": False,
                    "metadata_access": "process_unavailable",
                    "error": repr(error),
                },
            )
            continue

        thread_records = []
        for thread in thread_list:
            thread_records.append(
                {
                    "thread_id": int(thread.id),
                    "user_time": thread.user_time,
                    "system_time": thread.system_time,
                    "start_time": _thread_creation_time(thread.id),
                }
            )

        matching_windows = window_by_pid.get(pid, [])
        if matching_windows:
            main_window = matching_windows[0]
            main_window_handle = f"0x{main_window['hwnd']:x}"
            main_window_title = main_window["title"]
            responding = not bool(
                manager._user32.IsHungAppWindow(main_window["hwnd"])
            )
        else:
            main_window_handle = "0x0"
            main_window_title = ""
            responding = None

        snapshot = {
            "pid": pid,
            "process_exists": _process_exists(pid),
            "parent_pid": parent_pid,
            "process_name": process_name,
            "command_line": command_line,
            "command_line_text": " ".join(command_line),
            "executable_path": executable_path,
            "session_id": manager._session_id(pid),
            "creation_date": creation_date,
            "responding": responding,
            "main_window_handle": main_window_handle,
            "main_window_title": main_window_title,
            "threads_count": len(thread_records),
            "thread_ids": [thread["thread_id"] for thread in thread_records],
            "threads": thread_records,
            "relevant_flags": _relevant_chrome_flags(command_line),
            "process_kind": _classify_chrome_process(command_line),
            "matching_windows": [
                {
                    key: value
                    for key, value in window.items()
                    if key != "hwnd"
                }
                | {"hwnd": f"0x{window['hwnd']:x}"}
                for window in matching_windows
            ],
        }
        snapshots.append(snapshot)
        print("CHROME_PROCESS", snapshot)

    snapshot_by_pid = {snapshot["pid"]: snapshot for snapshot in snapshots}
    tree = []
    for snapshot in snapshots:
        parent_pid = snapshot["parent_pid"]
        tree.append(
            {
                "pid": snapshot["pid"],
                "kind": snapshot["process_kind"],
                "parent_pid": parent_pid,
                "parent_is_chrome": parent_pid in snapshot_by_pid,
                "chrome_children": [
                    child["pid"]
                    for child in snapshots
                    if child["parent_pid"] == snapshot["pid"]
                ],
            }
        )
    print(
        "CHROME_PROCESS_TREE",
        {
            "chrome_pids": chrome_pids,
            "nodes": tree,
        },
    )

    browser_processes = [
        snapshot
        for snapshot in snapshots
        if snapshot["process_kind"] == "browser process"
    ]
    browser_with_windows = [
        snapshot
        for snapshot in browser_processes
        if snapshot["main_window_handle"] != "0x0"
    ]
    intentional_no_window = [
        snapshot
        for snapshot in browser_processes
        if any(
            flag.lower().startswith(
                ("--headless", "--no-startup-window", "--app=")
            )
            for flag in snapshot["relevant_flags"]
        )
    ]
    if not browser_processes:
        case = "CASE 1"
        explanation = "Only Chrome subprocesses exist; no browser process was found."
    elif intentional_no_window:
        case = "CASE 4"
        explanation = (
            "A browser process exists with an intentional no-visible-window flag."
        )
    elif browser_with_windows:
        case = "WINDOW_PRESENT"
        explanation = "A browser process owns a currently visible top-level HWND."
    else:
        case = "CASE 2"
        explanation = "A browser process exists, but no qualifying top-level HWND was found."

    print(
        "CHROME_STATE_RESULT",
        {
            "case": case,
            "explanation": explanation,
            "browser_process_pids": [snapshot["pid"] for snapshot in browser_processes],
            "browser_processes_with_hwnd": [
                snapshot["pid"] for snapshot in browser_with_windows
            ],
            "intentional_no_window_pids": [
                snapshot["pid"] for snapshot in intentional_no_window
            ],
            "enumwindows_return": enum_result,
            "enumwindows_last_error": enum_error,
            "enumwindows_record_count": len(windows),
        },
    )
    return 0


def _experiment_profile_state():
    """Read-only Default-profile and DevToolsActivePort state."""
    user_data_dir = Path(
        os.environ.get("LOCALAPPDATA", "")
    ) / "Google" / "Chrome" / "User Data"
    port_path = user_data_dir / "DevToolsActivePort"
    state = {
        "user_data_dir": str(user_data_dir),
        "profile_directory": "Default",
        "profile_exists": (user_data_dir / "Default").is_dir(),
        "devtools_active_port_path": str(port_path),
        "devtools_active_port_exists": port_path.is_file(),
        "devtools_active_port_lines": [],
        "devtools_port": None,
        "devtools_port_open": False,
        "cdp_version": None,
        "cdp_version_error": "",
        "cdp_targets_count": None,
        "cdp_targets_error": "",
    }

    if not state["devtools_active_port_exists"]:
        return state
    try:
        lines = [
            line.strip()
            for line in port_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        state["devtools_active_port_lines"] = lines
        if lines:
            state["devtools_port"] = int(lines[0])
    except (OSError, ValueError) as error:
        state["cdp_version_error"] = repr(error)
        return state

    port = state["devtools_port"]
    if not isinstance(port, int) or not 1 <= port <= 65535:
        state["cdp_version_error"] = "invalid DevToolsActivePort value"
        return state

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            state["devtools_port_open"] = True
    except OSError as error:
        state["cdp_version_error"] = repr(error)
        return state

    try:
        with urllib_request.urlopen(
            f"http://127.0.0.1:{port}/json/version", timeout=0.5
        ) as response:
            state["cdp_version"] = json.load(response)
    except Exception as error:
        state["cdp_version_error"] = repr(error)

    try:
        with urllib_request.urlopen(
            f"http://127.0.0.1:{port}/json/list", timeout=0.5
        ) as response:
            state["cdp_targets_count"] = len(json.load(response))
    except Exception as error:
        state["cdp_targets_error"] = repr(error)
    return state


def _experiment_process_state(manager):
    """Capture compact process/window state without changing Chrome."""
    try:
        import psutil
    except ImportError:
        return {
            "chrome_pids": [],
            "processes": [],
            "windows": [],
            "enumwindows_return": None,
            "enumwindows_last_error": None,
            "profile": _experiment_profile_state(),
        }

    chrome_pids = _enumerate_chrome_pids()
    windows, enum_result, enum_error = _chrome_window_views(manager)
    process_records = []
    for pid in chrome_pids:
        try:
            process = psutil.Process(pid)
            command_line = process.cmdline()
            record = {
                "pid": pid,
                "process_exists": True,
                "parent_pid": process.ppid(),
                "command_line": command_line,
                "executable_path": process.exe(),
                "creation_date": datetime.fromtimestamp(
                    process.create_time(), timezone.utc
                ).isoformat(),
                "process_kind": _classify_chrome_process(command_line),
                "profile_flags": [
                    argument
                    for argument in command_line
                    if str(argument).lower().startswith(
                        ("--user-data-dir=", "--profile-directory=")
                    )
                ],
            }
        except psutil.AccessDenied as error:
            record = {
                "pid": pid,
                "process_exists": True,
                "metadata_access": "denied",
                "error": repr(error),
                "process_kind": "unknown",
                "parent_pid": None,
                "command_line": [],
                "executable_path": None,
                "creation_date": None,
                "profile_flags": [],
            }
        except (psutil.NoSuchProcess, psutil.ZombieProcess, OSError) as error:
            record = {
                "pid": pid,
                "process_exists": False,
                "metadata_access": "process_unavailable",
                "error": repr(error),
                "process_kind": "unknown",
                "parent_pid": None,
                "command_line": [],
                "executable_path": None,
                "creation_date": None,
                "profile_flags": [],
            }
        process_records.append(record)

    for window in windows:
        window["hwnd"] = f"0x{window['hwnd']:x}"

    return {
        "chrome_pids": chrome_pids,
        "processes": process_records,
        "windows": windows,
        "enumwindows_return": enum_result,
        "enumwindows_last_error": enum_error,
        "profile": _experiment_profile_state(),
    }


def _experiment_browser_processes(snapshot):
    return [
        process
        for process in snapshot["processes"]
        if process.get("process_kind") == "browser process"
        and process.get("process_exists")
    ]


def _experiment_visible_windows(snapshot, manager):
    chrome_pids = {
        process["pid"] for process in _experiment_browser_processes(snapshot)
    }
    return [
        window
        for window in snapshot["windows"]
        if window["owning_pid"] in chrome_pids
        and window["is_window"]
        and window["visible"]
        and not window["minimized"]
        and window["valid_rectangle"]
        and not window["owner_hwnd"]
        and window["class_name"] in manager._WINDOW_CLASSES
    ]


def _run_chrome_launch_experiment(manager, requested_case):
    """Run one preconditioned, no-wait normal Chrome invocation experiment."""
    before = _experiment_process_state(manager)
    browser_before = _experiment_browser_processes(before)
    visible_before = _experiment_visible_windows(before, manager)
    has_background = bool(browser_before) and not visible_before
    has_normal_window = bool(visible_before)
    has_no_chrome = not before["chrome_pids"]

    detected_case = (
        "CASE 1"
        if has_normal_window
        else "CASE 2"
        if has_background
        else "CASE 3"
        if has_no_chrome
        else "UNCLASSIFIED"
    )
    requested_label = f"CASE {requested_case}" if requested_case != "auto" else detected_case
    print(
        "CHROME_EXPERIMENT_BEFORE",
        {
            "detected_case": detected_case,
            "requested_case": requested_label,
            **before,
        },
    )

    precondition_matches = requested_case == "auto" or requested_label == detected_case
    if not precondition_matches:
        print(
            "CHROME_EXPERIMENT_SKIPPED",
            {
                "reason": "requested_case_precondition_not_present",
                "detected_case": detected_case,
                "requested_case": requested_label,
            },
        )
        return 2

    if requested_label == "CASE 1":
        print(
            "CHROME_EXPERIMENT_RESULT",
            {
                "case": "CASE 1",
                "invoked": False,
                "normal_existing_chrome_verified": bool(visible_before),
                "browser_pids": [process["pid"] for process in browser_before],
                "visible_hwnds": [window["hwnd"] for window in visible_before],
            },
        )
        return 0

    executable = manager._normal_chrome_executable()
    command = [executable, "--profile-directory=Default"]
    launch_error = None
    invoked_process_pid = None
    try:
        startupinfo = None
        creationflags = 0
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 5
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        launched = subprocess.Popen(
            command,
            startupinfo=startupinfo,
            creationflags=creationflags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
        invoked_process_pid = launched.pid
    except Exception as error:
        launch_error = repr(error)

    after = _experiment_process_state(manager)
    browser_after = _experiment_browser_processes(after)
    visible_after = _experiment_visible_windows(after, manager)
    before_pids = {process["pid"] for process in browser_before}
    after_pids = {process["pid"] for process in browser_after}
    new_browser_pids = sorted(after_pids - before_pids)
    same_browser_created_window = bool(
        set(window["owning_pid"] for window in visible_after) & before_pids
    )
    visible_hwnd_after = bool(visible_after)
    devtools_transport_without_window = bool(
        after["profile"]["devtools_active_port_exists"]
        and after["profile"]["devtools_port_open"]
    ) and not visible_hwnd_after
    cdp_http_without_window = bool(
        after["profile"]["cdp_version"]
    ) and not visible_hwnd_after
    result = {
        "case": requested_label,
        "invoked": launch_error is None,
        "command": command,
        "invoked_process_pid": invoked_process_pid,
        "launch_error": launch_error,
        "visible_hwnd_created": visible_hwnd_after and not visible_before,
        "existing_background_process_created_hwnd": same_browser_created_window,
        "another_browser_process_created": bool(new_browser_pids),
        "new_browser_pids": new_browser_pids,
        "no_visible_browser_after": not visible_hwnd_after,
        "automation_endpoint_without_visible_browser": devtools_transport_without_window,
        "usable_cdp_http_without_visible_browser": cdp_http_without_window,
        "before_browser_pids": sorted(before_pids),
        "after_browser_pids": sorted(after_pids),
        "after_visible_hwnds": [window["hwnd"] for window in visible_after],
    }
    print("CHROME_EXPERIMENT_AFTER", after)
    print("CHROME_EXPERIMENT_RESULT", result)
    return 0 if launch_error is None else 2


def _live_chrome_window(manager):
    """Find a current, visible, non-minimized top-level Chrome browser HWND."""
    chrome_pids = _enumerate_chrome_pids()
    user32 = manager._user32
    windows = []

    if user32 is not None and chrome_pids:
        pid_set = set(chrome_pids)

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def callback(hwnd, _extra):
            hwnd = int(hwnd or 0)
            if not hwnd or not bool(user32.IsWindow(hwnd)):
                return True

            window = manager._inspect_window(hwnd, pid_set)
            if not window:
                return True

            rectangle, valid_rectangle = _valid_rect(manager, hwnd)
            if (
                not bool(user32.IsWindowVisible(hwnd))
                or bool(user32.IsIconic(hwnd))
                or not valid_rectangle
                or window.class_name not in manager._WINDOW_CLASSES
            ):
                return True

            windows.append(window)
            return True

        user32.EnumWindows(callback, None)

    selected = None
    if windows:
        selected = max(
            enumerate(windows),
            key=lambda item: (
                bool(item[1].title.strip()),
                item[1].foreground,
                -item[0],
            ),
        )[1]

    print(
        {
            "python_pid": os.getpid(),
            "python_thread_id": threading.get_ident(),
            "chrome_pids": chrome_pids,
            "target_pid": selected.pid if selected else 0,
            "chrome_windows": [window.to_dict() for window in windows],
            "selected_chrome_pid": selected.pid if selected else 0,
            "selected_chrome_hwnd": (
                f"0x{selected.hwnd:x}" if selected else "0x0"
            ),
            "selected_chrome_title": selected.title if selected else "",
        }
    )
    if selected:
        print(
            f"Selected Chrome window: chrome_pid={selected.pid} "
            f"chrome_hwnd=0x{selected.hwnd:x} title={selected.title!r}"
        )
    return selected


async def _run_test_a(manager, chrome_window, candidate):
    if not _prepare_manual_baseline(
        manager, chrome_window, candidate, "test-a-manual-baseline"
    ):
        print({"test": "A", "status": "NOT_RUN", "reason": "baseline_setup_failed"})
        return None

    result = await asyncio.to_thread(
        _activate_direct_once,
        manager,
        chrome_window,
        "test-a-asyncio-to_thread",
    )
    print({"test": "A", "verified": result["verified"]})
    return result


async def _run_test_b(manager, chrome_window, candidate):
    if not _prepare_manual_baseline(
        manager, chrome_window, candidate, "test-b-manual-baseline"
    ):
        print({"test": "B", "status": "NOT_RUN", "reason": "baseline_setup_failed"})
        return None

    from browser.v3.manager import get_browser_manager
    from browser.v3.sync_proxy import _run_async

    browser_manager = get_browser_manager()
    details = _run_async(browser_manager.ensure_chrome_window())
    print({"test": "B", "result": details})
    return details


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("A", "B"), default="")
    parser.add_argument(
        "--prepare",
        action="store_true",
        help="Require manual foreground setup before running the experiments.",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Print unfiltered EnumWindows diagnostics and exit.",
    )
    parser.add_argument(
        "--chrome-state",
        action="store_true",
        help="Report Chrome process state, threads, flags, and process tree.",
    )
    parser.add_argument(
        "--chrome-launch-experiment",
        action="store_true",
        help="Run the preconditioned normal Chrome launch experiment.",
    )
    parser.add_argument(
        "--experiment-case",
        choices=("auto", "1", "2", "3"),
        default="auto",
        help="Experiment precondition: auto, normal, background, or closed.",
    )
    args = parser.parse_args()

    manager = ChromeWindowManager(launch_timeout=0.1)
    if args.raw:
        return _raw_discovery(manager)
    if args.chrome_state:
        return _chrome_state(manager)
    if args.chrome_launch_experiment:
        return _run_chrome_launch_experiment(manager, args.experiment_case)

    chrome_window = _live_chrome_window(manager)
    if not chrome_window:
        print({"status": "NOT_RUN", "reason": "no_live_chrome_hwnd"})
        return 2

    candidates = _enumerate_non_chrome_windows(manager, chrome_window.pid)
    candidate = _choose_non_chrome_window(candidates)
    print(
        {
            "non_chrome_candidates": candidates,
            "selected_non_chrome_candidate": candidate,
        }
    )
    if not candidate:
        print({"status": "NOT_RUN", "reason": "no_same_desktop_non_chrome_window"})
        return 2

    if not args.prepare:
        print(
            "BASELINE_SETUP_FAILED: automated foreground setup is intentionally "
            "disabled; rerun with --prepare and click the non-Chrome window."
        )
        return 2

    results = []
    if args.only in ("", "A"):
        result_a = await _run_test_a(manager, chrome_window, candidate)
        if result_a is not None:
            results.append(result_a["verified"])

    if args.only in ("", "B"):
        result_b = await _run_test_b(manager, chrome_window, candidate)
        if result_b is not None:
            results.append(bool(result_b.get("foreground_verified")))

    if not results:
        return 2
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
