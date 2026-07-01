import os
import shutil
from pathlib import Path

from core.folders import FOLDERS


def _resolve_path(value):

    if isinstance(value, Path):
        return value.expanduser()

    if not isinstance(value, str) or not value.strip():
        raise ValueError("A file or folder path is required.")

    value = os.path.expandvars(value.strip().strip("\"'"))
    path = Path(value).expanduser()

    if path.is_absolute():
        return path

    parts = path.parts
    folder_name = parts[0].lower()

    if folder_name in FOLDERS:

        folder = FOLDERS[folder_name]

        if folder == "explorer" or folder.startswith("shell:"):
            raise ValueError(f"'{parts[0]}' is not a filesystem path.")

        return Path(folder).expanduser().joinpath(*parts[1:])

    return path.resolve()


def _run_file_action(action):

    try:
        result = action()
        print(f"File Manager: {result}")
        return {
            "success": True,
            "message": f"File operation completed: {result}",
        }

    except (OSError, ValueError, shutil.Error) as error:
        print(f"File Manager Error: {error}")
        return {
            "success": False,
            "message": f"File operation failed: {error}",
        }


def create_folder(value):

    def action():
        path = _resolve_path(value)
        path.mkdir(parents=True, exist_ok=True)
        return path

    return _run_file_action(action)


def create_file(value):

    def action():
        path = _resolve_path(value)
        path.touch(exist_ok=True)
        return path

    return _run_file_action(action)


def rename(source, destination):

    def action():
        source_path = _resolve_path(source)
        destination_path = Path(destination)

        if (
            not destination_path.is_absolute()
            and len(destination_path.parts) == 1
            and destination.lower() not in FOLDERS
        ):
            destination_path = source_path.with_name(destination)
        else:
            destination_path = _resolve_path(destination)

        return source_path.rename(destination_path)

    return _run_file_action(action)


def delete(value):

    def action():
        path = _resolve_path(value)

        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()

        return path

    return _run_file_action(action)


def move(source, destination):

    def action():
        source_path = _resolve_path(source)
        destination_path = _resolve_path(destination)
        return Path(shutil.move(source_path, destination_path))

    return _run_file_action(action)


def copy(source, destination):

    def action():
        source_path = _resolve_path(source)
        destination_path = _resolve_path(destination)

        if source_path.is_dir():

            if destination_path.is_dir():
                destination_path = destination_path / source_path.name

            return Path(shutil.copytree(source_path, destination_path))

        return Path(shutil.copy2(source_path, destination_path))

    return _run_file_action(action)
