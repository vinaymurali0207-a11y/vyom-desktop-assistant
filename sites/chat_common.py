from browser.v3.sync_proxy import browser_proxy as browser
from memory import remember


class ChatSiteAdapter:

    def __init__(self, site, url, selectors):
        self.site = site
        self.url = url
        self.selectors = selectors

    def open_site(self):
        browser.set_current_site(self.site)
        browser.open_url(self.url)
        remember("last_chat_site", self.site)

        return {
            "success": True,
            "message": f"Opened {self.site.title()}.",
            "site": self.site,
        }

    def new_chat(self):
        browser.set_current_site(self.site)
        selector = self.selectors.get("new_chat")

        if selector:
            browser.click(selector, timeout=8000)
        else:
            browser.open_url(self.url)

        remember("last_chat_site", self.site)

        return {
            "success": True,
            "message": f"Started a new {self.site.title()} chat.",
            "site": self.site,
        }

    def type_prompt(self, prompt):
        browser.set_current_site(self.site)
        selector = self.selectors["prompt"]
        browser.click(selector, timeout=15000)
        browser.fill(selector, "")
        browser.type(selector, prompt)
        remember("last_search", prompt)
        remember("last_chat_site", self.site)

        return {
            "success": True,
            "message": f"Typed prompt in {self.site.title()}.",
            "query": prompt,
            "site": self.site,
        }

    def submit_prompt(self):
        browser.set_current_site(self.site)
        submit = self.selectors.get("submit")

        if submit:
            try:
                browser.click(submit, timeout=5000)
            except Exception as error:
                print(f"{self.site.title()} submit button click failed: {error}")
                browser.press("Enter")
        else:
            browser.press("Enter")

        remember("last_chat_site", self.site)

        return {
            "success": True,
            "message": f"Submitted prompt to {self.site.title()}.",
            "site": self.site,
        }

    def ask(self, prompt):
        if not isinstance(prompt, str) or not prompt.strip():
            return {
                "success": False,
                "message": f"A {self.site.title()} prompt is required.",
            }

        self.open_site()
        self.type_prompt(prompt)
        return self.submit_prompt()

    def continue_conversation(self, prompt):
        if not isinstance(prompt, str) or not prompt.strip():
            return {
                "success": False,
                "message": f"A {self.site.title()} prompt is required.",
            }

        self.type_prompt(prompt)
        return self.submit_prompt()

    def read_latest_response(self):
        browser.set_current_site(self.site)
        selector = self.selectors["response"]

        try:
            responses = browser.find_all(selector)
            count = responses.count()
            text = responses.nth(count - 1).inner_text() if count else ""
        except Exception as error:
            print(f"{self.site.title()} response read failed: {error}")
            text = ""

        return {
            "success": bool(text),
            "message": text or f"No {self.site.title()} response was found.",
            "response": text,
            "site": self.site,
        }
