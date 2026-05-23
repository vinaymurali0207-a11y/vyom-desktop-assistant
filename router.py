from commands.clipboard import (
    handle_clipboard
)

from commands.browser import (
    handle_browser
)

from commands.windows import (
    handle_windows
)

from commands.typing_cmd import (
    handle_typing
)

from commands.screenshot import (
    handle_screenshot
)

# =========================================
# LOCAL COMMAND ROUTER
# =========================================

def handle_local_commands(text):

    handlers = [

        handle_clipboard,
        handle_browser,
        handle_windows,
        handle_typing,
        handle_screenshot

    ]

    for handler in handlers:

        result = handler(text)

        if result["success"]:

            return result

    return {
        "success": False,
        "reply": ""
    }