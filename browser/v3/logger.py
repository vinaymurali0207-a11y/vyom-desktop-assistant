"""
Browser Subsystem V3 - Logging

Provides structured logging for all browser operations.
All actions are logged with timestamps for debugging and monitoring.
"""

import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum
import json


class LogLevel(Enum):
    """Log levels for browser operations."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ActionType(Enum):
    """Types of browser actions for logging."""
    LAUNCH = "launch"
    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    HOVER = "hover"
    SCROLL = "scroll"
    SEARCH = "search"
    DOWNLOAD = "download"
    UPLOAD = "upload"
    SELECT = "select"
    WAIT = "wait"
    RECOVERY = "recovery"
    RETRY = "retry"
    SHUTDOWN = "shutdown"
    TAB_OPEN = "tab_open"
    TAB_CLOSE = "tab_close"
    TAB_SWITCH = "tab_switch"
    CONTEXT_CREATE = "context_create"
    PAGE_CREATE = "page_create"
    ELEMENT_FIND = "element_find"
    SCRIPT_EXECUTE = "script_execute"
    QUEUE = "queue"


@dataclass
class BrowserLogEntry:
    """A single log entry for a browser operation."""
    timestamp: datetime
    action: ActionType
    level: LogLevel
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    duration_ms: Optional[float] = None
    success: bool = True
    error: Optional[str] = None
    thread_id: Optional[int] = None
    loop_id: Optional[int] = None
    greenlet_id: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "action": self.action.value,
            "level": self.level.value,
            "message": self.message,
            "details": self.details,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "error": self.error,
            "thread_id": self.thread_id,
            "loop_id": self.loop_id,
            "greenlet_id": self.greenlet_id,
        }
    
    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict())


class BrowserLogger:
    """
    Logger for browser subsystem operations.
    
    Provides structured logging with timestamps, action types,
    and detailed context for all browser operations.
    """
    
    def __init__(self, name: str = "BrowserV3", enable_console: bool = True):
        """
        Initialize the browser logger.
        
        Args:
            name: Logger name
            enable_console: Whether to enable console output
        """
        self._logger = logging.getLogger(name)
        self._entries: List[BrowserLogEntry] = []
        self._enable_console = enable_console
        self._max_entries = 1000
        
        if enable_console:
            handler = logging.StreamHandler()
            handler.setLevel(logging.INFO)
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            self._logger.addHandler(handler)
    
    def log(
        self,
        action: ActionType,
        message: str,
        level: LogLevel = LogLevel.INFO,
        details: Optional[Dict[str, Any]] = None,
        duration_ms: Optional[float] = None,
        success: bool = True,
        error: Optional[str] = None,
        thread_id: Optional[int] = None,
        loop_id: Optional[int] = None,
        greenlet_id: Optional[int] = None,
    ):
        """
        Log a browser operation.
        
        Args:
            action: Type of action performed
            message: Log message
            level: Log level
            details: Additional context details
            duration_ms: Operation duration in milliseconds
            success: Whether operation succeeded
            error: Error message if failed
            thread_id: Current Thread ID
            loop_id: Current Event Loop ID
            greenlet_id: Current Greenlet ID
        """
        entry = BrowserLogEntry(
            timestamp=datetime.now(),
            action=action,
            level=level,
            message=message,
            details=details or {},
            duration_ms=duration_ms,
            success=success,
            error=error,
            thread_id=thread_id,
            loop_id=loop_id,
            greenlet_id=greenlet_id,
        )
        
        self._entries.append(entry)
        
        # Keep only recent entries
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries:]
        
        # Console logging
        if self._enable_console:
            log_level = self._map_log_level(level)
            log_message = f"[{action.value.upper()}] {message}"
            if thread_id is not None:
                log_message = f"[T:{thread_id}|L:{loop_id}] " + log_message
                
            if error:
                log_message += f" - Error: {error}"
            if duration_ms:
                log_message += f" ({duration_ms:.2f}ms)"
            
            self._logger.log(log_level, log_message)
    
    def log_launch(self, browser_name: str, success: bool, duration_ms: float, error: Optional[str] = None):
        """Log browser launch."""
        self.log(
            action=ActionType.LAUNCH,
            message=f"Browser launch: {browser_name}",
            level=LogLevel.INFO if success else LogLevel.ERROR,
            details={"browser_name": browser_name},
            duration_ms=duration_ms,
            success=success,
            error=error,
        )
    
    def log_navigate(self, url: str, success: bool, duration_ms: float, error: Optional[str] = None):
        """Log navigation."""
        self.log(
            action=ActionType.NAVIGATE,
            message=f"Navigate to: {url}",
            level=LogLevel.INFO if success else LogLevel.ERROR,
            details={"url": url},
            duration_ms=duration_ms,
            success=success,
            error=error,
        )
    
    def log_click(self, selector: str, success: bool, duration_ms: float, error: Optional[str] = None):
        """Log click action."""
        self.log(
            action=ActionType.CLICK,
            message=f"Click element: {selector}",
            level=LogLevel.INFO if success else LogLevel.ERROR,
            details={"selector": selector},
            duration_ms=duration_ms,
            success=success,
            error=error,
        )
    
    def log_type(self, selector: str, text: str, success: bool, duration_ms: float, error: Optional[str] = None):
        """Log type action."""
        self.log(
            action=ActionType.TYPE,
            message=f"Type into element: {selector}",
            level=LogLevel.INFO if success else LogLevel.ERROR,
            details={"selector": selector, "text_length": len(text)},
            duration_ms=duration_ms,
            success=success,
            error=error,
        )
    
    def log_search(self, query: str, site: str, success: bool, duration_ms: float, error: Optional[str] = None):
        """Log search action."""
        self.log(
            action=ActionType.SEARCH,
            message=f"Search on {site}: {query}",
            level=LogLevel.INFO if success else LogLevel.ERROR,
            details={"query": query, "site": site},
            duration_ms=duration_ms,
            success=success,
            error=error,
        )
    
    def log_recovery(self, component: str, success: bool, duration_ms: float, error: Optional[str] = None):
        """Log recovery action."""
        self.log(
            action=ActionType.RECOVERY,
            message=f"Recovery for: {component}",
            level=LogLevel.WARNING if success else LogLevel.ERROR,
            details={"component": component},
            duration_ms=duration_ms,
            success=success,
            error=error,
        )
    
    def log_retry(self, action: str, attempt: int, max_attempts: int):
        """Log retry attempt."""
        self.log(
            action=ActionType.RETRY,
            message=f"Retry {action}: attempt {attempt}/{max_attempts}",
            level=LogLevel.WARNING,
            details={"action": action, "attempt": attempt, "max_attempts": max_attempts},
        )
    
    def log_shutdown(self, duration_ms: float):
        """Log browser shutdown."""
        self.log(
            action=ActionType.SHUTDOWN,
            message="Browser shutdown",
            level=LogLevel.INFO,
            duration_ms=duration_ms,
        )
    
    def get_entries(
        self,
        action: Optional[ActionType] = None,
        level: Optional[LogLevel] = None,
        success: Optional[bool] = None,
        limit: int = 100,
    ) -> List[BrowserLogEntry]:
        """
        Get log entries with optional filtering.
        
        Args:
            action: Filter by action type
            level: Filter by log level
            success: Filter by success status
            limit: Maximum number of entries to return
            
        Returns:
            Filtered log entries
        """
        filtered = self._entries
        
        if action:
            filtered = [e for e in filtered if e.action == action]
        if level:
            filtered = [e for e in filtered if e.level == level]
        if success is not None:
            filtered = [e for e in filtered if e.success == success]
        
        return filtered[-limit:]
    
    def get_errors(self, limit: int = 50) -> List[BrowserLogEntry]:
        """Get only error log entries."""
        return self.get_entries(level=LogLevel.ERROR, limit=limit)
    
    def get_recent(self, limit: int = 50) -> List[BrowserLogEntry]:
        """Get recent log entries."""
        return self._entries[-limit:]
    
    def clear(self):
        """Clear all log entries."""
        self._entries.clear()
    
    def _map_log_level(self, level: LogLevel) -> int:
        """Map LogLevel to logging module level."""
        mapping = {
            LogLevel.DEBUG: logging.DEBUG,
            LogLevel.INFO: logging.INFO,
            LogLevel.WARNING: logging.WARNING,
            LogLevel.ERROR: logging.ERROR,
            LogLevel.CRITICAL: logging.CRITICAL,
        }
        return mapping.get(level, logging.INFO)
