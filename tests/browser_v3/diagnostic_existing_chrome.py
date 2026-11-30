"""Minimal Browser V3 diagnostic; never launches Chrome or creates a page."""

import asyncio
import json
from pathlib import Path
import sys
import threading
from urllib.error import URLError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser.v3.window_manager import ChromeWindowManager


CDP_BASE = "http://127.0.0.1:9222"


def log(stage, message):
    try:
        loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        loop_id = None
    print(
        f"[{stage}] {message} thread={threading.get_ident()} loop={loop_id}",
        flush=True,
    )


def get_json(path):
    with urlopen(CDP_BASE + path, timeout=2) as response:
        return json.load(response)


def print_profile_and_windows():
    manager = ChromeWindowManager(launch_timeout=0.2)
    pids = manager.find_chrome_pids()
    log("window", f"pids={pids}")
    log("window", f"profile={manager._normal_profile_details()}")
    for pid in pids:
        try:
            import psutil

            process = psutil.Process(pid)
            log("profile", f"pid={pid} cmdline={process.cmdline()}")
        except Exception as error:
            log("profile", f"pid={pid} cmdline_error={error}")
    windows = manager.enumerate_chrome_windows(pids)
    log("window", f"windows={[window.to_dict() for window in windows]}")
    return windows


async def run():
    windows = print_profile_and_windows()
    if not windows:
        log("window", "Chrome processes exist, but no verified top-level browser HWND was found")
        print("Stage: window")
        print("Chrome is running, but its browser window was not found.")
        return 3
    try:
        version = get_json("/json/version")
        targets = get_json("/json/list")
    except (OSError, URLError, ValueError) as error:
        log("cdp", f"CDP_AVAILABLE=False error={error}")
        print("Stage: cdp")
        print("Chrome window was verified, but CDP is unavailable.")
        return 2

    log("cdp", f"CDP_AVAILABLE=True")
    log("cdp", f"CDP_BROWSER={version.get('Browser')}")
    log("cdp", f"CDP_ENDPOINT={version.get('webSocketDebuggerUrl')}")
    log("cdp", f"TARGET_COUNT={len(targets)}")

    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp(CDP_BASE)
        log("connect", f"browser_type={type(browser).__name__} connected={browser.is_connected()}")
        contexts = list(browser.contexts)
        log("context", f"count={len(contexts)} types={[type(context).__name__ for context in contexts]}")
        pages = [page for context in contexts for page in context.pages]
        log("page", f"count={len(pages)}")
        for index, page in enumerate(pages):
            log("page", f"index={index} type={type(page).__name__} url={page.url} closed={page.is_closed()} title={await page.title()}")
        usable = [page for page in pages if not page.is_closed() and page.url and not page.url.startswith("about:")]
        if not usable:
            log("page", "no existing usable page; stopping without creating one")
            return 3
        page = usable[0]
        await page.goto("https://www.google.com", wait_until="domcontentloaded", timeout=30000)
        log("navigate", f"google_url={page.url} title={await page.title()}")
        body = await page.locator("body").inner_text()
        log("dom", f"google_body_chars={len(body)}")
        await page.goto("https://www.youtube.com", wait_until="domcontentloaded", timeout=30000)
        log("navigate", f"youtube_url={page.url} title={await page.title()}")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
