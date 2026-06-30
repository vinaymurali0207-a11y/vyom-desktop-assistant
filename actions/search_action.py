from core.action_registry import register

from actions.browser import search_google


@register("search")
def search_action(value):

    print(f"Searching {value}")

    search_google(value)