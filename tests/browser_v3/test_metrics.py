"""
Browser Subsystem V3 - Metrics Tests
"""

import unittest
import time
from browser.v3.metrics import BrowserMetrics, MetricData


class TestMetricData(unittest.TestCase):
    """Test MetricData dataclass."""
    
    def test_metric_data_creation(self):
        """Test creating metric data."""
        data = MetricData(
            timestamp=None,
            value=100.0,
            metadata={"key": "value"},
        )
        
        self.assertEqual(data.value, 100.0)
        self.assertEqual(data.metadata["key"], "value")
    
    def test_metric_data_to_dict(self):
        """Test converting metric data to dict."""
        data = MetricData(timestamp=None, value=50.0)
        dict_data = data.to_dict()
        
        self.assertEqual(dict_data["value"], 50.0)
        self.assertIn("timestamp", dict_data)


class TestBrowserMetrics(unittest.TestCase):
    """Test BrowserMetrics class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.metrics = BrowserMetrics(retention_hours=1)
    
    def tearDown(self):
        """Clean up after tests."""
        self.metrics.reset()
    
    def test_increment(self):
        """Test incrementing a counter."""
        self.metrics.increment("test_counter")
        self.metrics.increment("test_counter", value=5)
        
        self.assertEqual(self.metrics.get_counter("test_counter"), 6)
    
    def test_decrement(self):
        """Test decrementing a counter."""
        self.metrics.increment("test_counter", value=10)
        self.metrics.decrement("test_counter", value=3)
        
        self.assertEqual(self.metrics.get_counter("test_counter"), 7)
    
    def test_set_gauge(self):
        """Test setting a gauge."""
        self.metrics.set_gauge("test_gauge", 42.0)
        
        self.assertEqual(self.metrics.get_gauge("test_gauge"), 42.0)
    
    def test_record_timing(self):
        """Test recording timing."""
        self.metrics.record_timing("test_timer", 100.0)
        self.metrics.record_timing("test_timer", 200.0)
        self.metrics.record_timing("test_timer", 150.0)
        
        stats = self.metrics.get_timing_stats("test_timer")
        self.assertEqual(stats["count"], 3)
        self.assertEqual(stats["min_ms"], 100.0)
        self.assertEqual(stats["max_ms"], 200.0)
    
    def test_timing_stats_percentiles(self):
        """Test timing statistics percentiles."""
        for i in range(100):
            self.metrics.record_timing("test_timer", float(i))
        
        stats = self.metrics.get_timing_stats("test_timer")
        
        self.assertIn("p50_ms", stats)
        self.assertIn("p95_ms", stats)
        self.assertIn("p99_ms", stats)
    
    def test_get_counter_nonexistent(self):
        """Test getting nonexistent counter."""
        self.assertEqual(self.metrics.get_counter("nonexistent"), 0)
    
    def test_get_gauge_nonexistent(self):
        """Test getting nonexistent gauge."""
        self.assertIsNone(self.metrics.get_gauge("nonexistent"))
    
    def test_get_timing_stats_nonexistent(self):
        """Test getting timing stats for nonexistent metric."""
        stats = self.metrics.get_timing_stats("nonexistent")
        self.assertEqual(stats, {})
    
    def test_get_time_series(self):
        """Test getting time series data."""
        self.metrics.record_timing("test_timer", 100.0)
        
        series = self.metrics.get_time_series("test_timer")
        self.assertEqual(len(series), 1)
        self.assertEqual(series[0].value, 100.0)
    
    def test_get_all_metrics(self):
        """Test getting all metrics."""
        self.metrics.increment("counter1")
        self.metrics.set_gauge("gauge1", 50.0)
        
        all_metrics = self.metrics.get_all_metrics()
        
        self.assertIn("counters", all_metrics)
        self.assertIn("gauges", all_metrics)
        self.assertEqual(all_metrics["counters"]["counter1"], 1)
        self.assertEqual(all_metrics["gauges"]["gauge1"], 50.0)
    
    def test_uptime(self):
        """Test uptime tracking."""
        all_metrics = self.metrics.get_all_metrics()
        self.assertIn("uptime_seconds", all_metrics)
        self.assertGreater(all_metrics["uptime_seconds"], 0)
    
    def test_reset(self):
        """Test resetting metrics."""
        self.metrics.increment("counter1")
        self.metrics.set_gauge("gauge1", 50.0)
        
        self.metrics.reset()
        
        self.assertEqual(self.metrics.get_counter("counter1"), 0)
        self.assertIsNone(self.metrics.get_gauge("gauge1"))
    
    def test_record_browser_launch(self):
        """Test recording browser launch metric."""
        self.metrics.record_browser_launch(True, 1000.0)
        
        self.assertEqual(self.metrics.get_counter("browser_launches_total"), 1)
        self.assertEqual(self.metrics.get_counter("browser_launches_success"), 1)
        
        stats = self.metrics.get_timing_stats("browser_launch_duration_ms")
        self.assertEqual(stats["count"], 1)
    
    def test_record_browser_launch_failed(self):
        """Test recording failed browser launch."""
        self.metrics.record_browser_launch(False, 500.0)
        
        self.assertEqual(self.metrics.get_counter("browser_launches_total"), 1)
        self.assertEqual(self.metrics.get_counter("browser_launches_failed"), 1)
    
    def test_record_recovery(self):
        """Test recording recovery metric."""
        self.metrics.record_recovery("browser", True, 2000.0)
        
        self.assertEqual(self.metrics.get_counter("recovery_browser_total"), 1)
        self.assertEqual(self.metrics.get_counter("recovery_browser_success"), 1)
    
    def test_record_navigation(self):
        """Test recording navigation metric."""
        self.metrics.record_navigation(True, 500.0)
        
        self.assertEqual(self.metrics.get_counter("navigations_total"), 1)
        self.assertEqual(self.metrics.get_counter("navigations_success"), 1)
    
    def test_record_search(self):
        """Test recording search metric."""
        self.metrics.record_search(True, 1000.0)
        
        self.assertEqual(self.metrics.get_counter("searches_total"), 1)
        self.assertEqual(self.metrics.get_counter("searches_success"), 1)
    
    def test_record_page_creation(self):
        """Test recording page creation."""
        self.metrics.record_page_creation()
        
        self.assertEqual(self.metrics.get_counter("pages_created_total"), 1)
    
    def test_record_page_recreation(self):
        """Test recording page recreation."""
        self.metrics.record_page_recreation()
        
        self.assertEqual(self.metrics.get_counter("pages_recreated_total"), 1)
    
    def test_update_queue_length(self):
        """Test updating queue length gauge."""
        self.metrics.update_queue_length(5)
        
        self.assertEqual(self.metrics.get_gauge("queue_length"), 5)
    
    def test_update_active_tasks(self):
        """Test updating active tasks gauge."""
        self.metrics.update_active_tasks(3)
        
        self.assertEqual(self.metrics.get_gauge("active_tasks"), 3)
    
    def test_record_retry(self):
        """Test recording retry metric."""
        self.metrics.record_retry("navigate")
        
        self.assertEqual(self.metrics.get_counter("retries_navigate_total"), 1)
    
    def test_record_failure(self):
        """Test recording failure metric."""
        self.metrics.record_failure("timeout")
        
        self.assertEqual(self.metrics.get_counter("failures_timeout_total"), 1)


if __name__ == "__main__":
    unittest.main()
