import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from browser.actions import run_logged
from browser.waits import retry_call
from memory import recall, remember

# V3 Browser Subsystem - Migration in Progress
# The new browser subsystem (browser/v3) provides:
# - Automatic recovery
# - Session persistence
# - Health monitoring
# - Queue-based execution
# - Comprehensive logging
# - Metrics collection
# - Platform adapters
#
# Production runtime is consolidated on BrowserManager (V3).
# BrowserController remains available only for tests and backwards compatibility.
USE_V3_BROWSER = True

if USE_V3_BROWSER:
    from browser.v3 import get_browser_manager


SUPPORTED_BROWSERS = {
    "chrome": {
        "display_name": "Chrome",
        "process_name": "chrome.exe",
        "port": 9222,
        "aliases": {
            "chrome",
            "google chrome",
            "googlechrome",
        },
        "executables": (
            "chrome",
            "chrome.exe",
        ),
        "paths": (
            r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
            r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
            r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
        ),
        "user_data_dir": r"%LOCALAPPDATA%\Google\Chrome\User Data",
        "default_profile": "Default",
        "window_tokens": (
            "google chrome",
        ),
        "brand_tokens": (
            "chrome",
        ),
    },
    "edge": {
        "display_name": "Edge",
        "process_name": "msedge.exe",
        "port": 9223,
        "aliases": {
            "edge",
            "microsoft edge",
            "ms edge",
            "msedge",
        },
        "executables": (
            "msedge",
            "msedge.exe",
        ),
        "paths": (
            r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe",
            r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe",
            r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe",
        ),
        "user_data_dir": r"%LOCALAPPDATA%\Microsoft\Edge\User Data",
        "default_profile": "Default",
        "window_tokens": (
            "microsoft edge",
        ),
        "brand_tokens": (
            "edge",
            "edg/",
        ),
    },
}


class BrowserController:
    """
    Generic Playwright browser engine for Chrome and Edge.

    This controller intentionally contains no website-specific behavior. It
    opens URLs and controls browser/page primitives only.
    """

    def __init__(self):
        # Production guard — V3 BrowserManager is the sole owner of browser state.
        # BrowserController may only be instantiated inside test suites.
        import os
        allow_legacy = os.environ.get("VYOM_ALLOW_V2_BROWSER", "false").lower() == "true"
        if not allow_legacy:
            raise RuntimeError(
                "Legacy BrowserController initialized while Browser V3 is active. "
                "Import from browser.v3.sync_proxy instead."
            )
        self._playwright = None
        self._sessions = {}
        self._processes = {}
        self.current_browser = ""
        self.browser = None
        self.context = None
        self.page = None

    # ---------------------------------
    # Browser resolution
    # ---------------------------------

    def normalize_browser_name(self, browser_name=""):
        value = str(browser_name or "").lower().strip()
        value = value.replace(".", " ").replace("-", " ")
        value = " ".join(value.split())

        if not value:
            return ""

        for name, config in SUPPORTED_BROWSERS.items():
            if value == name or value in config["aliases"]:
                return name

        return ""

    def detect_current_browser(self):
        browser_name = self.normalize_browser_name(self.current_browser)

        if browser_name and self._has_connected_session(browser_name):
            self._remember_browser(browser_name)
            return browser_name

        remembered = self.normalize_browser_name(recall("current_browser"))

        if remembered and self.is_browser_running(remembered):
            self.current_browser = remembered
            self._remember_browser(remembered)
            return remembered

        for candidate in SUPPORTED_BROWSERS:
            if self._has_connected_session(candidate):
                self.current_browser = candidate
                self._remember_browser(candidate)
                return candidate

        for candidate in SUPPORTED_BROWSERS:
            if self._cdp_endpoint_available(candidate):
                try:
                    self.attach_browser(candidate)
                    return candidate
                except Exception as error:
                    self._debug_log(
                        "Browser attach failed during detection",
                        browser_name=candidate,
                        error=repr(error),
                    )

        for candidate in SUPPORTED_BROWSERS:
            if self.is_browser_running(candidate):
                self.current_browser = candidate
                self._remember_browser(candidate)
                return candidate

        return ""

    def is_browser_running(self, browser_name=""):
        browser_name = self.normalize_browser_name(browser_name)

        if browser_name:
            return (
                self._has_connected_session(browser_name)
                or self._cdp_endpoint_available(browser_name)
                or self._process_running(browser_name)
            )

        return any(
            self.is_browser_running(candidate)
            for candidate in SUPPORTED_BROWSERS
        )

    def browser_running(self, browser_name=""):
        return self.is_browser_running(browser_name)

    # ---------------------------------
    # Launch / attach / close
    # ---------------------------------

    def launch_browser(self, browser_name="chrome"):
        browser_name = self.normalize_browser_name(browser_name) or "chrome"
        self._ensure_supported(browser_name)

        if self._has_connected_session(browser_name):
            session = self._sessions[browser_name]
            self.current_browser = browser_name
            self._bind_session(session, session.get("page"))
            self._update_memory(browser_name, session.get("page"))
            return session

        if self._cdp_endpoint_available(browser_name):
            try:
                return self.attach_browser(browser_name)
            except Exception as error:
                self._debug_log(
                    "Legacy browser attach failed",
                    browser_name=browser_name,
                    error=repr(error),
                )
                raise RuntimeError(
                    f"Could not connect to the existing {self._display_name(browser_name)}. "
                    "The legacy controller does not launch a replacement browser. "
                    "Use Browser V3 existing-Chrome auto-connect or explicit DEDICATED mode."
                ) from error

        raise RuntimeError(
            f"Could not connect to the existing {self._display_name(browser_name)}. "
            "Enable Chrome remote debugging from chrome://inspect/#remote-debugging "
            "or choose explicit DEDICATED mode."
        )

    def attach_browser(self, browser_name=""):
        browser_name = (
            self.normalize_browser_name(browser_name)
            or self.detect_current_browser()
            or "chrome"
        )
        self._ensure_supported(browser_name)

        if self._has_connected_session(browser_name):
            session = self._sessions[browser_name]
            self.current_browser = browser_name
            self._bind_session(session, session.get("page"))
            self._update_memory(browser_name, session.get("page"))
            return session

        if not self._cdp_endpoint_available(browser_name):
            raise RuntimeError(
                f"Could not connect to {self._display_name(browser_name)}. "
                "The browser is not authorized for remote debugging. "
                "Use Browser V3 and enable Chrome remote debugging from "
                "chrome://inspect/#remote-debugging."
            )

        playwright = self._start_playwright()
        browser = playwright.chromium.connect_over_cdp(
            self._cdp_endpoint(browser_name)
        )
        context = browser.contexts[0] if browser.contexts else (
            browser.new_context()
        )

        session = {
            "browser": browser,
            "context": context,
            "page": None,
        }
        self._debug_log(
            "Browser launched",
            browser_name=browser_name,
            browser_id=id(browser),
        )
        self._debug_log(
            "Context created",
            browser_name=browser_name,
            context_id=id(context),
        )
        page = self._ensure_page(session)
        session["page"] = page
        self._sessions[browser_name] = session
        self.current_browser = browser_name
        self._bind_session(session, page)
        self._update_memory(browser_name, page)
        return session

    def close_browser(self, browser_name=""):
        browser_name = (
            self.normalize_browser_name(browser_name)
            or self.normalize_browser_name(self.current_browser)
            or self.normalize_browser_name(recall("current_browser"))
        )

        if not browser_name:
            browser_name = self.detect_current_browser()

        if not browser_name:
            return False

        session = self._sessions.get(browser_name)

        if not session and self._cdp_endpoint_available(browser_name):
            session = self.attach_browser(browser_name)

        if not session and browser_name not in self._processes:
            return False

        self._sessions.pop(browser_name, None)

        if session:
            browser = session.get("browser")

            if browser and browser.is_connected():
                try:
                    browser.close()
                except Exception as error:
                    self._debug_log(
                        "Browser close failed",
                        browser_name=browser_name,
                        error=repr(error),
                    )

        process = self._processes.pop(browser_name, None)

        if process and process.poll() is None:
            process.terminate()

        if self.current_browser == browser_name:
            self.current_browser = ""
            self.browser = None
            self.context = None
            self.page = None

            for candidate, candidate_session in self._sessions.items():
                if self._has_connected_session(candidate):
                    self.current_browser = candidate
                    self._bind_session(candidate_session, candidate_session.get("page"))
                    self._update_memory(
                        candidate,
                        candidate_session.get("page"),
                    )
                    return True

            remember("current_browser", "")
            remember("current_tab", "")
            remember("current_url", "")
            remember("current_page_title", "")
            remember("current_site", "")

        self._stop_playwright_if_idle()
        return True

    # ---------------------------------
    # Page operations
    # ---------------------------------

    def open_url(self, url, browser_name=""):
        if not isinstance(url, str) or not url.strip():
            raise ValueError("A URL is required.")

        def action():
            normalized_url = self._normalize_url(url)
            resolved_browser = (
                self.normalize_browser_name(browser_name)
                or self.normalize_browser_name(self.current_browser)
                or self.normalize_browser_name(recall("current_browser"))
                or self.detect_current_browser()
                or "chrome"
            )

            session = self._ensure_session(resolved_browser)
            page = self._current_page(session)
            self._bind_session(session, page)

            self._debug_log(
                "URL before goto",
                url=normalized_url,
                page_id=id(page),
            )
            self._debug_log(
                "page.goto()",
                url=normalized_url,
                page_id=id(page),
                wait_until="domcontentloaded",
            )

            try:
                self.page.bring_to_front()
            except Exception as error:
                self._debug_log(
                    "Bring to front failed",
                    page_id=id(page),
                    error=repr(error),
                )

            try:
                self.page.goto(
                    normalized_url,
                    wait_until="domcontentloaded",
                    timeout=30000,
                )
                self.wait_until_loaded(self.page)
            except Exception as error:
                self._debug_log(
                    "Navigation failed",
                    url=normalized_url,
                    page_id=id(page),
                    error=repr(error),
                )
                raise

            after_url = page.url or ""
            after_title = ""
            try:
                after_title = page.title() or ""
            except Exception as error:
                self._debug_log(
                    "Title read failed",
                    page_id=id(page),
                    error=repr(error),
                )

            self._debug_log(
                "URL after goto",
                url=after_url,
                page_id=id(page),
            )
            self._debug_log(
                "Page title after goto",
                title=after_title,
                page_id=id(page),
            )
            self._debug_log(
                "Open pages",
                count=len(self._open_pages(self.context)) if self.context else 0,
            )
            self._debug_log(
                "Current active page",
                page_id=id(page),
                current_url=after_url,
                title=after_title,
            )
            if after_url == "about:blank":
                self._debug_log(
                    "about:blank remained after goto",
                    reason="navigation did not change the page target",
                    page_id=id(page),
                )

            self._update_memory(self.current_browser, page)
            return page.url

        return run_logged(
            self,
            "open_url",
            action,
        )

    def get_current_url(self):
        page = self._current_page(self._ensure_session())
        self._update_memory(self.current_browser, page)
        return page.url

    def peek_current_url(self):
        page = self.page

        if page and not page.is_closed():
            return page.url or ""

        return ""

    def current_url(self):
        return self.get_current_url()

    def get_page_title(self):
        page = self._current_page(self._ensure_session())
        self.wait_until_loaded(page)
        title = page.title()
        self._update_memory(self.current_browser, page, title=title)
        return title

    def page_title(self):
        return self.get_page_title()

    def wait_until_loaded(self, page=None, timeout=15000):
        page = page or self._current_page(self._ensure_session())

        for state in ("load", "networkidle"):
            try:
                page.wait_for_load_state(
                    state,
                    timeout=timeout,
                )
            except Exception as error:
                self._debug_log(
                    "Load-state wait failed",
                    state=state,
                    page_id=id(page),
                    error=repr(error),
                )

                if state == "load":
                    raise

        self._update_memory(self.current_browser, page)
        return True

    def wait_page(self, page=None, timeout=15000):
        return self.wait_until_loaded(page=page, timeout=timeout)

    def open_new_tab(self, url="about:blank", browser_name=""):
        def action():
            session = self._ensure_session(browser_name)
            context = session.get("context")

            if not context:
                raise RuntimeError("Browser context is not available.")

            page = context.new_page()
            session["page"] = page

            if url:
                self._bind_session(session, page)
                self.page.goto(
                    self._normalize_url(url),
                    wait_until="domcontentloaded",
                    timeout=30000,
                )
                self.wait_until_loaded(self.page)

            self._bind_session(session, page)
            self.page.bring_to_front()
            self._update_memory(self.current_browser, self.page)
            return self.page

        return run_logged(
            self,
            "new_tab",
            action,
        )

    def new_tab(self, url="about:blank", browser_name=""):
        return self.open_new_tab(url=url, browser_name=browser_name)

    def close_current_tab(self):
        def action():
            session = self._ensure_session()
            page = self._current_page(session)
            context = session.get("context")
            open_pages = self._open_pages(context) if context else []

            if page in open_pages and len(open_pages) > 1:
                try:
                    page.close()
                except Exception as error:
                    self._debug_log(
                        "Tab close failed",
                        page_id=id(page),
                        error=repr(error),
                    )

                remaining_pages = self._open_pages(context) if context else []
                replacement_page = (
                    remaining_pages[-1]
                    if remaining_pages
                    else self._ensure_page(session)
                )
                session["page"] = replacement_page
                self._bind_session(session, replacement_page)
                self._update_memory(self.current_browser, replacement_page)
                return True

            self._bind_session(session, page)
            self.page.bring_to_front()
            self._update_memory(self.current_browser, self.page)
            return True

        return run_logged(
            self,
            "close_tab",
            action,
        )

    def close_tab(self):
        return self.close_current_tab()

    def switch_tab(self, target=""):
        session = self._ensure_session()
        pages = self._open_pages(session["context"])

        if not pages:
            session["page"] = self._ensure_page(session)
            pages = [session["page"]]

        current_page = session.get("page")
        current_index = (
            pages.index(current_page)
            if current_page in pages
            else 0
        )
        target_index = self._resolve_tab_index(target, current_index, len(pages))
        page = pages[target_index]
        page.bring_to_front()
        session["page"] = page
        self._update_memory(self.current_browser, page)
        return page

    def go_back(self):
        def action():
            page = self._current_page(self._ensure_session())
            page.go_back(
                wait_until="domcontentloaded",
                timeout=30000,
            )
            self.wait_until_loaded(page)
            self._update_memory(self.current_browser, page)
            return page.url

        return run_logged(
            self,
            "back",
            action,
        )

    def back(self):
        return self.go_back()

    def go_forward(self):
        def action():
            page = self._current_page(self._ensure_session())
            page.go_forward(
                wait_until="domcontentloaded",
                timeout=30000,
            )
            self.wait_until_loaded(page)
            self._update_memory(self.current_browser, page)
            return page.url

        return run_logged(
            self,
            "forward",
            action,
        )

    def forward(self):
        return self.go_forward()

    def refresh_page(self):
        def action():
            page = self._current_page(self._ensure_session())
            page.reload(
                wait_until="domcontentloaded",
                timeout=30000,
            )
            self.wait_until_loaded(page)
            self._update_memory(self.current_browser, page)
            return page.url

        return run_logged(
            self,
            "refresh",
            action,
        )

    def refresh(self):
        return self.refresh_page()

    def wait_element(self, selector, timeout=10000, state="visible"):
        def action():
            page = self._current_page(self._ensure_session())
            locator = page.locator(selector).first
            locator.wait_for(
                state=state,
                timeout=timeout,
            )
            self._update_memory(self.current_browser, page)
            return locator

        return run_logged(
            self,
            "wait_element",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def click(self, selector, timeout=10000):
        def action():
            locator = self.wait_element(selector, timeout=timeout)
            locator.click(timeout=timeout)
            return True

        return run_logged(
            self,
            "click",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def fill(self, selector, value, timeout=10000):
        def action():
            locator = self.wait_element(selector, timeout=timeout)
            locator.fill(str(value), timeout=timeout)
            return True

        return run_logged(
            self,
            "fill",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def type(self, selector, value, timeout=10000, delay=20):
        def action():
            locator = self.wait_element(selector, timeout=timeout)
            locator.type(
                str(value),
                delay=delay,
                timeout=timeout,
            )
            return True

        return run_logged(
            self,
            "type",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def press(self, key, selector="", timeout=10000):
        def action():
            page = self._current_page(self._ensure_session())

            if selector:
                self.wait_element(selector, timeout=timeout).press(key)
            else:
                page.keyboard.press(key)

            self._update_memory(self.current_browser, page)
            return True

        return run_logged(
            self,
            "press",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def find(self, selector, timeout=5000):
        return self.wait_element(
            selector,
            timeout=timeout,
            state="attached",
        )

    def find_all(self, selector):
        page = self._current_page(self._ensure_session())
        locator = page.locator(selector)
        self._update_memory(self.current_browser, page)
        return locator

    def text(self, selector, timeout=10000):
        def action():
            return self.wait_element(selector, timeout=timeout).inner_text()

        return run_logged(
            self,
            "text",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def attribute(self, selector, name, timeout=10000):
        def action():
            return self.wait_element(
                selector,
                timeout=timeout,
                state="attached",
            ).get_attribute(name)

        return run_logged(
            self,
            "attribute",
            lambda: retry_call(action),
            selector=selector,
            site=recall("current_site"),
        )

    def html(self, selector="", timeout=10000):
        page = self._current_page(self._ensure_session())

        if not selector:
            self._update_memory(self.current_browser, page)
            return page.content()

        return self.wait_element(
            selector,
            timeout=timeout,
            state="attached",
        ).inner_html()

    def execute_js(self, script, *args):
        def action():
            page = self._current_page(self._ensure_session())
            if not args:
                result = page.evaluate(script)
            elif len(args) == 1:
                result = page.evaluate(script, args[0])
            else:
                result = page.evaluate(script, list(args))

            self._update_memory(self.current_browser, page)
            return result

        return run_logged(
            self,
            "execute_js",
            lambda: retry_call(action),
            site=recall("current_site"),
        )

    def scroll(self, amount=800):
        def action():
            page = self._current_page(self._ensure_session())
            page.mouse.wheel(0, amount)
            self._update_memory(self.current_browser, page)
            return True

        return run_logged(
            self,
            "scroll",
            action,
            site=recall("current_site"),
        )

    def take_screenshot(self, path):
        def action():
            page = self._current_page(self._ensure_session())
            page.screenshot(path=path, full_page=True)
            self._update_memory(self.current_browser, page)
            return path

        return run_logged(
            self,
            "take_screenshot",
            action,
            site=recall("current_site"),
        )

    def set_current_site(self, site):
        remember("current_site", site or "")

    # ---------------------------------
    # Internal helpers
    # ---------------------------------

    def _ensure_supported(self, browser_name):
        if browser_name not in SUPPORTED_BROWSERS:
            supported = ", ".join(SUPPORTED_BROWSERS)
            raise ValueError(f"Supported browsers: {supported}.")

    def _display_name(self, browser_name):
        return SUPPORTED_BROWSERS[browser_name]["display_name"]

    def _start_playwright(self):
        if not self._playwright:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as error:
                raise RuntimeError(
                    "Playwright is not installed. Install it with "
                    "`pip install playwright`."
                ) from error

            self._playwright = sync_playwright().start()

        return self._playwright

    def _ensure_session(self, browser_name=""):
        browser_name = (
            self.normalize_browser_name(browser_name)
            or self.normalize_browser_name(self.current_browser)
            or self.normalize_browser_name(recall("current_browser"))
            or self.detect_current_browser()
            or "chrome"
        )

        if self._has_connected_session(browser_name):
            self.current_browser = browser_name
            return self._sessions[browser_name]

        try:
            return self.launch_browser(browser_name)
        except Exception as error:
            raise RuntimeError(
                f"Could not connect to the browser. "
                f"Stage: Browser connection failed. "
                f"Error: {error}"
            ) from error

    def _has_connected_session(self, browser_name):
        session = self._sessions.get(browser_name)

        if not session:
            return False

        browser = session.get("browser")
        return bool(browser and browser.is_connected())

    def _start_browser_process(self, browser_name):
        return self._open_in_user_browser(browser_name)

    def _launch_controlled_browser(self, browser_name):
        """Launch an isolated browser that Playwright owns end-to-end."""
        self._ensure_supported(browser_name)
        playwright = self._start_playwright()
        executable = self._find_browser_executable(browser_name)
        launch_options = {
            "headless": False,
            "args": ["--autoplay-policy=no-user-gesture-required"],
        }

        if executable:
            launch_options["executable_path"] = executable

        try:
            controlled_browser = playwright.chromium.launch(**launch_options)
            context = controlled_browser.new_context()
            page = context.new_page()
        except Exception as error:
            self._debug_log(
                "Controlled browser launch failed",
                browser_name=browser_name,
                error=repr(error),
            )
            raise RuntimeError(
                f"Could not connect to the browser. "
                f"Stage: Automation-controlled browser launch failed. "
                f"Error: {error}"
            ) from error

        session = {
            "browser": controlled_browser,
            "context": context,
            "page": page,
            "controlled": True,
        }
        self._sessions[browser_name] = session
        self.current_browser = browser_name
        self._bind_session(session, page)
        self._update_memory(browser_name, page)
        self._debug_log(
            "Controlled browser launched",
            browser_name=browser_name,
            browser_id=id(controlled_browser),
            context_id=id(context),
            page_id=id(page),
        )
        return session

    def _wait_for_cdp_endpoint(self, browser_name, timeout=12):
        deadline = time.time() + timeout

        while time.time() < deadline:
            if self._cdp_endpoint_available(browser_name):
                return True

            process = self._processes.get(browser_name)

            if process and process.poll() is not None:
                break

            time.sleep(0.25)

        raise RuntimeError(
            f"{self._display_name(browser_name)} did not expose a "
            "Playwright attach endpoint."
        )

    def _cdp_endpoint(self, browser_name):
        port = SUPPORTED_BROWSERS[browser_name]["port"]
        return f"http://127.0.0.1:{port}"

    def _cdp_endpoint_available(self, browser_name):
        if browser_name not in SUPPORTED_BROWSERS:
            return False

        try:
            with urllib.request.urlopen(
                f"{self._cdp_endpoint(browser_name)}/json/version",
                timeout=0.5,
            ) as response:
                payload = response.read().decode("utf-8", errors="ignore")
        except (urllib.error.URLError, OSError, TimeoutError):
            return False

        browser_label = payload.lower()
        tokens = SUPPORTED_BROWSERS[browser_name]["brand_tokens"]
        return any(token in browser_label for token in tokens)

    def _find_browser_executable(self, browser_name):
        config = SUPPORTED_BROWSERS[browser_name]

        for executable in config["executables"]:
            found = shutil.which(executable)

            if found:
                return found

        for path in config["paths"]:
            expanded = os.path.expandvars(path)

            if os.path.exists(expanded):
                return expanded

        return None

    def _process_running(self, browser_name):
        process_name = SUPPORTED_BROWSERS[browser_name]["process_name"]

        if os.name == "nt":
            try:
                result = subprocess.run(
                    [
                        "tasklist",
                        "/FI",
                        f"IMAGENAME eq {process_name}",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            except OSError:
                return False

            return process_name.lower() in result.stdout.lower()

        process_key = process_name.removesuffix(".exe")

        try:
            result = subprocess.run(
                [
                    "pgrep",
                    "-f",
                    process_key,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return False

        return result.returncode == 0

    def _profile_dir(self, browser_name):
        profile = self._detect_user_profile(browser_name)
        return profile.get("path")

    def _user_data_dir(self, browser_name):
        configured = SUPPORTED_BROWSERS[browser_name].get("user_data_dir", "")
        expanded = os.path.expandvars(configured)

        if not expanded or "%" in expanded:
            return None

        return Path(expanded)

    def _detect_user_profile(self, browser_name):
        self._ensure_supported(browser_name)
        config = SUPPORTED_BROWSERS[browser_name]
        user_data_dir = self._user_data_dir(browser_name)
        default_profile = config.get("default_profile", "Default")
        profile_names = []

        if user_data_dir:
            local_state = user_data_dir / "Local State"

            if local_state.exists():
                try:
                    data = json.loads(local_state.read_text(encoding="utf-8"))
                    profile_state = data.get("profile", {})
                    profile_names.extend(
                        self._profile_names_from_local_state(profile_state)
                    )
                except (OSError, ValueError):
                    pass

            profile_names.append(default_profile)

            if user_data_dir.exists():
                for child in user_data_dir.iterdir():
                    if child.is_dir() and re.match(r"^Profile \d+$", child.name):
                        profile_names.append(child.name)

        for profile_name in self._unique_values(profile_names):
            profile_path = user_data_dir / profile_name if user_data_dir else None

            if profile_path and profile_path.exists():
                return {
                    "user_data_dir": user_data_dir,
                    "name": profile_name,
                    "path": profile_path,
                }

        return {
            "user_data_dir": user_data_dir,
            "name": default_profile,
            "path": user_data_dir / default_profile if user_data_dir else None,
        }

    def _profile_names_from_local_state(self, profile_state):
        names = []
        last_used = profile_state.get("last_used")

        if isinstance(last_used, str):
            names.append(last_used)

        last_active = profile_state.get("last_active_profiles")

        if isinstance(last_active, list):
            names.extend(
                name
                for name in last_active
                if isinstance(name, str)
            )

        info_cache = profile_state.get("info_cache")

        if isinstance(info_cache, dict):
            names.extend(
                name
                for name in info_cache
                if isinstance(name, str)
            )

        return names

    def _unique_values(self, values):
        seen = set()

        for value in values:
            if not value or value in seen:
                continue

            seen.add(value)
            yield value

    def _open_in_user_browser(self, browser_name, url=""):
        self._ensure_supported(browser_name)
        executable = self._find_browser_executable(browser_name)
        target = self._normalize_url(url) if url else ""

        if not executable:
            if os.name == "nt" and target:
                os.startfile(target)
                self._activate_browser_window(browser_name)
                return None

            raise RuntimeError(
                f"{self._display_name(browser_name)} was not found."
            )

        args = [executable]

        if not self._process_running(browser_name):
            profile = self._detect_user_profile(browser_name)
            profile_name = profile.get("name")

            if profile_name:
                args.append(f"--profile-directory={profile_name}")

        if target:
            args.append(target)

        process = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        time.sleep(0.5)
        self._activate_browser_window(browser_name)
        return process

    def _activate_browser_window(self, browser_name):
        if os.name != "nt":
            return False

        try:
            import pygetwindow as gw
        except Exception:
            return False

        tokens = SUPPORTED_BROWSERS[browser_name].get("window_tokens", ())

        try:
            windows = gw.getAllWindows()
        except Exception:
            return False

        for window in windows:
            title = getattr(window, "title", "") or ""
            lower_title = title.lower()

            if not any(token in lower_title for token in tokens):
                continue

            try:
                if window.isMinimized:
                    window.restore()

                window.activate()
                return True
            except Exception:
                return False

        return False

    def _bind_session(self, session, page=None):
        if not session:
            return None

        self.browser = session.get("browser")
        self.context = session.get("context")
        page = page if page is not None else session.get("page")
        self.page = page
        return page

    def _debug_log(self, message, **details):
        if os.getenv("VYOM_BROWSER_DEBUG", "").lower() not in (
            "1",
            "true",
            "yes",
        ):
            return

        parts = [f"[BrowserDebug] {message}"]

        for key, value in details.items():
            parts.append(f"{key}={value}")

        print(" | ".join(parts))

    def _stop_playwright_if_idle(self):
        if self._sessions or not self._playwright:
            return

        try:
            self._playwright.stop()
        except Exception as error:
            self._debug_log(
                "Playwright stop failed",
                error=repr(error),
            )
        finally:
            self._playwright = None

    def _ensure_page(self, session):
        context = session.get("context")

        if not context:
            return None

        if self.page and not self.page.is_closed() and self.page in self._open_pages(context):
            page = self.page
            self._debug_log(
                "Reusing existing page",
                page_id=id(page),
                url=getattr(page, "url", ""),
            )
        else:
            pages = self._open_pages(context)
            preferred_page = session.get("page")

            if preferred_page and preferred_page in pages:
                page = preferred_page
                self._debug_log(
                    "Reusing existing page",
                    page_id=id(page),
                    url=getattr(page, "url", ""),
                )
            elif pages:
                page = pages[-1]
                self._debug_log(
                    "Reusing existing page",
                    page_id=id(page),
                    url=getattr(page, "url", ""),
                )
            else:
                page = context.new_page()
                self._debug_log(
                    "Page created",
                    page_id=id(page),
                    url=getattr(page, "url", ""),
                )

        if page and not page.is_closed():
            session["page"] = page
            try:
                page.bring_to_front()
            except Exception as error:
                self._debug_log(
                    "Bring to front failed",
                    page_id=id(page),
                    error=repr(error),
                )
            self._bind_session(session, page)
            return page

        return None

    def _current_page(self, session):
        return self._ensure_page(session)

    def _open_pages(self, context):
        return [
            page
            for page in context.pages
            if not page.is_closed()
        ]

    def _normalize_url(self, url):
        value = url.strip()

        if value.startswith(("http://", "https://", "about:")):
            return value

        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", value):
            return value

        return f"https://{value}"

    def _resolve_tab_index(self, target, current_index, tab_count):
        value = str(target or "").lower().strip()

        if value in ("", "next", "next tab"):
            return (current_index + 1) % tab_count

        if value in ("previous", "previous tab", "prev", "prev tab"):
            return (current_index - 1) % tab_count

        match = re.search(r"\d+", value)

        if match:
            requested = int(match.group(0)) - 1
            return max(0, min(requested, tab_count - 1))

        return current_index

    def _remember_browser(self, browser_name):
        remember("current_browser", browser_name)
        remember("current_app", browser_name)

    def _update_memory(self, browser_name, page=None, title=None):
        if browser_name:
            self._remember_browser(browser_name)

        if not page or page.is_closed():
            remember("current_tab", "")
            return

        session = self._sessions.get(browser_name, {})
        context = session.get("context")
        pages = self._open_pages(context) if context else []

        if page in pages:
            remember("current_tab", str(pages.index(page) + 1))

        url = page.url or ""

        if url:
            remember("current_url", url)
            remember("last_url", url)

        if title is None:
            try:
                title = page.title()
            except Exception as error:
                self._debug_log(
                    "Title read failed",
                    page_id=id(page),
                    error=repr(error),
                )
                title = ""

        if title:
            remember("last_page_title", title)
            remember("current_page_title", title)

# BrowserController is DISABLED in production.
# All browser operations must go through browser.v3.sync_proxy.browser_proxy.
# To use BrowserController in tests, set VYOM_ALLOW_V2_BROWSER=true in the environment.
