"""
Browser Subsystem V3 - Production Browser Framework

A production-grade browser automation framework with:
- Automatic recovery
- Session persistence
- Health monitoring
- Queue-based execution
- Comprehensive logging
- Metrics collection
- Platform adapters
"""

from browser.v3.exceptions import *
from browser.v3.config import BrowserConfig, BrowserMode, default_config
from browser.v3.state import BrowserState, StateManager
from browser.v3.session import BrowserSession
from browser.v3.logger import BrowserLogger, ActionType
from browser.v3.metrics import BrowserMetrics
from browser.v3.health_monitor import BrowserHealthMonitor
from browser.v3.queue import BrowserQueue
from browser.v3.recovery_manager import BrowserRecoveryManager
from browser.v3.selectors import SelectorBuilder, Selector, SelectorType
from browser.v3.manager import BrowserManager, get_browser_manager
from browser.v3.existing_chrome import (
    ChromeRuntimeState,
    ChromeRuntimeStatus,
    ExistingChromeConnector,
    ExistingChromeConnection,
)
from browser.v3.adapters.base import PlatformAdapter
from browser.v3.adapters.youtube import YouTubeAdapter
from browser.v3.adapters.spotify import SpotifyAdapter
from browser.v3.adapters.google import GoogleAdapter

__all__ = [
    # Exceptions
    "BrowserError",
    "BrowserLaunchError",
    "ExistingChromeConnectionError",
    "ChromeNotRunningError",
    "ChromeAutomationPermissionError",
    "ChromeConnectionUnavailableError",
    "UnsupportedChromeVersionError",
    "ExistingPageUnavailableError",
    "BrowserClosedError",
    "BrowserDisconnectedError",
    "ContextClosedError",
    "PageClosedError",
    "NavigationTimeoutError",
    "NetworkTimeoutError",
    "SelectorMissingError",
    "ElementInvisibleError",
    "ElementNotClickableError",
    "ClickFailedError",
    "TypingFailedError",
    "RecoveryFailedError",
    "QueueTimeoutError",
    "SessionExpiredError",
    "AuthenticationError",
    "DownloadError",
    "UploadError",
    "ScriptExecutionError",
    "InvalidStateError",
    "ResourceLeakError",
    "AdapterError",
    "HealthCheckFailed",
    "BrowserHealthError",
    
    # Config
    "BrowserConfig",
    "BrowserMode",
    "default_config",
    
    # State
    "BrowserState",
    "StateManager",
    
    # Session
    "BrowserSession",
    
    # Logger
    "BrowserLogger",
    "ActionType",
    
    # Metrics
    "BrowserMetrics",
    
    # Health Monitor
    "BrowserHealthMonitor",
    
    # Queue
    "BrowserQueue",
    
    # Recovery
    "BrowserRecoveryManager",
    
    # Selectors
    "SelectorBuilder",
    "Selector",
    "SelectorType",
    
    # Manager
    "BrowserManager",
    "get_browser_manager",
    "ExistingChromeConnector",
    "ExistingChromeConnection",
    "ChromeRuntimeState",
    "ChromeRuntimeStatus",
    
    # Adapters
    "PlatformAdapter",
    "YouTubeAdapter",
    "SpotifyAdapter",
    "GoogleAdapter",
]

__version__ = "3.0.0"
