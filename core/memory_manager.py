from memory import session_memory

# =========================================
# MEMORY MANAGER
# =========================================

class MemoryManager:

    def update(self, entities):

        if entities.get("person"):
            session_memory["last_person"] = entities["person"]

        if entities.get("topic"):
            session_memory["last_topic"] = entities["topic"]

        if entities.get("app"):
            session_memory["last_app"] = entities["app"]

    def get(self):
        return session_memory

    def clear(self):

        session_memory["last_person"] = ""
        session_memory["last_topic"] = ""
        session_memory["last_app"] = ""
        session_memory["last_search"] = ""

    # =========================================
    # Resolve Memory
    # =========================================

    def resolve(self, text):

        if session_memory["last_person"]:

            person = session_memory["last_person"]

            replacements = {
                " his ": f" {person} ",
                " him ": f" {person} ",
                " he ": f" {person} ",
                " her ": f" {person} ",
                " she ": f" {person} ",
                " their ": f" {person} ",
                " them ": f" {person} ",
            }

            temp = " " + text.lower() + " "

            for old, new in replacements.items():
                temp = temp.replace(old, new)

            text = temp.strip()

        return text


manager = MemoryManager()