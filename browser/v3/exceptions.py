"""
Browser Subsystem V3 - Custom Exceptions

Provides a comprehensive exception hierarchy for browser operations.
All browser errors should use these exceptions for proper classification
and recovery handling.
"""


class BrowserError(Exception):
    """Base exception for all browser subsystem errors."""
    pass


class BrowserLaunchError(BrowserError):
    """Raised when browser fails to launch."""
    pass


class ExistingChromeConnectionError(BrowserLaunchError):
    """Base error for supported existing-Chrome attachment failures."""
    pass


class ChromeNotRunningError(ExistingChromeConnectionError):
    """Raised when the requested Chrome channel is not running."""
    pass


class ChromeAutomationPermissionError(ExistingChromeConnectionError):
    """Raised when Chrome has not authorized remote debugging."""
    pass


class ChromeConnectionUnavailableError(ExistingChromeConnectionError):
    """Raised when Chrome advertises debugging but cannot be reached."""
    pass


class UnsupportedChromeVersionError(ExistingChromeConnectionError):
    """Raised when the Chrome version cannot support channel auto-connect."""
    pass


class ExistingPageUnavailableError(ExistingChromeConnectionError):
    """Raised when an attached context has no usable existing page."""
    pass


class BrowserClosedError(BrowserError):
    """Raised when browser is unexpectedly closed."""
    pass


class BrowserDisconnectedError(BrowserError):
    """Raised when browser connection is lost."""
    pass


class ContextClosedError(BrowserError):
    """Raised when browser context is closed."""
    pass


class PageClosedError(BrowserError):
    """Raised when page is unexpectedly closed."""
    pass


class NavigationTimeoutError(BrowserError):
    """Raised when navigation times out."""
    pass


class NetworkTimeoutError(BrowserError):
    """Raised when network operation times out."""
    pass


class SelectorMissingError(BrowserError):
    """Raised when element selector cannot be found."""
    pass


class ElementInvisibleError(BrowserError):
    """Raised when element exists but is not visible."""
    pass


class ElementNotClickableError(BrowserError):
    """Raised when element cannot be clicked."""
    pass


class ClickFailedError(BrowserError):
    """Raised when click operation fails."""
    pass


class TypingFailedError(BrowserError):
    """Raised when typing operation fails."""
    pass


class RecoveryFailedError(BrowserError):
    """Raised when automatic recovery fails."""
    pass


class QueueTimeoutError(BrowserError):
    """Raised when queue operation times out."""
    pass


class SessionExpiredError(BrowserError):
    """Raised when browser session has expired."""
    pass


class AuthenticationError(BrowserError):
    """Raised when authentication is required or fails."""
    pass


class DownloadError(BrowserError):
    """Raised when download operation fails."""
    pass


class UploadError(BrowserError):
    """Raised when upload operation fails."""
    pass


class ScriptExecutionError(BrowserError):
    """Raised when JavaScript execution fails."""
    pass


class InvalidStateError(BrowserError):
    """Raised when browser is in invalid state for operation."""
    pass


class ResourceLeakError(BrowserError):
    """Raised when resource cleanup fails."""
    pass


class AdapterError(BrowserError):
    """Raised when platform adapter fails."""
    pass


class HealthCheckFailed(BrowserError):
    """Raised when health check fails."""
    pass


class BrowserHealthError(HealthCheckFailed):
    """Raised when an attached browser cannot perform a live health probe."""
    pass


class OperationTimeoutError(BrowserError):
    """Raised when an operation cannot begin a stage within its deadline."""

    def __init__(self, message="Operation deadline exhausted", *, stage="operation"):
        super().__init__(message)
        self.stage = stage


class BrowserShutdownIncompleteError(BrowserError):
    """Raised when shutdown could not be confirmed complete within its budget."""


class BrowserRestartRequiredError(BrowserError):
    """Raised when ownership is uncertain and the Vyom process must be restarted."""


class BrowserReentrancyError(BrowserError):
    """Raised for wrong-loop, duplicate-owner, or nested public-call access."""


class BrowserBusyError(BrowserError):
    """Raised when the browser exclusion is held or has queued waiters."""


class BrowserConfigError(BrowserError, ValueError):
    """Raised when browser timeout or runtime configuration is inconsistent."""


class CleanupChildCancelledError(BrowserError):
    """Raised when a cleanup child cancels itself independently of its owner."""
