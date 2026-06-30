import os
import shutil
import subprocess
from rapidfuzz import process

from actions.browser import open_url
from core.app_indexer import APP_INDEX
from core.app_aliases import ALIASES
from core.websites import WEBSITES
from core.folders import FOLDERS


# ------------------------------------
# SEARCH PATHS
# ------------------------------------

SEARCH_PATHS = [

    r"C:\Program Files",

    r"C:\Program Files (x86)",

    os.path.expandvars(r"%LOCALAPPDATA%\Programs")

]


# ------------------------------------
# FIND EXE
# ------------------------------------

def find_exe(name):

    name = name.lower().replace(" ", "")

    # Search PATH first

    for cmd in [

        name,

        name + ".exe"

    ]:

        exe = shutil.which(cmd)

        if exe:

            return exe

    # Search Program Files

    for root in SEARCH_PATHS:

        if not os.path.exists(root):

            continue

        for folder, _, files in os.walk(root):

            for file in files:

                filename = file.lower().replace(" ", "")

                if (

                    filename.endswith(".exe")

                    and

                    name in filename

                ):

                    return os.path.join(

                        folder,

                        file

                    )

    return None


# ------------------------------------
# FIND SHORTCUT
# ------------------------------------

def find_shortcut(name):

    name = (
        name.lower()
        .replace(".", "")
        .replace(",", "")
        .strip()
    )

    # ----------------------------
    # ALIASES
    # ----------------------------

    if name in ALIASES:
        name = ALIASES[name]

    # ----------------------------
    # EXACT MATCH
    # ----------------------------

    if name in APP_INDEX:

        print(f"Exact match: {name}")

        return APP_INDEX[name]

    # ----------------------------
    # FUZZY MATCH
    # ----------------------------

    result = process.extractOne(

        name,

        APP_INDEX.keys(),

        score_cutoff=90

    )

    if result:

        app = result[0]

        print(f"Fuzzy match: {app}")

        return APP_INDEX[app]

    return None


# ------------------------------------
# OPEN APP / WEBSITE / FOLDER
# ------------------------------------

def open_app(name):

    name = (
        name.lower()
        .replace(".", "")
        .replace(",", "")
        .strip()
    )

    print(f"\nOpening app: {name}")

    # ------------------------------------
    # ALIASES
    # ------------------------------------

    if name in ALIASES:
        name = ALIASES[name]

    # ------------------------------------
    # FOLDERS (CHECK FIRST)
    # ------------------------------------

    if name in FOLDERS:

        folder = FOLDERS[name]

        if folder == "explorer":

            os.startfile("explorer")

            return True

        if isinstance(folder, str) and folder.startswith("shell:"):

            os.startfile(folder)

            return True

        if os.path.exists(folder):

            print(f"Opening folder: {folder}")

            os.startfile(folder)

            return True

    # ------------------------------------
    # START MENU SHORTCUT
    # ------------------------------------

    app = find_shortcut(name)

    if app:

        print(f"Launching {app['type']}")
        print(app["path"])

        try:

            os.startfile(app["path"])

            return True

        except Exception as e:

            print(e)

    # ------------------------------------
    # EXECUTABLE
    # ------------------------------------

    exe = find_exe(name)

    if exe:

        print(f"Found executable:\n{exe}")

        subprocess.Popen(exe)

        return True

    # ------------------------------------
    # WEBSITE
    # ------------------------------------

    website = None

    if name in WEBSITES:

        website = WEBSITES[name]

    else:

        for key, url in WEBSITES.items():

            if name == key or name in key or key in name:

                website = url

                break

    if website:

        print(f"Opening website:\n{website}")

        open_url(

            website,

            name

        )

        return True

    # ------------------------------------
    # GOOGLE SEARCH
    # ------------------------------------

    print("Application not found.")
    print("Opening Google Search...")

    open_url(

        f"https://www.google.com/search?q={name}",

        "google"

    )

    return False