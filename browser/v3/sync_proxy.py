"""
Browser V3 - Synchronous Proxy

Provides a synchronous API that mirrors BrowserController (V2), but internally
delegates all calls to the BrowserManager (V3) singleton.

This is the ONLY module that bridge-code (sites/, actions/, core/) should import.
No production code may instantiate BrowserController directly.
"""

import asyncio
import threading
import logging
from memory import recall, remember
from browser.v3.exceptions import BrowserReentrancyError

logger = logging.getLogger(__name__)


_background_loop = None
_background_thread = None
_loop_lock = threading.Lock()


def _get_background_loop():
    """Get or create the dedicated background event loop thread for sync_proxy."""
    global _background_loop, _background_thread
    with _loop_lock:
        if _background_loop is None or _background_loop.is_closed() or (_background_thread and not _background_thread.is_alive()):
            _background_loop = asyncio.new_event_loop()

            def run_loop(loop):
                asyncio.set_event_loop(loop)
                loop.run_forever()

            _background_thread = threading.Thread(target=run_loop, args=(_background_loop,), daemon=True)
            _background_thread.start()
        return _background_loop


def _run_async(coro):
    """
    Run an async coroutine synchronously on the dedicated background event loop thread.
    This guarantees that all Playwright async calls run on the exact same loop thread.
    """
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None

    from browser.v3.lifecycle import run_public_call

    bg_loop = _get_background_loop()
    if current_loop is bg_loop:
        # The synchronous proxy cannot block its owner loop, and returning a
        # coroutine would silently break the synchronous API contract.
        close = getattr(coro, "close", None)
        if callable(close):
            close()
        raise BrowserReentrancyError(
            "synchronous browser proxy cannot be called from its owner event loop"
        )

    future = asyncio.run_coroutine_threadsafe(run_public_call(coro), bg_loop)
    return future.result(timeout=60)


def _ensure_initialized(focus_window=False):
    """Ensure BrowserManager is initialized before any browser action."""
    from browser.v3.manager import get_browser_manager
    mgr = get_browser_manager()

    # Explicit foreground activation is a Windows UI operation.  It must run
    # on the application/caller thread, before any work is submitted to the
    # BrowserManager loop.  Playwright objects remain exclusively owned by
    # that loop; this only touches ChromeWindowManager/Win32 HWND state.
    if focus_window:
        window_status = mgr.ensure_chrome_window_on_caller_thread()
        if not window_status or not window_status.get("success"):
            message = (window_status or {}).get(
                "message",
                "Chrome's browser window could not be verified in the foreground.",
            )
            if not str(message).startswith("Stage:"):
                message = f"Stage: window\n{message}"
            raise RuntimeError(message)

    # All Playwright state inspection is dispatched to the manager's owning
        # loop.  The caller thread must never touch Browser/Page objects directly.
    try:
        if not mgr.is_ready:
            initialized = _run_async(
                # Window activation has already completed synchronously above.
                mgr.initialize(focus_window=False)
            )
            if not initialized:
                raise RuntimeError("Browser initialization failed.")
        else:
            _run_async(mgr.ensure_healthy())
    except Exception as error:
        status = mgr.last_window_status
        if status and status.get("success") and "Stage: cdp" not in str(error):
            raise RuntimeError(
                "Chrome is visible, but Vyom could not establish browser control."
            ) from error
        raise
    return mgr


class SyncBrowserProxy:
    """
    Synchronous proxy over BrowserManager (V3).

    Exposes the same public API as BrowserController (V2) so that callers
    in sites/, actions/, and core/ can be swapped with a one-line import
    change, without any async refactoring.

    IMPORTANT: This class MUST NOT store any Playwright objects.
    It always goes through BrowserManager for all operations.
    """

    # -------------------------
    # Browser lifecycle
    # -------------------------

    def normalize_browser_name(self, browser_name=""):
        """Normalize browser name (always 'chrome')."""
        value = str(browser_name or "").lower().strip()
        if not value:
            return ""
        if value in ("chrome", "google chrome", "googlechrome"):
            return "chrome"
        if value in ("edge", "microsoft edge", "ms edge", "msedge"):
            return "edge"
        return ""

    def detect_current_browser(self):
        """Returns the current browser name from memory."""
        return recall("current_browser") or "chrome"

    def launch_browser(self, browser_name="chrome", focus_window=False):
        """Ensure BrowserManager is initialized.

        Foreground activation is opt-in because background browser work may
        legitimately run without disturbing the user's active application.
        The explicit ``Open Chrome`` action opts in and requires HWND proof.
        """
        mgr = _ensure_initialized(focus_window=focus_window)
        remember("current_browser", browser_name or "chrome")
        return bool(mgr)

    def close_browser(self, browser_name=""):
        """Shutdown BrowserManager."""
        from browser.v3.manager import get_browser_manager
        mgr = get_browser_manager()
        return bool(_run_async(mgr.shutdown()))

    # -------------------------
    # Navigation
    # -------------------------

    def open_url(self, url, browser_name=""):
        """Navigate to a URL using BrowserManager."""
        if not isinstance(url, str) or not url.strip():
            raise ValueError("A URL is required.")
        mgr = _ensure_initialized()
        success = _run_async(mgr.navigate(url))
        if not success:
            raise RuntimeError("Could not navigate to the requested URL.")
        current_url = mgr.current_url or url
        remember("current_url", current_url)
        remember("last_url", current_url)
        return current_url

    def get_current_url(self):
        """Get current URL."""
        mgr = _ensure_initialized()
        return mgr.current_url or recall("current_url") or ""

    def peek_current_url(self):
        """Peek at current URL without initializing."""
        from browser.v3.manager import get_browser_manager
        mgr = get_browser_manager()
        return mgr.current_url or recall("current_url") or ""

    def current_url(self):
        return self.get_current_url()

    def get_page_title(self):
        """Get current page title."""
        mgr = _ensure_initialized()
        return mgr.current_title or recall("current_page_title") or ""

    def page_title(self):
        return self.get_page_title()

    def wait_until_loaded(self, page=None, timeout=15000):
        """Wait until page is loaded (no-op here; navigate already waits)."""
        return True

    def wait_page(self, page=None, timeout=15000):
        return self.wait_until_loaded(page=page, timeout=timeout)

    def go_back(self):
        mgr = _ensure_initialized()
        return _run_async(mgr.go_back())

    def back(self):
        return self.go_back()

    def go_forward(self):
        mgr = _ensure_initialized()
        return _run_async(mgr.go_forward())

    def forward(self):
        return self.go_forward()

    def refresh_page(self):
        mgr = _ensure_initialized()
        return _run_async(mgr.refresh_page())

    def refresh(self):
        return self.refresh_page()

    # -------------------------
    # Tab management
    # -------------------------

    def open_new_tab(self, url="about:blank", browser_name=""):
        mgr = _ensure_initialized()
        tab_id = _run_async(mgr.open_new_tab())
        if url and url != "about:blank":
            _run_async(mgr.navigate(url))
        return tab_id

    def new_tab(self, url="about:blank", browser_name=""):
        return self.open_new_tab(url=url, browser_name=browser_name)

    def close_current_tab(self):
        mgr = _ensure_initialized()
        tabs = mgr.tabs
        if len(tabs) > 1:
            active = next((tab for tab in tabs if tab.get("is_active")), tabs[-1])
            tab_id = active.get("tab_id")
            if tab_id:
                return _run_async(mgr.close_tab(tab_id))
        return False

    def close_tab(self):
        return self.close_current_tab()

    def switch_tab(self, target=""):
        mgr = _ensure_initialized()
        tabs = mgr.tabs
        if not tabs:
            return
        tab_ids = [tab.get("tab_id") for tab in tabs]
        try:
            index = int(target) - 1 if str(target).isdigit() else 0
            index = max(0, min(index, len(tab_ids) - 1))
            tab_id = tab_ids[index]
            return _run_async(mgr.switch_tab(tab_id))
        except Exception:
            return

    # -------------------------
    # Element interactions
    # -------------------------

    def wait_element(self, selector, timeout=10000, state="visible"):
        """
        Wait for element and return a thin result object.
        Callers may call .click(), .fill(), .inner_text(), etc. on the returned
        object – we provide a lazy proxy that defers to BrowserManager.
        """
        mgr = _ensure_initialized()
        return _SyncLocatorProxy(mgr, selector, timeout)

    def click(self, selector, timeout=10000):
        mgr = _ensure_initialized()
        return _run_async(mgr.click(selector, timeout=timeout // 1000))

    def fill(self, selector, value, timeout=10000):
        mgr = _ensure_initialized()
        return _run_async(mgr.type_text(selector, str(value), timeout=timeout // 1000))

    def type(self, selector, value, timeout=10000, delay=20):
        return self.fill(selector, value, timeout=timeout)

    def press(self, key, selector="", timeout=10000):
        mgr = _ensure_initialized()
        return _run_async(mgr.press_key(key, selector=selector or None))

    def find(self, selector, timeout=5000):
        return self.wait_element(selector, timeout=timeout, state="attached")

    def find_all(self, selector):
        mgr = _ensure_initialized()
        return _SyncLocatorProxy(mgr, selector, 5000)

    def text(self, selector, timeout=10000):
        mgr = _ensure_initialized()
        return _run_async(mgr.get_text(selector))

    def attribute(self, selector, name, timeout=10000):
        mgr = _ensure_initialized()
        return _run_async(mgr.get_attribute(selector, name))

    def html(self, selector="", timeout=10000):
        mgr = _ensure_initialized()
        return _run_async(mgr.execute_javascript("() => document.documentElement.outerHTML"))

    def execute_js(self, script, *args):
        mgr = _ensure_initialized()
        if args:
            js = f"(arg) => ({script})(arg)"
            return _run_async(mgr.execute_javascript(js, args[0] if len(args) == 1 else list(args)))
        return _run_async(mgr.execute_javascript(f"() => ({script})()"))

    def scroll(self, amount=800):
        mgr = _ensure_initialized()
        return _run_async(mgr.execute_javascript(f"() => window.scrollBy(0, {amount})"))

    def take_screenshot(self, path):
        mgr = _ensure_initialized()
        _run_async(mgr.take_screenshot(path))
        return path

    # -------------------------
    # Site / memory helpers
    # -------------------------

    def set_current_site(self, site):
        remember("current_site", site or "")
        from browser.v3.manager import get_browser_manager
        get_browser_manager().set_current_site(site or "")

    # -------------------------
    # Internal helpers (called by actions/browser.py)
    # -------------------------

    def _find_browser_executable(self, browser_name):
        """Delegate to BrowserManager internal helper."""
        from browser.v3.manager import get_browser_manager
        mgr = get_browser_manager()
        try:
            return mgr._find_chrome_executable()
        except Exception:
            return None

    @property
    def page(self):
        """Expose page-like object (health only, no direct Playwright access)."""
        from browser.v3.manager import get_browser_manager
        return _PageProxy(get_browser_manager())

    @property
    def browser(self):
        """Expose browser-like object (health only)."""
        from browser.v3.manager import get_browser_manager
        return _BrowserProxy(get_browser_manager())


class _PageProxy:
    """
    Thin proxy exposing only is_closed() and url for compatibility.
    Callers MUST NOT use this to interact with Playwright directly.
    """
    def __init__(self, mgr):
        self._mgr = mgr

    def is_closed(self):
        return bool(_run_async(self._mgr.page_is_closed()))

    @property
    def url(self):
        """Return cached detached URL metadata; do not probe Playwright here."""
        return self._mgr.current_url

    def content(self):
        return _run_async(self._mgr.page_content())

    def evaluate(self, expression, arg=None):
        return _run_async(self._mgr.page_evaluate(expression, arg))


class _BrowserProxy:
    """
    Thin proxy exposing only is_connected() for compatibility.
    """
    def __init__(self, mgr):
        self._mgr = mgr

    def is_connected(self):
        return bool(_run_async(self._mgr.browser_is_connected()))


class _SyncLocatorProxy:
    """
    Thin proxy over a CSS selector, returned from wait_element() / find_all().

    Callers in sites/ may call:
      - .click(timeout=...)
      - .fill(value, timeout=...)
      - .inner_text()
      - .inner_html()
      - .get_attribute(name)
      - .count()
      - .nth(index) -> another _SyncLocatorProxy
    """

    def __init__(self, mgr, selector, timeout=10000):
        self._mgr = mgr
        self._selector = selector
        self._timeout = timeout
        self._index = None  # None means "first match"; int means nth
        self._locator_steps = [(selector, None)]

    def _effective_selector(self):
        return self._selector

    @property
    def first(self):
        return self.nth(0)

    def locator(self, selector):
        proxy = _SyncLocatorProxy(self._mgr, selector, self._timeout)
        proxy._locator_steps = list(self._locator_steps) + [(selector, None)]
        proxy._selector = selector
        proxy._index = None
        return proxy

    def click(self, timeout=10000):
        return _run_async(self._mgr.click(self._selector, timeout=timeout // 1000, locator_steps=self._locator_steps))

    def fill(self, value, timeout=10000):
        return _run_async(self._mgr.type_text(self._selector, str(value), timeout=timeout // 1000, locator_steps=self._locator_steps))

    def type(self, value, delay=20, timeout=10000):
        return self.fill(value, timeout=timeout)

    def press(self, key):
        return _run_async(
            self._mgr.press_key(
                key,
                selector=self._selector,
                locator_steps=self._locator_steps,
            )
        )

    def inner_text(self):
        return _run_async(self._mgr.get_text(self._selector, locator_steps=self._locator_steps)) or ""

    def inner_html(self):
        return _run_async(
            self._mgr.locator_inner_html(
                self._selector,
                locator_steps=self._locator_steps,
            )
        ) or ""

    def get_attribute(self, name):
        return _run_async(self._mgr.get_attribute(self._selector, name, locator_steps=self._locator_steps))

    def wait_for(self, state="visible", timeout=10000):
        return _run_async(
            self._mgr.wait_locator(
                self._selector,
                state=state,
                timeout=timeout // 1000,
                locator_steps=self._locator_steps,
            )
        )

    def count(self):
        try:
            return int(_run_async(self._mgr.count_locator(self._selector, locator_steps=self._locator_steps)))
        except Exception:
            return 0

    def nth(self, index):
        proxy = _SyncLocatorProxy(self._mgr, self._selector, self._timeout)
        proxy._locator_steps = list(self._locator_steps)
        proxy._locator_steps[-1] = (proxy._locator_steps[-1][0], index)
        proxy._index = index
        return proxy


# -------------------------
# Module-level singleton
# -------------------------

#: Drop-in replacement for `browser` (V2 BrowserController).
#: Import this instead:  from browser.v3.sync_proxy import browser_proxy as browser
browser_proxy = SyncBrowserProxy()
