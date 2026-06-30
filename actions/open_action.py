from core.action_registry import register
from core.app_manager import open_app


@register("open")
def open_action(value):

    print(f"Opening {value}")

    return open_app(value)