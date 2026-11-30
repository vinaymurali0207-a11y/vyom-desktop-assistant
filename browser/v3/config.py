"""
Browser Subsystem V3 - Configuration

Centralized configuration for browser operations.
All timeouts, limits, and settings are defined here.
"""

from dataclasses import dataclass, field
from typing import Dict, Any
from enum import Enum


class BrowserMode(Enum):
    DEDICATED = "dedicated"  # Launch and own a dedicated Vyom browser session
    EXISTING_AUTO_CONNECT = "existing_auto_connect"  # Chrome channel attach
    EXISTING = "existing_auto_connect"  # Backwards-compatible alias
    EXISTING_MANUAL_CDP = "existing_manual_cdp"  # Explicit endpoint only
    AUTO = "auto"  # Try existing; fallback only when explicitly allowed


@dataclass
class BrowserConfig:
    """Configuration for browser subsystem."""
    
    # Browser launch settings
    launch_timeout: int = 30  # seconds
    launch_retries: int = 3
    
    # Navigation settings
    navigation_timeout: int = 30  # seconds
    navigation_retries: int = 2
    wait_until: str = "domcontentloaded"  # load, domcontentloaded, networkidle, commit
    
    # Element interaction settings
    element_timeout: int = 10  # seconds
    click_timeout: int = 5  # seconds
    typing_timeout: int = 5  # seconds
    
    # Search settings
    search_timeout: int = 15  # seconds
    search_retries: int = 2
    
    # Download settings
    download_timeout: int = 60  # seconds
    download_dir: str = ""
    
    # Upload settings
    upload_timeout: int = 30  # seconds
    
    # Recovery settings
    recovery_timeout: int = 20  # seconds
    recovery_retries: int = 1  # Only retry once as per requirements
    
    # Queue settings
    queue_timeout: int = 120  # seconds
    max_queue_size: int = 100
    
    # Health check settings
    health_check_interval: int = 5  # seconds
    health_check_timeout: int = 5  # seconds
    
    # Session settings
    session_persistence: bool = True
    cookie_persistence: bool = True
    storage_persistence: bool = True
    
    # Browser settings
    headless: bool = False
    viewport_width: int = 1920
    viewport_height: int = 1080
    user_agent: str = ""
    
    # Ownership and Mode
    browser_mode: BrowserMode = BrowserMode.EXISTING_AUTO_CONNECT
    minimize_when_idle: bool = True
    
    # Context settings
    ignore_https_errors: bool = True
    java_script_enabled: bool = True
    bypass_csp: bool = False
    
    # Page settings
    default_navigation_timeout: int = 30  # seconds
    
    # Selector settings
    selector_priority: list = field(default_factory=lambda: [
        "role",
        "aria",
        "data",
        "css",
        "xpath",
        "text"
    ])
    
    # Logging settings
    log_actions: bool = True
    log_navigation: bool = True
    log_recovery: bool = True
    log_errors: bool = True
    
    # Metrics settings
    enable_metrics: bool = True
    metrics_retention_hours: int = 24
    
    # Platform adapter settings
    adapter_timeout: int = 10  # seconds
    
    # Browser-specific settings
    chrome_port: int = 9222  # Legacy/dedicated compatibility only
    edge_port: int = 9223
    
    # User data directories
    chrome_user_data: str = ""
    edge_user_data: str = ""
    
    # Persistent session settings
    persistent_session: bool = False  # Use existing Chrome profile
    connect_to_existing: bool = False  # Connect to already-running Chrome
    remote_debugging_port: int = 9222  # Manual/dedicated compatibility only
    manual_cdp_endpoint: str = ""  # Used only by EXISTING_MANUAL_CDP
    chrome_channel: str = "chrome"
    allow_dedicated_fallback: bool = False
    reuse_browser: bool = True  # Reuse browser across commands
    minimize_when_idle: bool = True  # Minimize window when not interacting
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary."""
        return {
            "launch_timeout": self.launch_timeout,
            "navigation_timeout": self.navigation_timeout,
            "element_timeout": self.element_timeout,
            "recovery_retries": self.recovery_retries,
            "headless": self.headless,
            "viewport": f"{self.viewport_width}x{self.viewport_height}",
        }


# Default configuration instance
default_config = BrowserConfig()
