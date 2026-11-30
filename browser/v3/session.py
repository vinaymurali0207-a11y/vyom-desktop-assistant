"""
Browser Subsystem V3 - Session Management

Manages browser session persistence including cookies, storage,
and authentication state across browser operations.
"""

from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from datetime import datetime
import json
from pathlib import Path
from threading import Lock


@dataclass
class SessionData:
    """Container for session persistence data."""
    cookies: List[Dict[str, Any]] = field(default_factory=list)
    local_storage: Dict[str, Any] = field(default_factory=dict)
    session_storage: Dict[str, Any] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "cookies": self.cookies,
            "local_storage": self.local_storage,
            "session_storage": self.session_storage,
            "last_updated": self.last_updated.isoformat(),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SessionData':
        """Create from dictionary."""
        return cls(
            cookies=data.get("cookies", []),
            local_storage=data.get("local_storage", {}),
            session_storage=data.get("session_storage", {}),
            last_updated=datetime.fromisoformat(data.get("last_updated", datetime.now().isoformat())),
        )


class BrowserSession:
    """
    Manages browser session persistence.
    
    Handles:
    - Cookie persistence
    - Local storage
    - Session storage
    - Authentication state
    - Session serialization/deserialization
    """
    
    def __init__(self, session_id: str, persistence_dir: Optional[str] = None):
        """
        Initialize browser session.
        
        Args:
            session_id: Unique session identifier
            persistence_dir: Directory for session persistence files
        """
        self._session_id = session_id
        self._lock = Lock()
        self._data = SessionData()
        
        # Persistence
        self._persistence_enabled = persistence_dir is not None
        self._persistence_dir = Path(persistence_dir) if persistence_dir else None
        self._persistence_file = None
        
        if self._persistence_dir:
            self._persistence_dir.mkdir(parents=True, exist_ok=True)
            self._persistence_file = self._persistence_dir / f"{session_id}.json"
            self._load()
    
    @property
    def session_id(self) -> str:
        """Get session ID."""
        return self._session_id
    
    @property
    def cookies(self) -> List[Dict[str, Any]]:
        """Get session cookies."""
        with self._lock:
            return self._data.cookies.copy()
    
    @property
    def local_storage(self) -> Dict[str, Any]:
        """Get local storage data."""
        with self._lock:
            return self._data.local_storage.copy()
    
    @property
    def session_storage(self) -> Dict[str, Any]:
        """Get session storage data."""
        with self._lock:
            return self._data.session_storage.copy()
    
    def update_cookies(self, cookies: List[Dict[str, Any]]):
        """
        Update session cookies.
        
        Args:
            cookies: List of cookie dictionaries
        """
        with self._lock:
            self._data.cookies = cookies
            self._data.last_updated = datetime.now()
            self._save()
    
    def add_cookie(self, cookie: Dict[str, Any]):
        """
        Add a single cookie to the session.
        
        Args:
            cookie: Cookie dictionary
        """
        with self._lock:
            # Remove existing cookie with same name/domain
            self._data.cookies = [
                c for c in self._data.cookies
                if not (c.get("name") == cookie.get("name") and c.get("domain") == cookie.get("domain"))
            ]
            self._data.cookies.append(cookie)
            self._data.last_updated = datetime.now()
            self._save()
    
    def remove_cookie(self, name: str, domain: Optional[str] = None):
        """
        Remove a cookie from the session.
        
        Args:
            name: Cookie name
            domain: Optional domain filter
        """
        with self._lock:
            if domain:
                self._data.cookies = [
                    c for c in self._data.cookies
                    if not (c.get("name") == name and c.get("domain") == domain)
                ]
            else:
                self._data.cookies = [
                    c for c in self._data.cookies
                    if c.get("name") != name
                ]
            self._data.last_updated = datetime.now()
            self._save()
    
    def get_cookie(self, name: str, domain: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Get a specific cookie.
        
        Args:
            name: Cookie name
            domain: Optional domain filter
            
        Returns:
            Cookie dictionary or None
        """
        with self._lock:
            for cookie in self._data.cookies:
                if cookie.get("name") == name:
                    if domain is None or cookie.get("domain") == domain:
                        return cookie
            return None
    
    def update_local_storage(self, storage: Dict[str, Any]):
        """
        Update local storage data.
        
        Args:
            storage: Local storage dictionary
        """
        with self._lock:
            self._data.local_storage.update(storage)
            self._data.last_updated = datetime.now()
            self._save()
    
    def set_local_storage_item(self, key: str, value: Any):
        """
        Set a local storage item.
        
        Args:
            key: Storage key
            value: Storage value
        """
        with self._lock:
            self._data.local_storage[key] = value
            self._data.last_updated = datetime.now()
            self._save()
    
    def get_local_storage_item(self, key: str) -> Optional[Any]:
        """
        Get a local storage item.
        
        Args:
            key: Storage key
            
        Returns:
            Storage value or None
        """
        with self._lock:
            return self._data.local_storage.get(key)
    
    def remove_local_storage_item(self, key: str):
        """
        Remove a local storage item.
        
        Args:
            key: Storage key
        """
        with self._lock:
            self._data.local_storage.pop(key, None)
            self._data.last_updated = datetime.now()
            self._save()
    
    def update_session_storage(self, storage: Dict[str, Any]):
        """
        Update session storage data.
        
        Args:
            storage: Session storage dictionary
        """
        with self._lock:
            self._data.session_storage.update(storage)
            self._data.last_updated = datetime.now()
            self._save()
    
    def set_session_storage_item(self, key: str, value: Any):
        """
        Set a session storage item.
        
        Args:
            key: Storage key
            value: Storage value
        """
        with self._lock:
            self._data.session_storage[key] = value
            self._data.last_updated = datetime.now()
            self._save()
    
    def get_session_storage_item(self, key: str) -> Optional[Any]:
        """
        Get a session storage item.
        
        Args:
            key: Storage key
            
        Returns:
            Storage value or None
        """
        with self._lock:
            return self._data.session_storage.get(key)
    
    def remove_session_storage_item(self, key: str):
        """
        Remove a session storage item.
        
        Args:
            key: Storage key
        """
        with self._lock:
            self._data.session_storage.pop(key, None)
            self._data.last_updated = datetime.now()
            self._save()
    
    def clear(self):
        """Clear all session data."""
        with self._lock:
            self._data = SessionData()
            self._save()
    
    def is_expired(self, max_age_hours: int = 24) -> bool:
        """
        Check if session is expired.
        
        Args:
            max_age_hours: Maximum session age in hours
            
        Returns:
            True if session is expired
        """
        with self._lock:
            age = datetime.now() - self._data.last_updated
            return age.total_seconds() > (max_age_hours * 3600)
    
    def _save(self):
        """Save session data to disk."""
        if not self._persistence_enabled or not self._persistence_file:
            return
        
        try:
            with open(self._persistence_file, 'w') as f:
                json.dump(self._data.to_dict(), f, indent=2)
        except Exception:
            # Silently fail on save errors
            pass
    
    def _load(self):
        """Load session data from disk."""
        if not self._persistence_enabled or not self._persistence_file:
            return
        
        if not self._persistence_file.exists():
            return
        
        try:
            with open(self._persistence_file, 'r') as f:
                data = json.load(f)
                self._data = SessionData.from_dict(data)
        except Exception:
            # Silently fail on load errors
            self._data = SessionData()
    
    def delete(self):
        """Delete session persistence file."""
        if self._persistence_file and self._persistence_file.exists():
            try:
                self._persistence_file.unlink()
            except Exception:
                pass
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary."""
        with self._lock:
            return {
                "session_id": self._session_id,
                "cookies_count": len(self._data.cookies),
                "local_storage_count": len(self._data.local_storage),
                "session_storage_count": len(self._data.session_storage),
                "last_updated": self._data.last_updated.isoformat(),
                "persistence_enabled": self._persistence_enabled,
            }
