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

    modern_standby = supports_modern_standby()

    if modern_standby is None:
        return {
            "success": False,
            "message": "Could not determine the available Windows sleep state.",
        }

    if not modern_standby:
        return {
            "success": False,
            "message": (
                "Modern Standby (S0 Low Power Idle) "
                "is not supported on this device."
            ),
        }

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
            message = f"Modern Standby request failed with Windows error {error}."
            print(f"Power Manager Error: {message}")
            return {
                "success": False,
                "message": message,
            }

        return {
            "success": True,
            "message": "Entering Modern Standby.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not enter Modern Standby: {error}",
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
                "message": message,
            }

        return {
            "success": True,
            "message": "",
        }

    except OSError as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "message": f"Windows power command failed: {error}",
        }


def shutdown_pc():

    result = _run_shutdown_command("/s", "/t", "0")

    if result["success"]:
        result["message"] = "Shutting down the PC."

    return result


def restart_pc():

    result = _run_shutdown_command("/r", "/t", "0")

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
                "message": message,
            }

        return {
            "success": True,
            "message": "PC locked.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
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
                "message": message,
            }

        return {
            "success": True,
            "message": "Signing out.",
        }

    except (AttributeError, OSError) as error:
        print(f"Power Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not sign out: {error}",
        }


# =========================================
# WINDOWS COMMANDS
# =========================================

def handle_windows(text):

    text = text.lower().strip()

    # =====================================
    # REMOVE PUNCTUATION
    # =====================================

    text = re.sub(
        r"[^\w\s]",
        "",
        text
    )

    # =====================================
    # STT NORMALIZATION
    # =====================================

    replacements = {

    "di": "the",

    "switch the window": "switch window",
    "switch to another window": "switch window",
    "switch another window": "switch window",

    "change the window": "switch window",
    "change window": "switch window",

    "next window": "switch window",

    "go to another window": "switch window",

    "move to another window": "switch window"

}

    for old, new in replacements.items():

        text = text.replace(
            old,
            new
        )

    # =====================================
    # GET ACTIVE WINDOW
    # =====================================

    active_window = ""

    try:

        current = gw.getActiveWindow()

        if current:

            active_window = (
                current.title.lower()
            )

    except:

        pass

    # =====================================
    # SWITCH TO SPECIFIC APP
    # =====================================

    if text.startswith("switch to"):

        target = (
            text.replace(
                "switch to",
                ""
            ).strip()
        )

        # =================================
        # REMOVE DUPLICATES
        # =================================

        target = " ".join(
            dict.fromkeys(
                target.split()
            )
        )

        try:

            windows = gw.getAllTitles()

            for title in windows:

                lower_title = title.lower()

                # =============================
                # CHROME
                # =============================

                if (
                    target == "chrome"
                    and
                    "chrome" in lower_title
                ):

                    win = gw.getWindowsWithTitle(
                        title
                    )[0]

                    try:

                        if win.isMinimized:

                            win.restore()

                        win.activate()

                    except:

                        pass

                    return {
                        "success": True,
                        "reply":
                        "Switched to Chrome."
                    }

                # =============================
                # VS CODE
                # =============================

                if (
                    target == "vscode"
                    or
                    target == "vs code"
                ):

                    if (
                        "visual studio code"
                        in lower_title
                        or
                        "code" in lower_title
                    ):

                        win = (
                            gw.getWindowsWithTitle(
                                title
                            )[0]
                        )

                        try:

                            if win.isMinimized:

                                win.restore()

                            win.activate()

                        except:

                            pass

                        return {
                            "success": True,
                            "reply":
                            "Switched to VS Code."
                        }

                # =============================
                # NOTEPAD
                # =============================

                if (
                    target == "notepad"
                    and
                    "notepad" in lower_title
                ):

                    win = gw.getWindowsWithTitle(
                        title
                    )[0]

                    try:

                        if win.isMinimized:

                            win.restore()

                        win.activate()

                    except:

                        pass

                    return {
                        "success": True,
                        "reply":
                        "Switched to Notepad."
                    }

            return {
                "success": True,
                "reply":
                f"{target} window not found."
            }

        except Exception as e:

            print(e)

            return {
                "success": True,
                "reply":
                "Failed to switch app."
            }

    # =====================================
    # NEW TAB
    # =====================================

    if "new tab" in text:

        pyautogui.keyDown("ctrl")

        pyautogui.press("t")

        pyautogui.keyUp("ctrl")

        return {
            "success": True,
            "reply": "Opened new tab."
        }

    # =====================================
    # NEW WINDOW
    # =====================================

    if "new window" in text:

        # =================================
        # VS CODE
        # =================================

        if (
            "visual studio code"
            in active_window
            or
            "code"
            in active_window
        ):

            pyautogui.keyDown("ctrl")

            pyautogui.keyDown("shift")

            pyautogui.press("n")

            pyautogui.keyUp("shift")

            pyautogui.keyUp("ctrl")

        # =================================
        # NORMAL APPS
        # =================================

        else:

            pyautogui.keyDown("ctrl")

            pyautogui.press("n")

            pyautogui.keyUp("ctrl")

        return {
            "success": True,
            "reply": "Opened new window."
        }

    # =====================================
    # SWITCH WINDOW
    # =====================================

    if (
        "switch window" in text
        or
        "another window" in text
    ):

        pyautogui.keyDown("alt")

        pyautogui.press("tab")

        pyautogui.keyUp("alt")

        return {
            "success": True,
            "reply": "Switching window."
        }

    # =====================================
    # CLOSE WINDOW
    # =====================================

    if text.startswith("close"):

        pyautogui.keyDown("alt")

        pyautogui.press("f4")

        pyautogui.keyUp("alt")

        return {
            "success": True,
            "reply": "Closing window."
        }

    # =====================================
    # MINIMIZE WINDOW
    # =====================================

    if "minimize" in text:

        pyautogui.hotkey(
            "win",
            "down"
        )

        return {
            "success": True,
            "reply": "Minimizing window."
        }

    # =====================================
    # MAXIMIZE WINDOW
    # =====================================

    if "maximize" in text:

        pyautogui.hotkey(
            "win",
            "up"
        )

        return {
            "success": True,
            "reply": "Maximizing window."
        }

    # =====================================
    # NO MATCH
    # =====================================

    return {
        "success": False,
        "reply": ""
    }
