"""
Browser Subsystem V3 - Logger Tests
"""

import unittest
from browser.v3.logger import BrowserLogger, BrowserLogEntry, ActionType, LogLevel


class TestBrowserLogEntry(unittest.TestCase):
    """Test BrowserLogEntry dataclass."""
    
    def test_log_entry_creation(self):
        """Test creating a log entry."""
        entry = BrowserLogEntry(
            timestamp=None,
            action=ActionType.NAVIGATE,
            level=LogLevel.INFO,
            message="Navigated to URL",
            details={"url": "https://example.com"},
            duration_ms=1000.0,
            success=True,
        )
        
        self.assertEqual(entry.action, ActionType.NAVIGATE)
        self.assertEqual(entry.level, LogLevel.INFO)
        self.assertEqual(entry.message, "Navigated to URL")
        self.assertEqual(entry.duration_ms, 1000.0)
        self.assertTrue(entry.success)
    
    def test_log_entry_to_dict(self):
        """Test converting log entry to dict."""
        entry = BrowserLogEntry(
            timestamp=None,
            action=ActionType.CLICK,
            level=LogLevel.INFO,
            message="Clicked element",
        )
        data = entry.to_dict()
        
        self.assertEqual(data["action"], "click")
        self.assertEqual(data["level"], "info")
        self.assertEqual(data["message"], "Clicked element")
    
    def test_log_entry_to_json(self):
        """Test converting log entry to JSON."""
        entry = BrowserLogEntry(
            timestamp=None,
            action=ActionType.TYPE,
            level=LogLevel.INFO,
            message="Typed text",
        )
        json_str = entry.to_json()
        
        self.assertIsInstance(json_str, str)
        self.assertIn("type", json_str)


class TestBrowserLogger(unittest.TestCase):
    """Test BrowserLogger class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.logger = BrowserLogger(enable_console=False)
    
    def tearDown(self):
        """Clean up after tests."""
        self.logger.clear()
    
    def test_log_basic(self):
        """Test basic logging."""
        self.logger.log(
            action=ActionType.NAVIGATE,
            message="Navigated",
            level=LogLevel.INFO,
        )
        
        entries = self.logger.get_entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].action, ActionType.NAVIGATE)
    
    def test_log_with_details(self):
        """Test logging with details."""
        self.logger.log(
            action=ActionType.CLICK,
            message="Clicked",
            level=LogLevel.INFO,
            details={"selector": "button"},
            duration_ms=500.0,
        )
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].details["selector"], "button")
        self.assertEqual(entries[0].duration_ms, 500.0)
    
    def test_log_with_error(self):
        """Test logging with error."""
        self.logger.log(
            action=ActionType.NAVIGATE,
            message="Navigation failed",
            level=LogLevel.ERROR,
            success=False,
            error="Timeout",
        )
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].success, False)
        self.assertEqual(entries[0].error, "Timeout")
    
    def test_log_launch(self):
        """Test launch logging helper."""
        self.logger.log_launch("chrome", True, 1000.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.LAUNCH)
        self.assertTrue(entries[0].success)
    
    def test_log_navigate(self):
        """Test navigate logging helper."""
        self.logger.log_navigate("https://example.com", True, 500.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.NAVIGATE)
        self.assertEqual(entries[0].details["url"], "https://example.com")
    
    def test_log_click(self):
        """Test click logging helper."""
        self.logger.log_click("button.submit", True, 200.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.CLICK)
        self.assertEqual(entries[0].details["selector"], "button.submit")
    
    def test_log_type(self):
        """Test type logging helper."""
        self.logger.log_type("input", "text", True, 300.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.TYPE)
        self.assertEqual(entries[0].details["text_length"], 4)
    
    def test_log_search(self):
        """Test search logging helper."""
        self.logger.log_search("query", "google", True, 1000.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.SEARCH)
        self.assertEqual(entries[0].details["query"], "query")
        self.assertEqual(entries[0].details["site"], "google")
    
    def test_log_recovery(self):
        """Test recovery logging helper."""
        self.logger.log_recovery("browser", True, 2000.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.RECOVERY)
        self.assertEqual(entries[0].details["component"], "browser")
    
    def test_log_retry(self):
        """Test retry logging helper."""
        self.logger.log_retry("navigate", 1, 2)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.RETRY)
        self.assertEqual(entries[0].details["attempt"], 1)
        self.assertEqual(entries[0].details["max_attempts"], 2)
    
    def test_log_shutdown(self):
        """Test shutdown logging helper."""
        self.logger.log_shutdown(500.0)
        
        entries = self.logger.get_entries()
        self.assertEqual(entries[0].action, ActionType.SHUTDOWN)
    
    def test_get_entries_with_filter(self):
        """Test filtering entries by action."""
        self.logger.log_launch("chrome", True, 1000.0)
        self.logger.log_navigate("https://example.com", True, 500.0)
        self.logger.log_click("button", True, 200.0)
        
        navigate_entries = self.logger.get_entries(action=ActionType.NAVIGATE)
        self.assertEqual(len(navigate_entries), 1)
        self.assertEqual(navigate_entries[0].action, ActionType.NAVIGATE)
    
    def test_get_entries_with_level_filter(self):
        """Test filtering entries by level."""
        self.logger.log(ActionType.NAVIGATE, "Info", LogLevel.INFO)
        self.logger.log(ActionType.NAVIGATE, "Error", LogLevel.ERROR)
        
        error_entries = self.logger.get_entries(level=LogLevel.ERROR)
        self.assertEqual(len(error_entries), 1)
    
    def test_get_entries_with_success_filter(self):
        """Test filtering entries by success."""
        self.logger.log(ActionType.NAVIGATE, "Success", LogLevel.INFO, success=True)
        self.logger.log(ActionType.NAVIGATE, "Failure", LogLevel.ERROR, success=False)
        
        success_entries = self.logger.get_entries(success=True)
        self.assertEqual(len(success_entries), 1)
    
    def test_get_errors(self):
        """Test getting only error entries."""
        self.logger.log(ActionType.NAVIGATE, "Info", LogLevel.INFO)
        self.logger.log(ActionType.NAVIGATE, "Error", LogLevel.ERROR)
        
        errors = self.logger.get_errors()
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].level, LogLevel.ERROR)
    
    def test_get_recent(self):
        """Test getting recent entries."""
        for i in range(10):
            self.logger.log(ActionType.NAVIGATE, f"Entry {i}")
        
        recent = self.logger.get_recent(limit=5)
        self.assertEqual(len(recent), 5)
    
    def test_clear(self):
        """Test clearing log entries."""
        self.logger.log(ActionType.NAVIGATE, "Entry 1")
        self.logger.log(ActionType.NAVIGATE, "Entry 2")
        
        self.logger.clear()
        
        entries = self.logger.get_entries()
        self.assertEqual(len(entries), 0)
    
    def test_max_entries_limit(self):
        """Test max entries limit."""
        # Add more than max entries (default 1000)
        for i in range(1100):
            self.logger.log(ActionType.NAVIGATE, f"Entry {i}")
        
        entries = self.logger.get_entries()
        # Should be limited to 1000
        self.assertLessEqual(len(entries), 1000)


if __name__ == "__main__":
    unittest.main()
