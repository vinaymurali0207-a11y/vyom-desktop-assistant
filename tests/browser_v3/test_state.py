"""
Browser Subsystem V3 - State Management Tests
"""

import unittest
from datetime import datetime
from browser.v3.state import (
    BrowserState,
    StateManager,
    PageState,
    TabState,
    BrowserSessionState,
    InvalidStateError,
)


class TestBrowserState(unittest.TestCase):
    """Test BrowserState enum and transitions."""
    
    def test_state_values(self):
        """Test state enum values."""
        self.assertEqual(BrowserState.NOT_INITIALIZED.value, "not_initialized")
        self.assertEqual(BrowserState.STARTING.value, "starting")
        self.assertEqual(BrowserState.READY.value, "ready")
        self.assertEqual(BrowserState.BUSY.value, "busy")
        self.assertEqual(BrowserState.RECOVERING.value, "recovering")
        self.assertEqual(BrowserState.SHUTDOWN.value, "shutdown")
        self.assertEqual(BrowserState.FAILED.value, "failed")


class TestStateManager(unittest.TestCase):
    """Test StateManager class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.manager = StateManager()
    
    def test_initial_state(self):
        """Test initial state is NOT_INITIALIZED."""
        self.assertEqual(self.manager.get_state(), BrowserState.NOT_INITIALIZED)
    
    def test_valid_transition(self):
        """Test valid state transitions."""
        self.manager.set_state(BrowserState.STARTING, "Initializing")
        self.assertEqual(self.manager.get_state(), BrowserState.STARTING)
        
        self.manager.set_state(BrowserState.READY, "Ready")
        self.assertEqual(self.manager.get_state(), BrowserState.READY)
    
    def test_invalid_transition(self):
        """Test invalid state transitions raise error."""
        self.manager.set_state(BrowserState.STARTING)
        
        # Cannot go from STARTING to SHUTDOWN directly
        with self.assertRaises(InvalidStateError):
            self.manager.set_state(BrowserState.SHUTDOWN)
    
    def test_transition_history(self):
        """Test transition history is recorded."""
        self.manager.set_state(BrowserState.STARTING, "Init")
        self.manager.set_state(BrowserState.READY, "Ready")
        
        history = self.manager.get_transition_history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["from"], "not_initialized")
        self.assertEqual(history[0]["to"], "starting")
        self.assertEqual(history[1]["from"], "starting")
        self.assertEqual(history[1]["to"], "ready")
    
    def test_state_queries(self):
        """Test state query methods."""
        self.assertFalse(self.manager.is_ready())
        self.assertFalse(self.manager.is_busy())
        self.assertFalse(self.manager.is_recovering())
        self.assertFalse(self.manager.is_healthy())
        
        self.manager.set_state(BrowserState.READY)
        self.assertTrue(self.manager.is_ready())
        self.assertTrue(self.manager.is_healthy())
        
        self.manager.set_state(BrowserState.BUSY)
        self.assertTrue(self.manager.is_busy())
        self.assertTrue(self.manager.is_healthy())
        
        self.manager.set_state(BrowserState.RECOVERING)
        self.assertTrue(self.manager.is_recovering())
        self.assertFalse(self.manager.is_healthy())
    
    def test_reset(self):
        """Test reset clears state."""
        self.manager.set_state(BrowserState.READY)
        self.manager.set_session_state(BrowserSessionState("test"))
        
        self.manager.reset()
        
        self.assertEqual(self.manager.get_state(), BrowserState.NOT_INITIALIZED)
        self.assertIsNone(self.manager.get_session_state())


class TestPageState(unittest.TestCase):
    """Test PageState dataclass."""
    
    def test_page_state_creation(self):
        """Test creating page state."""
        state = PageState(page_id="page1", url="https://example.com", title="Example")
        
        self.assertEqual(state.page_id, "page1")
        self.assertEqual(state.url, "https://example.com")
        self.assertEqual(state.title, "Example")
        self.assertTrue(state.is_active)
        self.assertFalse(state.is_loading)
    
    def test_page_state_to_dict(self):
        """Test converting page state to dict."""
        state = PageState(page_id="page1", url="https://example.com")
        data = state.to_dict()
        
        self.assertEqual(data["page_id"], "page1")
        self.assertEqual(data["url"], "https://example.com")
        self.assertIn("created_at", data)


class TestTabState(unittest.TestCase):
    """Test TabState dataclass."""
    
    def test_tab_state_creation(self):
        """Test creating tab state."""
        state = TabState(tab_id="tab1", page_id="page1", url="https://example.com")
        
        self.assertEqual(state.tab_id, "tab1")
        self.assertEqual(state.page_id, "page1")
        self.assertEqual(state.url, "https://example.com")
    
    def test_tab_state_to_dict(self):
        """Test converting tab state to dict."""
        state = TabState(tab_id="tab1")
        data = state.to_dict()
        
        self.assertEqual(data["tab_id"], "tab1")
        self.assertIn("created_at", data)


class TestBrowserSessionState(unittest.TestCase):
    """Test BrowserSessionState dataclass."""
    
    def test_session_state_creation(self):
        """Test creating session state."""
        state = BrowserSessionState(
            browser_id="browser1",
            browser_name="chrome",
            current_url="https://example.com",
        )
        
        self.assertEqual(state.browser_id, "browser1")
        self.assertEqual(state.browser_name, "chrome")
        self.assertEqual(state.current_url, "https://example.com")
        self.assertFalse(state.is_connected)
    
    def test_session_state_to_dict(self):
        """Test converting session state to dict."""
        state = BrowserSessionState(browser_id="browser1")
        data = state.to_dict()
        
        self.assertEqual(data["browser_id"], "browser1")
        self.assertIn("created_at", data)


if __name__ == "__main__":
    unittest.main()
