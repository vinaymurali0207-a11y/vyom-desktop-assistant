"""
Browser Subsystem V3 - State Management

Defines the state machine and state tracking for the browser subsystem.
"""

from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any, List
from threading import Lock
from browser.v3.exceptions import InvalidStateError


class BrowserState(Enum):
    """Browser lifecycle states."""
    NOT_INITIALIZED = "not_initialized"
    STARTING = "starting"
    READY = "ready"
    BUSY = "busy"
    RECOVERING = "recovering"
    SHUTDOWN = "shutdown"
    FAILED = "failed"


@dataclass
class PageState:
    """State tracking for a single page."""
    page_id: str
    url: str = ""
    title: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    is_active: bool = True
    is_loading: bool = False
    dom_ready: bool = False
    network_idle: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "page_id": self.page_id,
            "url": self.url,
            "title": self.title,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "is_active": self.is_active,
            "is_loading": self.is_loading,
            "dom_ready": self.dom_ready,
            "network_idle": self.network_idle,
        }


@dataclass
class TabState:
    """State tracking for browser tabs."""
    tab_id: str
    page_id: Optional[str] = None
    url: str = ""
    title: str = ""
    is_active: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "tab_id": self.tab_id,
            "page_id": self.page_id,
            "url": self.url,
            "title": self.title,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class BrowserSessionState:
    """State tracking for browser session."""
    browser_id: str
    browser_name: str = ""
    context_id: str = ""
    current_tab_id: Optional[str] = None
    current_page_id: Optional[str] = None
    current_url: str = ""
    current_title: str = ""
    current_site: str = ""
    
    # Session persistence
    cookies: List[Dict[str, Any]] = field(default_factory=list)
    local_storage: Dict[str, Any] = field(default_factory=dict)
    session_storage: Dict[str, Any] = field(default_factory=dict)
    
    # History
    navigation_history: List[Dict[str, Any]] = field(default_factory=list)
    
    # State tracking
    is_connected: bool = False
    is_authenticated: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "browser_id": self.browser_id,
            "browser_name": self.browser_name,
            "context_id": self.context_id,
            "current_tab_id": self.current_tab_id,
            "current_page_id": self.current_page_id,
            "current_url": self.current_url,
            "current_title": self.current_title,
            "current_site": self.current_site,
            "is_connected": self.is_connected,
            "is_authenticated": self.is_authenticated,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "cookies_count": len(self.cookies),
            "navigation_history_count": len(self.navigation_history),
        }


class StateManager:
    """
    Manages browser state transitions and tracking.
    
    Thread-safe state management with state machine validation.
    """
    
    def __init__(self):
        self._state = BrowserState.NOT_INITIALIZED
        self._lock = Lock()
        self._session_state: Optional[BrowserSessionState] = None
        self._pages: Dict[str, PageState] = {}
        self._tabs: Dict[str, TabState] = {}
        self._state_transitions: List[Dict[str, Any]] = []
        
    def get_state(self) -> BrowserState:
        """Get current browser state."""
        with self._lock:
            return self._state
    
    def set_state(self, new_state: BrowserState, reason: str = ""):
        """
        Transition to a new state.
        
        Args:
            new_state: The target state
            reason: Reason for the transition
            
        Raises:
            InvalidStateError: If transition is invalid
        """
        with self._lock:
            old_state = self._state
            
            # Validate transition
            if not self._is_valid_transition(old_state, new_state):
                from browser.v3.exceptions import InvalidStateError
                raise InvalidStateError(
                    f"Invalid state transition: {old_state.value} -> {new_state.value}"
                )
            
            self._state = new_state
            
            # Log transition
            self._state_transitions.append({
                "from": old_state.value,
                "to": new_state.value,
                "timestamp": datetime.now().isoformat(),
                "reason": reason,
            })
            
            # Keep only last 100 transitions
            if len(self._state_transitions) > 100:
                self._state_transitions = self._state_transitions[-100:]
    
    def _is_valid_transition(self, from_state: BrowserState, to_state: BrowserState) -> bool:
        """Validate state transition is allowed."""
        valid_transitions = {
            BrowserState.NOT_INITIALIZED: {
                BrowserState.STARTING,
                BrowserState.SHUTDOWN,
            },
            BrowserState.STARTING: {
                BrowserState.READY,
                BrowserState.FAILED,
                BrowserState.SHUTDOWN,
            },
            BrowserState.READY: {
                BrowserState.BUSY,
                BrowserState.RECOVERING,
                BrowserState.SHUTDOWN,
            },
            BrowserState.BUSY: {
                BrowserState.READY,
                BrowserState.RECOVERING,
                BrowserState.SHUTDOWN,
            },
            BrowserState.RECOVERING: {
                BrowserState.READY,
                BrowserState.FAILED,
                BrowserState.SHUTDOWN,
            },
            BrowserState.FAILED: {
                BrowserState.RECOVERING,
                BrowserState.SHUTDOWN,
                BrowserState.STARTING,  # Allow retry initialization
            },
            BrowserState.SHUTDOWN: {
                BrowserState.NOT_INITIALIZED,
            },
        }
        
        return to_state in valid_transitions.get(from_state, set())
    
    def try_set_state(
        self,
        new_state: BrowserState,
        allowed_from=None,
        reason: str = "",
    ) -> bool:
        """Attempt a transition without raising when its source state is not allowed.

        When allowed_from is supplied, it is an additional guard: the current
        state must be a member before the transition table is evaluated.
        Invalid or disallowed transitions leave state and history unchanged.
        """
        with self._lock:
            old_state = self._state
            if allowed_from is not None and old_state not in set(allowed_from):
                return False
            if not self._is_valid_transition(old_state, new_state):
                return False

            self._state = new_state
            self._state_transitions.append({
                "from": old_state.value,
                "to": new_state.value,
                "timestamp": datetime.now().isoformat(),
                "reason": reason,
            })
            if len(self._state_transitions) > 100:
                self._state_transitions = self._state_transitions[-100:]
            return True

    def set_session_state(self, session_state: BrowserSessionState):
        """Set the current session state."""
        with self._lock:
            self._session_state = session_state
    
    def get_session_state(self) -> Optional[BrowserSessionState]:
        """Get the current session state."""
        with self._lock:
            return self._session_state
    
    def add_page(self, page_state: PageState):
        """Add or update a page state."""
        with self._lock:
            self._pages[page_state.page_id] = page_state
    
    def get_page(self, page_id: str) -> Optional[PageState]:
        """Get a page state by ID."""
        with self._lock:
            return self._pages.get(page_id)
    
    def remove_page(self, page_id: str):
        """Remove a page state."""
        with self._lock:
            self._pages.pop(page_id, None)
    
    def add_tab(self, tab_state: TabState):
        """Add or update a tab state."""
        with self._lock:
            self._tabs[tab_state.tab_id] = tab_state
    
    def get_tab(self, tab_id: str) -> Optional[TabState]:
        """Get a tab state by ID."""
        with self._lock:
            return self._tabs.get(tab_id)
    
    def remove_tab(self, tab_id: str):
        """Remove a tab state."""
        with self._lock:
            self._tabs.pop(tab_id, None)
    
    def get_all_pages(self) -> List[PageState]:
        """Get all page states."""
        with self._lock:
            return list(self._pages.values())
    
    def get_all_tabs(self) -> List[TabState]:
        """Get all tab states."""
        with self._lock:
            return list(self._tabs.values())
    
    def get_transition_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get state transition history."""
        with self._lock:
            return self._state_transitions[-limit:]
    
    def is_busy(self) -> bool:
        """Check if browser is busy."""
        with self._lock:
            return self._state == BrowserState.BUSY
    
    def is_recovering(self) -> bool:
        """Check if browser is recovering."""
        with self._lock:
            return self._state == BrowserState.RECOVERING
    
    def is_ready(self) -> bool:
        """Check if browser is ready."""
        with self._lock:
            return self._state == BrowserState.READY
    
    def is_idle(self) -> bool:
        """Return whether no startup, operation, or recovery is in flight."""
        with self._lock:
            return self._state not in {
                BrowserState.STARTING,
                BrowserState.BUSY,
                BrowserState.RECOVERING,
            }

    def is_healthy(self) -> bool:
        """Check if browser is in a healthy state operations."""
        with self._lock:
            return self._state in {
                BrowserState.READY,
                BrowserState.BUSY,
            }
    
    def reset(self):
        """Reset state to NOT_INITIALIZED."""
        with self._lock:
            self._state = BrowserState.NOT_INITIALIZED
            self._session_state = None
            self._pages.clear()
            self._tabs.clear()
            self._state_transitions.clear()
