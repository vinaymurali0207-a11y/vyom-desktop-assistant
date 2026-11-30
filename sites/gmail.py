from urllib.parse import quote

from browser.v3.sync_proxy import browser_proxy as browser
from memory import remember


SITE = "gmail"
URL = "https://mail.google.com/mail/u/0"
SELECTORS = {
    "first_email": "tr[role='row']",
    "compose": "div[role='button'][gh='cm']",
    "to": "textarea[name='to']",
    "subject": "input[name='subjectbox']",
    "body": "div[aria-label='Message Body'], div[role='textbox']",
    "send": "div[role='button'][aria-label*='Send']",
    "reply": "div[aria-label*='Reply'], span[role='link'][aria-label*='Reply']",
    "archive": "div[aria-label='Archive']",
    "delete": "div[aria-label='Delete']",
}


def open_site():
    browser.set_current_site(SITE)
    browser.open_url(URL)

    return {
        "success": True,
        "message": "Opened Gmail.",
        "site": SITE,
    }


def search_email(query):
    if not isinstance(query, str) or not query.strip():
        return {
            "success": False,
            "message": "A Gmail search query is required.",
        }

    encoded = quote(query, safe="")
    url = f"{URL}/#search/{encoded}"
    browser.set_current_site(SITE)
    browser.open_url(url)
    remember("last_search", query)

    return {
        "success": True,
        "message": f"Searching Gmail for {query}.",
        "url": url,
        "query": query,
        "site": SITE,
    }


def open_first_email():
    browser.set_current_site(SITE)
    browser.click(SELECTORS["first_email"], timeout=12000)

    return {
        "success": True,
        "message": "Opened the first Gmail email.",
        "site": SITE,
    }


def compose_email(to="", subject="", body=""):
    browser.set_current_site(SITE)
    browser.click(SELECTORS["compose"], timeout=12000)

    if to:
        browser.fill(SELECTORS["to"], to)

    if subject:
        browser.fill(SELECTORS["subject"], subject)

    if body:
        browser.fill(SELECTORS["body"], body)

    return {
        "success": True,
        "message": "Composed a Gmail email.",
        "site": SITE,
    }


def reply(body=""):
    browser.set_current_site(SITE)
    browser.click(SELECTORS["reply"], timeout=12000)

    if body:
        browser.fill(SELECTORS["body"], body)

    return {
        "success": True,
        "message": "Prepared a Gmail reply.",
        "site": SITE,
    }


def archive():
    browser.set_current_site(SITE)
    browser.click(SELECTORS["archive"], timeout=8000)

    return {
        "success": True,
        "message": "Archived the Gmail email.",
        "site": SITE,
    }


def delete():
    browser.set_current_site(SITE)
    browser.click(SELECTORS["delete"], timeout=8000)

    return {
        "success": True,
        "message": "Deleted the Gmail email.",
        "site": SITE,
    }
