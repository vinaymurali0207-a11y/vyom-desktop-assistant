"""Supported Chrome-channel discovery for an already-running browser.

Chrome 144+ exposes a permission-mediated remote debugging server after the
user enables it at chrome://inspect/#remote-debugging. Playwright's current
channel resolver consumes the resulting DevToolsActivePort file and connects
directly to the browser WebSocket path. This module mirrors that discovery
without launching Chrome, reading cookies, copying profiles, or assuming 9222.
"""

from dataclasses import dataclass
from enum import Enum
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import time
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from urllib.parse import urlsplit

from browser.v3.exceptions import (
    ChromeAutomationPermissionError,
    ChromeConnectionUnavailableError,
    ChromeNotRunningError,
    ExistingChromeConnectionError,
    UnsupportedChromeVersionError,
)


class ChromeRuntimeState(str, Enum):
    CLOSED = "CLOSED"
    BACKGROUND_CHROME_NO_WINDOW = "BACKGROUND_CHROME_NO_WINDOW"
    VISIBLE_BROWSER = "VISIBLE_BROWSER"
    AUTOMATION_READY = "AUTOMATION_READY"
    INVALID_OR_STALE_CDP = "INVALID_OR_STALE_CDP"


@dataclass(frozen=True)
class ChromeRuntimeStatus:
    state: str
    chrome_pids: tuple = ()
    browser_pids: tuple = ()
    window: object = None


@dataclass(frozen=True)
class ExistingChromeConnection:
    channel: str
    user_data_dir: Path
    endpoint: str
    port: int
    permission_state: str = "granted"
    profile_directory: str = "Default"
    cdp_browser: str = ""
    target_count: int = 0

    def to_log_details(self):
        return {
            "connection_strategy": "chrome_channel",
            "chrome_channel": self.channel,
            "user_data_dir": str(self.user_data_dir),
            "profile_directory": self.profile_directory,
            "endpoint_discovery": "DevToolsActivePort",
            "endpoint": self.endpoint,
            "port": self.port,
            "permission_state": self.permission_state,
            "ownership": "EXTERNAL",
            "cdp_browser": self.cdp_browser,
            "target_count": self.target_count,
        }


class _CDPWebSocketTimeout(TimeoutError):
    """The WebSocket handshake or CDP probe exceeded its bounded timeout."""


class _CDPWebSocketConnectionRefused(ConnectionRefusedError):
    """The advertised WebSocket endpoint refused the TCP connection."""


class _CDPWebSocketProtocolError(ConnectionError):
    """The endpoint did not complete a valid WebSocket/CDP exchange."""


class ExistingChromeConnector:
    """Resolve an authorized Chrome channel without starting a browser."""

    _CDP_RETRY_ATTEMPTS = 3
    _CDP_RETRY_DELAY = 0.1
    _CDP_HANDSHAKE_TIMEOUT = 1.5
    _WEBSOCKET_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    _CHANNEL_DIRS = {
        "chrome": ("Google", "Chrome", "User Data"),
        "chrome-beta": ("Google", "Chrome Beta", "User Data"),
        "chrome-dev": ("Google", "Chrome Dev", "User Data"),
        "chrome-canary": ("Google", "Chrome SxS", "User Data"),
    }
    _PROCESS_NAMES = {"chrome", "chrome.exe"}

    def __init__(self, channel: str = "chrome", env: Optional[dict] = None):
        self.channel = (channel or "chrome").strip().lower()
        self._env = env if env is not None else os.environ

    @property
    def user_data_dir(self) -> Path:
        if self.channel not in self._CHANNEL_DIRS:
            raise UnsupportedChromeVersionError(
                f"Unsupported Chrome channel: {self.channel}."
            )

        local_app_data = self._env.get("LOCALAPPDATA")
        if not local_app_data:
            raise ChromeConnectionUnavailableError(
                "Could not locate Chrome's local application data directory."
            )
        return Path(local_app_data).joinpath(*self._CHANNEL_DIRS[self.channel])

    def chrome_is_running(self) -> bool:
        """Return whether any Chrome process for this channel is running.

        This is process evidence only and is never treated as browser readiness.
        """
        try:
            import psutil

            for process in psutil.process_iter(["name"]):
                try:
                    name = (process.info.get("name") or "").lower()
                    if name in self._PROCESS_NAMES:
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except ImportError:
            # psutil is already used by BrowserManager, but a missing optional
            # dependency should not make the connector launch anything.
            return False
        return False

    def _process_ids(self):
        """Return all channel PIDs and browser-process PIDs separately."""
        try:
            import psutil
        except ImportError:
            return [], []

        chrome_pids = []
        browser_pids = []
        for process in psutil.process_iter(["name", "cmdline"]):
            try:
                name = (process.info.get("name") or "").lower()
                if name not in self._PROCESS_NAMES:
                    continue
                pid = int(process.pid)
                chrome_pids.append(pid)
                command_line = process.info.get("cmdline") or []
                if not any(
                    str(argument).lower().startswith("--type=")
                    for argument in command_line
                ):
                    browser_pids.append(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, ValueError):
                continue
        return sorted(set(chrome_pids)), sorted(set(browser_pids))

    def classify_runtime_state(self, window_manager=None) -> ChromeRuntimeStatus:
        """Classify Chrome without treating process existence as readiness."""
        chrome_pids, browser_pids = self._process_ids()
        if not browser_pids:
            return ChromeRuntimeStatus(
                ChromeRuntimeState.CLOSED.value,
                tuple(chrome_pids),
                tuple(browser_pids),
            )

        window = None
        if window_manager is not None:
            window = window_manager.find_verified_existing_window(browser_pids)
        if window is None:
            return ChromeRuntimeStatus(
                ChromeRuntimeState.BACKGROUND_CHROME_NO_WINDOW.value,
                tuple(chrome_pids),
                tuple(browser_pids),
            )
        return ChromeRuntimeStatus(
            ChromeRuntimeState.VISIBLE_BROWSER.value,
            tuple(chrome_pids),
            tuple(browser_pids),
            window,
        )

    @staticmethod
    def _port_is_open(port: int) -> bool:
        for host in ("127.0.0.1", "localhost"):
            try:
                with socket.create_connection((host, port), timeout=0.5):
                    return True
            except OSError:
                continue
        return False

    @staticmethod
    def _recv_exact(connection, size: int) -> bytes:
        data = bytearray()
        while len(data) < size:
            chunk = connection.recv(size - len(data))
            if not chunk:
                raise _CDPWebSocketProtocolError(
                    "WebSocket peer closed before the expected frame data arrived"
                )
            data.extend(chunk)
        return bytes(data)

    @staticmethod
    def _send_websocket_frame(connection, opcode: int, payload: bytes = b"") -> None:
        """Send one client-masked RFC 6455 frame."""
        payload = bytes(payload)
        first = 0x80 | (opcode & 0x0F)
        length = len(payload)
        if length < 126:
            header = bytes((first, 0x80 | length))
        elif length <= 0xFFFF:
            header = bytes((first, 0x80 | 126)) + struct.pack("!H", length)
        else:
            header = bytes((first, 0x80 | 127)) + struct.pack("!Q", length)
        mask = secrets.token_bytes(4)
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        connection.sendall(header + mask + masked)

    @classmethod
    def _recv_websocket_frame(cls, connection):
        first, second = cls._recv_exact(connection, 2)
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", cls._recv_exact(connection, 2))[0]
        elif length == 127:
            length = struct.unpack("!Q", cls._recv_exact(connection, 8))[0]
        if length > 16 * 1024 * 1024:
            raise _CDPWebSocketProtocolError("WebSocket frame is too large")
        mask = cls._recv_exact(connection, 4) if masked else None
        payload = cls._recv_exact(connection, length) if length else b""
        if mask:
            payload = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        return fin, opcode, payload

    @classmethod
    def _recv_websocket_message(cls, connection):
        """Read one complete text message, servicing ping frames."""
        fragments = []
        expected_opcode = None
        while True:
            fin, opcode, payload = cls._recv_websocket_frame(connection)
            if opcode == 0x9:  # ping
                cls._send_websocket_frame(connection, 0xA, payload)
                continue
            if opcode == 0x8:
                raise _CDPWebSocketProtocolError("WebSocket peer sent a close frame")
            if opcode in (0x1, 0x2):
                if expected_opcode is not None:
                    raise _CDPWebSocketProtocolError("Unexpected new WebSocket data frame")
                expected_opcode = opcode
            elif opcode != 0x0 or expected_opcode is None:
                raise _CDPWebSocketProtocolError("Invalid WebSocket continuation frame")
            fragments.append(payload)
            if fin:
                if expected_opcode != 0x1:
                    raise _CDPWebSocketProtocolError("CDP response was not a text frame")
                return b"".join(fragments)

    @classmethod
    def _validate_browser_websocket(cls, endpoint: str, timeout: float = 3.0):
        """Validate RFC 6455 and one real CDP response before Playwright.

        This deliberately uses a short, dependency-free probe. It avoids
        treating TCP reachability as readiness and avoids making the optional
        ``websockets`` package part of the production CDP path.
        """
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme not in {"ws", "wss"}
            or not parsed.hostname
            or not parsed.port
            or parsed.username
            or parsed.password
        ):
            raise ValueError(f"Invalid browser WebSocket endpoint: {endpoint}")

        connection = None
        handshake_complete = False
        command_id = 1
        try:
            try:
                connection = socket.create_connection(
                    (parsed.hostname, parsed.port),
                    timeout=timeout,
                )
            except (socket.timeout, TimeoutError) as error:
                raise _CDPWebSocketTimeout(
                    "timed out while waiting for handshake response"
                ) from error
            except ConnectionRefusedError as error:
                raise _CDPWebSocketConnectionRefused(
                    "connection refused while opening browser WebSocket"
                ) from error
            except OSError as error:
                raise _CDPWebSocketConnectionRefused(
                    f"connection failed while opening browser WebSocket: {error}"
                ) from error

            connection.settimeout(timeout)
            key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
            host = parsed.netloc
            request = (
                f"GET {parsed.path or '/'}"
                f"{('?' + parsed.query) if parsed.query else ''} HTTP/1.1\r\n"
                f"Host: {host}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                "\r\n"
            ).encode("ascii")
            connection.sendall(request)

            response = bytearray()
            while b"\r\n\r\n" not in response:
                try:
                    chunk = connection.recv(4096)
                except (socket.timeout, TimeoutError) as error:
                    raise _CDPWebSocketTimeout(
                        "timed out while waiting for handshake response"
                    ) from error
                if not chunk:
                    raise _CDPWebSocketProtocolError(
                        "browser WebSocket closed before handshake response"
                    )
                response.extend(chunk)
                if len(response) > 65536:
                    raise _CDPWebSocketProtocolError(
                        "browser WebSocket handshake response is too large"
                    )

            header_block = bytes(response).split(b"\r\n\r\n", 1)[0]
            header_lines = header_block.decode("latin-1").split("\r\n")
            if not header_lines or not header_lines[0].startswith("HTTP/1.1 101"):
                status = header_lines[0] if header_lines else "no response"
                raise _CDPWebSocketProtocolError(
                    f"browser WebSocket handshake failed: {status}"
                )

            headers = {}
            for line in header_lines[1:]:
                name, separator, value = line.partition(":")
                if separator:
                    headers[name.strip().lower()] = value.strip()
            expected_accept = base64.b64encode(
                hashlib.sha1(
                    (key + cls._WEBSOCKET_GUID).encode("ascii")
                ).digest()
            ).decode("ascii")
            if headers.get("upgrade", "").lower() != "websocket":
                raise _CDPWebSocketProtocolError(
                    "browser WebSocket handshake omitted Upgrade: websocket"
                )
            if "upgrade" not in headers.get("connection", "").lower():
                raise _CDPWebSocketProtocolError(
                    "browser WebSocket handshake omitted Connection: Upgrade"
                )
            if headers.get("sec-websocket-accept") != expected_accept:
                raise _CDPWebSocketProtocolError(
                    "browser WebSocket handshake returned an invalid Sec-WebSocket-Accept"
                )
            handshake_complete = True

            cls._send_websocket_frame(
                connection,
                0x1,
                json.dumps(
                    {"id": command_id, "method": "Browser.getVersion"},
                    separators=(",", ":"),
                ).encode("utf-8"),
            )
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    message = cls._recv_websocket_message(connection)
                except (socket.timeout, TimeoutError) as error:
                    raise _CDPWebSocketTimeout(
                        "timed out while waiting for CDP response"
                    ) from error
                try:
                    payload = json.loads(message.decode("utf-8"))
                except (UnicodeDecodeError, ValueError) as error:
                    raise _CDPWebSocketProtocolError(
                        "browser WebSocket returned a non-JSON CDP message"
                    ) from error
                if payload.get("id") != command_id:
                    continue
                if payload.get("error"):
                    raise _CDPWebSocketProtocolError(
                        f"Browser.getVersion returned a CDP error: {payload['error']}"
                    )
                result = payload.get("result")
                if not isinstance(result, dict) or not any(
                    result.get(field)
                    for field in ("product", "Browser", "userAgent", "protocolVersion")
                ):
                    raise _CDPWebSocketProtocolError(
                        "Browser.getVersion returned no browser version metadata"
                    )
                return result
            raise _CDPWebSocketTimeout("timed out while waiting for CDP response")
        finally:
            if connection is not None:
                if handshake_complete:
                    try:
                        cls._send_websocket_frame(connection, 0x8, b"\x03\xe8")
                    except OSError:
                        pass
                try:
                    connection.close()
                except OSError:
                    pass

    def _read_active_port_snapshot(self):
        """Read and parse the root-level DevToolsActivePort file once."""
        port_file = self.user_data_dir / "DevToolsActivePort"
        try:
            contents = port_file.read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise ChromeAutomationPermissionError(
                "Stage: cdp\nChrome is running, but CDP is unavailable. "
                "Chrome automation permission is not enabled. "
                "Open chrome://inspect/#remote-debugging and allow remote "
                "debugging for this browser instance."
            ) from error
        except OSError as error:
            raise ChromeConnectionUnavailableError(
                "Stage: cdp\nChrome is running, but CDP is unavailable. "
                f"Could not read Chrome's authorized connection state: {error}"
            ) from error

        lines = contents.splitlines()
        first_line = lines[0].strip() if lines else ""
        websocket_path = lines[1].strip() if len(lines) > 1 else ""
        invalid_endpoint = (
            "State: INVALID_OR_STALE_CDP\n"
            "Stage: cdp\nChrome is running, but CDP is unavailable. "
            "Chrome's DevToolsActivePort endpoint is malformed."
        )
        if not first_line or not websocket_path:
            raise ChromeConnectionUnavailableError(invalid_endpoint)
        try:
            port = int(first_line)
        except (TypeError, ValueError) as error:
            raise ChromeConnectionUnavailableError(invalid_endpoint) from error

        if not 1 <= port <= 65535:
            raise ChromeConnectionUnavailableError(
                "State: INVALID_OR_STALE_CDP\n"
                "Stage: cdp\nChrome is running, but CDP is unavailable. "
                f"Chrome reported an invalid debugging port: {port}."
            )
        if not websocket_path.startswith("/"):
            raise ChromeConnectionUnavailableError(invalid_endpoint)
        if not (
            websocket_path == "/devtools/browser"
            or websocket_path.startswith("/devtools/browser/")
        ):
            raise ChromeConnectionUnavailableError(invalid_endpoint)

        return contents, port, websocket_path

    def _runtime_identity(self, window_manager=None, runtime_status=None):
        """Return live PID/HWND evidence for bounded CDP retries."""
        chrome_pids, browser_pids = self._process_ids()
        expected_pids = tuple(getattr(runtime_status, "browser_pids", ()) or ())
        expected_window = getattr(runtime_status, "window", None)
        current_window = None
        if window_manager is not None and expected_pids:
            current_window = window_manager.find_verified_existing_window(expected_pids)

        expected_pid = int(getattr(expected_window, "pid", 0) or 0)
        expected_hwnd = int(getattr(expected_window, "hwnd", 0) or 0)
        current_pid = int(getattr(current_window, "pid", 0) or 0)
        current_hwnd = int(getattr(current_window, "hwnd", 0) or 0)
        if expected_window is not None:
            same_browser = (
                current_pid == expected_pid
                and current_hwnd == expected_hwnd
            )
        elif expected_pids:
            same_browser = bool(set(expected_pids).intersection(browser_pids))
        else:
            same_browser = self.chrome_is_running()

        return {
            "chrome_pid": current_pid or expected_pid,
            "hwnd": current_hwnd or expected_hwnd,
            "chrome_visible": bool(getattr(current_window, "visible", False)),
            "browser_process_alive": bool(
                set(expected_pids).intersection(browser_pids)
            ) if expected_pids else self.chrome_is_running(),
            "same_browser": same_browser,
            "chrome_pids": tuple(chrome_pids),
            "browser_pids": tuple(browser_pids),
        }

    @staticmethod
    def _cdp_failure_message(
        error,
        attempt,
        timeout,
        changed,
        endpoint,
        port,
        websocket_path,
        identity,
    ):
        return (
            "State: INVALID_OR_STALE_CDP\n"
            "Stage: cdp\nChrome's browser WebSocket could not be opened: "
            f"{error}\n"
            "CDP diagnostics: "
            f"chrome_pid={identity.get('chrome_pid', 0)} "
            f"hwnd={identity.get('hwnd', 0)} "
            f"port={port} websocket_path={websocket_path} endpoint={endpoint} "
            f"attempt={attempt} exception_type={type(error).__name__} "
            f"timeout_seconds={timeout} "
            f"devtools_active_port_changed={bool(changed)} "
            f"chrome_visible={bool(identity.get('chrome_visible'))} "
            f"browser_process_alive={bool(identity.get('browser_process_alive'))}"
        )

    def _read_authorized_endpoint(
        self,
        window_manager=None,
        runtime_status=None,
    ):
        """Discover, probe, and stabilize the authorized browser endpoint."""
        previous_contents = None
        active_port_changed = False
        last_error = None
        last_port = 0
        last_path = ""
        last_endpoint = ""
        timeout = self._CDP_HANDSHAKE_TIMEOUT

        for attempt in range(1, self._CDP_RETRY_ATTEMPTS + 1):
            contents, port, websocket_path = self._read_active_port_snapshot()
            if previous_contents is not None and contents != previous_contents:
                active_port_changed = True
            previous_contents = contents
            endpoint = f"ws://127.0.0.1:{port}{websocket_path}"
            last_port = port
            last_path = websocket_path
            last_endpoint = endpoint

            try:
                websocket_version = self._validate_browser_websocket(
                    endpoint,
                    timeout=timeout,
                ) or {}

                # Never return an endpoint that was replaced while the probe
                # was in flight. The next attempt must use the new file.
                latest_contents, _, _ = self._read_active_port_snapshot()
                if latest_contents != contents:
                    active_port_changed = True
                    if attempt < self._CDP_RETRY_ATTEMPTS:
                        time.sleep(self._CDP_RETRY_DELAY)
                        continue
                    raise _CDPWebSocketProtocolError(
                        "DevToolsActivePort changed during WebSocket validation"
                    )

                identity = self._runtime_identity(window_manager, runtime_status)
                if not identity["same_browser"]:
                    raise _CDPWebSocketProtocolError(
                        "Chrome PID/HWND changed during WebSocket validation"
                    )

                # These endpoints are useful metadata when available, but
                # Chrome 153 can validly return 404 for the HTTP endpoints.
                version = {}
                targets = []
                try:
                    with urlopen(
                        f"http://127.0.0.1:{port}/json/version",
                        timeout=1,
                    ) as response:
                        version = json.load(response)
                    with urlopen(
                        f"http://127.0.0.1:{port}/json/list",
                        timeout=1,
                    ) as response:
                        targets = json.load(response)
                except (HTTPError, URLError, OSError, ValueError):
                    version = websocket_version if isinstance(websocket_version, dict) else {}
                    targets = []

                return port, websocket_path, version, targets
            except (OSError, ValueError, ConnectionError) as error:
                last_error = error
                identity = self._runtime_identity(window_manager, runtime_status)
                if not identity["same_browser"]:
                    raise ChromeConnectionUnavailableError(
                        self._cdp_failure_message(
                            error,
                            attempt,
                            timeout,
                            active_port_changed,
                            endpoint,
                            port,
                            websocket_path,
                            identity,
                        )
                    ) from error
                if attempt < self._CDP_RETRY_ATTEMPTS:
                    time.sleep(self._CDP_RETRY_DELAY)
                    continue

                raise ChromeConnectionUnavailableError(
                    self._cdp_failure_message(
                        last_error,
                        attempt,
                        timeout,
                        active_port_changed,
                        last_endpoint,
                        last_port,
                        last_path,
                        identity,
                    )
                ) from error

        identity = self._runtime_identity(window_manager, runtime_status)
        raise ChromeConnectionUnavailableError(
            self._cdp_failure_message(
                last_error or ConnectionError("unknown CDP validation failure"),
                self._CDP_RETRY_ATTEMPTS,
                timeout,
                active_port_changed,
                last_endpoint,
                last_port,
                last_path,
                identity,
            )
        )

    def _read_authorized_port(self) -> int:
        """Return the discovered port (kept for compatibility)."""
        return self._read_authorized_endpoint()[0]

    def _discover_profile_directory(self) -> str:
        """Discover the active normal Chrome profile without creating one."""
        # The browser process is the strongest signal when it exposes the
        # profile flag.  This is intentionally read-only.
        try:
            import psutil

            for process in psutil.process_iter(["name", "cmdline"]):
                try:
                    name = (process.info.get("name") or "").lower()
                    if name not in self._PROCESS_NAMES:
                        continue
                    cmdline = process.info.get("cmdline") or []
                    for argument in cmdline:
                        if argument.startswith("--profile-directory="):
                            value = argument.split("=", 1)[1].strip()
                            if value:
                                return value
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except ImportError:
            pass

        # Local State records the most recently active profile.  It is only a
        # fallback because it may be stale while Chrome is running.
        try:
            local_state = self.user_data_dir / "Local State"
            data = json.loads(local_state.read_text(encoding="utf-8"))
            active = data.get("profile", {}).get("last_active_profiles") or []
            if active and isinstance(active[0], str):
                return active[0]
        except (OSError, ValueError, TypeError):
            pass
        return "Default"

    def resolve(
        self,
        timeout: float = 5.0,
        require_visible_window: bool = False,
        window_manager=None,
    ) -> ExistingChromeConnection:
        import time
        if self.channel not in self._CHANNEL_DIRS:
            raise UnsupportedChromeVersionError(
                f"Unsupported Chrome channel: {self.channel}."
            )

        runtime_status = None
        if require_visible_window:
            runtime_status = self.classify_runtime_state(window_manager)
            status = runtime_status
            if status.state == ChromeRuntimeState.CLOSED.value:
                raise ChromeNotRunningError(
                    "State: CLOSED\n"
                    f"Chrome channel '{self.channel}' is not running."
                )
            if status.state == ChromeRuntimeState.BACKGROUND_CHROME_NO_WINDOW.value:
                raise ChromeConnectionUnavailableError(
                    "State: BACKGROUND_CHROME_NO_WINDOW\n"
                    "Stage: window\nChrome is running without a valid visible browser window."
                )

        start = time.time()
        last_error = None
        while time.time() - start <= timeout:
            if self.chrome_is_running():
                try:
                    port, websocket_path, version, targets = self._read_authorized_endpoint(
                        window_manager=window_manager,
                        runtime_status=runtime_status,
                    )
                    profile_directory = self._discover_profile_directory()
                    if profile_directory != "Default":
                        raise ChromeConnectionUnavailableError(
                            "State: INVALID_OR_STALE_CDP\n"
                            "Stage: profile\n"
                            f"Chrome is using profile '{profile_directory}', not Default."
                        )
                    return ExistingChromeConnection(
                        channel=self.channel,
                        user_data_dir=self.user_data_dir,
                        # Prefer an explicit IPv4 loopback endpoint.  Chrome's
                        # localhost resolution can select IPv6 on some Windows
                        # machines even though the DevTools server is bound
                        # to IPv4.
                        endpoint=f"ws://127.0.0.1:{port}{websocket_path}",
                        port=port,
                        profile_directory=profile_directory,
                        cdp_browser=str(version.get("Browser", "")),
                        target_count=len(targets),
                    )
                except ChromeConnectionUnavailableError:
                    raise
                except Exception as err:
                    last_error = err
            time.sleep(0.2)

        if not self.chrome_is_running():
            raise ChromeNotRunningError(
                f"Chrome channel '{self.channel}' is not running."
            )
        if last_error:
            raise last_error
        raise ChromeConnectionUnavailableError(
            f"Chrome channel '{self.channel}' authorized connection is unavailable."
        )

    @staticmethod
    def validate_manual_endpoint(endpoint: str) -> str:
        value = (endpoint or "").strip()
        if not value.startswith(("http://", "https://", "ws://", "wss://")):
            raise ExistingChromeConnectionError(
                "Manual CDP mode requires an explicit HTTP or WebSocket endpoint."
            )
        return value
