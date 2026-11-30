"""
Browser Subsystem V3 - Spotify Adapter

Platform adapter for Spotify-specific browser operations.
"""

from typing import Dict, Any
from urllib.parse import quote
from browser.v3.adapters.base import PlatformAdapter
from browser.v3.selectors import SelectorBuilder, Selector


class SpotifyAdapter(PlatformAdapter):
    """Adapter for Spotify operations."""
    
    def __init__(self, browser_manager):
        super().__init__(browser_manager)
        self._site_name = "spotify"
        self._base_url = "https://open.spotify.com"
        self._register_selectors()
    
    def _register_selectors(self):
        """Register Spotify-specific selectors."""
        # Search box
        search_selectors = SelectorBuilder()\
            .add_css("input[data-testid='search-input']")\
            .add_css("input[placeholder*='Search']")\
            .add_aria("Search")\
            .add_role("textbox", "search")\
            .build()
        self.register_selector("search_box", search_selectors)
        
        # Track result
        track_selectors = SelectorBuilder()\
            .add_css("a[data-testid='track-link']")\
            .add_css("div[data-testid='tracklist-row'] a")\
            .add_css(".track-list .track a")\
            .build()
        self.register_selector("track_result", track_selectors)
        
        # Play button
        play_selectors = SelectorBuilder()\
            .add_css("button[data-testid='play-button']")\
            .add_css("button[aria-label*='Play']")\
            .add_aria("Play")\
            .build()
        self.register_selector("play_button", play_selectors)
        
        # Pause button
        pause_selectors = SelectorBuilder()\
            .add_css("button[data-testid='pause-button']")\
            .add_css("button[aria-label*='Pause']")\
            .add_aria("Pause")\
            .build()
        self.register_selector("pause_button", pause_selectors)
        
        # Next button
        next_selectors = SelectorBuilder()\
            .add_css("button[data-testid='control-skip-forward']")\
            .add_css("button[aria-label*='Next']")\
            .build()
        self.register_selector("next_button", next_selectors)
        
        # Previous button
        prev_selectors = SelectorBuilder()\
            .add_css("button[data-testid='control-skip-back']")\
            .add_css("button[aria-label*='Previous']")\
            .build()
        self.register_selector("previous_button", prev_selectors)
        
        # Shuffle button
        shuffle_selectors = SelectorBuilder()\
            .add_css("button[data-testid='control-shuffle']")\
            .add_css("button[aria-label*='Shuffle']")\
            .build()
        self.register_selector("shuffle_button", shuffle_selectors)
        
        # Repeat button
        repeat_selectors = SelectorBuilder()\
            .add_css("button[data-testid='control-repeat']")\
            .add_css("button[aria-label*='Repeat']")\
            .build()
        self.register_selector("repeat_button", repeat_selectors)
    
    async def open_site(self) -> Dict[str, Any]:
        """Open Spotify."""
        try:
            success = await self.navigate_to_site()
            await self.wait_for_page_load()
            
            return self.build_result(
                success=success,
                message="Opened Spotify" if success else "Failed to open Spotify",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Error opening Spotify: {str(e)}",
            )
    
    async def search(self, query: str) -> Dict[str, Any]:
        """
        Search Spotify.
        
        Args:
            query: Search query
        """
        if not query or not query.strip():
            return self.build_result(
                success=False,
                message="A Spotify search query is required.",
            )
        
        try:
            # Build search URL
            encoded = quote(query, safe="")
            search_url = f"{self._base_url}/search/{encoded}"
            
            # Navigate
            await self._manager.navigate(search_url)
            self._manager.set_current_site(self._site_name)
            await self.wait_for_page_load()
            
            return self.build_result(
                success=True,
                message=f"Searching Spotify for {query}",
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
            selectors = self.get_selector("track_result")
            
            if not selectors:
                return self.build_result(
                    success=False,
                    message="Track result selector not configured",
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
                                    href = f"https://open.spotify.com{href}"
                                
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
                message=f"Playing: {result.get('title', 'Track')}",
                title=result.get("title", ""),
                url=url,
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to open result: {str(e)}",
            )
    
    async def play(self) -> Dict[str, Any]:
        """Click play button."""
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
                        message="Playing",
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
                message=f"Failed to play: {str(e)}",
            )
    
    async def pause(self) -> Dict[str, Any]:
        """Click pause button."""
        try:
            selectors = self.get_selector("pause_button")
            
            if not selectors:
                return self.build_result(
                    success=False,
                    message="Pause button selector not configured",
                )
            
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    await self._manager.click(playwright_selector)
                    return self.build_result(
                        success=True,
                        message="Paused",
                    )
                except Exception:
                    continue
            
            return self.build_result(
                success=False,
                message="Could not find pause button",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to pause: {str(e)}",
            )
    
    async def next_track(self) -> Dict[str, Any]:
        """Click next button."""
        try:
            selectors = self.get_selector("next_button")
            
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    await self._manager.click(playwright_selector)
                    return self.build_result(
                        success=True,
                        message="Next track",
                    )
                except Exception:
                    continue
            
            return self.build_result(
                success=False,
                message="Could not find next button",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to skip to next: {str(e)}",
            )
    
    async def previous_track(self) -> Dict[str, Any]:
        """Click previous button."""
        try:
            selectors = self.get_selector("previous_button")
            
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    await self._manager.click(playwright_selector)
                    return self.build_result(
                        success=True,
                        message="Previous track",
                    )
                except Exception:
                    continue
            
            return self.build_result(
                success=False,
                message="Could not find previous button",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to skip to previous: {str(e)}",
            )
    
    async def shuffle(self) -> Dict[str, Any]:
        """Toggle shuffle."""
        try:
            selectors = self.get_selector("shuffle_button")
            
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    await self._manager.click(playwright_selector)
                    return self.build_result(
                        success=True,
                        message="Shuffle toggled",
                    )
                except Exception:
                    continue
            
            return self.build_result(
                success=False,
                message="Could not find shuffle button",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to toggle shuffle: {str(e)}",
            )
    
    async def repeat(self) -> Dict[str, Any]:
        """Toggle repeat."""
        try:
            selectors = self.get_selector("repeat_button")
            
            for selector_obj in selectors:
                try:
                    playwright_selector = selector_obj.to_playwright()
                    await self._manager.click(playwright_selector)
                    return self.build_result(
                        success=True,
                        message="Repeat toggled",
                    )
                except Exception:
                    continue
            
            return self.build_result(
                success=False,
                message="Could not find repeat button",
            )
        except Exception as e:
            return self.build_result(
                success=False,
                message=f"Failed to toggle repeat: {str(e)}",
            )
