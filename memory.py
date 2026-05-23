from config import MAX_HISTORY

# =========================================
# CONVERSATION MEMORY
# =========================================

conversation_history = []

# =========================================
# ADD MESSAGE
# =========================================

def add_message(role, text):

    global conversation_history

    conversation_history.append(
        f"{role}: {text}"
    )

    # =====================================
    # KEEP ONLY RECENT MSGS
    # =====================================

    conversation_history = conversation_history[
        -MAX_HISTORY:
    ]

# =========================================
# GET MEMORY CONTEXT
# =========================================

def get_memory_context():

    return "\n".join(
        conversation_history
    )