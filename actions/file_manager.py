import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from core.folders import (
    FOLDERS,
    normalize_filename,
    resolve_path,
    search_roots,
    to_extended_path,
)

_INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
}

_SPECIAL_FOLDER_ALIASES = {
    "desktop": "Desktop",
    "documents": "Documents",
    "downloads": "Downloads",
    "pictures": "Pictures",
    "videos": "Videos",
    "music": "Music",
    "onedrive": "OneDrive",
}


def _is_windows_drive_root(part):
    if not isinstance(part, str):
        return False
    return bool(re.fullmatch(r"[A-Za-z]:[\\/]", part) or re.fullmatch(r"[A-Za-z]:", part))


def _normalize_path_for_validation(path_str):
    if not isinstance(path_str, str):
        return ""

    raw = path_str.strip().strip("\"'")
    if not raw:
        return ""

    if raw.startswith("\\\\?\\UNC\\"):
        return raw[len("\\\\?\\UNC\\"):] 

    if raw.startswith("\\\\?\\"):
        return raw[len("\\\\?\\"):] 

    return raw


def _resolve_special_folder_base(folder_name):
    normalized = str(folder_name).strip().lower()
    if not normalized:
        return None

    if normalized in FOLDERS:
        folder_path = FOLDERS[normalized]
        if isinstance(folder_path, str) and folder_path not in {"explorer"} and not str(folder_path).startswith("shell:"):
            return Path(folder_path)

    alias = _SPECIAL_FOLDER_ALIASES.get(normalized)
    if alias:
        return Path.home() / alias

    return None


def _resolve_special_folder_path(value):
    if not isinstance(value, str) or not value.strip():
        return None

    raw = value.strip().strip("\"'")
    if not raw:
        return None

    parts = Path(raw.replace("\\", "/")).parts
    if not parts:
        return None

    first_part = parts[0].lower()
    if first_part not in _SPECIAL_FOLDER_ALIASES:
        return None

    base_path = _resolve_special_folder_base(first_part)
    if base_path is None:
        return None

    if len(parts) == 1:
        return to_extended_path(base_path)

    return to_extended_path(base_path.joinpath(*parts[1:]))


def _resolve_path_value(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A file or folder path is required.")

    special_path = _resolve_special_folder_path(value)
    if special_path is not None:
        return special_path

    return resolve_path(value)


def _get_search_roots():
    roots = []
    for root in search_roots():
        if isinstance(root, Path) and root.exists():
            roots.append(root)

    cwd = Path.cwd()
    if cwd.exists() and cwd not in roots:
        roots.append(cwd)

    return roots


def _normalize_name(value):
    if not isinstance(value, str):
        return ""

    return re.sub(r"[\s_\-]+", "", value).strip().lower()


def _normalize_plural(name):
    normalized = _normalize_name(name)
    if not normalized:
        return normalized

    if normalized.endswith("ies") and len(normalized) > 4:
        return normalized[:-3] + "y"
    if normalized.endswith("es") and len(normalized) > 3:
        return normalized[:-2]
    if normalized.endswith("s") and len(normalized) > 3:
        return normalized[:-1]
    return normalized


def _matches_name(candidate, query):
    if not candidate or not query:
        return False

    candidate_name = _normalize_name(candidate)
    query_name = _normalize_name(query)

    if not candidate_name or not query_name:
        return False

    if candidate_name == query_name:
        return True

    if _normalize_plural(candidate_name) == _normalize_plural(query_name):
        return True

    return candidate_name.startswith(query_name) or query_name.startswith(candidate_name)


def _should_skip_directory(path):
    if not isinstance(path, Path):
        return False

    name = path.name.lower()
    if name in {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information", "recycler"}:
        return True

    for parent in path.parents:
        parent_name = parent.name.lower()
        if parent_name in {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information", "recycler"}:
            return True

    return False


def _iter_local_drives():
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(f"{letter}:")
        if drive.exists() and drive.is_dir():
            yield drive


def _check_read_permission(path):
    p = Path(path)
    if p.exists() and not os.access(p, os.R_OK):
        raise PermissionError(f"Permission denied (no read access): {path}")


def _check_write_permission(path):
    p = Path(path)
    while p and not p.exists():
        p = p.parent
    if p.exists() and not os.access(p, os.W_OK):
        raise PermissionError(f"Permission denied (no write access): {path}")


def _validate_path_components(path_str):
    if not isinstance(path_str, str):
        return

    raw = _normalize_path_for_validation(path_str)
    if not raw:
        return

    parts = Path(raw.replace("\\", "/")).parts
    if not parts:
        return

    for part in parts:
        if _is_windows_drive_root(part):
            continue
        if part in {".", "..", "/", "\\"}:
            continue
        _validate_filename(part)


def _validate_parent_folder(path):
    parent = Path(path).parent
    if not parent.exists():
        raise ValueError(f"Parent folder does not exist: {parent}")
    if not parent.is_dir():
        raise ValueError(f"Parent path is not a directory: {parent}")
    _check_write_permission(parent)


def _validate_new_item_path(path, is_file=False):
    _validate_path_components(str(path))
    _validate_parent_folder(path)
    if path.exists():
        kind = "File" if is_file else "Folder"
        raise FileExistsError(f"{kind} already exists: {path}")
    _check_write_permission(path)


def _validate_path_characters(path_str):
    if not isinstance(path_str, str):
        return
    path_to_check = path_str
    if len(path_to_check) >= 2 and path_to_check[1] == ":" and path_to_check[0].isalpha():
        path_to_check = path_to_check[2:]
    
    if path_to_check.startswith(("\\\\", "//")):
        parts = [p for p in path_to_check.replace("\\", "/").split("/") if p]
        if len(parts) >= 2:
            path_to_check = "/".join(parts[2:])
        else:
            path_to_check = ""

    invalid_chars = '<>:"|?*'
    for char in invalid_chars:
        if char in path_to_check:
            raise ValueError(f"Invalid characters in path: {path_str}")


def _format_size(size):
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size)

    for unit in units:
        if value < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024

    return f"{size} B"


def _validate_filename(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("A file or folder name is required.")

    cleaned = name.strip().strip("\"'")

    if _INVALID_FILENAME_CHARS_RE.search(cleaned):
        raise ValueError(f"Invalid name: {cleaned}")

    if cleaned.endswith("."):
        raise ValueError(f"Invalid name: {cleaned}")

    stem = Path(cleaned).name.split('.')[0].upper()
    if stem in _RESERVED_NAMES:
        raise ValueError(f"Reserved Windows filename: {cleaned}")

    return cleaned


def _ensure_parent(path):
    parent = Path(path).parent
    if parent and not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)


def _require_exists(path, kind="path", folders_only=False, files_only=False):
    _validate_path_characters(path)
    try:
        resolved = resolve_item_path(path, folders_only=folders_only, files_only=files_only)
    except FileNotFoundError:
        if folders_only:
            raise FileNotFoundError(f"Folder not found: {path}")
        elif files_only:
            raise FileNotFoundError(f"File not found: {path}")
        else:
            raise FileNotFoundError(f"File or folder not found: {path}")

    if not resolved.exists():
        if folders_only:
            raise FileNotFoundError(f"Folder not found: {resolved}")
        elif files_only:
            raise FileNotFoundError(f"File not found: {resolved}")
        else:
            raise FileNotFoundError(f"File or folder not found: {resolved}")

    return resolved


def _require_not_exists(path, kind="path"):
    _validate_path_characters(path)
    resolved = resolve_path(path)

    if resolved.exists():
        raise FileExistsError(f"{kind.capitalize()} already exists: {resolved}")

    return resolved


def _resolve_create_path(value, *, is_file=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A file or folder path is required.")

    _validate_path_characters(value)
    raw = value.strip().strip("\"'")
    parts = Path(raw.replace("\\", "/")).parts

    if not parts:
        raise ValueError("A file or folder path is required.")

    for part in parts:
        if _is_windows_drive_root(part):
            continue
        if part in {".", "..", "/", "\\"}:
            continue
        _validate_filename(part)

    folder_name = parts[0].lower()

    if _is_windows_drive_root(parts[0]):
        drive_prefix = parts[0]
        remaining_parts = parts[1:]
        if not remaining_parts:
            raise ValueError("A file or folder path is required.")

        if is_file:
            if len(remaining_parts) == 1:
                filename = normalize_filename(remaining_parts[0])
                drive_prefix = drive_prefix.rstrip("\\/")
                return _resolve_path_value(f"{drive_prefix}/{filename}")
            tail = list(remaining_parts)
            tail[-1] = normalize_filename(tail[-1])
            drive_prefix = drive_prefix.rstrip("\\/")
            return _resolve_path_value("/".join((drive_prefix, *tail)))

        drive_prefix = drive_prefix.rstrip("\\/")
        return _resolve_path_value("/".join((drive_prefix, *remaining_parts)))

    if folder_name in FOLDERS and len(parts) == 1 and not is_file:
        return _resolve_path_value(raw)

    if folder_name in FOLDERS or folder_name in _SPECIAL_FOLDER_ALIASES:
        head = parts[0]
        tail = parts[1:]

        if is_file and tail:
            tail = list(tail)
            tail[-1] = normalize_filename(tail[-1])
        elif is_file:
            raise ValueError("A file name is required.")

        rebuilt = "/".join((head, *tail))
        return _resolve_path_value(rebuilt)

    if is_file:
        if len(parts) == 1:
            return _resolve_path_value(normalize_filename(raw))
        return _resolve_path_value(
            "/".join(parts[:-1] + (normalize_filename(parts[-1]),))
        )

    return _resolve_path_value(raw)


def _resolve_rename_destination(source_path, destination):
    _validate_path_characters(destination)
    destination_path = Path(destination)

    if (
        not destination_path.is_absolute()
        and len(destination_path.parts) == 1
        and destination.lower() not in FOLDERS
        and destination.lower() not in _SPECIAL_FOLDER_ALIASES
    ):
        destination_path = source_path.with_name(
            normalize_filename(destination, default_extension=source_path.suffix or ".txt")
            if source_path.is_file() and not Path(destination).suffix
            else destination
        )
    else:
        destination_path = _resolve_path_value(destination)

    if destination_path.exists():
        raise FileExistsError(
            f"Destination already exists: {destination_path}"
        )

    return destination_path


def _resolve_copy_destination(source_path, destination_path):
    _validate_path_characters(destination_path)
    destination_path = _resolve_path_value(destination_path)

    if destination_path.is_dir():
        destination_path = destination_path / source_path.name

    if destination_path.exists():
        raise FileExistsError(
            f"Destination already exists: {destination_path}"
        )

    return destination_path


def _run_file_action(action):
    try:
        result = action()
        print(f"File Manager: {result}")
        return {
            "success": True,
            "message": f"File operation completed: {result}",
        }

    except FileNotFoundError as error:
        print(f"File Manager Error: {error}")
        return {
            "success": False,
            "message": str(error),
        }

    except FileExistsError as error:
        print(f"File Manager Error: {error}")
        return {
            "success": False,
            "message": str(error),
        }

    except PermissionError as error:
        print(f"File Manager Error: {error}")
        winerror = getattr(error, "winerror", None)
        if winerror in (32, 33):
            return {
                "success": False,
                "message": f"File is locked or in use by another process: {error.strerror or str(error)}",
            }
        return {
            "success": False,
            "message": f"Permission denied: {error}",
        }

    except (OSError, ValueError, shutil.Error) as error:
        print(f"File Manager Error: {error}")
        winerror = getattr(error, "winerror", None)
        if winerror in (32, 33):
            return {
                "success": False,
                "message": f"File is locked or in use by another process: {error.strerror or str(error)}",
            }
        return {
            "success": False,
            "message": f"File operation failed: {error}",
        }


def _match_query(path, query):
    query = query.strip().lower()

    if not query:
        return False

    stem = path.stem.lower()
    name = path.name.lower()

    if _matches_name(name, query):
        return True

    return (
        stem == query
        or _matches_name(stem, query)
        or name == query + path.suffix.lower()
        or stem.startswith(query)
    )


def search_items(name, *, folders_only=False, files_only=False, limit=25):
    try:
        _validate_filename(name.replace("\\", "/").split("/")[-1])
    except ValueError:
        return []

    query = name.strip().lower()
    matches = []
    seen = set()

    roots = list(_get_search_roots())
    fallback_roots = list(_iter_local_drives())

    for root in roots + fallback_roots:
        if not root.exists():
            continue

        try:
            for current_root, dir_names, file_names in os.walk(root, topdown=True):
                current_path = Path(current_root)

                if _should_skip_directory(current_path):
                    dir_names[:] = []
                    continue

                dir_names[:] = [d for d in dir_names if not _should_skip_directory(current_path / d)]

                if folders_only:
                    for dir_name in dir_names:
                        candidate = current_path / dir_name
                        if candidate in seen:
                            continue
                        if _match_query(candidate, query):
                            matches.append(candidate)
                            seen.add(candidate)

                if files_only:
                    for file_name in file_names:
                        candidate = current_path / file_name
                        if candidate in seen:
                            continue
                        if _match_query(candidate, query):
                            matches.append(candidate)
                            seen.add(candidate)

                if not folders_only and not files_only:
                    for file_name in file_names:
                        candidate = current_path / file_name
                        if candidate in seen:
                            continue
                        if _match_query(candidate, query):
                            matches.append(candidate)
                            seen.add(candidate)

                    for dir_name in dir_names:
                        candidate = current_path / dir_name
                        if candidate in seen:
                            continue
                        if _match_query(candidate, query):
                            matches.append(candidate)
                            seen.add(candidate)

                if len(matches) >= limit:
                    return matches[:limit]

        except PermissionError:
            continue

    return matches[:limit]


def _score_match(path, query):
    name_lower = path.name.lower()
    stem_lower = path.stem.lower()
    query_lower = query.strip().lower()

    if _matches_name(name_lower, query_lower):
        if path.suffix.lower() == ".txt":
            match_type_score = 0
        else:
            match_type_score = 1
    elif _matches_name(stem_lower, query_lower):
        if path.suffix.lower() == ".txt":
            match_type_score = 2
        else:
            match_type_score = 3
    elif name_lower.startswith(query_lower) or stem_lower.startswith(query_lower):
        match_type_score = 4
    else:
        match_type_score = 5

    root_priority = {
        "desktop": 0,
        "documents": 1,
        "downloads": 2,
        "pictures": 3,
        "videos": 4,
        "music": 5,
        "onedrive": 6
    }

    folder_score = 99
    for parent in path.parents:
        parent_name = parent.name.lower()
        if parent_name in root_priority:
            folder_score = root_priority[parent_name]
            break

    try:
        mtime = -path.stat().st_mtime
    except Exception:
        mtime = 0

    return (match_type_score, folder_score, mtime)


def find_item(name, *, folders_only=False, files_only=False):
    matches = search_items(
        name,
        folders_only=folders_only,
        files_only=files_only,
        limit=25,
    )

    if not matches:
        kind = "folder" if folders_only else "file" if files_only else "item"
        raise FileNotFoundError(f"No {kind} found matching '{name}'.")

    best_match = min(matches, key=lambda p: _score_match(p, name))
    return best_match


def _resolve_relative_subpath(stripped, *, folders_only=False, files_only=False):
    for base in [Path.cwd()] + _get_search_roots():
        candidate = base / stripped
        if candidate.exists():
            if folders_only and not candidate.is_dir():
                continue
            if files_only and not candidate.is_file():
                continue
            return to_extended_path(candidate)

    if not folders_only:
        parts = Path(stripped.replace("\\", "/")).parts
        if parts and not Path(parts[-1]).suffix:
            txt_stripped = stripped + ".txt"
            for base in [Path.cwd()] + _get_search_roots():
                candidate = base / txt_stripped
                if candidate.exists():
                    if files_only and not candidate.is_file():
                        continue
                    return to_extended_path(candidate)
    return None


def _find_match_in_parent(resolved_path, folders_only=False, files_only=False):
    parent = resolved_path.parent
    if not parent.exists() or not parent.is_dir():
        return None
    target_name = resolved_path.name.lower()
    candidates = []
    try:
        for entry in parent.iterdir():
            if folders_only and not entry.is_dir():
                continue
            if files_only and not entry.is_file():
                continue
            if entry.name.lower() == target_name or entry.stem.lower() == target_name:
                candidates.append(entry)
    except PermissionError:
        return None

    if not candidates:
        return None

    best = min(candidates, key=lambda p: _score_match(p, resolved_path.name))
    return best


def resolve_item_path(value, *, folders_only=False, files_only=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A file or folder path is required.")

    _validate_path_characters(value)
    stripped = value.strip().strip("\"'")

    if os.path.isabs(stripped) or stripped.startswith(("~", ".")):
        path = _resolve_path_value(stripped)
        if path.exists():
            return path
        matched = _find_match_in_parent(path, folders_only, files_only)
        if matched:
            return matched
        raise FileNotFoundError(f"Path not found: {path}")

    parts = Path(stripped.replace("\\", "/")).parts

    special_path = _resolve_special_folder_path(stripped)
    if special_path is not None:
        path = special_path
        if path.exists():
            return path
        matched = _find_match_in_parent(path, folders_only, files_only)
        if matched:
            return matched
        if not folders_only and not Path(parts[-1]).suffix:
            path_with_ext = _resolve_path_value(stripped + ".txt")
            if path_with_ext.exists():
                return path_with_ext
        raise FileNotFoundError(f"Path not found: {path}")

    if parts and parts[0].lower() in FOLDERS:
        path = _resolve_path_value(stripped)
        if path.exists():
            return path
        matched = _find_match_in_parent(path, folders_only, files_only)
        if matched:
            return matched
        if not folders_only and not Path(parts[-1]).suffix:
            path_with_ext = _resolve_path_value(stripped + ".txt")
            if path_with_ext.exists():
                return path_with_ext
        raise FileNotFoundError(f"Path not found: {path}")

    if len(parts) == 1:
        return find_item(
            stripped,
            folders_only=folders_only,
            files_only=files_only,
        )

    resolved = _resolve_relative_subpath(stripped, folders_only=folders_only, files_only=files_only)
    if resolved:
        return resolved

    path = _resolve_path_value(stripped)
    if path.exists():
        return path
    matched = _find_match_in_parent(path, folders_only, files_only)
    if matched:
        return matched

    raise FileNotFoundError(f"Path not found: {path}")


def create_folder(value):
    def action():
        path = _resolve_create_path(value, is_file=False)
        _ensure_parent(path)
        _validate_new_item_path(path, is_file=False)
        path.mkdir(parents=True, exist_ok=True)
        return path

    return _run_file_action(action)


def create_file(value):
    def action():
        path = _resolve_create_path(value, is_file=True)
        _ensure_parent(path)
        _validate_new_item_path(path, is_file=True)
        path.touch()
        return path

    return _run_file_action(action)


def rename(source, destination):
    def action():
        source_path = _require_exists(source, "source")
        _check_write_permission(source_path)

        destination_path = _resolve_rename_destination(
            source_path,
            destination,
        )
        _ensure_parent(destination_path)
        _validate_path_components(str(destination_path))
        _validate_parent_folder(destination_path)
        if destination_path.exists():
            raise FileExistsError(f"Destination already exists: {destination_path}")
        _check_write_permission(destination_path)

        return source_path.rename(destination_path)

    return _run_file_action(action)


def delete(value):
    def action():
        path = _require_exists(value, "path")
        _check_write_permission(path)

        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()

        return path

    return _run_file_action(action)


def delete_file(value):
    def action():
        path = _require_exists(value, "file", files_only=True)
        if not path.is_file():
            raise ValueError(f"Not a file: {path}")
        _check_write_permission(path)
        path.unlink()
        return path

    return _run_file_action(action)


def delete_folder(value):
    def action():
        path = _require_exists(value, "folder", folders_only=True)
        if not path.is_dir():
            raise ValueError(f"Not a folder: {path}")
        _check_write_permission(path)
        shutil.rmtree(path)
        return path

    return _run_file_action(action)


def move(source, destination):
    def action():
        source_path = _require_exists(source, "source")
        _check_write_permission(source_path)
        _validate_path_characters(destination)
        destination_path = _resolve_path_value(destination)

        if destination_path.is_dir():
            destination_path = destination_path / source_path.name

        _ensure_parent(destination_path)
        _validate_path_components(str(destination_path))
        _validate_parent_folder(destination_path)
        if destination_path.exists():
            raise FileExistsError(
                f"Destination already exists: {destination_path}"
            )

        _check_write_permission(destination_path)
        return Path(shutil.move(source_path, destination_path))

    return _run_file_action(action)


def copy(source, destination):
    def action():
        source_path = _require_exists(source, "source")
        _check_read_permission(source_path)
        destination_path = _resolve_copy_destination(
            source_path,
            destination,
        )
        _ensure_parent(destination_path)
        _validate_path_components(str(destination_path))
        _validate_parent_folder(destination_path)
        if destination_path.exists():
            raise FileExistsError(
                f"Destination already exists: {destination_path}"
            )

        _check_write_permission(destination_path)

        if source_path.is_dir():
            return Path(
                shutil.copytree(
                    source_path,
                    destination_path,
                )
            )

        return Path(shutil.copy2(source_path, destination_path))

    return _run_file_action(action)


def open_file(value):
    def action():
        path = _require_exists(value, "file", files_only=True)

        if not path.is_file():
            raise ValueError(f"Not a file: {path}")

        _check_read_permission(path)
        os.startfile(str(path))
        return path

    return _run_file_action(action)


def open_folder(value):
    def action():
        path = _require_exists(value, "folder", folders_only=True)

        if not path.is_dir():
            raise ValueError(f"Not a folder: {path}")

        _check_read_permission(path)
        os.startfile(str(path))
        return path

    return _run_file_action(action)


def search_file(name):
    def action():
        matches = search_items(name, files_only=True, limit=25)

        if not matches:
            raise FileNotFoundError(f"No file found matching '{name}'.")

        listing = "\n".join(str(match) for match in matches[:10])
        return listing

    return _run_file_action(action)


def search_folder(name):
    def action():
        matches = search_items(name, folders_only=True, limit=25)

        if not matches:
            raise FileNotFoundError(f"No folder found matching '{name}'.")

        listing = "\n".join(str(match) for match in matches[:10])
        return listing

    return _run_file_action(action)


def read_text_file(value, *, encoding="utf-8"):
    def action():
        path = _require_exists(value, "file", files_only=True)

        if not path.is_file():
            raise ValueError(f"Not a file: {path}")

        _check_read_permission(path)
        try:
            content = path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            try:
                content = path.read_text(encoding="latin-1")
            except Exception as err:
                raise ValueError(f"Could not decode file as text (UTF-8 or Latin-1): {err}")

        preview = content if len(content) <= 500 else content[:500] + "..."
        return preview

    return _run_file_action(action)


def write_text_file(value, content="", *, encoding="utf-8", overwrite=False):
    def action():
        if isinstance(value, dict):
            path_value = value.get("path", value.get("target", ""))
            text = value.get("content", content)
            ow = value.get("overwrite", overwrite)
            if isinstance(ow, str):
                ow = ow.lower() in ("true", "1", "yes")
        else:
            path_value = value
            text = content
            ow = overwrite

        path = _resolve_create_path(path_value, is_file=True)
        _validate_path_components(str(path))
        _validate_parent_folder(path)

        if path.exists() and not ow:
            raise FileExistsError(f"File already exists: {path}")

        _check_write_permission(path)
        path.write_text(text if text is not None else "", encoding=encoding)
        return path

    return _run_file_action(action)


def append_text(value, content="", *, encoding="utf-8"):
    def action():
        if isinstance(value, dict):
            path_value = value.get("path", value.get("target", ""))
            text = value.get("content", content)
        else:
            path_value = value
            text = content

        path = _require_exists(path_value, "file", files_only=True)

        if not path.is_file():
            raise ValueError(f"Not a file: {path}")

        _check_write_permission(path)
        with path.open("a", encoding=encoding) as handle:
            handle.write(text if text is not None else "")

        return path

    return _run_file_action(action)


def get_file_info(value):
    def action():
        path = _require_exists(value, "path")
        _check_read_permission(path)
        stat = path.stat()
        modified = datetime.fromtimestamp(stat.st_mtime).isoformat(sep=" ", timespec="seconds")
        created = datetime.fromtimestamp(stat.st_ctime).isoformat(sep=" ", timespec="seconds")
        kind = "folder" if path.is_dir() else "file"

        info = (
            f"{kind}: {path}\n"
            f"size: {_format_size(stat.st_size)}\n"
            f"modified: {modified}\n"
            f"created: {created}"
        )
        return info

    return _run_file_action(action)


read_file = read_text_file
write_file = write_text_file


def duplicate(value):
    def action():
        source_path = _require_exists(value, "source")
        _check_read_permission(source_path)
        
        if source_path.is_dir():
            dest_name = f"{source_path.name} - Copy"
            destination_path = source_path.parent / dest_name
        else:
            stem = source_path.stem
            suffix = source_path.suffix
            dest_name = f"{stem} - Copy{suffix}"
            destination_path = source_path.parent / dest_name
            
        counter = 2
        while destination_path.exists():
            if source_path.is_dir():
                destination_path = source_path.parent / f"{source_path.name} - Copy ({counter})"
            else:
                destination_path = source_path.parent / f"{stem} - Copy ({counter}){suffix}"
            counter += 1
            
        _ensure_parent(destination_path)
        _validate_path_components(str(destination_path))
        _validate_parent_folder(destination_path)
        _check_write_permission(destination_path)
        
        if source_path.is_dir():
            return Path(shutil.copytree(source_path, destination_path))
        return Path(shutil.copy2(source_path, destination_path))
        
    return _run_file_action(action)


def recent_files(limit=10):
    def action():
        try:
            limit_val = int(limit)
        except (ValueError, TypeError):
            limit_val = 10
            
        roots = list(_get_search_roots())
        files = []
        for root in roots:
            if not root.exists():
                continue
            for current_root, dir_names, file_names in os.walk(root, topdown=True):
                current_path = Path(current_root)
                if _should_skip_directory(current_path):
                    dir_names[:] = []
                    continue
                dir_names[:] = [d for d in dir_names if not _should_skip_directory(current_path / d)]
                for file_name in file_names:
                    candidate = current_path / file_name
                    try:
                        mtime = candidate.stat().st_mtime
                        files.append((candidate, mtime))
                    except Exception:
                        continue
                        
        files.sort(key=lambda x: x[1], reverse=True)
        recent = [str(f[0]) for f in files[:limit_val]]
        if not recent:
            return "No recent files found."
        return "\n".join(recent)
        
    return _run_file_action(action)


def empty_recycle_bin():
    def action():
        if os.name == "nt":
            import ctypes
            flags = 0x00000007 
            result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
            if result == 0 or result == 0x80004005:  # E_FAIL can occur if already empty or no items
                return "Recycle Bin emptied successfully."
            raise OSError(f"SHEmptyRecycleBinW failed with code {result}")
        else:
            raise NotImplementedError("Emptying Recycle Bin is only supported on Windows.")
            
    return _run_file_action(action)

