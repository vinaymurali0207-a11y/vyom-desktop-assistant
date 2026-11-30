from urllib.parse import quote

from browser.v3.sync_proxy import browser_proxy as browser
from memory import remember


SITE = "github"
URL = "https://github.com"
SELECTORS = {
    "repository_result": "a[href*='search?'], a[href*='/'][data-testid='results-list']",
    "repo_links": "a[href^='/'][href$='']",
}


def open_site():
    browser.set_current_site(SITE)
    browser.open_url(URL)

    return {
        "success": True,
        "message": "Opened GitHub.",
        "site": SITE,
    }


def search_repository(query):
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A GitHub repository search query is required.",
        }

    encoded = quote(query, safe="")
    url = f"{URL}/search?q={encoded}&type=repositories"
    browser.set_current_site(SITE)
    browser.open_url(url)
    remember("last_search", query)

    return {
        "success": True,
        "message": f"Searching GitHub repositories for {query}.",
        "url": url,
        "query": query,
        "site": SITE,
    }


def open_repository(repository):
    if not isinstance(repository, str) or not repository.strip():
        return {
            "success": False,
            "message": "A GitHub repository is required.",
        }

    value = repository.strip().strip("/")
    url = value if value.startswith("http") else f"{URL}/{value}"
    browser.set_current_site(SITE)
    browser.open_url(url)
    remember("last_repository", value)

    return {
        "success": True,
        "message": f"Opened GitHub repository {value}.",
        "url": url,
        "repository": value,
        "site": SITE,
    }


def search_issues(query, repository=""):
    if repository:
        base = f"{URL}/{repository.strip().strip('/')}/issues"
        url = f"{base}?q={quote(query, safe='')}"
    else:
        url = f"{URL}/search?q={quote(query, safe='')}&type=issues"

    browser.set_current_site(SITE)
    browser.open_url(url)

    return {
        "success": True,
        "message": f"Searching GitHub issues for {query}.",
        "url": url,
        "query": query,
        "site": SITE,
    }


def search_pull_requests(query, repository=""):
    if repository:
        base = f"{URL}/{repository.strip().strip('/')}/pulls"
        url = f"{base}?q={quote(query, safe='')}"
    else:
        url = f"{URL}/search?q={quote(query, safe='')}&type=pullrequests"

    browser.set_current_site(SITE)
    browser.open_url(url)

    return {
        "success": True,
        "message": f"Searching GitHub pull requests for {query}.",
        "url": url,
        "query": query,
        "site": SITE,
    }
