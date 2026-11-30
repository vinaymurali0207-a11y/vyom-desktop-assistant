import asyncio
from core.llm_planner import create_plan
from core.action_executor import execute_plan
from memory import recall, remember


# =========================================
# DESTRUCTIVE INTENTS
# =========================================

_DESTRUCTIVE_INTENTS = {
    "delete",
    "delete_file",
    "delete_folder",
    "empty_recycle_bin",
    "shutdown_pc",
    "restart_pc",
    "sign_out",
    "format",
}

# Words that mean "yes" in a confirmation dialog.
_YES_WORDS = {"yes", "yeah", "yep", "sure", "ok", "okay", "proceed", "confirm", "do it"}

# Words that mean "no" / cancel.
_NO_WORDS = {"no", "nope", "cancel", "stop", "abort", "don't", "dont", "never mind", "nevermind"}


# =========================================
# HELPERS
# =========================================

def _has_destructive_step(plan):
    """Return True if any step in the plan requires confirmation."""
    for step in plan.get("steps", []):
        if step.get("intent", "") in _DESTRUCTIVE_INTENTS:
            return True
    return False


def _is_clarification_result(result):
    return result.get("status") == "CLARIFICATION"


def _normalize(text):
    return " ".join(str(text or "").lower().strip().split()).strip(" .!?,;")


def _is_explicit_open_chrome_plan(plan):
    steps = plan.get("steps", [])
    if len(steps) != 1 or not isinstance(steps[0], dict):
        return False

    step = steps[0]
    intent = step.get("intent")
    value = _normalize(step.get("value", ""))
    chrome_names = {"chrome", "google chrome", "googlechrome"}
    return (
        intent == "open" and value in chrome_names
    ) or (
        intent == "open_browser" and (not value or value in chrome_names)
    )


# =========================================
# LOCAL COMMAND ROUTER
# =========================================

def handle_local_commands(text):
    """
    Route a user utterance through the planner/executor pipeline.

    State machine
    -------------
    1. If ``pending_conf_query`` is set we are waiting for a confirmation
       response (Yes / No) to a destructive action.
    2. If ``pending_query`` is set we are waiting for a clarification answer
       (e.g. "Which file?").
    3. Otherwise plan the utterance fresh.

    After planning:
    * If the plan contains a clarification step, store the query and return
      the question.
    * If the plan contains a destructive step and is not yet confirmed, store
      the query and ask "Are you sure?".
    * Otherwise execute the plan normally.
    """

    normalized = _normalize(text)

    # ----------------------------------------------------------
    # STATE 1: Awaiting confirmation for a destructive action
    # ----------------------------------------------------------
    pending_conf_query = recall("pending_conf_query")
    if pending_conf_query:
        if normalized in _YES_WORDS:
            # User confirmed — mark and re-execute original query.
            remember("pending_conf_query", "")
            remember("action_confirmed", True)
            result = handle_local_commands(pending_conf_query)
            remember("action_confirmed", False)
            return result
        else:
            # User declined or said something else — cancel.
            remember("pending_conf_query", "")
            remember("action_confirmed", False)
            return {
                "success": True,
                "message": "Action cancelled.",
            }

    # ----------------------------------------------------------
    # STATE 2: Awaiting clarification answer
    # ----------------------------------------------------------
    pending_query = recall("pending_query")
    if pending_query:
        if normalized in _NO_WORDS or normalized == "cancel":
            remember("pending_query", "")
            return {
                "success": True,
                "message": "Action cancelled.",
            }

        # Combine the original intent with the user's answer and retry.
        combined = f"{pending_query} {text}"
        remember("pending_query", "")
        return handle_local_commands(combined)

    # ----------------------------------------------------------
    # STATE 3: Fresh utterance — plan it
    # ----------------------------------------------------------
    plan = create_plan(text)

    print("\nPLAN:\n")
    print(plan)

    if not plan.get("steps"):
        return {
            "success": False,
            "message": "",
        }

    # Check for a clarification step (planner detected missing info).
    steps = plan.get("steps", [])
    if steps and steps[0].get("intent") == "clarification":
        question = str(steps[0].get("value", "Could you clarify?"))
        # Store the original query so the next turn can combine them.
        remember("pending_query", text)
        return {
            "success": False,
            "status": "CLARIFICATION",
            "message": question,
        }

    # Check for destructive steps — ask for confirmation unless already granted.
    action_confirmed = recall("action_confirmed")
    if _has_destructive_step(plan) and not action_confirmed:
        remember("pending_conf_query", text)
        return {
            "success": False,
            "status": "CONFIRMATION",
            "message": "Are you sure? This action cannot be undone.",
        }

    return execute_plan(plan)


async def handle_local_commands_async(text):
    """
    Async version of handle_local_commands.
    
    This function wraps the synchronous router logic but uses async
    for the planner (Gemini API calls). The executor remains synchronous and
    normally runs via asyncio.to_thread. Explicit Open Chrome stays on the
    control thread for Win32 activation.
    """
    normalized = _normalize(text)

    # ----------------------------------------------------------
    # STATE 1: Awaiting confirmation for a destructive action
    # ----------------------------------------------------------
    pending_conf_query = recall("pending_conf_query")
    if pending_conf_query:
        if normalized in _YES_WORDS:
            # User confirmed — mark and re-execute original query.
            remember("pending_conf_query", "")
            remember("action_confirmed", True)
            result = await handle_local_commands_async(pending_conf_query)
            remember("action_confirmed", False)
            return result
        else:
            # User declined or said something else — cancel.
            remember("pending_conf_query", "")
            remember("action_confirmed", False)
            return {
                "success": True,
                "message": "Action cancelled.",
            }

    # ----------------------------------------------------------
    # STATE 2: Awaiting clarification answer
    # ----------------------------------------------------------
    pending_query = recall("pending_query")
    if pending_query:
        if normalized in _NO_WORDS or normalized == "cancel":
            remember("pending_query", "")
            return {
                "success": True,
                "message": "Action cancelled.",
            }

        # Combine the original intent with the user's answer and retry.
        combined = f"{pending_query} {text}"
        remember("pending_query", "")
        return await handle_local_commands_async(combined)

    # ----------------------------------------------------------
    # STATE 3: Fresh utterance — plan it (async)
    # ----------------------------------------------------------
    plan = await create_plan(text)

    print("\nPLAN:\n")
    print(plan)

    if not plan.get("steps"):
        return {
            "success": False,
            "message": "",
        }

    # Check for a clarification step (planner detected missing info).
    steps = plan.get("steps", [])
    if steps and steps[0].get("intent") == "clarification":
        question = str(steps[0].get("value", "Could you clarify?"))
        # Store the original query so the next turn can combine them.
        remember("pending_query", text)
        return {
            "success": False,
            "status": "CLARIFICATION",
            "message": question,
        }

    # Check for destructive steps — ask for confirmation unless already granted.
    action_confirmed = recall("action_confirmed")
    if _has_destructive_step(plan) and not action_confirmed:
        remember("pending_conf_query", text)
        return {
            "success": False,
            "status": "CONFIRMATION",
            "message": "Are you sure? This action cannot be undone.",
        }

    # Open Chrome owns a synchronous Win32 foreground phase. Keep that action
    # on this control thread; the sync browser proxy dispatches async work to
    # BrowserManager's dedicated runtime only after activation succeeds.
    if _is_explicit_open_chrome_plan(plan):
        return execute_plan(plan)

    # Execute other plans on a worker because the executor is synchronous.
    return await asyncio.to_thread(execute_plan, plan)
