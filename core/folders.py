import os

USER = os.path.expanduser("~")

FOLDERS = {

    # =====================================
    # WINDOWS USER FOLDERS
    # =====================================

    "desktop": os.path.join(USER, "Desktop"),

    "downloads": os.path.join(USER, "Downloads"),

    "documents": os.path.join(USER, "Documents"),

    "pictures": os.path.join(USER, "OneDrive", "Pictures"),

    "videos": os.path.join(USER, "Videos"),

    "music": os.path.join(USER, "Music"),

    "onedrive": os.path.join(USER, "OneDrive"),

    "contacts": os.path.join(USER, "Contacts"),

    "favorites": os.path.join(USER, "Favorites"),

    "saved games": os.path.join(USER, "Saved Games"),

    "searches": os.path.join(USER, "Searches"),

    # =====================================
    # YOUR D DRIVE
    # =====================================

    "mystudies": r"D:\MyStudies",

    "installed softwares": r"D:\InstalledSofwares",

    "certifications": r"D:\Certifications",

    "code chef": r"D:\Code Chef",

    "phone link": r"D:\Phone Link",

    "user data": r"D:\User Data",

    "data": r"D:\data",

    # =====================================
    # SPECIAL WINDOWS LOCATIONS
    # =====================================

    "this pc": "explorer",

    "file explorer": "explorer",

    "explorer": "explorer",

    "recycle bin": "shell:RecycleBinFolder"
}