import time

from runtime_debug import (
    log_runtime_checkpoint,
)


class BrowserActionLogger:

    def log(
        self,
        browser="",
        site="",
        url="",
        action="",
        selector="",
        elapsed=0,
        error="",
    ):
        parts = [
            f"Current Browser: {browser or 'unknown'}",
            f"Current Website: {site or 'unknown'}",
            f"Current URL: {url or 'unknown'}",
            f"Current Action: {action or 'unknown'}",
        ]

        if selector:
            parts.append(f"Selector Used: {selector}")

        parts.append(f"Execution Time: {elapsed:.2f}s")

        if error:
            parts.append(f"Errors: {error}")

        print(" | ".join(parts))


logger = BrowserActionLogger()


def run_logged(controller, action, callback, selector="", site=""):
    log_runtime_checkpoint(f"Entering browser action: {action}", include_stack=True)

    start = time.perf_counter()
    error = ""

    try:
        return callback()
    except Exception as exc:
        error = str(exc)
        raise
    finally:
        elapsed = time.perf_counter() - start
        url = ""

        try:
            url = controller.peek_current_url()
        except Exception:
            url = ""

        logger.log(
            browser=getattr(controller, "current_browser", ""),
            site=site,
            url=url,
            action=action,
            selector=selector,
            elapsed=elapsed,
            error=error,
        )
