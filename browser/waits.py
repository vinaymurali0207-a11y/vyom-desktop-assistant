import time


DEFAULT_RETRIES = 3
DEFAULT_DELAY = 0.5


def retry_call(action, retries=DEFAULT_RETRIES, delay=DEFAULT_DELAY):
    """
    Retry a small browser/DOM action and return its result.
    """

    last_error = None

    for attempt in range(1, retries + 1):
        try:
            return action()
        except Exception as error:
            last_error = error

            if attempt < retries:
                time.sleep(delay * attempt)

    raise last_error


def safe_call(action, default=None, retries=DEFAULT_RETRIES, delay=DEFAULT_DELAY):
    """
    Retry an action and return a default value instead of raising.
    """

    try:
        return retry_call(action, retries=retries, delay=delay)
    except Exception as error:
        print(f"Browser wait failed: {error}")
        return default
