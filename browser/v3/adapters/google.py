"""
Browser Subsystem V3 - Google Adapter

Platform adapter for Google-specific browser operations.
"""

from typing import Dict, Any
from urllib.parse import quote
from browser.v3.adapters.base import PlatformAdapter
from browser.v3.selectors import SelectorBuilder, Selector


class GoogleAdapter(PlatformAdapter):
    """Adapter for Google operations."""
    
    def __init__(self, browser_manager):
        super().__init__(browser_manager)
        self._site_name = "google"
        self._base_url = "https://www.google.com"
        self._register_selectors()
    
    def _register_selectors(self):
        """Register Google-specific selectors."""
        # Search box
        search_selectors = SelectorBuilder()\
            .add_css("textarea[name='q']")\
            .add_css("input[name='q']")\
            .add_aria("Search")\
            .add_role("textbox", "search")\
            .build()
        self.register_selector("search_box", search_selectors)
        
        # Search button
        search_button_selectors = SelectorBuilder()\
            .add_css("input[name='btnK']")\
            .add_css("button[type='submit']")\
            .add_aria("Google Search")\
            .add_role("button", "search")\
            .build()
        self.register_selector("search_button", search_button_selectors)
        
        # Search result
        result_selectors = SelectorBuilder()\
            .add_css("a:has(h3)")\
            .add_css("h3 a")\
            .add_css(".g a")\
            .build()
        self.register_selector("search_result", result_selectors)
        
        # Result title
        title_selectors = SelectorBuilder()\
            .add_css("h3")\
            .add_css("h3 LC20lb MBeuO DKV0Md")\
            .build()
        self.register_selector("result_title", title_selectors)
        
        # No results message
        no_results_selectors = SelectorBuilder()\
            .add_css("text=/did not match any documents/i")\
            .add_css("text=/No results found/i")\
            .build()
        self.register_selector("no_results", no_results_selectors)
    
    async def open_site(self) -> Dict[str, Any]:
        """Open Google."""
        try:
            success = await self.navigate_to_site()
            await self.wait_for_page_load()
            
            return self.build_result(
                success=success,
                message="Opened Google" if success else "Failed to open Google",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Error opening Google: {str(e)}",
            )
    
    async def search(self, query: str) -> Dict[str, Any]:
        """
        Search Google.
        
        Args:
            query: Search query
        """
        if not query or not query.strip():
            return self.build_result(
                success=False,
                message="A Google search query is required.",
            )
        
        try:
            # Build search URL
            encoded = quote(query, safe="")
            search_url = f"{self._base_url}/search?q={encoded}"
            
            # Navigate
            await self._manager.navigate(search_url)
            self._manager.set_current_site(self._site_name)
            await self.wait_for_page_load()
            
            return self.build_result(
                success=True,
                message=f"Searching Google for {query}",
                url=search_url,
                query=query,
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Search failed: {str(e)}",
            )
    
    async def read_results(self, limit: int = 10) -> Dict[str, Any]:
        """
        Read search results.
        
        Args:
            limit: Maximum number of results
        """
        try:
            results = []
            selectors = self.get_selector("search_result")
            
            if not selectors:
                return self.build_result(
                    success=False,
                    message="Search result selector not configured",
                )
            
            # Check for no results
            no_results_selectors = self.get_selector("no_results")
            if no_results_selectors:
                for selector_obj in no_results_selectors:
                    try:
                        playwright_selector = selector_obj.to_playwright()
                        element = await self._manager.page.query_selector(playwright_selector)
                        if element:
                            return self.build_result(
                                success=False,
                                message="No results found",
                                results=[],
                            )
                    except Exception:
                        continue
            
            # Try each result selector
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    elements = await self._manager.page.query_selector_all(playwright_selector)
                    
                    if elements:
                        for i, element in enumerate(elements[:limit]):
                            try:
                                title = await element.inner_text()
                                href = await element.get_attribute("href")
                                
                                results.append({
                                    "index": i + 1,
                                    "title": title,
                                    "url": href or "",
                                })
                            except Exception:
                                continue
                        
                        if results:
                            break
                except Exception:
                    continue
            
            if not results:
                return self.build_result(
                    success=False,
                    message="No results found",
                    results=[],
                )
            
            return self.build_result(
                success=True,
                message=f"Found {len(results)} results",
                results=results,
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to read results: {str(e)}",
            )
    
    async def open_result(self, index: int) -> Dict[str, Any]:
        """
        Open a specific search result.
        
        Args:
            index: Result index (1-based)
        """
        try:
            results_data = await self.read_results(limit=index)
            
            if not results_data.get("success"):
                return results_data
            
            results = results_data.get("results", [])
            
            if index < 1 or index > len(results):
                return self.build_result(
                    success=False,
                    message=f"Invalid result index: {index}",
                )
            
            result = results[index - 1]
            url = result.get("url")
            
            if not url:
                return self.build_result(
                    success=False,
                    message="Result has no URL",
                )
            
            await self._manager.navigate(url)
            await self.wait_for_page_load()
            
            return self.build_result(
                success=True,
                message=f"Opened: {result.get('title', 'Result')}",
                title=result.get("title", ""),
                url=url,
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to open result: {str(e)}",
            )
