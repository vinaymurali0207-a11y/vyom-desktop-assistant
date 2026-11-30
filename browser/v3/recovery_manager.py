"""
Browser Subsystem V3 - Recovery Manager

Handles automatic recovery from browser failures.
Implements the recovery pipeline with retry logic and state restoration.
"""

from typing import Optional, Callable, Dict, Any
from datetime import datetime
from dataclasses import dataclass
import time
import asyncio


@dataclass
class RecoveryResult:
    """Result of a recovery operation."""
    success: bool
    component: str
    action: str
    duration_ms: float
    error: Optional[str] = None
    details: Dict[str, Any] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "component": self.component,
            "action": self.action,
            "duration_ms": self.duration_ms,
            "error": self.error,
            "details": self.details or {},
        }


class BrowserRecoveryManager:
    """
    Manages automatic recovery from browser failures.
    
    Recovery pipeline:
    1. Detect failure type
    2. Attempt appropriate recovery
    3. Restore state if possible
    4. Retry original action once
    5. Return structured result
    """
    
    def __init__(self, max_retries: int = 1, timeout: int = 20):
        """
        Initialize recovery manager.
        
        Args:
            max_retries: Maximum number of recovery attempts per failure
            timeout: Recovery operation timeout in seconds
        """
        self._max_retries = max_retries
        self._timeout = timeout
        self._recovery_count = 0
        self._recovery_history: list = []
        
        # Recovery callbacks (to be set by BrowserManager)
        self._recover_browser: Optional[Callable] = None
        self._recover_context: Optional[Callable] = None
        self._recover_page: Optional[Callable] = None
        self._restore_session: Optional[Callable] = None
        self._browser_manager = None
    
    def set_recovery_callbacks(
        self,
        recover_browser: Optional[Callable] = None,
        recover_context: Optional[Callable] = None,
        recover_page: Optional[Callable] = None,
        restore_session: Optional[Callable] = None,
        browser_manager=None,
    ):
        """
        Set recovery callback functions.
        
        Args:
            recover_browser: Function to recover browser
            recover_context: Function to recover context
            recover_page: Function to recover page
            restore_session: Function to restore session
        """
        self._recover_browser = recover_browser
        self._recover_context = recover_context
        self._recover_page = recover_page
        self._restore_session = restore_session
        self._browser_manager = browser_manager

    def _classify_error(self, error: Exception) -> str:
        """Classify an exception for the ordered recovery pipeline."""
        return self._identify_component(str(error))
    
    async def recover_from_error(
        self,
        error: Exception,
        original_action: Optional[Callable] = None,
        action_args: tuple = (),
        action_kwargs: Optional[dict] = None,
    ) -> RecoveryResult:
        """
        Attempt to recover from an error and retry the original action.
        
        Args:
            error: The exception that occurred
            original_action: The original function that failed
            action_args: Arguments for the original action
            action_kwargs: Keyword arguments for the original action
            
        Returns:
            RecoveryResult with outcome
        """
        start_time = time.time()
        component = self._classify_error(error)
        
        try:
            # Attempt recovery based on error type
            recovery_success = await self._attempt_recovery(component)
            
            duration_ms = (time.time() - start_time) * 1000
            
            if not recovery_success:
                from browser.v3.exceptions import RecoveryFailedError
                return RecoveryResult(
                    success=False,
                    component=component,
                    action="recovery",
                    duration_ms=duration_ms,
                    error="Recovery attempt failed",
                )
            
            # Retry original action if provided
            if original_action:
                try:
                    if asyncio.iscoroutinefunction(original_action):
                        result = await original_action(*action_args, **(action_kwargs or {}))
                    else:
                        result = original_action(*action_args, **(action_kwargs or {}))
                    return RecoveryResult(
                        success=True,
                        component=component,
                        action="retry",
                        duration_ms=duration_ms,
                        details={"retry_result": "success"},
                    )
                except Exception as retry_error:
                    return RecoveryResult(
                        success=False,
                        component=component,
                        action="retry",
                        duration_ms=duration_ms,
                        error=f"Retry failed: {str(retry_error)}",
                    )
            
            return RecoveryResult(
                success=True,
                component=component,
                action="recovery",
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return RecoveryResult(
                success=False,
                component=component,
                action="recovery",
                duration_ms=duration_ms,
                error=f"Recovery failed with exception: {str(e)}",
            )
    
    def _identify_component(self, error_message: str) -> str:
        """
        Identify which component needs recovery based on error message.
        
        Args:
            error_message: Error message to analyze
            
        Returns:
            Component name that needs recovery
        """
        error_message = error_message.lower()
        
        # CDP connection errors (for persistent sessions)
        if "cdp" in error_message or "remote debugging" in error_message or "connection refused" in error_message:
            return "cdp"
        
        # Browser-level errors
        if "browser" in error_message or "target closed" in error_message:
            return "browser"
        
        # Context-level errors
        if "context" in error_message:
            return "context"
        
        # Page-level errors
        if "page" in error_message or "target page" in error_message:
            return "page"
        
        # Network errors
        if "network" in error_message or "timeout" in error_message:
            return "network"
        
        # Default to page recovery
        return "page"
    
    async def _attempt_recovery(self, component: str) -> bool:
        """
        Attempt recovery for a specific component.
        
        Args:
            component: Component to recover
            
        Returns:
            True if recovery succeeded
        """
        self._recovery_count += 1
        
        try:
            if component == "browser":
                return await self._recover_browser_component()
            elif component == "context":
                return await self._recover_context_component()
            elif component == "page":
                return await self._recover_page_component()
            elif component == "network":
                return await self._recover_network_component()
            elif component == "cdp":
                return await self._recover_cdp_component()
            return False
        except Exception:
            return False
    
    async def _recover_browser_component(self) -> bool:
        """Recover browser component."""
        if self._recover_browser:
            if asyncio.iscoroutinefunction(self._recover_browser):
                result = await self._recover_browser()
            else:
                result = self._recover_browser()
            self._record_recovery("browser", result)
            return result
        return False
    
    async def _recover_context_component(self) -> bool:
        """Recover context component."""
        if self._recover_context:
            if asyncio.iscoroutinefunction(self._recover_context):
                result = await self._recover_context()
            else:
                result = self._recover_context()
            self._record_recovery("context", result)
            return result
        return False
    
    async def _recover_page_component(self) -> bool:
        """Recover page component."""
        if self._recover_page:
            if asyncio.iscoroutinefunction(self._recover_page):
                result = await self._recover_page()
            else:
                result = self._recover_page()
            self._record_recovery("page", result)
            return result
        return False
    
    async def _recover_network_component(self) -> bool:
        """Recover from network issues (usually page retry)."""
        if self._recover_page:
            if asyncio.iscoroutinefunction(self._recover_page):
                result = await self._recover_page()
            else:
                result = self._recover_page()
            self._record_recovery("network", result)
            return result
        return False
    
    async def _recover_cdp_component(self) -> bool:
        """
        Recover CDP connection by reconnecting to the same Chrome profile.
        
        For persistent sessions, this reconnects to the existing Chrome instance
        without relaunching the browser or losing the user profile.
        """
        try:
            # Get the browser manager reference
            manager = self._browser_manager
            if not manager:
                return False
            
            # Only external browser sessions use this recovery path. Dedicated
            # sessions are owned by BrowserManager and may be relaunched there.
            if not getattr(manager, "_external_connection", False):
                return False
            # BrowserManager owns channel rediscovery, existing-page selection,
            # and the no-launch/no-new-page guarantees.
            result = await manager._reconnect_existing_browser()
            self._record_recovery("chrome_channel", result)
            return result
            
        except Exception as e:
            self._record_recovery("chrome_channel", False)
            return False
    
    def _record_recovery(self, component: str, success: bool):
        """Record recovery attempt in history."""
        self._recovery_history.append({
            "timestamp": datetime.now().isoformat(),
            "component": component,
            "success": success,
            "total_recoveries": self._recovery_count,
        })
        
        # Keep only last 100 records
        if len(self._recovery_history) > 100:
            self._recovery_history = self._recovery_history[-100:]
    
    def get_recovery_count(self) -> int:
        """Get total recovery attempts."""
        return self._recovery_count
    
    def get_recovery_history(self, limit: int = 50) -> list:
        """Get recovery history."""
        return self._recovery_history[-limit:]
    
    def get_recovery_statistics(self) -> Dict[str, Any]:
        """Get recovery statistics."""
        if not self._recovery_history:
            return {
                "total_recoveries": 0,
                "success_rate": 1.0,
                "by_component": {},
            }
        
        by_component = {}
        successful = 0
        
        for record in self._recovery_history:
            component = record["component"]
            if component not in by_component:
                by_component[component] = {"total": 0, "successful": 0}
            
            by_component[component]["total"] += 1
            if record["success"]:
                by_component[component]["successful"] += 1
                successful += 1
        
        return {
            "total_recoveries": self._recovery_count,
            "success_rate": successful / len(self._recovery_history),
            "by_component": by_component,
        }
    
    def reset(self):
        """Reset recovery manager state."""
        self._recovery_count = 0
        self._recovery_history.clear()
