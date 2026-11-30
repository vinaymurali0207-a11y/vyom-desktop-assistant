"""
Browser Subsystem V3 - YouTube Adapter

Platform adapter for YouTube-specific browser operations.
"""

from typing import Dict, Any, List
from urllib.parse import quote
from browser.v3.adapters.base import PlatformAdapter
from browser.v3.selectors import SelectorBuilder, Selector
from browser.v3.logger import ActionType


class YouTubeAdapter(PlatformAdapter):
    """Adapter for YouTube operations."""
    
    def __init__(self, browser_manager):
        super().__init__(browser_manager)
        self._site_name = "youtube"
        self._base_url = "https://www.youtube.com"
        self._register_selectors()
    
    def _register_selectors(self):
        """Register YouTube-specific selectors."""
        # Search box
        search_selectors = SelectorBuilder()\
            .add_css("input#search")\
            .add_css("input[name='search_query']")\
            .add_aria("Search")\
            .add_role("textbox", "search")\
            .build()
        self.register_selector("search_box", search_selectors)
        
        # Search button
        search_button_selectors = SelectorBuilder()\
            .add_css("button#search-icon-legacy")\
            .add_css("button.search-button")\
            .add_aria("Search")\
            .add_role("button", "search")\
            .build()
        self.register_selector("search_button", search_button_selectors)
        
        # Video result
        video_selectors = SelectorBuilder()\
            .add_css("a#video-title")\
            .add_css("a.yt-simple-endpoint")\
            .add_css("h3 a")\
            .build()
        self.register_selector("video_result", video_selectors)
        
        # Video title
        title_selectors = SelectorBuilder()\
            .add_css("h1.ytd-watch-metadata yt-formatted-string")\
            .add_css("h1.title yt-formatted-string")\
            .add_css("h1")\
            .build()
        self.register_selector("video_title", title_selectors)
        
        # Play button
        play_selectors = SelectorBuilder()\
            .add_css(".ytp-play-button")\
            .add_css("button.ytp-play-button")\
            .add_aria("Play")\
            .build()
        self.register_selector("play_button", play_selectors)
        
        # Fullscreen button
        fullscreen_selectors = SelectorBuilder()\
            .add_css(".ytp-fullscreen-button")\
            .add_css("button.ytp-fullscreen-button")\
            .add_aria("Fullscreen")\
            .build()
        self.register_selector("fullscreen_button", fullscreen_selectors)
    
    async def open_site(self) -> Dict[str, Any]:
        """Open YouTube."""
        try:
            success = await self.navigate_to_site()
            await self.wait_for_page_load()
            
            return self.build_result(
                success=success,
                message="Opened YouTube" if success else "Failed to open YouTube",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Error opening YouTube: {str(e)}",
            )
    
    async def search(self, query: str) -> Dict[str, Any]:
        """
        Search YouTube.
        
        Args:
            query: Search query
        """
        if not query or not query.strip():
            return self.build_result(
                success=False,
                message="A YouTube search query is required.",
            )
        
        try:
            # Build search URL
            encoded = quote(query, safe="")
            search_url = f"{self._base_url}/results?search_query={encoded}"
            
            # Navigate
            await self._manager.navigate(search_url)
            self._manager.set_current_site(self._site_name)
            await self.wait_for_page_load()
            
            return self.build_result(
                success=True,
                message=f"Searching YouTube for {query}",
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
            selectors = self.get_selector("video_result")
            
            if not selectors:
                return self.build_result(
                    success=False,
                    message="Video result selector not configured",
                )
            
            # Try each selector
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    elements = await self._manager.page.query_selector_all(playwright_selector)
                    
                    if elements:
                        for i, element in enumerate(elements[:limit]):
                            try:
                                title = await element.inner_text()
                                href = await element.get_attribute("href")
                                
                                if href and not href.startswith("http"):
                                    href = f"https://www.youtube.com{href}"
                                
                                results.append({
                                    "index": i + 1,
                                    "title": title,
                                    "url": href,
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
                message=f"Playing: {result.get('title', 'Video')}",
                title=result.get("title", ""),
                url=url,
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to open result: {str(e)}",
            )
    
    async def play_video(self) -> Dict[str, Any]:
        """Click play button on current video."""
        try:
            selectors = self.get_selector("play_button")
            
            if not selectors:
                return self.build_result(
                    success=False,
                    message="Play button selector not configured",
                )
            
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    await self._manager.click(playwright_selector)
                    return self.build_result(
                        success=True,
                        message="Playing video",
                    )
                except Exception:
                    continue
            
            return self.build_result(
                success=False,
                message="Could not find play button",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to play video: {str(e)}",
            )
    
    async def get_current_title(self) -> str:
        """Get current video title."""
        selectors = self.get_selector("video_title")
        
        if not selectors:
            return ""
        
        for selector_obj in selectors:
            try:
                playwright_selector = selector_obj.to_playwright()
                element = await self._manager.page.query_selector(playwright_selector)
                if element:
                    return await element.inner_text()
            except Exception:
                continue
        
        return ""
