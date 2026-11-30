"""
Browser Subsystem V3 - Health Monitor

Monitors browser health and detects issues before they cause failures.
Provides proactive health checks and status reporting.
"""

from dataclasses import dataclass
from typing import Optional, Dict, Any, Callable
from datetime import datetime
from threading import Lock
import time


@dataclass
class HealthStatus:
    """Health check result."""
    healthy: bool
    component: str
    message: str
    timestamp: datetime
    details: Dict[str, Any] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "healthy": self.healthy,
            "component": self.component,
            "message": self.message,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "details": self.details or {},
        }


class BrowserHealthMonitor:
    """
    Monitors browser health and detects issues.
    
    Performs health checks on:
    - Browser instance
    - Browser context
    - Page instance
    - Network connectivity
    - Resource usage
    """
    
    def __init__(self, check_interval: int = 5):
        """
        Initialize health monitor.
        
        Args:
            check_interval: Seconds between automatic health checks
        """
        self._lock = Lock()
        self._check_interval = check_interval
        self._last_check: Optional[datetime] = None
        self._last_status: Optional[HealthStatus] = None
        self._health_history: list = []
        self._unhealthy_count = 0
        self._total_checks = 0
        
        # Component references (to be set by BrowserManager)
        self._browser = None
        self._context = None
        self._page = None
    
    def set_components(self, browser=None, context=None, page=None):
        """
        Set component references for health checking.
        
        Args:
            browser: Playwright browser instance
            context: Playwright browser context
            page: Playwright page instance
        """
        with self._lock:
            self._browser = browser
            self._context = context
            self._page = page
    
    def check_browser(self) -> HealthStatus:
        """
        Check browser health.
        
        Returns:
            HealthStatus for browser component
        """
        try:
            if self._browser is None:
                return HealthStatus(
                    healthy=False,
                    component="browser",
                    message="Browser not initialized",
                    timestamp=datetime.now(),
                )
            
            # Check if browser is connected
            if hasattr(self._browser, 'is_connected'):
                if not self._browser.is_connected():
                    return HealthStatus(
                        healthy=False,
                        component="browser",
                        message="Browser disconnected",
                        timestamp=datetime.now(),
                    )
            
            # Check if browser is closed
            if hasattr(self._browser, 'is_closed'):
                if self._browser.is_closed():
                    return HealthStatus(
                        healthy=False,
                        component="browser",
                        message="Browser closed",
                        timestamp=datetime.now(),
                    )
            
            return HealthStatus(
                healthy=True,
                component="browser",
                message="Browser healthy",
                timestamp=datetime.now(),
            )
            
        except Exception as e:
            return HealthStatus(
                healthy=False,
                component="browser",
                message=f"Browser check failed: {str(e)}",
                timestamp=datetime.now(),
            )
    
    def check_context(self) -> HealthStatus:
        """
        Check browser context health.
        
        Returns:
            HealthStatus for context component
        """
        try:
            if self._context is None:
                return HealthStatus(
                    healthy=False,
                    component="context",
                    message="Context not initialized",
                    timestamp=datetime.now(),
                )
            
            # Check if context is closed
            if hasattr(self._context, 'is_closed'):
                if self._context.is_closed():
                    return HealthStatus(
                        healthy=False,
                        component="context",
                        message="Context closed",
                        timestamp=datetime.now(),
                    )
            
            # Check if pages exist
            pages = self._context.pages
            if not pages:
                return HealthStatus(
                    healthy=False,
                    component="context",
                    message="Context has no pages",
                    timestamp=datetime.now(),
                )
            
            return HealthStatus(
                healthy=True,
                component="context",
                message="Context healthy",
                timestamp=datetime.now(),
                details={"page_count": len(pages)},
            )
            
        except Exception as e:
            return HealthStatus(
                healthy=False,
                component="context",
                message=f"Context check failed: {str(e)}",
                timestamp=datetime.now(),
            )
    
    def check_page(self) -> HealthStatus:
        """
        Check page health.
        
        Returns:
            HealthStatus for page component
        """
        try:
            if self._page is None:
                return HealthStatus(
                    healthy=False,
                    component="page",
                    message="Page not initialized",
                    timestamp=datetime.now(),
                )
            
            # Check if page is closed
            if hasattr(self._page, 'is_closed'):
                if self._page.is_closed():
                    return HealthStatus(
                        healthy=False,
                        component="page",
                        message="Page closed",
                        timestamp=datetime.now(),
                    )
            
            # Check page URL
            url = self._page.url
            if not url or url == "about:blank":
                return HealthStatus(
                    healthy=False,
                    component="page",
                    message="Page has no valid URL",
                    timestamp=datetime.now(),
                    details={"url": url},
                )
            
            return HealthStatus(
                healthy=True,
                component="page",
                message="Page healthy",
                timestamp=datetime.now(),
                details={"url": url},
            )
            
        except Exception as e:
            return HealthStatus(
                healthy=False,
                component="page",
                message=f"Page check failed: {str(e)}",
                timestamp=datetime.now(),
            )

    async def check_page_live(self) -> HealthStatus:
        """Check the selected page with real async Playwright operations."""
        try:
            page = self._page
            if page is None:
                return HealthStatus(False, "page", "Page not initialized", datetime.now())
            if page.is_closed():
                return HealthStatus(False, "page", "Page closed", datetime.now())
            url = page.url
            title = await page.title()
            evaluated = await page.evaluate("() => true")
            if evaluated is not True:
                return HealthStatus(
                    False,
                    "page",
                    "Page evaluation probe returned a false result",
                    datetime.now(),
                    {"url": url, "title": title, "evaluation": evaluated},
                )
            return HealthStatus(
                True,
                "page",
                "Page healthy",
                datetime.now(),
                {"url": url, "title": title, "evaluation": True},
            )
        except Exception as error:
            return HealthStatus(
                False,
                "page",
                f"Page live check failed: {error}",
                datetime.now(),
            )

    async def check_all_async(self) -> Dict[str, HealthStatus]:
        """Check all components, including an async probe on the selected page."""
        with self._lock:
            self._total_checks += 1
            results = {
                "browser": self.check_browser(),
                "context": self.check_context(),
            }
        results["page"] = await self.check_page_live()
        healthy = all(status.healthy for status in results.values())
        status = HealthStatus(
            healthy=healthy,
            component="all",
            message="All components healthy" if healthy else "One or more components unhealthy",
            timestamp=datetime.now(),
            details={key: (value.to_dict() if hasattr(value, "to_dict") else value) for key, value in results.items()},
        )
        with self._lock:
            self._last_check = status.timestamp
            self._last_status = status
            self._health_history.append(status)
            if not healthy:
                self._unhealthy_count += 1
            if len(self._health_history) > 100:
                self._health_history = self._health_history[-100:]
        return results
    
    def check_cdp_connection(self, port: int = 9222) -> HealthStatus:
        """
        Check Chrome DevTools Protocol connection health.
        
        Args:
            port: CDP port to check
            
        Returns:
            HealthStatus for CDP connection
        """
        import socket
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('localhost', port))
            sock.close()
            
            if result == 0:
                return HealthStatus(
                    healthy=True,
                    component="cdp",
                    message=f"CDP connection alive on port {port}",
                    timestamp=datetime.now(),
                    details={"port": port},
                )
            else:
                return HealthStatus(
                    healthy=False,
                    component="cdp",
                    message=f"CDP connection not available on port {port}",
                    timestamp=datetime.now(),
                    details={"port": port},
                )
        except Exception as e:
            return HealthStatus(
                healthy=False,
                component="cdp",
                message=f"CDP check failed: {str(e)}",
                timestamp=datetime.now(),
            )
    
    def check_all(self) -> Dict[str, HealthStatus]:
        """
        Check health of all components.
        
        Returns:
            Dictionary mapping component names to HealthStatus
        """
        with self._lock:
            self._total_checks += 1
            
            results = {
                "browser": self.check_browser(),
                "context": self.check_context(),
                "page": self.check_page(),
            }
            
            # Determine overall health
            all_healthy = all(
                (status.healthy if hasattr(status, "healthy") else status.get("healthy", False))
                for status in results.values()
            )
            
            overall_status = HealthStatus(
                healthy=all_healthy,
                component="overall",
                message="All components healthy" if all_healthy else "Some components unhealthy",
                timestamp=datetime.now(),
                details={k: (v.to_dict() if hasattr(v, "to_dict") else v) for k, v in results.items()},
            )
            
            self._last_check = datetime.now()
            self._last_status = overall_status
            
            if not all_healthy:
                self._unhealthy_count += 1
            
            # Record health history
            self._health_history.append({
                "timestamp": datetime.now().isoformat(),
                "overall_healthy": all_healthy,
                "components": {k: (v.to_dict() if hasattr(v, "to_dict") else v) for k, v in results.items()},
            })
            
            # Keep only last 100 checks
            if len(self._health_history) > 100:
                self._health_history = self._health_history[-100:]
            
            return results
    
    def is_healthy(self) -> bool:
        """
        Check if overall system is healthy.
        
        Returns:
            True if all components are healthy
        """
        results = self.check_all()
        return all(status.healthy for status in results.values())
    
    def get_last_status(self) -> Optional[HealthStatus]:
        """Get the last overall health status."""
        with self._lock:
            return self._last_status
    
    def get_health_summary(self) -> Dict[str, Any]:
        """
        Get health summary statistics.
        
        Returns:
            Dictionary with health statistics
        """
        with self._lock:
            return {
                "last_check": self._last_check.isoformat() if self._last_check else None,
                "last_healthy": self._last_status.healthy if self._last_status else None,
                "total_checks": self._total_checks,
                "unhealthy_count": self._unhealthy_count,
                "health_rate": 1.0 - (self._unhealthy_count / max(self._total_checks, 1)),
                "history_count": len(self._health_history),
            }
    
    def get_health_history(self, limit: int = 50) -> list:
        """
        Get health check history.
        
        Args:
            limit: Maximum number of history entries
            
        Returns:
            List of health check records
        """
        with self._lock:
            return self._health_history[-limit:]
    
    def reset(self):
        """Reset health monitor state."""
        with self._lock:
            self._last_check = None
            self._last_status = None
            self._health_history.clear()
            self._unhealthy_count = 0
            self._total_checks = 0
            self._browser = None
            self._context = None
            self._page = None
