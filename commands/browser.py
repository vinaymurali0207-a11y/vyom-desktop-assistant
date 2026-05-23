import webbrowser
import os

# =========================================
# APP REGISTRY
# =========================================

apps = {

    "chrome":
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",

    "vscode":
    r"C:\Users\Admin1\AppData\Local\Programs\Microsoft VS Code\Code.exe",

    "notepad":
    "notepad.exe",

    "calculator":
    "calc.exe"

}

# =========================================
# BROWSER COMMANDS
# =========================================

def handle_browser(text):

    text = text.lower().strip()

    # =====================================
    # OPEN APP
    # =====================================

    if text.startswith("open "):

        app_name = text.replace(
            "open ",
            ""
        ).strip()

        # =================================
        # OPEN YOUTUBE
        # =================================

        if app_name == "youtube":

            webbrowser.open(
                "https://www.youtube.com"
            )

            return {
                "success": True,
                "reply": "Opening YouTube."
            }

        # =================================
        # OPEN GOOGLE
        # =================================

        if app_name == "google":

            webbrowser.open(
                "https://www.google.com"
            )

            return {
                "success": True,
                "reply": "Opening Google."
            }

        # =================================
        # LOCAL APPS
        # =================================

        for app in apps:

            if app == app_name:

                try:

                    os.startfile(
                        apps[app]
                    )

                    return {
                        "success": True,
                        "reply": f"Opening {app}."
                    }

                except Exception as e:

                    print(e)

                    return {
                        "success": True,
                        "reply": "Failed to open app."
                    }

    # =====================================
    # SEARCH GOOGLE
    # =====================================

    if text.startswith("search "):

        query = text.replace(
            "search ",
            ""
        ).strip()

        webbrowser.open(
            f"https://www.google.com/search?q={query}"
        )

        return {
            "success": True,
            "reply": f"Searching {query}"
        }

    # =====================================
    # NO MATCH
    # =====================================

    return {
        "success": False,
        "reply": ""
    }