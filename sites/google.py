from urllib.parse import quote
import asyncio

from browser.v3.sync_proxy import browser_proxy as browser
from memory import recall, remember
from browser.v3 import get_browser_manager, GoogleAdapter


SITE = "google"
URL = "https://www.google.com"
SELECTORS = {
    "search_box": "textarea[name='q'], input[name='q']",
    "result": "a:has(h3)",
    "title": "h3",
    "no_results": "text=/did not match any documents|No results found/i",
}

# V3 adapter instance (lazy initialization)
_v3_adapter = None


def _get_v3_adapter():
    """Get or create the V3 Google adapter."""
    global _v3_adapter
    if _v3_adapter is None:
        manager = get_browser_manager()
        _v3_adapter = GoogleAdapter(manager)
    return _v3_adapter


def open_site():
    """Open Google site using V3 BrowserManager via sync proxy."""
    try:
        browser.set_current_site(SITE)
        browser.open_url(URL)

        return {
            "success": True,
            "message": "Opened Google.",
            "site": SITE,
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to open Google: {str(e)}",
            "site": SITE,
        }


async def open_site_async():
    """Open Google site using V3 adapter (async version)."""
    try:
        adapter = _get_v3_adapter()
        result = await adapter.open_site()
        return result
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to open Google: {str(e)}",
            "site": SITE,
        }


def search(query):
    """Search Google using V3 BrowserManager via sync proxy."""
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A Google search query is required.",
        }

    try:
        encoded = quote(query, safe="")
        url = f"{URL}/search?q={encoded}"
        browser.set_current_site(SITE)
        browser.open_url(url)
        remember("last_search", query)

        return {
            "success": True,
            "message": f"Searching Google for {query}.",
            "url": url,
            "query": query,
            "site": SITE,
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Search failed: {str(e)}",
            "site": SITE,
        }


async def search_async(query):
    """Search Google using V3 adapter (async version)."""
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A Google search query is required.",
        }

    try:
        adapter = _get_v3_adapter()
        result = await adapter.search(query)
        remember("last_search", query)
        return result
    except Exception as e:
        return {
            "success": False,
            "message": f"Search failed: {str(e)}",
            "site": SITE,
        }


def read_results(limit=10):
    browser.set_current_site(SITE)
    results = []

    try:
        browser.wait_element(SELECTORS["result"], timeout=10000)
        links = browser.find_all(SELECTORS["result"])
        count = min(links.count(), limit)

        for index in range(count):
            item = links.nth(index)
            href = item.get_attribute("href")
            title = item.locator(SELECTORS["title"]).first.inner_text()

            if title and href:
                results.append(
                    {
                        "title": title,
                        "url": href,
                    }
                )

    except Exception as error:
        # An unreadable page is not evidence of zero search results. Keep the
        # pipeline stage explicit so callers stop before clicking/continuing.
        raise RuntimeError(f"Stage: results\nCould not read Google results: {error}") from error

    return results


def read_titles(limit=10):
    return [
        item["title"]
        for item in read_results(limit=limit)
    ]


def read_urls(limit=10):
    return [
        item["url"]
        for item in read_results(limit=limit)
    ]


def open_result(index=1):
    try:
        results = read_results(limit=index)

        if len(results) < index:
            return {
                "success": False,
                "message": "No Google result was available to open.",
                "site": SITE,
            }

        target = results[index - 1]
        browser.open_url(target["url"])

        return {
            "success": True,
            "message": f"Opened Google result {index}.",
            "url": target["url"],
            "title": target["title"],
            "site": SITE,
            "query": recall("last_search"),
        }
    except RuntimeError as error:
        if "Could not connect to the browser" in str(error):
            return {
                "success": False,
                "message": f"Stage: Click search result failed - {error}",
                "site": SITE,
            }
        raise


def open_first_result():
    return open_result(1)


def detect_no_results():
    try:
        no_results = browser.find_all(SELECTORS["no_results"])
        return no_results.count() > 0
    except Exception as error:
        print(f"Google no-results detection failed: {error}")
        return False
