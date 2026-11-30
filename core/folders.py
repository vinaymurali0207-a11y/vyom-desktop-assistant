import ctypes
import os
import re
import uuid
from ctypes import wintypes
from pathlib import Path

USER = os.path.expanduser("~")

# Windows Known Folder GUIDs (FOLDERID_*)
_WINDOWS_KNOWN_FOLDERS = {
    "desktop": "{B4BFAB40-8ADB-43B6-B97F-8B76F4CB4DC8}",
    "documents": "{FDD39AD0-238F-46AF-AD4D-85EDF1489682}",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "pictures": "{33E281B5-39B2-4C03-9C79-A7ABBE55B37E}",
    "videos": "{18989B1D-99B5-455B-841C-AB7E4DE1DD15}",
    "music": "{4D2C4A86-6BD2-4EAF-9D31-D67DCB6F4D98}",
    "onedrive": "{82D1EA15-8CE4-4E96-894A-AD9855EE9DCF}",
    "contacts": "{679F85CB-0220-4381-9B38-081DB5E716BE}",
    "favorites": "{1777F761-68AD-4D8A-87BD-30B759FA33DD}",
    "saved games": "{4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4}",
    "searches": "{7D1D3A0D-047B-418D-8F49-693D67D38C1C}",
}

_WINDOWS_FOLDER_FALLBACKS = {
    "desktop": ("Desktop",),
    "documents": ("Documents",),
    "downloads": ("Downloads",),
    "pictures": ("Pictures", "OneDrive", "Pictures"),
    "videos": ("Videos",),
    "music": ("Music",),
    "onedrive": ("OneDrive",),
    "contacts": ("Contacts",),
    "favorites": ("Favorites",),
    "saved games": ("Saved Games",),
    "searches": ("Searches",),
}

_CUSTOM_FOLDERS = {
    "mystudies": r"D:\MyStudies",
    "installed softwares": r"D:\InstalledSofwares",
    "certifications": r"D:\Certifications",
    "code chef": r"D:\Code Chef",
    "phone link": r"D:\Phone Link",
    "user data": r"D:\User Data",
    "data": r"D:\data",
}

_SPECIAL_FOLDERS = {
    "this pc": "explorer",
    "file explorer": "explorer",
    "explorer": "explorer",
    "recycle bin": "shell:RecycleBinFolder",
}

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

_GUID = None


def _load_guid_type():

    global _GUID

    if _GUID is not None:
        return _GUID

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", wintypes.BYTE * 8),
        ]

    _GUID = GUID
    return _GUID


def _get_known_folder_path(folder_guid):

    if os.name != "nt":
        return None

    try:
        guid = _load_guid_type()()
        guid_bytes = uuid.UUID(folder_guid).bytes_le
        ctypes.memmove(ctypes.byref(guid), guid_bytes, len(guid_bytes))

        path_ptr = ctypes.c_wchar_p()
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(guid),
            0,
            None,
            ctypes.byref(path_ptr),
        )

        if result != 0:
            return None

        try:
            return path_ptr.value
        finally:
            ctypes.windll.ole32.CoTaskMemFree(path_ptr)

    except (AttributeError, OSError, ValueError):
        return None


def _resolve_windows_folder(name):

    lowered = name.lower().strip()

    if lowered in _WINDOWS_KNOWN_FOLDERS:
        known_path = _get_known_folder_path(_WINDOWS_KNOWN_FOLDERS[lowered])

        if known_path and os.path.isdir(known_path):
            return known_path

        for part in _WINDOWS_FOLDER_FALLBACKS.get(lowered, ()):
            candidate = Path(USER).joinpath(*part.split("/"))

            if candidate.is_dir():
                return str(candidate)

    return None


def _build_folders_registry():

    folders = {}

    for name in _WINDOWS_KNOWN_FOLDERS:
        resolved = _resolve_windows_folder(name)

        if resolved:
            folders[name] = resolved

    folders.update(_CUSTOM_FOLDERS)
    folders.update(_SPECIAL_FOLDERS)
    return folders


FOLDERS = _build_folders_registry()

SEARCH_ROOTS = [
    name
    for name in (
        "desktop",
        "documents",
        "downloads",
        "pictures",
        "videos",
        "music",
        "onedrive",
        "mystudies",
        "certifications",
    )
    if name in FOLDERS and FOLDERS[name] not in ("explorer",)
    and not str(FOLDERS[name]).startswith("shell:")
]


def is_special_folder(value):

    folder = FOLDERS.get(str(value).lower().strip(), "")
    return folder == "explorer" or str(folder).startswith("shell:")


def is_filesystem_folder(value):

    folder = FOLDERS.get(str(value).lower().strip(), "")

    return (
        isinstance(folder, str)
        and folder
        and folder != "explorer"
        and not folder.startswith("shell:")
    )


def folder_path(name):

    if not isinstance(name, str):
        return ""

    folder = FOLDERS.get(name.lower().strip(), "")

    if is_filesystem_folder(name):
        return folder

    return ""


def normalize_filename(name, default_extension=".txt"):

    if not isinstance(name, str) or not name.strip():
        raise ValueError("A file name is required.")

    cleaned = name.strip().strip("\"'")
    cleaned = cleaned.replace("\\", "/").split("/")[-1].strip()

    if not cleaned or cleaned in (".", ".."):
        raise ValueError("A valid file name is required.")

    if _INVALID_FILENAME_CHARS.search(cleaned):
        raise ValueError(f"Invalid file name: {cleaned}")

    if cleaned.endswith("."):
        raise ValueError(f"Invalid file name: {cleaned}")

    if Path(cleaned).suffix:
        return cleaned

    return cleaned + default_extension


def to_extended_path(path):

    path = Path(path)

    if os.name != "nt":
        return path

    resolved = str(path.resolve())

    if resolved.startswith("\\\\?\\"):
        return Path(resolved)

    if len(resolved) >= 240:
        if resolved.startswith("\\\\"):
            return Path("\\\\?\\UNC\\" + resolved[2:])
        return Path("\\\\?\\" + resolved)

    return path


def resolve_path(value):

    if isinstance(value, Path):
        return to_extended_path(value.expanduser())

    if not isinstance(value, str) or not value.strip():
        raise ValueError("A file or folder path is required.")

    value = os.path.expandvars(value.strip().strip("\"'"))
    path = Path(value).expanduser()

    if path.is_absolute():
        return to_extended_path(path)

    parts = path.parts
    folder_name = parts[0].lower()

    if folder_name in FOLDERS:
        folder = FOLDERS[folder_name]

        if folder == "explorer" or str(folder).startswith("shell:"):
            raise ValueError(f"'{parts[0]}' is not a filesystem path.")

        return to_extended_path(
            Path(folder).expanduser().joinpath(*parts[1:])
        )

    return to_extended_path(path.resolve())


def search_roots():

    roots = []

    for name in SEARCH_ROOTS:
        root = folder_path(name)

        if root and os.path.isdir(root):
            roots.append(Path(root))

    return roots
