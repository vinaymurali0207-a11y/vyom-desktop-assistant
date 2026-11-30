import ctypes
import re
import subprocess
from ctypes import wintypes

import pyautogui
import pygetwindow as gw


# =========================================
# WINDOWS POWER MANAGEMENT
# =========================================

HWND_BROADCAST = 0xFFFF
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
MONITOR_POWER_OFF = 2
SMTO_ABORTIFHUNG = 0x0002

EWX_LOGOFF = 0x00000000
SHTDN_REASON_MAJOR_OTHER = 0x00000000
SHTDN_REASON_MINOR_OTHER = 0x00000000
SHTDN_REASON_FLAG_PLANNED = 0x80000000


class BATTERY_REPORTING_SCALE(ctypes.Structure):

    _fields_ = [
        ("Granularity", wintypes.DWORD),
        ("Capacity", wintypes.DWORD),
    ]


class SYSTEM_POWER_CAPABILITIES(ctypes.Structure):

    _fields_ = [
        ("PowerButtonPresent", wintypes.BYTE),
        ("SleepButtonPresent", wintypes.BYTE),
        ("LidPresent", wintypes.BYTE),
        ("SystemS1", wintypes.BYTE),
        ("SystemS2", wintypes.BYTE),
        ("SystemS3", wintypes.BYTE),
        ("SystemS4", wintypes.BYTE),
        ("SystemS5", wintypes.BYTE),
        ("HiberFilePresent", wintypes.BYTE),
        ("FullWake", wintypes.BYTE),
        ("VideoDimPresent", wintypes.BYTE),
        ("ApmPresent", wintypes.BYTE),
        ("UpsPresent", wintypes.BYTE),
        ("ThermalControl", wintypes.BYTE),
        ("ProcessorThrottle", wintypes.BYTE),
        ("ProcessorMinThrottle", wintypes.BYTE),
        ("ProcessorMaxThrottle", wintypes.BYTE),
        ("FastSystemS4", wintypes.BYTE),
        ("Hiberboot", wintypes.BYTE),
        ("WakeAlarmPresent", wintypes.BYTE),
        ("AoAc", wintypes.BYTE),
        ("DiskSpinDown", wintypes.BYTE),
        ("HiberFileType", wintypes.BYTE),
        ("AoAcConnectivitySupported", wintypes.BYTE),
        ("spare3", wintypes.BYTE * 6),
        ("SystemBatteriesPresent", wintypes.BYTE),
        ("BatteriesAreShortTerm", wintypes.BYTE),
        ("BatteryScale", BATTERY_REPORTING_SCALE * 3),
        ("AcOnLineWake", wintypes.INT),
        ("SoftLidWake", wintypes.INT),
        ("RtcWake", wintypes.INT),
        ("MinDeviceWakeState", wintypes.INT),
        ("DefaultLowLatencyWake", wintypes.INT),
    ]


def _windows_dll(name):

    return ctypes.WinDLL(
        name,
        use_last_error=True,
    )


def supports_modern_standby():

    try:
        capabilities = SYSTEM_POWER_CAPABILITIES()
        powrprof = _windows_dll("PowrProf.dll")
        get_capabilities = powrprof.GetPwrCapabilities
        get_capabilities.argtypes = [
            ctypes.POINTER(SYSTEM_POWER_CAPABILITIES),
        ]
        get_capabilities.restype = wintypes.BOOL

        if not get_capabilities(ctypes.byref(capabilities)):
            error = ctypes.get_last_error()
            print(f"Power Manager Error: GetPwrCapabilities failed ({error}).")
            return None

        return bool(capabilities.AoAc)

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return None


def sleep_pc():
    try:
        powrprof = _windows_dll("PowrProf.dll")
        suspend = powrprof.SetSuspendState
        suspend.argtypes = [wintypes.BOOLEAN, wintypes.BOOLEAN, wintypes.BOOLEAN]
        suspend.restype = wintypes.BOOLEAN
        if not suspend(False, False, False):
            error = ctypes.get_last_error()
            message = f"Sleep request failed with Windows error {error}."
            print(f"Power Manager Error: {message}")
            return {
                "success": False,
                "status": "FAILED",
                "message": message,
            }

        return {
            "success": True,
            "status": "SUCCESS",
            "message": "Putting the PC to sleep.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "status": "NOT SUPPORTED",
            "message": f"Could not enter sleep: {error}",
        }


def _run_shutdown_command(*arguments):

    try:
        result = subprocess.run(
            ["shutdown.exe", *arguments],
            capture_output=True,
            text=True,
            check=False,
        )

        if result.returncode != 0:
            message = result.stderr.strip() or result.stdout.strip()
            message = (
                message
                or f"shutdown.exe returned exit code {result.returncode}."
            )
            print(f"Power Manager Error: {message}")
            return {
                "success": False,
                "status": "FAILED",
                "message": message,
            }

        return {
            "success": True,
            "status": "SUCCESS",
            "message": "",
        }

    except OSError as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "status": "FAILED",
            "message": f"Windows power command failed: {error}",
        }


def cancel_shutdown():
    """Cancel a pending shutdown/restart and verify shutdown.exe accepted it."""
    result = _run_shutdown_command("/a")
    result.setdefault("status", "SUCCESS" if result.get("success") else "FAILED")
    if result["success"]:
        result["message"] = "Pending shutdown or restart cancelled."
    return result


def shutdown_pc():

    result = _run_shutdown_command("/s", "/t", "0")
    result.setdefault("status", "SUCCESS" if result.get("success") else "FAILED")

    if result["success"]:
        result["message"] = "Shutting down the PC."

    return result


def restart_pc():

    result = _run_shutdown_command("/r", "/t", "0")
    result.setdefault("status", "SUCCESS" if result.get("success") else "FAILED")

    if result["success"]:
        result["message"] = "Restarting the PC."

    return result


def lock_pc():

    try:
        user32 = _windows_dll("user32.dll")
        user32.LockWorkStation.argtypes = []
        user32.LockWorkStation.restype = wintypes.BOOL

        if not user32.LockWorkStation():
            error = ctypes.get_last_error()
            message = f"LockWorkStation failed with Windows error {error}."
            print(f"Power Manager Error: {message}")
            return {
                "success": False,
                "status": "FAILED",
                "message": message,
            }

        return {
            "success": True,
            "status": "SUCCESS",
            "message": "PC locked.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "status": "NOT SUPPORTED",
            "message": f"Could not lock the PC: {error}",
        }


def sign_out():

    try:
        user32 = _windows_dll("user32.dll")
        user32.ExitWindowsEx.argtypes = [
            wintypes.UINT,
            wintypes.DWORD,
        ]
        user32.ExitWindowsEx.restype = wintypes.BOOL
        reason = (
            SHTDN_REASON_MAJOR_OTHER
            | SHTDN_REASON_MINOR_OTHER
            | SHTDN_REASON_FLAG_PLANNED
        )

        if not user32.ExitWindowsEx(EWX_LOGOFF, reason):
            error = ctypes.get_last_error()
            message = f"ExitWindowsEx failed with Windows error {error}."
            print(f"Power Manager Error: {message}")
            return {
                "success": False,
                "status": "FAILED",
                "message": message,
            }

        return {
            "success": True,
            "status": "SUCCESS",
            "message": "Signing out.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "status": "NOT SUPPORTED",
            "message": f"Could not sign out: {error}",
        }


def hibernate_pc():

    result = _run_shutdown_command("/h")
    result.setdefault("status", "SUCCESS" if result.get("success") else "FAILED")

    if result["success"]:
        result["message"] = "Hibernating the PC."

    return result


def monitor_off():

    try:
        user32 = _windows_dll("user32.dll")
        send_message = user32.SendMessageTimeoutW
        send_message.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
            wintypes.UINT,
            wintypes.UINT,
            ctypes.POINTER(wintypes.WPARAM),
        ]
        send_message.restype = wintypes.LPARAM
        message_result = wintypes.WPARAM()

        result = send_message(
            HWND_BROADCAST,
            WM_SYSCOMMAND,
            SC_MONITORPOWER,
            MONITOR_POWER_OFF,
            SMTO_ABORTIFHUNG,
            5000,
            ctypes.byref(message_result),
        )

        if not result:
            error = ctypes.get_last_error()
            message = f"Monitor power-off failed with Windows error {error}."
            print(f"Power Manager Error: {message}")
            return {
                "success": False,
                "status": "FAILED",
                "message": message,
            }

        return {
            "success": True,
            "status": "SUCCESS",
            "message": "Turning monitor off.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "status": "NOT SUPPORTED",
            "message": f"Could not turn monitor off: {error}",
        }
