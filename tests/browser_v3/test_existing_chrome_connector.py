import asyncio
import base64
import hashlib
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError, URLError
import json

from browser.v3.config import BrowserConfig, BrowserMode
from browser.v3.exceptions import (
    ChromeAutomationPermissionError,
    ChromeConnectionUnavailableError,
    ChromeNotRunningError,
    ExistingPageUnavailableError,
)
from browser.v3.existing_chrome import ExistingChromeConnector
from browser.v3.existing_chrome import ChromeRuntimeState
from browser.v3.manager import BrowserManager


class FakePage:
    def __init__(self, url, closed=False):
        self.url = url
        self.closed = closed

    def is_closed(self):
        return self.closed

    def set_default_timeout(self, timeout):
        return None

    async def title(self):
        return "Existing page"

    async def evaluate(self, script):
        return True


class UnusablePage(FakePage):
    async def title(self):
        raise RuntimeError("stale CDP target")


class FakeContext:
    def __init__(self, pages):
        self.pages = pages


class FakeBrowser:
    def __init__(self, pages):
        self.version = "151.0.7922.138"
        self.contexts = [FakeContext(pages)]

    def is_connected(self):
        return True


class FakeBrowserType:
    def __init__(self, browser):
        self.browser = browser
        self.endpoint = None
        self.options = None

    async def connect_over_cdp(self, endpoint, **options):
        self.endpoint = endpoint
        self.options = options
        return self.browser


class FakeBrowserWebSocket:
    """Small RFC 6455 peer for the dependency-free CDP probe tests."""

    def __init__(self, *, handshake=True, cdp_response=True, timeout=False):
        self.handshake = handshake
        self.cdp_response = cdp_response
        self.timeout = timeout
        self.incoming = bytearray()
        self.sent = []
        self.closed = False
        self.timeout_value = None
        self.handshake_delivered = False

    def settimeout(self, value):
        self.timeout_value = value

    def sendall(self, data):
        self.sent.append(bytes(data))
        if data.startswith(b"GET "):
            if self.timeout:
                return
            request = data.decode("latin-1")
            key = next(
                line.split(":", 1)[1].strip()
                for line in request.split("\r\n")
                if line.lower().startswith("sec-websocket-key:")
            )
            if not self.handshake:
                self.incoming.extend(b"HTTP/1.1 503 Service Unavailable\r\n\r\n")
                return
            accept = base64.b64encode(
                hashlib.sha1(
                    (key + ExistingChromeConnector._WEBSOCKET_GUID).encode("ascii")
                ).digest()
            ).decode("ascii")
            response = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
            self.incoming.extend(response)
            if self.cdp_response:
                payload = b'{"id":1,"result":{"Browser":"Chrome/153.0.0"}}'
                self.incoming.extend(bytes((0x81, len(payload))) + payload)

    def recv(self, size):
        if self.timeout or not self.incoming:
            raise socket.timeout("timed out")
        if not self.handshake_delivered:
            marker = self.incoming.find(b"\r\n\r\n")
            if marker >= 0:
                end = marker + 4
                chunk = bytes(self.incoming[:end])
                del self.incoming[:end]
                self.handshake_delivered = True
                return chunk
        chunk = bytes(self.incoming[:size])
        del self.incoming[:size]
        return chunk

    def close(self):
        self.closed = True


class ExistingChromeConnectorTests(unittest.TestCase):
    @staticmethod
    def _cdp_responses():
        class Response:
            def __init__(self, payload):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(self.payload).encode("utf-8")

        return [
            Response({"Browser": "Chrome/151.0.0"}),
            Response([{"type": "page", "url": "https://example.com"}]),
        ]

    def test_resolves_discovered_port_without_using_9222(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text("41783\n/devtools/browser\n")

            connector = ExistingChromeConnector(
                env={"LOCALAPPDATA": temp_dir},
            )
            with patch.object(connector, "chrome_is_running", return_value=True), \
                 patch.object(connector, "_port_is_open", return_value=True), \
                 patch.object(connector, "_validate_browser_websocket"), \
                 patch("browser.v3.existing_chrome.urlopen", side_effect=self._cdp_responses()):
                connection = connector.resolve()

            self.assertEqual(connection.port, 41783)
            self.assertEqual(
                connection.endpoint,
                "ws://127.0.0.1:41783/devtools/browser",
            )
            self.assertNotIn("9222", connection.endpoint)

    def test_uses_authorized_websocket_path_from_active_port_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            path = "/devtools/browser/authorized-session"
            (user_data / "DevToolsActivePort").write_text(f"9222\n{path}\n")

            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=True), \
                 patch.object(connector, "_port_is_open", return_value=True), \
                 patch.object(connector, "_validate_browser_websocket"), \
                 patch("browser.v3.existing_chrome.urlopen", side_effect=self._cdp_responses()):
                connection = connector.resolve()

            self.assertEqual(connection.endpoint, f"ws://127.0.0.1:9222{path}")

    def test_missing_authorization_is_clear(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=True):
                with self.assertRaises(ChromeAutomationPermissionError) as raised:
                    connector.resolve()
            self.assertIn("Chrome automation permission is not enabled", str(raised.exception))

    def test_http_metadata_failure_does_not_override_valid_websocket(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text("41783\n/devtools/browser\n")

            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=True), \
                 patch.object(connector, "_port_is_open", return_value=True), \
                 patch.object(connector, "_validate_browser_websocket"), \
                 patch("browser.v3.existing_chrome.urlopen", side_effect=URLError("offline")):
                connection = connector.resolve()

            self.assertEqual(connection.port, 41783)
            self.assertEqual(connection.target_count, 0)

    def test_not_running_is_distinct(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=False):
                with self.assertRaises(ChromeNotRunningError):
                    connector.resolve()

    def test_http_404_does_not_mean_cdp_is_unavailable(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text(
                "41783\n/devtools/browser\n"
            )

            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=True), \
                 patch.object(connector, "_port_is_open", return_value=True), \
                 patch.object(connector, "_validate_browser_websocket"), \
                 patch(
                     "browser.v3.existing_chrome.urlopen",
                     side_effect=HTTPError(
                         "http://127.0.0.1:41783/json/version", 404, "Not Found", {}, None
                     ),
                 ):
                connection = connector.resolve(timeout=0.1)

            self.assertEqual(connection.endpoint, "ws://127.0.0.1:41783/devtools/browser")

    def test_malformed_devtools_active_port_is_invalid_stale_cdp(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text("not-a-port\n")

            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=True):
                with self.assertRaises(ChromeConnectionUnavailableError) as raised:
                    connector.resolve(timeout=0.1)

            self.assertIn("INVALID_OR_STALE_CDP", str(raised.exception))

    def test_stale_browser_websocket_is_invalid_stale_cdp(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text(
                "41783\n/devtools/browser/stale\n"
            )

            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(connector, "chrome_is_running", return_value=True), \
                 patch.object(
                     connector,
                     "_validate_browser_websocket",
                     side_effect=OSError("connection refused"),
                 ):
                with self.assertRaises(ChromeConnectionUnavailableError) as raised:
                    connector.resolve(timeout=0.1)

            self.assertIn("INVALID_OR_STALE_CDP", str(raised.exception))

    def test_visible_browser_with_valid_websocket_resolves(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text(
                "41783\n/devtools/browser/visible\n"
            )

            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            window_manager = type(
                "WindowManager",
                (),
                {"find_verified_existing_window": lambda self, pids: object()},
            )()
            with patch.object(
                connector,
                "_process_ids",
                return_value=([13672], [13672]),
            ), patch.object(connector, "chrome_is_running", return_value=True), \
                 patch.object(connector, "_validate_browser_websocket"), \
                 patch.object(connector, "_discover_profile_directory", return_value="Default"), \
                 patch(
                     "browser.v3.existing_chrome.urlopen",
                     side_effect=HTTPError(
                         "http://127.0.0.1:41783/json/version", 404, "Not Found", {}, None
                     ),
                 ):
                connection = connector.resolve(
                    require_visible_window=True,
                    window_manager=window_manager,
                )

            self.assertEqual(connection.profile_directory, "Default")
            self.assertEqual(
                connection.endpoint,
                "ws://127.0.0.1:41783/devtools/browser/visible",
            )

    def test_valid_browser_websocket_handshake_is_accepted(self):
        fake_socket = FakeBrowserWebSocket()
        with patch(
            "browser.v3.existing_chrome.socket.create_connection",
            return_value=fake_socket,
        ):
            result = ExistingChromeConnector._validate_browser_websocket(
                "ws://127.0.0.1:41783/devtools/browser/valid",
                timeout=0.1,
            )

        self.assertEqual(result["Browser"], "Chrome/153.0.0")
        self.assertTrue(fake_socket.closed)
        self.assertTrue(any(item.startswith(b"\x81") for item in fake_socket.sent))
        self.assertTrue(any(item.startswith(b"\x88") for item in fake_socket.sent))

    def test_websocket_connection_refused_is_distinct(self):
        with patch(
            "browser.v3.existing_chrome.socket.create_connection",
            side_effect=ConnectionRefusedError("refused"),
        ):
            with self.assertRaises(ConnectionRefusedError) as raised:
                ExistingChromeConnector._validate_browser_websocket(
                    "ws://127.0.0.1:41783/devtools/browser/refused",
                    timeout=0.1,
                )
        self.assertIn("connection refused", str(raised.exception))

    def test_websocket_handshake_timeout_is_distinct(self):
        fake_socket = FakeBrowserWebSocket(timeout=True)
        with patch(
            "browser.v3.existing_chrome.socket.create_connection",
            return_value=fake_socket,
        ):
            with self.assertRaises(TimeoutError) as raised:
                ExistingChromeConnector._validate_browser_websocket(
                    "ws://127.0.0.1:41783/devtools/browser/timeout",
                    timeout=0.1,
                )
        self.assertIn("timed out while waiting for handshake response", str(raised.exception))

    def test_devtools_active_port_changes_between_retries(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            port_file = user_data / "DevToolsActivePort"
            port_file.write_text("41783\n/devtools/browser/old\n")
            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            calls = []

            def probe(endpoint, timeout):
                calls.append(endpoint)
                if len(calls) == 1:
                    port_file.write_text("41784\n/devtools/browser/new\n")
                return {"Browser": "Chrome/153.0.0"}

            with patch.object(connector, "_validate_browser_websocket", side_effect=probe), \
                 patch.object(connector, "chrome_is_running", return_value=True), \
                 patch("browser.v3.existing_chrome.urlopen", side_effect=URLError("offline")):
                result = connector._read_authorized_endpoint()

            self.assertEqual(result[0], 41784)
            self.assertEqual(result[1], "/devtools/browser/new")
            self.assertEqual(
                calls,
                [
                    "ws://127.0.0.1:41783/devtools/browser/old",
                    "ws://127.0.0.1:41784/devtools/browser/new",
                ],
            )

    def test_retry_succeeds_after_initial_timeout(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text(
                "41783\n/devtools/browser/retry\n"
            )
            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(
                connector,
                "_validate_browser_websocket",
                side_effect=[TimeoutError("timed out"), {"Browser": "Chrome/153.0.0"}],
            ) as validate, patch.object(connector, "chrome_is_running", return_value=True), \
                 patch("browser.v3.existing_chrome.urlopen", side_effect=URLError("offline")):
                result = connector._read_authorized_endpoint()

            self.assertEqual(result[0], 41783)
            self.assertEqual(validate.call_count, 2)

    def test_retry_exhaustion_has_precise_diagnostics(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            user_data = Path(temp_dir) / "Google" / "Chrome" / "User Data"
            user_data.mkdir(parents=True)
            (user_data / "DevToolsActivePort").write_text(
                "41783\n/devtools/browser/exhausted\n"
            )
            connector = ExistingChromeConnector(env={"LOCALAPPDATA": temp_dir})
            with patch.object(
                connector,
                "_validate_browser_websocket",
                side_effect=TimeoutError("timed out while waiting for handshake response"),
            ), patch.object(connector, "chrome_is_running", return_value=True):
                with self.assertRaises(ChromeConnectionUnavailableError) as raised:
                    connector._read_authorized_endpoint()

            message = str(raised.exception)
            for expected in (
                "chrome_pid=0",
                "hwnd=0",
                "port=41783",
                "websocket_path=/devtools/browser/exhausted",
                "endpoint=ws://127.0.0.1:41783/devtools/browser/exhausted",
                "attempt=3",
                "exception_type=TimeoutError",
                "timeout_seconds=1.5",
                "devtools_active_port_changed=False",
                "chrome_visible=False",
                "browser_process_alive=True",
            ):
                self.assertIn(expected, message)

    def test_malformed_endpoint_is_rejected_before_websocket(self):
        with self.assertRaises(ValueError):
            ExistingChromeConnector._validate_browser_websocket(
                "not-a-websocket-endpoint"
            )

    def test_background_process_without_window_is_not_visible_browser(self):
        connector = ExistingChromeConnector()
        window_manager = type(
            "WindowManager",
            (),
            {"find_verified_existing_window": lambda self, pids: None},
        )()
        with patch.object(connector, "_process_ids", return_value=([13672], [13672])):
            status = connector.classify_runtime_state(window_manager)
            self.assertEqual(
                status.state,
                ChromeRuntimeState.BACKGROUND_CHROME_NO_WINDOW.value,
            )
            with self.assertRaises(ChromeConnectionUnavailableError) as raised:
                connector.resolve(
                    require_visible_window=True,
                    window_manager=window_manager,
                )
        self.assertIn("BACKGROUND_CHROME_NO_WINDOW", str(raised.exception))


class ExistingPageSelectionTests(unittest.TestCase):
    def setUp(self):
        self.manager = BrowserManager(
            BrowserConfig(
                browser_mode=BrowserMode.EXISTING_AUTO_CONNECT,
                log_actions=False,
            )
        )

    def test_existing_page_is_selected_without_creating_one(self):
        pages = [
            FakePage("chrome-extension://ignored"),
            FakePage("https://example.com"),
            FakePage("https://openai.com"),
        ]
        self.manager._current_site = "openai"
        selected = asyncio.run(self.manager._select_existing_page(FakeContext(pages)))
        self.assertIs(selected, pages[2])
        self.assertEqual(len(pages), 3)

    def test_no_usable_page_selects_navigable_about_blank(self):
        pages = [FakePage("about:blank")]
        selected = asyncio.run(self.manager._select_existing_page(FakeContext(pages)))
        self.assertIs(selected, pages[0])
        self.assertEqual(len(pages), 1)

    def test_only_extension_pages_fails(self):
        pages = [FakePage("chrome-extension://ignored")]
        with self.assertRaises(ExistingPageUnavailableError):
            asyncio.run(self.manager._select_existing_page(FakeContext(pages)))
        self.assertEqual(len(pages), 1)

    def test_stale_page_fails_live_probe_without_creating_tab(self):
        pages = [UnusablePage("https://example.com")]
        with self.assertRaises(ExistingPageUnavailableError) as raised:
            asyncio.run(self.manager._select_existing_page(FakeContext(pages)))
        self.assertIn("live page probe failed", str(raised.exception))
        self.assertEqual(len(pages), 1)

    def test_manager_attaches_to_dynamic_endpoint_and_reuses_existing_page(self):
        pages = [FakePage("https://mail.google.com/")]
        browser = FakeBrowser(pages)
        browser_type = FakeBrowserType(browser)
        connection = type(
            "Connection",
            (),
            {
                "endpoint": "ws://127.0.0.1:41783/devtools/browser",
                "to_log_details": lambda self: {
                    "connection_strategy": "chrome_channel",
                    "endpoint_discovery": "DevToolsActivePort",
                    "ownership": "EXTERNAL",
                },
            },
        )()

        with patch(
            "browser.v3.manager.ExistingChromeConnector.resolve",
            return_value=connection,
        ):
            result = asyncio.run(
                self.manager._connect_existing_browser("chrome", browser_type)
            )

        self.assertTrue(result)
        self.assertEqual(browser_type.endpoint, connection.endpoint)
        self.assertNotIn("9222", browser_type.endpoint)
        self.assertTrue(self.manager._external_connection)
        self.assertFalse(self.manager._browser_owned)
        self.assertIs(self.manager._page, pages[0])
        self.assertEqual(
            self.manager._attachment_diagnostics["runtime_state"],
            "AUTOMATION_READY",
        )
        self.assertEqual(len(pages), 1)

    def test_automation_ready_is_recorded_only_after_health_validation(self):
        pages = [FakePage("https://example.com/")]
        browser = FakeBrowser(pages)
        browser_type = FakeBrowserType(browser)
        connection = type(
            "Connection",
            (),
            {
                "endpoint": "ws://127.0.0.1:41783/devtools/browser/ready",
                "to_log_details": lambda self: {
                    "connection_strategy": "chrome_channel",
                    "endpoint_discovery": "DevToolsActivePort",
                    "ownership": "EXTERNAL",
                    "profile_directory": "Default",
                    "user_data_dir": "C:/Users/Admin1/AppData/Local/Google/Chrome/User Data",
                },
            },
        )()
        health = AsyncMock(
            return_value={
                "page_url": pages[0].url,
                "page_title": "Existing page",
                "page_alive": True,
            }
        )
        self.manager._validate_runtime = health

        with patch(
            "browser.v3.manager.ExistingChromeConnector.resolve",
            return_value=connection,
        ):
            result = asyncio.run(
                self.manager._connect_existing_browser("chrome", browser_type)
            )

        self.assertTrue(result)
        health.assert_awaited_once_with(stage="attach", require_non_blank=False)
        self.assertEqual(
            self.manager._attachment_diagnostics["runtime_state"],
            "AUTOMATION_READY",
        )


if __name__ == "__main__":
    unittest.main()
