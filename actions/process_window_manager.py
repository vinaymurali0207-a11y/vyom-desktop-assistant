import subprocess

import psutil
import pygetwindow as gw
import win32con
import win32gui
import win32process

from core.app_aliases import ALIASES


def _normalized(value):

    return "".join(
        character
        for character in value.lower()
        if character.isalnum()
    )


def _process_targets(value):

    target = value.lower().removesuffix(".exe").strip()
    targets = {target}

    if target in ALIASES:
        targets.add(ALIASES[target])

    for alias, app in ALIASES.items():

        if target == app:
            targets.add(alias)

    return {
        _normalized(name)
        for name in targets
        if name
    }


def _log_process_error(process, error):

    process_id = getattr(process, "pid", "unknown")
    print(f"Process Manager: skipped PID {process_id}: {error}")


def _matching_processes(value):

    if not isinstance(value, str) or not value.strip():
        raise ValueError("An application or process name is required.")

    targets = _process_targets(value)
    matches = []

    for process in psutil.process_iter(["name", "exe", "cmdline"]):

        try:
            info = process.info
            name = info.get("name") or ""
            executable = info.get("exe") or ""
            command = " ".join(info.get("cmdline") or [])
            process_name = _normalized(name.lower().removesuffix(".exe"))
            process_details = _normalized(f"{executable} {command}")

            if any(
                target == process_name
                or (len(target) >= 4 and target in process_details)
                for target in targets
            ):
                matches.append(process)

        except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess) as error:
            _log_process_error(process, error)

    return matches


def _request_window_close(processes):

    process_ids = {
        process.pid
        for process in processes
    }
    closed_process_ids = set()

    def close_window(window_handle, _extra):

        _, process_id = win32process.GetWindowThreadProcessId(window_handle)

        if (
            process_id in process_ids
            and win32gui.IsWindowVisible(window_handle)
        ):
            win32gui.PostMessage(
                window_handle,
                win32con.WM_CLOSE,
                0,
                0,
            )
            closed_process_ids.add(process_id)

    win32gui.EnumWindows(close_window, None)
    return closed_process_ids


def _wait_for_exit(processes, timeout):

    _, alive = psutil.wait_procs(processes, timeout=timeout)

    if alive:
        process_ids = ", ".join(str(process.pid) for process in alive)
        print(f"Process Manager: processes still running: {process_ids}")
        return False

    return True


def close_app(value):

    try:
        processes = _matching_processes(value)

        if not processes:
            message = f"{value} is not running."
            print(f"Process Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        closed_process_ids = _request_window_close(processes)

        if closed_process_ids:
            window_processes = [
                process
                for process in processes
                if process.pid in closed_process_ids
            ]

            if not _wait_for_exit(window_processes, timeout=5):
                return {
                    "success": False,
                    "message": f"{value} did not close within five seconds.",
                }

            return {
                "success": True,
                "message": f"Closed {value}.",
            }

        for process in processes:
            process.terminate()

        if not _wait_for_exit(processes, timeout=5):
            return {
                "success": False,
                "message": f"{value} did not close within five seconds.",
            }

        return {
            "success": True,
            "message": f"Closed {value}.",
        }

    except Exception as error:
        print(f"Process Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not close {value}: {error}",
        }


def kill_process(value):

    try:
        processes = _matching_processes(value)

        if not processes:
            message = f"{value} is not running."
            print(f"Process Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        for process in processes:
            process.kill()

        if not _wait_for_exit(processes, timeout=5):
            return {
                "success": False,
                "message": f"Could not force-close every {value} process.",
            }

        return {
            "success": True,
            "message": f"Force-closed {value}.",
        }

    except Exception as error:
        print(f"Process Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not force-close {value}: {error}",
        }


def restart_app(value):

    try:
        processes = _matching_processes(value)

        if not processes:
            message = f"{value} is not running."
            print(f"Process Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        process = min(
            processes,
            key=lambda item: len(item.info.get("cmdline") or [])
        )
        command = process.info.get("cmdline") or []
        executable = process.info.get("exe")

        if not command and executable:
            command = [executable]

        if not command:
            message = f"Could not determine how to restart {value}."
            print(f"Process Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        for running_process in processes:
            running_process.terminate()

        _, alive = psutil.wait_procs(processes, timeout=5)

        for running_process in alive:
            running_process.kill()

        if alive and not _wait_for_exit(alive, timeout=5):
            return {
                "success": False,
                "message": f"{value} did not stop, so it was not restarted.",
            }

        subprocess.Popen(command)
        return {
            "success": True,
            "message": f"Restarted {value}.",
        }

    except Exception as error:
        print(f"Process Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not restart {value}: {error}",
        }


def list_running_apps(_value=""):

    try:
        applications = set()

        for process in psutil.process_iter(["name"]):

            try:
                name = process.info.get("name") or ""

                if name:
                    applications.add(name.lower().removesuffix(".exe"))

            except (
                psutil.AccessDenied,
                psutil.NoSuchProcess,
                psutil.ZombieProcess,
            ) as error:
                _log_process_error(process, error)

        print("\nRunning applications:")

        sorted_applications = sorted(applications, key=str.lower)

        for application in sorted_applications:
            print(application)

        if not sorted_applications:
            return {
                "success": True,
                "message": "No running applications were found.",
            }

        return {
            "success": True,
            "message": (
                "Running applications: "
                + ", ".join(sorted_applications)
            ),
        }

    except Exception as error:
        print(f"Process Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not list running applications: {error}",
        }


def _find_window(value=""):

    target = value.lower().strip() if isinstance(value, str) else ""

    if not target or target in ("current", "current window", "this window"):
        return gw.getActiveWindow()

    for window in gw.getAllWindows():

        if target in window.title.lower():
            return window

    return None


def get_active_window_title():

    try:
        window = gw.getActiveWindow()
        return window.title if window else ""

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return ""


def _activate_window(window):

    if window.isMinimized:
        window.restore()

    window.activate()
    return True


def minimize_window(value=""):

    try:
        window = _find_window(value)

        if not window:
            message = f"{value or 'Current'} window was not found."
            print(f"Window Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        title = window.title
        window.minimize()
        return {
            "success": True,
            "message": f"Minimized {title}.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not minimize the window: {error}",
        }


def maximize_window(value=""):

    try:
        window = _find_window(value)

        if not window:
            message = f"{value or 'Current'} window was not found."
            print(f"Window Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        title = window.title
        window.maximize()
        return {
            "success": True,
            "message": f"Maximized {title}.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not maximize the window: {error}",
        }


def restore_window(value=""):

    try:
        window = _find_window(value)

        if not window:
            message = f"{value or 'Current'} window was not found."
            print(f"Window Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        title = window.title
        window.restore()
        return {
            "success": True,
            "message": f"Restored {title}.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not restore the window: {error}",
        }


def switch_window(value=""):

    try:

        if value and value.lower().strip() not in ("next", "next window"):
            window = _find_window(value)

            if not window:
                message = f"{value} window was not found."
                print(f"Window Manager: {message}")
                return {
                    "success": False,
                    "message": message,
                }

            if not _activate_window(window):
                return {
                    "success": False,
                    "message": f"Could not switch to {value}.",
                }

            return {
                "success": True,
                "message": f"Switched to {window.title}.",
            }

        windows = [
            window
            for window in gw.getAllWindows()
            if window.title.strip()
        ]

        if not windows:
            print("Window Manager: no windows are available.")
            return {
                "success": False,
                "message": "No windows are available to switch to.",
            }

        active = gw.getActiveWindow()
        active_index = windows.index(active) if active in windows else -1
        window = windows[(active_index + 1) % len(windows)]

        if not _activate_window(window):
            return {
                "success": False,
                "message": "Could not switch windows.",
            }

        return {
            "success": True,
            "message": f"Switched to {window.title}.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not switch windows: {error}",
        }


def bring_to_front(value):

    try:
        window = _find_window(value)

        if not window:
            message = f"{value or 'Requested'} window was not found."
            print(f"Window Manager: {message}")
            return {
                "success": False,
                "message": message,
            }

        if not _activate_window(window):
            return {
                "success": False,
                "message": f"Could not bring {value} to the front.",
            }

        return {
            "success": True,
            "message": f"Brought {window.title} to the front.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not bring the window to the front: {error}",
        }


def snap_window(value=""):
    """Snap the current window using Win+Arrow keys."""

    try:
        direction = str(value).lower().strip() if value else ""

        snap_keys = {
            "left": ("win", "left"),
            "right": ("win", "right"),
            "up": ("win", "up"),
            "top": ("win", "up"),
            "down": ("win", "down"),
            "bottom": ("win", "down"),
            "maximize": ("win", "up"),
            "minimize": ("win", "down"),
        }

        keys = snap_keys.get(direction)

        if not keys:
            return {
                "success": False,
                "message": (
                    f"Unknown snap direction: {value}. "
                    "Use left, right, up, or down."
                ),
            }

        import pyautogui
        pyautogui.hotkey(*keys)

        return {
            "success": True,
            "message": f"Snapped window {direction}.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not snap window: {error}",
        }


def new_window():
    """Open a new window for the current application (Ctrl+N)."""

    try:
        import pyautogui
        pyautogui.hotkey("ctrl", "n")

        return {
            "success": True,
            "message": "Opened a new window.",
        }

    except Exception as error:
        print(f"Window Manager Error: {error}")
        return {
            "success": False,
            "message": f"Could not open new window: {error}",
        }

