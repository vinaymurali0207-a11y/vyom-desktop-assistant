import asyncio
import os
import threading
import traceback


_LOOP_OWNERS = {}
_AUDIT_INSTALLED = False
_ORIGINAL_POLICY_NEW_EVENT_LOOP = None


def debug_runtime_enabled():
    return os.getenv("DEBUG_RUNTIME", "").lower() in ("1", "true", "yes")


def _format_stack(limit=12):
    stack = traceback.format_stack(limit=limit)
    return "".join(stack[:-2]).rstrip()


def _caller_owner():
    frames = traceback.extract_stack()

    for frame in reversed(frames[:-2]):
        filename = frame.filename.replace("\\", "/")

        if filename.endswith("/runtime_debug.py"):
            continue

        if "/asyncio/" in filename:
            continue

        return f"{frame.filename}:{frame.lineno} in {frame.name}"

    return "unknown"


def _loop_details(loop):
    if loop is None:
        return "none"

    owner = _LOOP_OWNERS.get(id(loop), "external/unknown")
    return (
        f"{type(loop).__name__}(id={id(loop)}, "
        f"running={loop.is_running()}, closed={loop.is_closed()}, "
        f"owner={owner})"
    )


def _running_loop():
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def register_loop_owner(loop, owner):
    if loop is not None:
        _LOOP_OWNERS[id(loop)] = owner


def install_asyncio_loop_audit():
    global _AUDIT_INSTALLED
    global _ORIGINAL_POLICY_NEW_EVENT_LOOP

    if _AUDIT_INSTALLED or not debug_runtime_enabled():
        return

    policy = asyncio.get_event_loop_policy()
    _ORIGINAL_POLICY_NEW_EVENT_LOOP = policy.new_event_loop

    def audited_new_event_loop():
        loop = _ORIGINAL_POLICY_NEW_EVENT_LOOP()
        owner = _caller_owner()
        register_loop_owner(loop, owner)
        print("\n[RuntimeDebug] asyncio event loop created")
        print(f"[RuntimeDebug] Thread: {threading.current_thread().name}")
        print(f"[RuntimeDebug] Loop: {_loop_details(loop)}")
        print("[RuntimeDebug] Creation stack:")
        print(_format_stack())
        return loop

    policy.new_event_loop = audited_new_event_loop
    _AUDIT_INSTALLED = True


def log_runtime_checkpoint(label, include_stack=False):
    if not debug_runtime_enabled():
        return

    loop = _running_loop()
    print(f"\n[RuntimeDebug] {label}")
    print(f"[RuntimeDebug] Thread: {threading.current_thread().name}")
    print(f"[RuntimeDebug] Current event loop: {_loop_details(loop)}")

    if include_stack:
        print("[RuntimeDebug] Call stack:")
        print(_format_stack())


def assert_synchronous_runtime(label):
    loop = _running_loop()

    if loop is None:
        return

    raise RuntimeError(
        "Vyom is configured for a synchronous runtime, but "
        f"{label} is running inside an active asyncio event loop: "
        f"{_loop_details(loop)}. Start Vyom from a normal synchronous Python "
        "process or migrate every runtime component to async together."
    )
