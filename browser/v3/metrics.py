"""
Browser Subsystem V3 - Metrics

Tracks performance and operational metrics for the browser subsystem.
Provides insights into browser health, performance, and usage patterns.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from collections import defaultdict
from threading import Lock
import time


@dataclass
class MetricData:
    """Single metric data point."""
    timestamp: datetime
    value: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "value": self.value,
            "metadata": self.metadata,
        }


class BrowserMetrics:
    """
    Metrics collector for browser subsystem.
    
    Tracks various operational metrics including:
    - Browser launches and recoveries
    - Navigation and search performance
    - Queue length and active tasks
    - Failure rates and retry counts
    """
    
    def __init__(self, retention_hours: int = 24):
        """
        Initialize metrics collector.
        
        Args:
            retention_hours: How long to retain metric data
        """
        self._lock = Lock()
        self._retention = timedelta(hours=retention_hours)
        
        # Counters
        self._counters: Dict[str, int] = defaultdict(int)
        
        # Timers (list of durations in ms)
        self._timers: Dict[str, List[float]] = defaultdict(list)
        
        # Gauges (current values)
        self._gauges: Dict[str, float] = {}
        
        # Time series data
        self._time_series: Dict[str, List[MetricData]] = defaultdict(list)
        
        # Start time
        self._start_time = datetime.now()
    
    def increment(self, metric_name: str, value: int = 1):
        """
        Increment a counter metric.
        
        Args:
            metric_name: Name of the metric
            value: Value to increment by
        """
        with self._lock:
            self._counters[metric_name] += value
            self._record_time_series(metric_name, self._counters[metric_name])
    
    def decrement(self, metric_name: str, value: int = 1):
        """
        Decrement a counter metric.
        
        Args:
            metric_name: Name of the metric
            value: Value to decrement by
        """
        with self._lock:
            self._counters[metric_name] -= value
            self._record_time_series(metric_name, self._counters[metric_name])
    
    def set_gauge(self, metric_name: str, value: float):
        """
        Set a gauge metric.
        
        Args:
            metric_name: Name of the metric
            value: Value to set
        """
        with self._lock:
            self._gauges[metric_name] = value
            self._record_time_series(metric_name, value)
    
    def record_timing(self, metric_name: str, duration_ms: float):
        """
        Record a timing metric.
        
        Args:
            metric_name: Name of the metric
            duration_ms: Duration in milliseconds
        """
        with self._lock:
            self._timers[metric_name].append(duration_ms)
            # Keep only last 1000 data points
            if len(self._timers[metric_name]) > 1000:
                self._timers[metric_name] = self._timers[metric_name][-1000:]
            self._record_time_series(metric_name, duration_ms)
    
    def _record_time_series(self, metric_name: str, value: float, metadata: Optional[Dict[str, Any]] = None):
        """Record a time series data point."""
        self._time_series[metric_name].append(
            MetricData(
                timestamp=datetime.now(),
                value=value,
                metadata=metadata or {},
            )
        )
        self._cleanup_old_data()
    
    def _cleanup_old_data(self):
        """Remove data older than retention period."""
        cutoff = datetime.now() - self._retention
        
        for metric_name in self._time_series:
            self._time_series[metric_name] = [
                data for data in self._time_series[metric_name]
                if data.timestamp > cutoff
            ]
    
    def get_counter(self, metric_name: str) -> int:
        """Get a counter value."""
        with self._lock:
            return self._counters.get(metric_name, 0)
    
    def get_gauge(self, metric_name: str) -> Optional[float]:
        """Get a gauge value."""
        with self._lock:
            return self._gauges.get(metric_name)
    
    def get_timing_stats(self, metric_name: str) -> Dict[str, float]:
        """
        Get timing statistics for a metric.
        
        Returns:
            Dictionary with min, max, avg, p50, p95, p99
        """
        with self._lock:
            timings = self._timers.get(metric_name, [])
            if not timings:
                return {}
            
            sorted_timings = sorted(timings)
            n = len(sorted_timings)
            
            return {
                "count": n,
                "min_ms": sorted_timings[0],
                "max_ms": sorted_timings[-1],
                "avg_ms": sum(sorted_timings) / n,
                "p50_ms": sorted_timings[int(n * 0.5)],
                "p95_ms": sorted_timings[int(n * 0.95)],
                "p99_ms": sorted_timings[int(n * 0.99)],
            }
    
    def get_time_series(self, metric_name: str, limit: int = 100) -> List[MetricData]:
        """Get time series data for a metric."""
        with self._lock:
            return self._time_series.get(metric_name, [])[-limit:]
    
    def get_all_metrics(self) -> Dict[str, Any]:
        """Get all current metrics."""
        with self._lock:
            return {
                "counters": dict(self._counters),
                "gauges": dict(self._gauges),
                "uptime_seconds": (datetime.now() - self._start_time).total_seconds(),
            }
    
    def reset(self):
        """Reset all metrics."""
        with self._lock:
            self._counters.clear()
            self._timers.clear()
            self._gauges.clear()
            self._time_series.clear()
            self._start_time = datetime.now()
    
    # Convenience methods for common browser metrics
    
    def record_browser_launch(self, success: bool, duration_ms: float):
        """Record browser launch metric."""
        self.increment("browser_launches_total")
        if success:
            self.increment("browser_launches_success")
        else:
            self.increment("browser_launches_failed")
        self.record_timing("browser_launch_duration_ms", duration_ms)
    
    def record_recovery(self, component: str, success: bool, duration_ms: float):
        """Record recovery metric."""
        self.increment(f"recovery_{component}_total")
        if success:
            self.increment(f"recovery_{component}_success")
        else:
            self.increment(f"recovery_{component}_failed")
        self.record_timing(f"recovery_{component}_duration_ms", duration_ms)
    
    def record_navigation(self, success: bool, duration_ms: float):
        """Record navigation metric."""
        self.increment("navigations_total")
        if success:
            self.increment("navigations_success")
        else:
            self.increment("navigations_failed")
        self.record_timing("navigation_duration_ms", duration_ms)
    
    def record_search(self, success: bool, duration_ms: float):
        """Record search metric."""
        self.increment("searches_total")
        if success:
            self.increment("searches_success")
        else:
            self.increment("searches_failed")
        self.record_timing("search_duration_ms", duration_ms)
    
    def record_page_creation(self):
        """Record page creation metric."""
        self.increment("pages_created_total")
    
    def record_page_recreation(self):
        """Record page recreation metric."""
        self.increment("pages_recreated_total")
    
    def record_context_creation(self):
        """Record context creation metric."""
        self.increment("contexts_created_total")
    
    def record_context_recreation(self):
        """Record context recreation metric."""
        self.increment("contexts_recreated_total")
    
    def update_queue_length(self, length: int):
        """Update queue length gauge."""
        self.set_gauge("queue_length", length)
    
    def update_active_tasks(self, count: int):
        """Update active tasks gauge."""
        self.set_gauge("active_tasks", count)
    
    def record_retry(self, action: str):
        """Record retry metric."""
        self.increment(f"retries_{action}_total")
    
    def record_failure(self, error_type: str):
        """Record failure metric."""
        self.increment(f"failures_{error_type}_total")
