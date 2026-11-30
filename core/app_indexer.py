import os

# ---------------------------------------
# LOCATIONS TO INDEX
# ---------------------------------------

SEARCH_PATHS = [

    # Start Menu (All Users)
    os.path.expandvars(
        r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"
    ),

    # Start Menu (Current User)
    os.path.expandvars(
        r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"
    ),

    # Desktop
    os.path.expandvars(
        r"%USERPROFILE%\Desktop"
    ),

    # Public Desktop
    os.path.expandvars(
        r"%PUBLIC%\Desktop"
    ),

    # Local Programs
    os.path.expandvars(
        r"%LOCALAPPDATA%\Programs"
    ),

    # Program Files
    r"C:\Program Files",

    # Program Files x86
    r"C:\Program Files (x86)"

]

# ---------------------------------------
# BUILD APP INDEX
# ---------------------------------------

def build_index():

    apps = {}

    print("\nBuilding App Index...\n")

    for root in SEARCH_PATHS:

        if not os.path.exists(root):
            continue

        for folder, _, files in os.walk(root):

            for file in files:

                lower = file.lower()

                # -------------------------
                # SHORTCUT
                # -------------------------

                if lower.endswith(".lnk"):

                    name = os.path.splitext(file)[0].lower()

                    apps[name] = {

                        "type": "shortcut",

                        "path": os.path.join(folder, file)

                    }

                # -------------------------
                # EXECUTABLE
                # -------------------------

                elif lower.endswith(".exe"):

                    name = os.path.splitext(file)[0].lower()

                    apps[name] = {

                        "type": "exe",

                        "path": os.path.join(folder, file)

                    }

    print(f"Indexed {len(apps)} applications.\n")

    return apps


_APP_INDEX = None


def get_app_index(force_refresh=False):

    global _APP_INDEX

    if force_refresh or _APP_INDEX is None:
        _APP_INDEX = build_index()

    return _APP_INDEX
