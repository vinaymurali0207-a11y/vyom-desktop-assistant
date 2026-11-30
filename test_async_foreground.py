import asyncio
import ctypes
from ctypes import wintypes
import subprocess
import json
import threading
import os

user32 = ctypes.WinDLL("user32", use_last_error=True)

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.GetForegroundWindow.restype = wintypes.HWND

def activate():
    print("\n--- WORKER THREAD ---")
    print("PID    :", os.getpid())
    print("Thread :", threading.get_ident())

    raw = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-Process chrome | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1 Id,MainWindowHandle,MainWindowTitle | ConvertTo-Json -Compress)"
        ],
        text=True
    )

    data = json.loads(raw)
    hwnd = wintypes.HWND(int(data["MainWindowHandle"]))

    print("Chrome PID :", data["Id"])
    print("Chrome HWND:", hex(hwnd.value))
    print("Title     :", data["MainWindowTitle"])

    before = user32.GetForegroundWindow()

    print("Before    :", hex(before))

    show = user32.ShowWindow(hwnd, 9)
    bring = user32.BringWindowToTop(hwnd)
    setfg = user32.SetForegroundWindow(hwnd)

    after = user32.GetForegroundWindow() or 0

    print("Show      :", bool(show))
    print("Bring     :", bool(bring))
    print("Set       :", bool(setfg))
    print("After     :", hex(after))
    print("Expected  :", hex(hwnd.value))
    print("SUCCESS   :", after == hwnd.value)

    return after == hwnd.value

async def main():
    print("--- ASYNCIO MAIN ---")
    print("PID    :", os.getpid())
    print("Thread :", threading.get_ident())

    result = await asyncio.to_thread(activate)

    print("\nFINAL RESULT:", result)

asyncio.run(main())
