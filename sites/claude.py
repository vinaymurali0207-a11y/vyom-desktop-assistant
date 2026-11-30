from sites.chat_common import ChatSiteAdapter


SITE = "claude"
URL = "https://claude.ai/new"
SELECTORS = {
    "new_chat": "a[href='/new'], a[aria-label*='New chat'], button[aria-label*='New chat']",
    "prompt": "div[contenteditable='true'], textarea",
    "submit": "button[aria-label*='Send'], button[aria-label*='Submit']",
    "response": "[data-testid*='message'], div.font-claude-message",
}

adapter = ChatSiteAdapter(SITE, URL, SELECTORS)

open_site = adapter.open_site
new_chat = adapter.new_chat
type_prompt = adapter.type_prompt
submit_prompt = adapter.submit_prompt
read_latest_response = adapter.read_latest_response
continue_conversation = adapter.continue_conversation
ask = adapter.ask
