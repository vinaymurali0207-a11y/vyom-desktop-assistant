"""
Browser Subsystem V3 - Configuration Tests
"""

import unittest
from browser.v3.config import BrowserConfig, BrowserMode, default_config


class TestBrowserConfig(unittest.TestCase):
    """Test BrowserConfig dataclass."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = BrowserConfig()
        
        self.assertEqual(config.launch_timeout, 30)
        self.assertEqual(config.navigation_timeout, 30)
        self.assertEqual(config.element_timeout, 10)
        self.assertEqual(config.recovery_retries, 1)
        self.assertEqual(config.headless, False)
        self.assertEqual(config.viewport_width, 1920)
        self.assertEqual(config.viewport_height, 1080)
        self.assertTrue(config.session_persistence)
        self.assertEqual(config.browser_mode, BrowserMode.EXISTING_AUTO_CONNECT)
        self.assertFalse(config.allow_dedicated_fallback)

    def test_existing_connection_modes_are_explicit(self):
        self.assertEqual(BrowserMode.EXISTING.value, "existing_auto_connect")
        self.assertEqual(BrowserMode.EXISTING_MANUAL_CDP.value, "existing_manual_cdp")
    
    def test_custom_config(self):
        """Test custom configuration values."""
        config = BrowserConfig(
            headless=True,
            viewport_width=1280,
            viewport_height=720,
            navigation_timeout=60,
        )
        
        self.assertTrue(config.headless)
        self.assertEqual(config.viewport_width, 1280)
        self.assertEqual(config.viewport_height, 720)
        self.assertEqual(config.navigation_timeout, 60)
    
    def test_config_to_dict(self):
        """Test converting config to dictionary."""
        config = BrowserConfig(headless=True)
        data = config.to_dict()
        
        self.assertIn("launch_timeout", data)
        self.assertIn("navigation_timeout", data)
        self.assertIn("headless", data)
        self.assertIn("viewport", data)
    
    def test_default_config_instance(self):
        """Test default config instance."""
        self.assertIsInstance(default_config, BrowserConfig)
        self.assertFalse(default_config.headless)


class TestSelectorPriority(unittest.TestCase):
    """Test selector priority configuration."""
    
    def test_selector_priority_order(self):
        """Test selector priority is in correct order."""
        config = BrowserConfig()
        expected = ["role", "aria", "data", "css", "xpath", "text"]
        self.assertEqual(config.selector_priority, expected)


if __name__ == "__main__":
    unittest.main()
