"""
Browser Subsystem V3 - Session Management Tests
"""

import unittest
import tempfile
import shutil
from pathlib import Path
from browser.v3.session import BrowserSession, SessionData


class TestSessionData(unittest.TestCase):
    """Test SessionData dataclass."""
    
    def test_session_data_creation(self):
        """Test creating session data."""
        data = SessionData(
            cookies=[{"name": "test", "value": "value"}],
            local_storage={"key": "value"},
        )
        
        self.assertEqual(len(data.cookies), 1)
        self.assertEqual(data.local_storage["key"], "value")
    
    def test_session_data_to_dict(self):
        """Test converting session data to dict."""
        data = SessionData()
        dict_data = data.to_dict()
        
        self.assertIn("cookies", dict_data)
        self.assertIn("local_storage", dict_data)
        self.assertIn("last_updated", dict_data)
    
    def test_session_data_from_dict(self):
        """Test creating session data from dict."""
        dict_data = {
            "cookies": [{"name": "test", "value": "value"}],
            "local_storage": {"key": "value"},
            "session_storage": {},
            "last_updated": "2024-01-01T00:00:00",
        }
        
        data = SessionData.from_dict(dict_data)
        
        self.assertEqual(len(data.cookies), 1)
        self.assertEqual(data.local_storage["key"], "value")


class TestBrowserSession(unittest.TestCase):
    """Test BrowserSession class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        self.session = BrowserSession("test_session", self.temp_dir)
    
    def tearDown(self):
        """Clean up after tests."""
        self.session.delete()
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_session_id(self):
        """Test session ID."""
        self.assertEqual(self.session.session_id, "test_session")
    
    def test_update_cookies(self):
        """Test updating cookies."""
        cookies = [
            {"name": "cookie1", "value": "value1"},
            {"name": "cookie2", "value": "value2"},
        ]
        self.session.update_cookies(cookies)
        
        retrieved = self.session.cookies
        self.assertEqual(len(retrieved), 2)
    
    def test_add_cookie(self):
        """Test adding a single cookie."""
        cookie = {"name": "test", "value": "value"}
        self.session.add_cookie(cookie)
        
        retrieved = self.session.get_cookie("test")
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved["value"], "value")
    
    def test_remove_cookie(self):
        """Test removing a cookie."""
        cookie = {"name": "test", "value": "value"}
        self.session.add_cookie(cookie)
        self.session.remove_cookie("test")
        
        retrieved = self.session.get_cookie("test")
        self.assertIsNone(retrieved)
    
    def test_update_local_storage(self):
        """Test updating local storage."""
        storage = {"key1": "value1", "key2": "value2"}
        self.session.update_local_storage(storage)
        
        retrieved = self.session.local_storage
        self.assertEqual(retrieved["key1"], "value1")
        self.assertEqual(retrieved["key2"], "value2")
    
    def test_set_local_storage_item(self):
        """Test setting a local storage item."""
        self.session.set_local_storage_item("key", "value")
        
        retrieved = self.session.get_local_storage_item("key")
        self.assertEqual(retrieved, "value")
    
    def test_remove_local_storage_item(self):
        """Test removing a local storage item."""
        self.session.set_local_storage_item("key", "value")
        self.session.remove_local_storage_item("key")
        
        retrieved = self.session.get_local_storage_item("key")
        self.assertIsNone(retrieved)
    
    def test_update_session_storage(self):
        """Test updating session storage."""
        storage = {"key1": "value1"}
        self.session.update_session_storage(storage)
        
        retrieved = self.session.session_storage
        self.assertEqual(retrieved["key1"], "value1")
    
    def test_set_session_storage_item(self):
        """Test setting a session storage item."""
        self.session.set_session_storage_item("key", "value")
        
        retrieved = self.session.get_session_storage_item("key")
        self.assertEqual(retrieved, "value")
    
    def test_clear(self):
        """Test clearing session data."""
        self.session.add_cookie({"name": "test", "value": "value"})
        self.session.set_local_storage_item("key", "value")
        
        self.session.clear()
        
        self.assertEqual(len(self.session.cookies), 0)
        self.assertEqual(len(self.session.local_storage), 0)
    
    def test_is_expired(self):
        """Test session expiration check."""
        # Fresh session should not be expired
        self.assertFalse(self.session.is_expired())
        
        # Session with 1 hour max age should not be expired
        self.assertFalse(self.session.is_expired(max_age_hours=1))
    
    def test_to_dict(self):
        """Test converting session to dict."""
        dict_data = self.session.to_dict()
        
        self.assertEqual(dict_data["session_id"], "test_session")
        self.assertIn("cookies_count", dict_data)
        self.assertIn("local_storage_count", dict_data)
    
    def test_session_without_persistence(self):
        """Test session without disk persistence."""
        session = BrowserSession("no_persist", None)
        
        session.add_cookie({"name": "test", "value": "value"})
        
        # Should still work in memory
        self.assertIsNotNone(session.get_cookie("test"))
        
        session.delete()


if __name__ == "__main__":
    unittest.main()
