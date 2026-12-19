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
    recovery_retries: int = 1  # Maximum failure recoveries per operation
    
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
    
    # Browser V3 lifecycle contract (Revision 6d S1)
    exclusion_waiting: bool = False
    lock_wait_cap: float = 30.0
    proxy_margin: float = 5.0
    post_cancel_verify_timeout: float = 5.0
    cleanup_floor: float = 5.0
    release_step_timeout: float = 5.0
    driver_stop_wait: float = 15.0
    driver_exit_hard_cap: float = 60.0
    driver_exit_poll: float = 2.0
    phase_b_acquire_timeout: float = 5.0
    shutdown_wait_cap: float = 50.0
    close_browser_proxy_timeout: float = 55.0
    recancel_interval: float = 5.0
    recancel_max: int = 3
    straggler_advice_after: float = 60.0
    init_operation_timeout: float = 60.0
    navigate_operation_timeout: float = 115.0
    click_type_operation_timeout: float = 75.0
    load_state_operation_timeout: float = 85.0
    preflight_timeout: float = 25.0
    navigate_attempt_timeout: float = 35.0
    click_type_attempt_timeout: float = 15.0
    load_state_attempt_timeout: float = 20.0
    cleanup_reserve: float = 25.0

    def validate_timeouts(self) -> Dict[str, float]:
        """Validate the Revision 6d timeout hierarchy and return derived budgets.

        Queue waiting remains disabled by default (S2-S6). The 30-second lock
        cap is activated only when exclusion_waiting is enabled in S7.
        """
        import math
        import sys
        from browser.v3.exceptions import BrowserConfigError

        if sys.version_info < (3, 11):
            raise BrowserConfigError("Browser V3 requires Python 3.11 or newer")

        positive = {
            "proxy_margin": self.proxy_margin,
            "post_cancel_verify_timeout": self.post_cancel_verify_timeout,
            "cleanup_floor": self.cleanup_floor,
            "release_step_timeout": self.release_step_timeout,
            "driver_stop_wait": self.driver_stop_wait,
            "driver_exit_hard_cap": self.driver_exit_hard_cap,
            "driver_exit_poll": self.driver_exit_poll,
            "phase_b_acquire_timeout": self.phase_b_acquire_timeout,
            "shutdown_wait_cap": self.shutdown_wait_cap,
            "close_browser_proxy_timeout": self.close_browser_proxy_timeout,
            "recancel_interval": self.recancel_interval,
            "straggler_advice_after": self.straggler_advice_after,
            "init_operation_timeout": self.init_operation_timeout,
            "navigate_operation_timeout": self.navigate_operation_timeout,
            "click_type_operation_timeout": self.click_type_operation_timeout,
            "load_state_operation_timeout": self.load_state_operation_timeout,
            "preflight_timeout": self.preflight_timeout,
            "navigate_attempt_timeout": self.navigate_attempt_timeout,
            "click_type_attempt_timeout": self.click_type_attempt_timeout,
            "load_state_attempt_timeout": self.load_state_attempt_timeout,
            "cleanup_reserve": self.cleanup_reserve,
            "recovery_timeout": self.recovery_timeout,
            "health_check_timeout": self.health_check_timeout,
        }
        for name, value in positive.items():
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
                raise BrowserConfigError(f"{name} must be a finite positive number")
        if not isinstance(self.lock_wait_cap, (int, float)) or isinstance(self.lock_wait_cap, bool) or not math.isfinite(self.lock_wait_cap) or self.lock_wait_cap < 0:
            raise BrowserConfigError("lock_wait_cap must be a finite non-negative number")
        if not isinstance(self.recancel_max, int) or isinstance(self.recancel_max, bool) or self.recancel_max < 0:
            raise BrowserConfigError("recancel_max must be a non-negative integer")
        if not isinstance(self.recovery_retries, int) or isinstance(self.recovery_retries, bool) or self.recovery_retries < 0:
            raise BrowserConfigError("recovery_retries must be a non-negative integer")
        if self.proxy_margin < self.post_cancel_verify_timeout:
            raise BrowserConfigError("proxy_margin must cover post_cancel_verify_timeout")
        if self.driver_exit_hard_cap < self.driver_stop_wait:
            raise BrowserConfigError("driver_exit_hard_cap must be >= driver_stop_wait")

        effective_lock_wait = float(self.lock_wait_cap) if self.exclusion_waiting else 0.0
        expected_shutdown = (
            self.cleanup_reserve
            + self.phase_b_acquire_timeout
            + self.driver_stop_wait
            + self.proxy_margin
        )
        if abs(float(self.shutdown_wait_cap) - expected_shutdown) > 1e-9:
            raise BrowserConfigError(
                "shutdown_wait_cap must equal cleanup_reserve + phase_b_acquire_timeout + driver_stop_wait + proxy_margin"
            )
        expected_close_proxy = float(self.shutdown_wait_cap) + float(self.proxy_margin)
        if abs(float(self.close_browser_proxy_timeout) - expected_close_proxy) > 1e-9:
            raise BrowserConfigError("close_browser_proxy_timeout must equal shutdown_wait_cap + proxy_margin")
        if abs(float(self.cleanup_reserve) - (float(self.cleanup_floor) + float(self.recovery_timeout))) > 1e-9:
            raise BrowserConfigError("cleanup_reserve must equal cleanup_floor + recovery_timeout")
        if abs(float(self.preflight_timeout) - (float(self.health_check_timeout) + float(self.recovery_timeout))) > 1e-9:
            raise BrowserConfigError("preflight_timeout must equal health_check_timeout + recovery_timeout")
        if self.exclusion_waiting and self.lock_wait_cap <= 0:
            raise BrowserConfigError("lock_wait_cap must be positive when exclusion_waiting is enabled")

        operation = {
            "navigate": self.navigate_operation_timeout,
            "click": self.click_type_operation_timeout,
            "type": self.click_type_operation_timeout,
            "type_text": self.click_type_operation_timeout,
            "page_wait_for_load_state": self.load_state_operation_timeout,
        }
        return {
            "effective_lock_wait": effective_lock_wait,
            "navigate_attempt": self.navigate_attempt_timeout,
            "click_type_attempt": self.click_type_attempt_timeout,
            "load_state_attempt": self.load_state_attempt_timeout,
            "preflight": self.preflight_timeout,
            "failure_recovery": self.recovery_timeout,
            "cleanup_reserve": self.cleanup_reserve,
            "navigate_operation": self.navigate_operation_timeout,
            "click_type_operation": self.click_type_operation_timeout,
            "load_state_operation": self.load_state_operation_timeout,
            "navigate_request": effective_lock_wait + self.navigate_operation_timeout + self.cleanup_reserve,
            "click_type_request": effective_lock_wait + self.click_type_operation_timeout + self.cleanup_reserve,
            "load_state_request": effective_lock_wait + self.load_state_operation_timeout + self.cleanup_reserve,
            "init_cleanup": self.driver_stop_wait + self.release_step_timeout,
            "init_request": effective_lock_wait + self.init_operation_timeout + self.driver_stop_wait + self.release_step_timeout,
            "init_proxy": effective_lock_wait + self.init_operation_timeout + self.driver_stop_wait + self.release_step_timeout + self.proxy_margin,
            "shutdown_wait": self.shutdown_wait_cap,
            "close_browser_proxy": self.close_browser_proxy_timeout,
            **{f"operation_{key}": value for key, value in operation.items()},
        }

    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary."""
        return {
            "launch_timeout": self.launch_timeout,
            "navigation_timeout": self.navigation_timeout,
            "element_timeout": self.element_timeout,
            "recovery_retries": self.recovery_retries,
            "exclusion_waiting": self.exclusion_waiting,
            "lock_wait_cap": self.lock_wait_cap,
            "proxy_margin": self.proxy_margin,
            "driver_stop_wait": self.driver_stop_wait,
            "driver_exit_hard_cap": self.driver_exit_hard_cap,
            "shutdown_wait_cap": self.shutdown_wait_cap,
            "headless": self.headless,
            "viewport": f"{self.viewport_width}x{self.viewport_height}",
        }


# Default configuration instance
default_config = BrowserConfig()
