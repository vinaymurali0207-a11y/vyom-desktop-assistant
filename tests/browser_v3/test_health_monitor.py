"""
Browser Subsystem V3 - Health Monitor Tests
"""

import unittest
from browser.v3.health_monitor import BrowserHealthMonitor, HealthStatus


class TestHealthStatus(unittest.TestCase):
    """Test HealthStatus dataclass."""
    
    def test_health_status_creation(self):
        """Test creating health status."""
        status = HealthStatus(
            healthy=True,
            component="browser",
            message="Browser is healthy",
            timestamp=None,
        )
        
        self.assertTrue(status.healthy)
        self.assertEqual(status.component, "browser")
        self.assertEqual(status.message, "Browser is healthy")
    
    def test_health_status_to_dict(self):
        """Test converting health status to dict."""
        status = HealthStatus(
            healthy=False,
            component="context",
            message="Context closed",
            timestamp=None,
            details={"error": "closed"},
        )
        dict_data = status.to_dict()
        
        self.assertFalse(dict_data["healthy"])
        self.assertEqual(dict_data["component"], "context")
        self.assertEqual(dict_data["details"]["error"], "closed")


class TestBrowserHealthMonitor(unittest.TestCase):
    """Test BrowserHealthMonitor class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.monitor = BrowserHealthMonitor(check_interval=5)
    
    def tearDown(self):
        """Clean up after tests."""
        self.monitor.reset()
    
    def test_initial_state(self):
        """Test initial state."""
        self.assertIsNone(self.monitor.get_last_status())
        self.assertEqual(self.monitor.get_health_summary()["total_checks"], 0)
    
    def test_set_components(self):
        """Test setting component references."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: True, 'is_closed': lambda self: False})()
        mock_context = type('MockContext', (), {'is_closed': lambda: False, 'pages': []})()
        mock_page = type('MockPage', (), {'is_closed': lambda: False, 'url': 'https://example.com'})()
        
        self.monitor.set_components(browser=mock_browser, context=mock_context, page=mock_page)
        
        self.assertIsNotNone(self.monitor._browser)
        self.assertIsNotNone(self.monitor._context)
        self.assertIsNotNone(self.monitor._page)
    
    def test_check_browser_no_browser(self):
        """Test browser check with no browser instance."""
        status = self.monitor.check_browser()
        
        self.assertFalse(status.healthy)
        self.assertEqual(status.component, "browser")
        self.assertIn("not initialized", status.message.lower())
    
    def test_check_browser_healthy(self):
        """Test browser check with healthy browser."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: True, 'is_closed': lambda self: False})()
        self.monitor.set_components(browser=mock_browser)
        
        status = self.monitor.check_browser()
        
        self.assertTrue(status.healthy)
        self.assertEqual(status.component, "browser")
    
    def test_check_browser_disconnected(self):
        """Test browser check with disconnected browser."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: False, 'is_closed': lambda self: False})()
        self.monitor.set_components(browser=mock_browser)
        
        status = self.monitor.check_browser()
        
        self.assertFalse(status.healthy)
        self.assertIn("disconnected", status.message.lower())
    
    def test_check_browser_closed(self):
        """Test browser check with closed browser."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: True, 'is_closed': lambda self: True})()
        self.monitor.set_components(browser=mock_browser)
        
        status = self.monitor.check_browser()
        
        self.assertFalse(status.healthy)
        self.assertIn("closed", status.message.lower())
    
    def test_check_context_no_context(self):
        """Test context check with no context instance."""
        status = self.monitor.check_context()
        
        self.assertFalse(status.healthy)
        self.assertEqual(status.component, "context")
    
    def test_check_context_healthy(self):
        """Test context check with healthy context."""
        mock_context = type('MockContext', (), {'is_closed': lambda self: False, 'pages': [1, 2, 3]})()
        self.monitor.set_components(context=mock_context)
        
        status = self.monitor.check_context()
        
        self.assertTrue(status.healthy)
        self.assertEqual(status.component, "context")
    
    def test_check_context_closed(self):
        """Test context check with closed context."""
        mock_context = type('MockContext', (), {'is_closed': lambda self: True, 'pages': []})()
        self.monitor.set_components(context=mock_context)
        
        status = self.monitor.check_context()
        
        self.assertFalse(status.healthy)
        self.assertIn("closed", status.message.lower())
    
    def test_check_context_no_pages(self):
        """Test context check with no pages."""
        mock_context = type('MockContext', (), {'is_closed': lambda self: False, 'pages': []})()
        self.monitor.set_components(context=mock_context)
        
        status = self.monitor.check_context()
        
        self.assertFalse(status.healthy)
        self.assertIn("no pages", status.message.lower())
    
    def test_check_page_no_page(self):
        """Test page check with no page instance."""
        status = self.monitor.check_page()
        
        self.assertFalse(status.healthy)
        self.assertEqual(status.component, "page")
    
    def test_check_page_healthy(self):
        """Test page check with healthy page."""
        mock_page = type('MockPage', (), {'is_closed': lambda self: False, 'url': 'https://example.com'})()
        self.monitor.set_components(page=mock_page)
        
        status = self.monitor.check_page()
        
        self.assertTrue(status.healthy)
        self.assertEqual(status.component, "page")
    
    def test_check_page_closed(self):
        """Test page check with closed page."""
        mock_page = type('MockPage', (), {'is_closed': lambda self: True, 'url': 'https://example.com'})()
        self.monitor.set_components(page=mock_page)
        
        status = self.monitor.check_page()
        
        self.assertFalse(status.healthy)
        self.assertIn("closed", status.message.lower())
    
    def test_check_page_invalid_url(self):
        """Test page check with invalid URL."""
        mock_page = type('MockPage', (), {'is_closed': lambda self: False, 'url': 'about:blank'})()
        self.monitor.set_components(page=mock_page)
        
        status = self.monitor.check_page()
        
        self.assertFalse(status.healthy)
        self.assertIn("no valid url", status.message.lower())
    
    def test_check_all(self):
        """Test checking all components."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: True, 'is_closed': lambda self: False})()
        mock_context = type('MockContext', (), {'is_closed': lambda self: False, 'pages': [1]})()
        mock_page = type('MockPage', (), {'is_closed': lambda self: False, 'url': 'https://example.com'})()
        
        self.monitor.set_components(browser=mock_browser, context=mock_context, page=mock_page)
        
        results = self.monitor.check_all()
        
        self.assertIn("browser", results)
        self.assertIn("context", results)
        self.assertIn("page", results)
        self.assertTrue(all(status.healthy for status in results.values()))
    
    def test_check_all_unhealthy(self):
        """Test checking all components with unhealthy state."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: False, 'is_closed': lambda self: False})()
        
        self.monitor.set_components(browser=mock_browser)
        
        results = self.monitor.check_all()
        
        self.assertFalse(results["browser"].healthy)
    
    def test_is_healthy(self):
        """Test is_healthy method."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda self: True, 'is_closed': lambda self: False})()
        mock_context = type('MockContext', (), {'is_closed': lambda self: False, 'pages': [1]})()
        mock_page = type('MockPage', (), {'is_closed': lambda self: False, 'url': 'https://example.com'})()
        
        self.monitor.set_components(browser=mock_browser, context=mock_context, page=mock_page)
        
        self.assertTrue(self.monitor.is_healthy())
    
    def test_is_healthy_false(self):
        """Test is_healthy returns False when unhealthy."""
        self.assertFalse(self.monitor.is_healthy())
    
    def test_get_last_status(self):
        """Test getting last status."""
        self.monitor.check_all()
        
        last_status = self.monitor.get_last_status()
        self.assertIsNotNone(last_status)
    
    def test_get_health_summary(self):
        """Test getting health summary."""
        self.monitor.check_all()
        
        summary = self.monitor.get_health_summary()
        
        self.assertIn("last_check", summary)
        self.assertIn("total_checks", summary)
        self.assertIn("health_rate", summary)
    
    def test_get_health_history(self):
        """Test getting health history."""
        self.monitor.check_all()
        self.monitor.check_all()
        
        history = self.monitor.get_health_history()
        
        self.assertEqual(len(history), 2)
    
    def test_health_history_limit(self):
        """Test health history is limited."""
        for _ in range(150):
            self.monitor.check_all()
        
        history = self.monitor.get_health_history()
        self.assertLessEqual(len(history), 100)
    
    def test_unhealthy_count(self):
        """Test unhealthy count increments."""
        mock_browser = type('MockBrowser', (), {'is_connected': lambda: False, 'is_closed': lambda: False})()
        self.monitor.set_components(browser=mock_browser)
        
        self.monitor.check_all()
        
        summary = self.monitor.get_health_summary()
        self.assertEqual(summary["unhealthy_count"], 1)
    
    def test_reset(self):
        """Test resetting health monitor."""
        self.monitor.check_all()
        
        self.monitor.reset()
        
        self.assertIsNone(self.monitor.get_last_status())
        self.assertEqual(self.monitor.get_health_summary()["total_checks"], 0)


if __name__ == "__main__":
    unittest.main()
