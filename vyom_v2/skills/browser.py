"""Allowlisted browser operations; no arbitrary URL execution."""

from collections.abc import Callable
from urllib.parse import urlencode
import webbrowser

from vyom_v2.core.contracts import ActionResult


WEBSITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
}


class BrowserSkill:
    def __init__(self, open_url: Callable[[str], object] | None = None) -> None:
        self._open_url = open_url or webbrowser.open_new_tab

    def open_website(self, website: str) -> ActionResult:
        if not isinstance(website, str):
            return ActionResult.fail("Website name must be text.")
        normalized = website.strip().casefold()
        url = WEBSITES.get(normalized)
        if url is None:
            return ActionResult.fail("That website is not in Vyom's approved website list.")
        try:
            opened = self._open_url(url)
        except Exception:
            return ActionResult.fail(f"Could not open {normalized}.")
        if opened is False:
            return ActionResult.fail(f"Could not open {normalized}.")
        return ActionResult.ok(f"Opening {normalized}.", url=url)

    def search_web(self, query: str) -> ActionResult:
        if not isinstance(query, str) or not query.strip():
            return ActionResult.fail("Search query cannot be empty.")
        if len(query) > 500:
            return ActionResult.fail("Search query is too long.")
        url = "https://www.google.com/search?" + urlencode({"q": query.strip()})
        try:
            opened = self._open_url(url)
        except Exception:
            return ActionResult.fail("Could not open the web search.")
        if opened is False:
            return ActionResult.fail("Could not open the web search.")
        return ActionResult.ok(f"Searching for {query.strip()}.", url=url)
