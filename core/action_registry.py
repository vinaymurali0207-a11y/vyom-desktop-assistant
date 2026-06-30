ACTIONS = {}


def register(name):

    def decorator(func):

        ACTIONS[name] = func

        return func

    return decorator


def execute(intent, value):

    action = ACTIONS.get(intent)

    if action:

        return action(value)

    print(f"No handler registered for '{intent}'")