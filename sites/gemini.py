from sites.chat_common import ChatSiteAdapter


SITE = "gemini"
URL = "https://gemini.google.com/app"
SELECTORS = {
    "new_chat": "button[aria-label*='New chat'], a[href*='/app']",
    "prompt": "rich-textarea div[contenteditable='true'], textarea",
    "submit": "button[aria-label*='Send'], button[aria-label*='Submit']",
    "response": "message-content, .model-response-text",
}

adapter = ChatSiteAdapter(SITE, URL, SELECTORS)

open_site = adapter.open_site
new_chat = adapter.new_chat
type_prompt = adapter.type_prompt
submit_prompt = adapter.submit_prompt
read_latest_response = adapter.read_latest_response
continue_conversation = adapter.continue_conversation
ask = adapter.ask
