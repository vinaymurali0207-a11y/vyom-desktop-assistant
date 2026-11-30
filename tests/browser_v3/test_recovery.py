"""
Browser Subsystem V3 - Recovery Manager Tests
"""

import unittest
from browser.v3.recovery_manager import BrowserRecoveryManager, RecoveryResult


class TestRecoveryResult(unittest.TestCase):
    """Test RecoveryResult dataclass."""
    
    def test_recovery_result_creation(self):
        """Test creating recovery result."""
        result = RecoveryResult(
            success=True,
            component="browser",
            action="recovery",
            duration_ms=1000.0,
        )
        
        self.assertTrue(result.success)
        self.assertEqual(result.component, "browser")
        self.assertEqual(result.action, "recovery")
        self.assertEqual(result.duration_ms, 1000.0)
    
    def test_recovery_result_to_dict(self):
        """Test converting recovery result to dict."""
        result = RecoveryResult(
            success=False,
            component="context",
            action="recovery",
            duration_ms=500.0,
            error="Failed to recover",
        )
        dict_data = result.to_dict()
        
        self.assertFalse(dict_data["success"])
        self.assertEqual(dict_data["component"], "context")
        self.assertEqual(dict_data["error"], "Failed to recover")


class TestBrowserRecoveryManager(unittest.TestCase):
    """Test BrowserRecoveryManager class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.recovery = BrowserRecoveryManager(max_retries=1, timeout=20)
    
    def tearDown(self):
        """Clean up after tests."""
        self.recovery.reset()
    
    def test_initial_state(self):
        """Test initial state."""
        self.assertEqual(self.recovery.get_recovery_count(), 0)
        self.assertEqual(len(self.recovery.get_recovery_history()), 0)
    
    def test_classify_error_browser(self):
        """Test error classification for browser errors."""
        error = Exception("Browser closed")
        component = self.recovery._classify_error(error)
        
        self.assertEqual(component, "browser")
    
    def test_classify_error_context(self):
        """Test error classification for context errors."""
        error = Exception("Context closed")
        component = self.recovery._classify_error(error)
        
        self.assertEqual(component, "context")
    
    def test_classify_error_page(self):
        """Test error classification for page errors."""
        error = Exception("Page closed")
        component = self.recovery._classify_error(error)
        
        self.assertEqual(component, "page")
    
    def test_classify_error_network(self):
        """Test error classification for network errors."""
        error = Exception("Network timeout")
        component = self.recovery._classify_error(error)
        
        self.assertEqual(component, "network")
    
    def test_classify_error_default(self):
        """Test default error classification."""
        error = Exception("Unknown error")
        component = self.recovery._classify_error(error)
        
        self.assertEqual(component, "page")
    
    def test_set_recovery_callbacks(self):
        """Test setting recovery callbacks."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        # Callback should be set (internal state)
        self.assertIsNotNone(self.recovery._recover_browser)
    
    def test_recover_from_error_without_callbacks(self):
        """Test recovery without callbacks returns failure."""
        error = Exception("Test error")
        result = self.recovery.recover_from_error(error)
        
        self.assertFalse(result.success)
        self.assertEqual(result.component, "page")
    
    def test_recover_from_error_with_successful_callback(self):
        """Test recovery with successful callback."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        error = Exception("Browser closed")
        result = self.recovery.recover_from_error(error)
        
        self.assertTrue(result.success)
        self.assertEqual(result.component, "browser")
    
    def test_recover_from_error_with_failed_callback(self):
        """Test recovery with failed callback."""
        def recover_browser():
            return False
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        error = Exception("Browser closed")
        result = self.recovery.recover_from_error(error)
        
        self.assertFalse(result.success)
        self.assertEqual(result.component, "browser")
    
    def test_recover_from_error_with_retry(self):
        """Test recovery with original action retry."""
        def recover_browser():
            return True
        
        def original_action():
            return "success"
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        error = Exception("Browser closed")
        result = self.recovery.recover_from_error(
            error,
            original_action=original_action,
        )
        
        self.assertTrue(result.success)
        self.assertEqual(result.action, "retry")
    
    def test_recover_from_error_retry_failure(self):
        """Test recovery with failed retry."""
        def recover_browser():
            return True
        
        def original_action():
            raise Exception("Retry failed")
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        error = Exception("Browser closed")
        result = self.recovery.recover_from_error(
            error,
            original_action=original_action,
        )
        
        self.assertFalse(result.success)
        self.assertEqual(result.action, "retry")
    
    def test_recovery_count_increments(self):
        """Test recovery count increments."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        self.recovery.recover_from_error(Exception("Test"))
        self.recovery.recover_from_error(Exception("Test"))
        
        self.assertEqual(self.recovery.get_recovery_count(), 2)
    
    def test_recovery_history(self):
        """Test recovery history is recorded."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        self.recovery.recover_from_error(Exception("Test"))
        
        history = self.recovery.get_recovery_history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["component"], "browser")
        self.assertTrue(history[0]["success"])
    
    def test_recovery_history_limit(self):
        """Test recovery history is limited."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        # Add more than limit (default 100)
        for _ in range(150):
            self.recovery.recover_from_error(Exception("Test"))
        
        history = self.recovery.get_recovery_history()
        self.assertLessEqual(len(history), 100)
    
    def test_get_recovery_statistics(self):
        """Test recovery statistics."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        
        self.recovery.recover_from_error(Exception("Test"))
        self.recovery.recover_from_error(Exception("Test"))
        
        stats = self.recovery.get_recovery_statistics()
        
        self.assertEqual(stats["total_recoveries"], 2)
        self.assertIn("success_rate", stats)
        self.assertIn("by_component", stats)
    
    def test_reset(self):
        """Test resetting recovery manager."""
        def recover_browser():
            return True
        
        self.recovery.set_recovery_callbacks(recover_browser=recover_browser)
        self.recovery.recover_from_error(Exception("Test"))
        
        self.recovery.reset()
        
        self.assertEqual(self.recovery.get_recovery_count(), 0)
        self.assertEqual(len(self.recovery.get_recovery_history()), 0)


if __name__ == "__main__":
    unittest.main()
