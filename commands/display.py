"""Windows display capability and brightness helpers.

The public helpers deliberately perform a read-back after every write.  A
successful API call only means that Windows accepted the request; it does not
mean that the panel or monitor applied it.
"""

import ctypes
import logging
import os
import subprocess
from ctypes import wintypes


logger = logging.getLogger(__name__)

SUCCESS = "SUCCESS"
FAILED = "FAILED"
NOT_SUPPORTED = "NOT SUPPORTED"
PERMISSION_DENIED = "PERMISSION DENIED"
ALREADY = "ALREADY IN DESIRED STATE"
UNKNOWN = "UNKNOWN ERROR"


def _result(status, message, **extra):
    result = {
        "success": status in (SUCCESS, ALREADY),
        "status": status,
        "message": message,
    }
    result.update(extra)
    return result


def _powershell(script):
    if os.name != "nt":
        raise OSError("Windows PowerShell is unavailable on this operating system")
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(completed.stderr.strip() or "PowerShell command failed")
    return completed.stdout.strip()


def _wmi_brightness():
    output = _powershell(
        "$m = Get-CimInstance -Namespace root/WMI "
        "-ClassName WmiMonitorBrightness | Select-Object -First 1; "
        "if (-not $m) { exit 2 }; "
        "[int]$m.CurrentBrightness"
    )
    if not output:
        raise RuntimeError("WMI returned no brightness value")
    return int(output.splitlines()[-1].strip())


def get_wmi_brightness():
    """Return the internal-panel brightness, or raise if WMI is unavailable."""
    return max(0, min(100, _wmi_brightness()))


def set_wmi_brightness(level):
    level = max(0, min(100, int(level)))
    _powershell(
        "$method = Get-CimInstance -Namespace root/WMI "
        "-ClassName WmiMonitorBrightnessMethods | Select-Object -First 1; "
        "if (-not $method) { exit 3 }; "
        f"$result = $method.WmiSetBrightness(1, {level}); "
        "if ($result.ReturnValue -ne 0) { exit $result.ReturnValue }"
    )
    actual = get_wmi_brightness()
    if abs(actual - level) > 1:
        raise RuntimeError(f"WMI brightness read-back was {actual}%")
    return actual


class _PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [
        ("hPhysicalMonitor", wintypes.HANDLE),
        ("szPhysicalMonitorDescription", wintypes.WCHAR * 128),
    ]


def _ddc_handles():
    """Yield physical monitor handles exposed by dxva2.dll."""
    if os.name != "nt":
        return []

    try:
        user32 = ctypes.WinDLL("user32.dll", use_last_error=True)
        dxva2 = ctypes.WinDLL("dxva2.dll", use_last_error=True)
        enum_monitors = user32.EnumDisplayMonitors
        enum_monitors.argtypes = [
            wintypes.HDC,
            ctypes.POINTER(wintypes.RECT),
            ctypes.c_void_p,
            wintypes.LPARAM,
        ]
        enum_monitors.restype = wintypes.BOOL
        dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, ctypes.POINTER(wintypes.DWORD)]
        dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.restype = wintypes.BOOL
        dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, wintypes.DWORD, ctypes.POINTER(_PHYSICAL_MONITOR)]
        dxva2.GetPhysicalMonitorsFromHMONITOR.restype = wintypes.BOOL
        callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL,
            wintypes.HMONITOR,
            wintypes.HDC,
            ctypes.POINTER(wintypes.RECT),
            wintypes.LPARAM,
        )
        handles = []

        def callback(monitor, _hdc, _rect, _data):
            count = wintypes.DWORD()
            if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(
                monitor, ctypes.byref(count)
            ):
                return True
            physical = (_PHYSICAL_MONITOR * count.value)()
            if not dxva2.GetPhysicalMonitorsFromHMONITOR(
                monitor, count, physical
            ):
                return True
            handles.extend(physical[i] for i in range(count.value))
            return True

        callback = callback_type(callback)
        if not enum_monitors(None, None, callback, 0):
            return []
        return handles
    except (AttributeError, OSError, ctypes.ArgumentError):
        logger.debug("Windows Monitor Configuration API is unavailable", exc_info=True)
        return []


def get_ddc_brightness():
    """Return DDC/CI brightness values for external/physical monitors."""
    if os.name != "nt":
        return []
    try:
        dxva2 = ctypes.WinDLL("dxva2.dll", use_last_error=True)
        dxva2.GetVCPFeatureAndVCPFeatureReply.argtypes = [
            wintypes.HANDLE,
            wintypes.BYTE,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        dxva2.GetVCPFeatureAndVCPFeatureReply.restype = wintypes.BOOL
        dxva2.DestroyPhysicalMonitor.argtypes = [wintypes.HANDLE]
        dxva2.DestroyPhysicalMonitor.restype = wintypes.BOOL
        values = []
        monitors = _ddc_handles()
        for monitor in monitors:
            current = wintypes.DWORD()
            maximum = wintypes.DWORD()
            value_type = wintypes.DWORD()
            try:
                ok = dxva2.GetVCPFeatureAndVCPFeatureReply(
                    monitor.hPhysicalMonitor,
                    0x10,
                    ctypes.byref(value_type),
                    ctypes.byref(current),
                    ctypes.byref(maximum),
                )
                if ok and maximum.value:
                    values.append(
                        round(current.value * 100 / maximum.value)
                    )
            finally:
                dxva2.DestroyPhysicalMonitor(monitor.hPhysicalMonitor)
        return values
    except (AttributeError, OSError, ctypes.ArgumentError):
        logger.debug("DDC/CI brightness read failed", exc_info=True)
        return []


def set_ddc_brightness(level):
    """Set and verify DDC/CI brightness on all compatible physical monitors."""
    if os.name != "nt":
        raise OSError("DDC/CI is only available on Windows")
    level = max(0, min(100, int(level)))
    dxva2 = ctypes.WinDLL("dxva2.dll", use_last_error=True)
    dxva2.GetVCPFeatureAndVCPFeatureReply.argtypes = [
        wintypes.HANDLE,
        wintypes.BYTE,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    dxva2.GetVCPFeatureAndVCPFeatureReply.restype = wintypes.BOOL
    dxva2.SetVCPFeature.argtypes = [wintypes.HANDLE, wintypes.BYTE, wintypes.DWORD]
    dxva2.SetVCPFeature.restype = wintypes.BOOL
    dxva2.DestroyPhysicalMonitor.argtypes = [wintypes.HANDLE]
    dxva2.DestroyPhysicalMonitor.restype = wintypes.BOOL
    monitors = _ddc_handles()
    if not monitors:
        raise RuntimeError("No physical monitors were exposed by Windows")
    applied = 0
    try:
        for monitor in monitors:
            current = wintypes.DWORD()
            maximum = wintypes.DWORD()
            value_type = wintypes.DWORD()
            try:
                if not dxva2.GetVCPFeatureAndVCPFeatureReply(
                    monitor.hPhysicalMonitor,
                    0x10,
                    ctypes.byref(value_type),
                    ctypes.byref(current),
                    ctypes.byref(maximum),
                ) or not maximum.value:
                    continue
                target = round(level * maximum.value / 100)
                if not dxva2.SetVCPFeature(
                    monitor.hPhysicalMonitor, 0x10, target
                ):
                    continue
                applied += 1
            finally:
                dxva2.DestroyPhysicalMonitor(monitor.hPhysicalMonitor)
    except (AttributeError, OSError, ctypes.ArgumentError) as error:
        raise RuntimeError(f"DDC/CI brightness write failed: {error}") from error

    if not applied:
        raise RuntimeError("No monitor accepted the DDC/CI brightness command")

    values = get_ddc_brightness()
    if not values or any(abs(value - level) > 3 for value in values):
        raise RuntimeError(f"DDC/CI brightness read-back did not reach {level}%")
    return round(sum(values) / len(values))


def _sbc_get(brightness):
    values = brightness.get_brightness(display=0)
    if isinstance(values, (list, tuple)):
        values = values[0] if values else None
    if values is None:
        raise RuntimeError("Brightness library returned no value")
    return max(0, min(100, int(values)))


def set_library_brightness(level=None, change=None):
    """Use screen-brightness-control only when it can prove the new value."""
    try:
        import screen_brightness_control as brightness
    except ImportError as error:
        raise NotImplementedError("screen-brightness-control is not installed") from error

    current = _sbc_get(brightness)
    target = int(level) if level is not None else current + int(change or 0)
    target = max(0, min(100, target))
    brightness.set_brightness(target, display=0)
    actual = _sbc_get(brightness)
    if abs(actual - target) > 2:
        raise RuntimeError(f"Brightness read-back was {actual}%")
    return actual


def set_brightness(level=None, change=None):
    """Try WMI, DDC/CI, then the optional library, always reading back."""
    level = int(level) if level is not None else None
    errors = []
    if level is None:
        try:
            current = get_wmi_brightness()
            level = max(0, min(100, current + int(change or 0)))
        except Exception as error:
            errors.append(f"WMI read: {error}")
            try:
                current = get_ddc_brightness()[0]
                level = max(0, min(100, current + int(change or 0)))
            except Exception as ddc_error:
                errors.append(f"DDC read: {ddc_error}")

    backends = (
        ("WMI", set_wmi_brightness),
        ("DDC/CI", set_ddc_brightness),
        ("screen-brightness-control", set_library_brightness),
    )
    for name, setter in backends:
        try:
            actual = setter(level) if name != "screen-brightness-control" else setter(level=level)
            return _result(
                ALREADY if actual == level and change == 0 else SUCCESS,
                f"Brightness set to {actual}%.",
                value=actual,
                backend=name,
            )
        except NotImplementedError as error:
            errors.append(str(error))
        except Exception as error:
            errors.append(f"{name}: {error}")

    ddc_values = get_ddc_brightness()
    if not ddc_values and not errors:
        return _result(NOT_SUPPORTED, "This device does not expose a controllable display brightness interface.")
    external = bool(ddc_values)
    message = (
        "Brightness control is not supported for this external monitor."
        if external
        else "Windows could not verify a brightness change on this device."
    )
    if any("access denied" in error.lower() for error in errors):
        return _result(
            PERMISSION_DENIED,
            "Windows denied access to the display brightness interface.",
            diagnostics=errors,
        )
    return _result(NOT_SUPPORTED, message, diagnostics=errors)


def get_display_capabilities():
    """Return non-invasive capability information for diagnostics/tests."""
    wmi = None
    try:
        wmi = get_wmi_brightness()
    except Exception:
        pass
    ddc = get_ddc_brightness()
    return {
        "wmi_brightness": wmi,
        "ddc_brightness": ddc,
        "external_monitors": bool(ddc),
        "desktop_or_unsupported": wmi is None and not ddc,
    }
