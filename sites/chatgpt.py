from sites.chat_common import ChatSiteAdapter


SITE = "chatgpt"
URL = "https://chatgpt.com"
SELECTORS = {
    "new_chat": "a[href='/'], a[aria-label*='New chat'], button[aria-label*='New chat']",
    "prompt": "#prompt-textarea, textarea, [contenteditable='true']",
    "submit": "button[data-testid='send-button'], button[aria-label*='Send']",
    "response": "[data-message-author-role='assistant']",
}

adapter = ChatSiteAdapter(SITE, URL, SELECTORS)

open_site = adapter.open_site
new_chat = adapter.new_chat
type_prompt = adapter.type_prompt
submit_prompt = adapter.submit_prompt
read_latest_response = adapter.read_latest_response
continue_conversation = adapter.continue_conversation
ask = adapter.ask
