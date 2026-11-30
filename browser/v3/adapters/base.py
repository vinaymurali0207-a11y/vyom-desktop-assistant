"""
Browser Subsystem V3 - Platform Adapter Base

Abstract base class for platform-specific browser adapters.
Adapters provide site-specific behavior while using the shared BrowserManager.
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from browser.v3.manager import BrowserManager
from browser.v3.selectors import SelectorBuilder, Selector


class PlatformAdapter(ABC):
    """
    Abstract base class for platform adapters.
    
    Platform adapters encapsulate site-specific behavior:
    - Site-specific selectors
    - Site-specific workflows
    - Site-specific error handling
    - Site-specific authentication
    """
    
    def __init__(self, browser_manager: BrowserManager):
        """
        Initialize platform adapter.
        
        Args:
            browser_manager: BrowserManager instance
        """
        self._manager = browser_manager
        self._site_name = ""
        self._base_url = ""
        self._selectors: Dict[str, List[Selector]] = {}
    
    @property
    def site_name(self) -> str:
        """Get site name."""
        return self._site_name
    
    @property
    def base_url(self) -> str:
        """Get base URL."""
        return self._base_url
    
    @abstractmethod
    async def open_site(self) -> Dict[str, Any]:
        """
        Open the site.
        
        Returns:
            Result dictionary with success status
        """
        pass
    
    @abstractmethod
    async def search(self, query: str) -> Dict[str, Any]:
        """
        Search on the site.
        
        Args:
            query: Search query
            
        Returns:
            Result dictionary with success status
        """
        pass
    
    @abstractmethod
    async def read_results(self, limit: int = 10) -> Dict[str, Any]:
        """
        Read search results.
        
        Args:
            limit: Maximum number of results
            
        Returns:
            Result dictionary with results
        """
        pass
    
    @abstractmethod
    async def open_result(self, index: int) -> Dict[str, Any]:
        """
        Open a specific search result.
        
        Args:
            index: Result index (1-based)
            
        Returns:
            Result dictionary with success status
        """
        pass
    
    def get_selector(self, name: str) -> Optional[List[Selector]]:
        """
        Get a selector by name.
        
        Args:
            name: Selector name
            
        Returns:
            List of Selector objects or None
        """
        return self._selectors.get(name)
    
    def register_selector(self, name: str, selectors: List[Selector]):
        """
        Register a selector.
        
        Args:
            name: Selector name
            selectors: List of Selector objects
        """
        self._selectors[name] = selectors
    
    async def navigate_to_site(self) -> bool:
        """
        Navigate to the site base URL.
        
        Returns:
            True if navigation successful
        """
        try:
            result = await self._manager.navigate(self._base_url)
            self._manager.set_current_site(self._site_name)
            return result
        except Exception:
            return False
    
    async def wait_for_page_load(self, timeout: int = 10) -> bool:
        """
        Wait for page to fully load.
        
        Args:
            timeout: Timeout in seconds
            
        Returns:
            True if page loaded successfully
        """
        try:
            await self._manager.page.wait_for_load_state(
                "networkidle",
                timeout=timeout * 1000
            )
            return True
        except Exception:
            return False
    
    def build_result(
        self,
        success: bool,
        message: str,
        **extra
    ) -> Dict[str, Any]:
        """
        Build a standardized result dictionary.
        
        Args:
            success: Whether operation succeeded
            message: Result message
            **extra: Additional fields
            
        Returns:
            Result dictionary
        """
        result = {
            "success": success,
            "message": message,
            "site": self._site_name,
        }
        result.update(extra)
        return result
