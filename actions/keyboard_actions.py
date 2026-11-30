"""
Keyboard and clipboard actions for Vyom.

Every function returns ``{"success": bool, "message": str}``.
"""

import json
import os
import subprocess
import time

import pyautogui
import pyperclip


SUCCESS = "SUCCESS"
FAILED = "FAILED"
NOT_SUPPORTED = "NOT SUPPORTED"


def _result(status, message, **extra):
    result = {
        "success": status == SUCCESS,
        "status": status,
        "message": message,
    }
    result.update(extra)
    return result


def _hotkey(*keys, message):
    try:
        pyautogui.hotkey(*keys)
        return _result(SUCCESS, message, verified="OS accepted keyboard input")
    except Exception as error:
        return _result(FAILED, f"Could not execute {message.lower()}: {error}")


def _press(key, message):
    try:
        pyautogui.press(key)
        return _result(SUCCESS, message, verified="OS accepted keyboard input")
    except Exception as error:
        return _result(FAILED, f"Could not execute {message.lower()}: {error}")


# ---------------------------------------------------------
# Keyboard shortcut actions
# ---------------------------------------------------------

def keyboard_copy():
    return _hotkey("ctrl", "c", message="Copied.")


def keyboard_paste():
    return _hotkey("ctrl", "v", message="Pasted.")


def keyboard_cut():
    return _hotkey("ctrl", "x", message="Cut.")


def keyboard_undo():
    return _hotkey("ctrl", "z", message="Undone.")


def keyboard_redo():
    return _hotkey("ctrl", "y", message="Redone.")


def keyboard_save():
    return _hotkey("ctrl", "s", message="Save shortcut sent.")


def keyboard_save_as():
    return _hotkey("ctrl", "shift", "s", message="Save As shortcut sent.")


def keyboard_select_all():
    return _hotkey("ctrl", "a", message="Select All shortcut sent.")


def keyboard_find():
    return _hotkey("ctrl", "f", message="Find shortcut sent.")


def keyboard_replace():
    return _hotkey("ctrl", "h", message="Replace shortcut sent.")


def keyboard_print():
    pyautogui.hotkey("ctrl", "p")
    return {"success": True, "message": "Print dialog opened."}


def keyboard_new():
    pyautogui.hotkey("ctrl", "n")
    return {"success": True, "message": "New document."}


def keyboard_delete():
    pyautogui.press("delete")
    return {"success": True, "message": "Deleted."}


def keyboard_backspace():
    pyautogui.press("backspace")
    return {"success": True, "message": "Backspace pressed."}


def keyboard_enter():
    pyautogui.press("enter")
    return {"success": True, "message": "Enter pressed."}


def keyboard_escape():
    pyautogui.press("escape")
    return {"success": True, "message": "Escape pressed."}


def keyboard_tab():
    pyautogui.press("tab")
    return {"success": True, "message": "Tab pressed."}


def keyboard_shift_tab():
    pyautogui.hotkey("shift", "tab")
    return {"success": True, "message": "Shift+Tab pressed."}


def keyboard_home():
    pyautogui.press("home")
    return {"success": True, "message": "Home pressed."}


def keyboard_end():
    pyautogui.press("end")
    return {"success": True, "message": "End pressed."}


def keyboard_page_up():
    pyautogui.press("pageup")
    return {"success": True, "message": "Page Up pressed."}


def keyboard_page_down():
    pyautogui.press("pagedown")
    return {"success": True, "message": "Page Down pressed."}


# ---------------------------------------------------------
# Arrow keys
# ---------------------------------------------------------

def keyboard_arrow(direction="down", count=1):
    """Press an arrow key *count* times."""
    direction = str(direction).lower().strip()
    key_map = {"up": "up", "down": "down", "left": "left", "right": "right"}
    key = key_map.get(direction)

    if not key:
        return {
            "success": False,
            "message": f"Unknown arrow direction: {direction}.",
        }

    pyautogui.press(key, presses=max(1, int(count)))
    return {"success": True, "message": f"Arrow {direction} pressed."}


# ---------------------------------------------------------
# Toggle keys
# ---------------------------------------------------------

def keyboard_caps_lock():
    return _press("capslock", "Caps Lock sent.")


def keyboard_num_lock():
    return _press("numlock", "Num Lock sent.")


def keyboard_scroll_lock():
    return _press("scrolllock", "Scroll Lock sent.")


def keyboard_insert():
    return _press("insert", "Insert sent.")


# ---------------------------------------------------------
# System shortcuts
# ---------------------------------------------------------

def keyboard_alt_tab():
    return _hotkey("alt", "tab", message="Alt+Tab sent.")


def keyboard_win_tab():
    return _hotkey("win", "tab", message="Win+Tab sent.")


def keyboard_alt_f4():
    return _hotkey("alt", "f4", message="Alt+F4 sent.")


def keyboard_ctrl_shift_esc():
    return _hotkey("ctrl", "shift", "escape", message="Ctrl+Shift+Esc sent.")


def keyboard_win_key():
    return _press("win", "Windows key sent.")


# ---------------------------------------------------------
# Keyboard backlight (vendor WMI interfaces)
# ---------------------------------------------------------

def _backlight_powershell(script):
    if os.name != "nt":
        raise NotImplementedError
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode == 20:
        raise NotImplementedError
    if completed.returncode:
        raise RuntimeError(completed.stderr.strip() or "Keyboard backlight WMI failed")
    return json.loads(completed.stdout or "{}")


_BACKLIGHT_DISCOVERY = r'''
$classes = Get-CimClass -Namespace root/WMI -ErrorAction SilentlyContinue |
  Where-Object { $_.CimClassName -match '(?i)(keyboard|kbd).*(backlight|light)|(backlight|light).*(keyboard|kbd)' }
if (-not $classes) { exit 20 }
foreach ($class in $classes) {
  $item = Get-CimInstance -Namespace root/WMI -ClassName $class.CimClassName -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($item) {
    $properties = @($class.CimClassProperties.Name)
    $value = $null
    foreach ($name in 'CurrentBrightness','Brightness','BacklightLevel','Level','State') {
      if ($properties -contains $name) { $value = [int]$item.$name; break }
    }
    [pscustomobject]@{Class=$class.CimClassName; Properties=$properties; Value=$value; Methods=@($class.CimClassMethods.Name)} | ConvertTo-Json -Compress
    exit 0
  }
}
exit 20
'''


def _backlight_info():
    return _backlight_powershell(_BACKLIGHT_DISCOVERY)


def _backlight_supported():
    try:
        return _backlight_info()
    except NotImplementedError:
        return None
    except Exception:
        return None


def _set_keyboard_backlight_value(level):
    level = max(0, min(100, int(level)))
    # Invoke only methods exposed by the device's WMI class.  There is no
    # universal Windows keyboard-backlight API; vendor firmware is authoritative.
    script = rf'''
$class = Get-CimClass -Namespace root/WMI -ErrorAction SilentlyContinue |
  Where-Object {{ $_.CimClassName -eq 'PLACEHOLDER' }}
$item = Get-CimInstance -Namespace root/WMI -ClassName 'PLACEHOLDER' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $class -or -not $item) {{ exit 20 }}
$method = @($class.CimClassMethods.Name) | Where-Object {{ $_ -match '^(?i)(SetKeyboardBacklight|SetBacklight|SetBrightness|SetLevel)$' }} | Select-Object -First 1
if (-not $method) {{ exit 21 }}
$parameters = $class.CimClassMethods[$method].Parameters.Keys
$name = $parameters | Where-Object {{ $_ -match '^(?i)(Level|Brightness|Value|State)$' }} | Select-Object -First 1
if (-not $name) {{ exit 21 }}
$args = @{{}}
$args[$name] = [uint32]{level}
$reply = Invoke-CimMethod -InputObject $item -MethodName $method -Arguments $args
if ($reply.ReturnValue -ne 0) {{ exit ([int]$reply.ReturnValue) }}
Start-Sleep -Milliseconds 100
$fresh = Get-CimInstance -Namespace root/WMI -ClassName 'PLACEHOLDER' | Select-Object -First 1
$value = $null
foreach ($property in 'CurrentBrightness','Brightness','BacklightLevel','Level','State') {{
  if ($fresh.PSObject.Properties.Name -contains $property) {{ $value = [int]$fresh.$property; break }}
}}
[pscustomobject]@{{Value=$value}} | ConvertTo-Json -Compress
'''
    info = _backlight_info()
    if not info or not info.get("Class"):
        raise NotImplementedError
    output = _backlight_powershell(script.replace("PLACEHOLDER", info["Class"]))
    actual = output.get("Value")
    if actual is None or abs(int(actual) - level) > 1:
        raise RuntimeError("Keyboard backlight read-back did not match the requested level")
    return int(actual)


def _keyboard_backlight(level=None, change=None, toggle=False):
    info = _backlight_supported()
    if not info:
        return _result(
            NOT_SUPPORTED,
            "This device does not support keyboard backlight control.",
        )
    current = info.get("Value")
    if current is None:
        return _result(
            NOT_SUPPORTED,
            "This device does not support keyboard backlight control.",
        )
    current = int(current)
    if toggle:
        target = 0 if current > 0 else 100
    elif level is not None:
        try:
            target = int(str(level).strip().rstrip("%"))
        except ValueError:
            return _result(FAILED, "Keyboard brightness must be between 0% and 100%.")
    else:
        target = current + int(change or 0)
    if not 0 <= target <= 100:
        return _result(FAILED, "Keyboard brightness must be between 0% and 100%.")
    if target == current:
        return _result(ALREADY, f"Keyboard backlight is already {current}%.")
    try:
        actual = _set_keyboard_backlight_value(target)
        return _result(SUCCESS, f"Keyboard backlight set to {actual}%.", value=actual)
    except NotImplementedError:
        return _result(
            NOT_SUPPORTED,
            "This device does not support keyboard backlight control.",
        )
    except Exception as error:
        return _result(FAILED, f"Keyboard backlight change could not be verified: {error}")


def keyboard_backlight_on():
    return _keyboard_backlight(level=100)


def keyboard_backlight_off():
    return _keyboard_backlight(level=0)


def keyboard_backlight_up():
    return _keyboard_backlight(change=25)


def keyboard_backlight_down():
    return _keyboard_backlight(change=-25)


def keyboard_backlight_toggle():
    return _keyboard_backlight(toggle=True)


def keyboard_backlight_set(value=""):
    return _keyboard_backlight(level=value)


# ---------------------------------------------------------
# Text input
# ---------------------------------------------------------

def type_text(value=""):
    """Type the given text string."""
    if not isinstance(value, str) or not value:
        return {
            "success": False,
            "message": "Text content is required for typing.",
        }

    pyautogui.write(value, interval=0)
    return {"success": True, "message": "Typing completed."}


def press_key(value=""):
    """Press a single key by name (e.g. 'enter', 'f5', 'space')."""
    if not isinstance(value, str) or not value.strip():
        return {
            "success": False,
            "message": "A key name is required.",
        }

    key = value.strip().lower()

    try:
        pyautogui.press(key)
        return {"success": True, "message": f"Pressed {key}."}
    except Exception as error:
        return {
            "success": False,
            "message": f"Could not press {key}: {error}",
        }


def hotkey(value=""):
    """
    Press a hotkey combo. *value* is a ``+``-separated string such as
    ``"ctrl+shift+n"`` or a list of key names.
    """
    if isinstance(value, str):
        keys = [k.strip().lower() for k in value.replace("+", " ").split() if k.strip()]
    elif isinstance(value, (list, tuple)):
        keys = [str(k).strip().lower() for k in value if str(k).strip()]
    else:
        return {
            "success": False,
            "message": "A key combination is required (e.g. 'ctrl+shift+n').",
        }

    if not keys:
        return {
            "success": False,
            "message": "A key combination is required.",
        }

    try:
        pyautogui.hotkey(*keys)
        return {
            "success": True,
            "message": f"Pressed {'+'.join(keys)}.",
        }
    except Exception as error:
        return {
            "success": False,
            "message": f"Hotkey failed: {error}",
        }


# ---------------------------------------------------------
# Clear text
# ---------------------------------------------------------

def clear_text():
    """Select all and delete."""
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.1)
    pyautogui.press("backspace")
    return {"success": True, "message": "Cleared text."}


# ---------------------------------------------------------
# Clipboard helpers
# ---------------------------------------------------------

def read_clipboard():
    """Return the current clipboard text."""
    try:
        text = pyperclip.paste()
        if text and text.strip():
            preview = text[:300] if len(text) > 300 else text
            return {"success": True, "message": preview}
        return {"success": True, "message": "Clipboard is empty."}
    except Exception as error:
        return {
            "success": False,
            "message": f"Could not read clipboard: {error}",
        }


def clear_clipboard():
    """Empty the system clipboard."""
    try:
        pyperclip.copy("")
        return {"success": True, "message": "Clipboard cleared."}
    except Exception as error:
        return {
            "success": False,
            "message": f"Could not clear clipboard: {error}",
        }


def clipboard_history():
    """Open the Windows clipboard history panel (Win+V)."""
    pyautogui.hotkey("win", "v")
    return {"success": True, "message": "Clipboard history opened."}


# ---------------------------------------------------------
# Dispatch table  (used by the action executor)
# ---------------------------------------------------------

KEYBOARD_ACTIONS = {
    "keyboard_copy": keyboard_copy,
    "keyboard_paste": keyboard_paste,
    "keyboard_cut": keyboard_cut,
    "keyboard_undo": keyboard_undo,
    "keyboard_redo": keyboard_redo,
    "keyboard_save": keyboard_save,
    "keyboard_save_as": keyboard_save_as,
    "keyboard_select_all": keyboard_select_all,
    "keyboard_find": keyboard_find,
    "keyboard_replace": keyboard_replace,
    "keyboard_print": keyboard_print,
    "keyboard_new": keyboard_new,
    "keyboard_delete": keyboard_delete,
    "keyboard_backspace": keyboard_backspace,
    "keyboard_enter": keyboard_enter,
    "keyboard_escape": keyboard_escape,
    "keyboard_tab": keyboard_tab,
    "keyboard_shift_tab": keyboard_shift_tab,
    "keyboard_home": keyboard_home,
    "keyboard_end": keyboard_end,
    "keyboard_page_up": keyboard_page_up,
    "keyboard_page_down": keyboard_page_down,
    "keyboard_caps_lock": keyboard_caps_lock,
    "keyboard_num_lock": keyboard_num_lock,
    "keyboard_scroll_lock": keyboard_scroll_lock,
    "keyboard_insert": keyboard_insert,
    "keyboard_alt_tab": keyboard_alt_tab,
    "keyboard_win_tab": keyboard_win_tab,
    "keyboard_alt_f4": keyboard_alt_f4,
    "keyboard_ctrl_shift_esc": keyboard_ctrl_shift_esc,
    "keyboard_win_key": keyboard_win_key,
    "keyboard_backlight_on": keyboard_backlight_on,
    "keyboard_backlight_off": keyboard_backlight_off,
    "keyboard_backlight_up": keyboard_backlight_up,
    "keyboard_backlight_down": keyboard_backlight_down,
    "keyboard_backlight_toggle": keyboard_backlight_toggle,
    "keyboard_backlight_set": keyboard_backlight_set,
    "clear_text": clear_text,
    "read_clipboard": read_clipboard,
    "clear_clipboard": clear_clipboard,
    "clipboard_history": clipboard_history,
}
