import os
import shutil
import subprocess

from actions.browser import open_url
from core.app_indexer import get_app_index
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
    for cmd in [name, name + ".exe"]:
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
                if filename.endswith(".exe") and name in filename:
                    return os.path.join(folder, file)

    return None


# ------------------------------------
# APP MATCHING & RESOLUTION
# ------------------------------------

STOP_WORDS = {"app", "application", "tool", "program", "software", "open", "launch", "run", "the", "a", "an"}
BRAND_PREFIXES = {"google", "microsoft", "windows", "adobe", "apple", "mozilla"}


def _normalize_app_name(name):
    return (
        str(name or "")
        .lower()
        .replace(".", "")
        .replace(",", "")
        .strip()
    )


def _strip_brand_prefix(name):
    words = name.split()
    if len(words) > 1 and words[0] in BRAND_PREFIXES:
        return " ".join(words[1:])
    return name


def resolve_app_match(name, app_index=None):
    if app_index is None:
        app_index = get_app_index()
    if not app_index:
        return None, "", "NO_MATCH"

    raw_name = _normalize_app_name(name)
    resolved_name = ALIASES.get(raw_name, raw_name)

    # 1. EXACT MATCH
    if resolved_name in app_index:
        return app_index[resolved_name], resolved_name.title(), "EXACT"

    stripped_query = _strip_brand_prefix(resolved_name)
    if stripped_query != resolved_name:
        if stripped_query in app_index:
            return app_index[stripped_query], stripped_query.title(), "EXACT"
        if ALIASES.get(stripped_query) in app_index:
            alias_key = ALIASES[stripped_query]
            return app_index[alias_key], alias_key.title(), "EXACT"

    for app_key, app_val in app_index.items():
        if _strip_brand_prefix(app_key) == resolved_name or _strip_brand_prefix(app_key) == stripped_query:
            return app_val, app_key.title(), "EXACT"

    # 2. FUZZY / WORD MATCH AUDIT
    Q_tokens = resolved_name.split()
    sig_Q = [w for w in Q_tokens if w not in STOP_WORDS]
    leading_q = sig_Q[0] if sig_Q else (Q_tokens[0] if Q_tokens else "")

    best_cand_key = None
    best_cand_app = None
    best_score = 0.0
    is_partial_extra_keywords = False
    is_most_sig_failed = False
    is_leading_ignored = False

    for cand_key, cand_app in app_index.items():
        C_tokens = cand_key.split()
        sig_C = [w for w in C_tokens if w not in STOP_WORDS]

        matched_sig = set(sig_Q) & set(sig_C)
        unmatched_Q_sig = [w for w in sig_Q if w not in matched_sig]

        if not matched_sig:
            continue

        coverage_Q = len(matched_sig) / len(sig_Q) if sig_Q else 0.0
        coverage_C = len(matched_sig) / len(sig_C) if sig_C else 0.0
        base_score = 0.5 * coverage_Q + 0.5 * coverage_C

        cand_most_failed = (len(sig_Q) >= 2 and len(matched_sig) <= len(sig_Q) / 2)
        cand_extra_unmatched = (len(unmatched_Q_sig) > 0)
        cand_leading_ignored = bool(leading_q and leading_q not in C_tokens and leading_q not in sig_C)

        score = base_score
        if cand_most_failed:
            score *= 0.2
        if cand_extra_unmatched:
            score *= 0.5
        if cand_leading_ignored:
            score *= 0.3

        if score > best_score:
            best_score = score
            best_cand_key = cand_key
            best_cand_app = cand_app
            is_partial_extra_keywords = cand_extra_unmatched
            is_most_sig_failed = cand_most_failed
            is_leading_ignored = cand_leading_ignored

    if best_cand_key and best_score > 0.0:
        display_name = best_cand_key.title()
        if best_score >= 0.75 and not (is_partial_extra_keywords or is_most_sig_failed or is_leading_ignored):
            return best_cand_app, display_name, "HIGH_CONFIDENCE"
        if is_partial_extra_keywords or (best_score > 0.1 and not is_most_sig_failed):
            return None, display_name, "LOW_CONFIDENCE"

    return None, "", "NO_MATCH"


# ------------------------------------
# OPEN APP / WEBSITE / FOLDER
# ------------------------------------

def open_app(name):
    if not isinstance(name, str) or not name.strip():
        return {
            "success": False,
            "message": "An application, website, or folder name is required.",
        }

    requested_name = name.strip()
    requested_path = os.path.abspath(
        os.path.expandvars(
            os.path.expanduser(requested_name)
        )
    )
    name = _normalize_app_name(name)

    print(f"\nOpening app: {name}")

    if name in ALIASES:
        name = ALIASES[name]

    # 1. FOLDERS (CHECK FIRST)
    if name in FOLDERS:
        folder = FOLDERS[name]
        try:
            if folder == "explorer":
                os.startfile("explorer")
                return {"success": True, "message": f"Opened {requested_name}."}
            if isinstance(folder, str) and folder.startswith("shell:"):
                os.startfile(folder)
                return {"success": True, "message": f"Opened {requested_name}."}
            if os.path.exists(folder):
                print(f"Opening folder: {folder}")
                os.startfile(folder)
                return {"success": True, "message": f"Opened {requested_name}."}
        except OSError as error:
            print(f"Open Error: {error}")
            return {"success": False, "message": f"Could not open {requested_name}: {error}"}

    if os.path.exists(requested_path):
        try:
            os.startfile(requested_path)
            return {"success": True, "message": f"Opened {requested_name}."}
        except OSError as error:
            return {"success": False, "message": f"Could not open {requested_name}: {error}"}

    # 2. START MENU SHORTCUT & MATCHING AUDIT
    app, cand_name, match_status = resolve_app_match(name)

    if match_status in ("EXACT", "HIGH_CONFIDENCE") and app:
        print(f"Launching {app['type']}")
        print(app["path"])
        try:
            os.startfile(app["path"])
            return {"success": True, "message": f"Opened {requested_name}."}
        except Exception as e:
            print(f"Open Error: {e}")
            return {"success": False, "message": f"Could not open {requested_name}: {e}"}

    elif match_status == "LOW_CONFIDENCE" and cand_name:
        return {
            "success": False,
            "status": "CLARIFICATION",
            "message": f"Did you mean {cand_name}?",
        }

    # 3. EXECUTABLE
    exe = find_exe(name)
    if exe:
        print(f"Found executable:\n{exe}")
        try:
            subprocess.Popen(exe)
            return {"success": True, "message": f"Opened {requested_name}."}
        except OSError as error:
            print(f"Open Error: {error}")
            return {"success": False, "message": f"Could not open {requested_name}: {error}"}

    # 4. WEBSITE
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
        opened = open_url(website, name)
        if opened:
            return {"success": True, "message": f"Opened {requested_name}."}
        return {"success": False, "message": f"Could not open {requested_name} in the browser."}

    # 5. GOOGLE SEARCH
    print("Application not found.")
    print("Opening Google Search...")
    opened = open_url(f"https://www.google.com/search?q={name}", "google")
    message = f"Could not find {requested_name}."
    if opened:
        message += " Opened a Google search instead."
    return {"success": False, "message": message}
