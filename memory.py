# =========================================
# SESSION MEMORY
# =========================================

session_memory = {

    # -------------------------
    # Browser
    # -------------------------

    "last_search": "",
    "last_url": "",
    "last_page_title": "",
    "current_url": "",
    "current_page_title": "",
    "current_browser": "",
    "current_tab": "",
    "current_site": "",

    # -------------------------
    # Desktop
    # -------------------------

    "last_app": "",
    "current_app": "",
    "current_window": "",
    "current_folder": "",

    # -------------------------
    # Conversation
    # -------------------------

    "last_person": "",
    "last_topic": "",
    "last_command": "",

    # -------------------------
    # Files
    # -------------------------

    "last_file": "",
    "last_created_file": "",
    "last_created_folder": "",

    # -------------------------
    # Media
    # -------------------------

    "current_song": "",
    "current_video": "",
    "last_song": "",
    "last_video": "",
    "last_chat_site": "",
    "last_repository": "",

    # -------------------------
    # Conversational Intelligence
    # -------------------------

    "pending_query": "",
    "pending_conf_query": "",
    "action_confirmed": False,
}


# =========================================
# REMEMBER
# =========================================

def remember(key, value):
    """
    Save a value in session memory.
    """

    if key in session_memory:
        session_memory[key] = value


# =========================================
# RECALL
# =========================================

def recall(key):
    """
    Retrieve a value from session memory.
    """

    return session_memory.get(key, "")


# =========================================
# CLEAR MEMORY
# =========================================

def clear_memory():
    """
    Reset all session memory.
    """

    for key in session_memory:
        session_memory[key] = ""


# =========================================
# GET FULL MEMORY
# =========================================

def get_memory():
    """
    Return the complete session memory.
    """

    return session_memory


# =========================================
# UPDATE MULTIPLE VALUES
# =========================================

def update_memory(**kwargs):
    """
    Update multiple memory values at once.
    Example:
        update_memory(
            current_app="youtube",
            last_search="Interstellar"
        )
    """

    for key, value in kwargs.items():
        if key in session_memory:
            session_memory[key] = value


# =========================================
# CHECK MEMORY
# =========================================

def has_memory(key):
    """
    Returns True if a memory value exists.
    """

    return bool(session_memory.get(key))
