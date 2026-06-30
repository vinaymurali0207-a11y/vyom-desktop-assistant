from core.llm_planner import create_plan
from core.action_executor import execute_plan

from commands.browser import handle_browser
from commands.windows import handle_windows
from commands.typing_cmd import handle_typing
from commands.clipboard import handle_clipboard
from commands.screenshot import handle_screenshot


# =========================================
# LOCAL COMMAND ROUTER
# =========================================

def handle_local_commands(text):

    plan = create_plan(text)

    print("\nPLAN:\n")
    print(plan)

    if plan.get("steps"):

        execute_plan(plan)

        return {
            "success": True,
            "reply": "Done."
        }

    handlers = [

        handle_browser,

        handle_windows,

        handle_typing,

        handle_clipboard,

        handle_screenshot

    ]

    for handler in handlers:

        try:

            result = handler(text)

            if result["success"]:

                return result

        except Exception as e:

            print(e)

    return {

        "success": False,

        "reply": ""

    }