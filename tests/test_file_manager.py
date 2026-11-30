import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import file_manager
from core.folders import FOLDERS, normalize_filename, resolve_path


class FileManagerTests(unittest.TestCase):

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.test_folders = {
            "desktop": str(self.root / "Desktop"),
            "documents": str(self.root / "Documents"),
            "downloads": str(self.root / "Downloads"),
            "mystudies": str(self.root / "MyStudies"),
        }

        for path in self.test_folders.values():
            Path(path).mkdir(parents=True, exist_ok=True)

        self.folder_patch = patch.dict(FOLDERS, self.test_folders, clear=False)
        self.folder_patch.start()
        self.search_patch = patch(
            "actions.file_manager.search_roots",
            return_value=[Path(path) for path in self.test_folders.values()],
        )
        self.search_patch.start()

    def tearDown(self):

        self.search_patch.stop()
        self.folder_patch.stop()
        # Use the \\?\\ extended-path prefix so Windows can delete deeply-nested
        # directories created by long-path tests without raising WinError 145.
        extended_root = Path("\\\\?\\" + str(self.root.resolve()))
        shutil.rmtree(extended_root, ignore_errors=True)
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_normalize_filename_defaults_to_txt(self):

        self.assertEqual(normalize_filename("Vinay"), "Vinay.txt")
        self.assertEqual(normalize_filename("report.pdf"), "report.pdf")

    def test_create_file_on_desktop(self):

        result = file_manager.create_file("desktop/Vinay")

        self.assertTrue(result["success"])
        created = self.root / "Desktop" / "Vinay.txt"
        self.assertTrue(created.is_file())

    def test_create_file_rejects_duplicate(self):

        target = self.root / "Desktop" / "notes.txt"
        target.write_text("existing", encoding="utf-8")

        result = file_manager.create_file("desktop/notes.txt")

        self.assertFalse(result["success"])
        self.assertIn("already exists", result["message"])

    def test_create_file_allows_drive_root_path(self):

        def fake_resolve_path(value):
            value = str(value).strip().strip('"\'')
            if value.startswith("D:/"):
                return self.root / "DDrive" / value.split("/", 1)[1]
            return resolve_path(value)

        with patch("actions.file_manager.resolve_path", side_effect=fake_resolve_path):
            result = file_manager.create_file("D:/solar")

        self.assertTrue(result["success"])
        self.assertTrue((self.root / "DDrive" / "solar.txt").is_file())

    def test_create_folder(self):

        result = file_manager.create_folder("desktop/Projects")

        self.assertTrue(result["success"])
        self.assertTrue((self.root / "Desktop" / "Projects").is_dir())

    def test_rename_move_copy_delete(self):

        source = self.root / "Desktop" / "old.txt"
        source.write_text("data", encoding="utf-8")

        rename_result = file_manager.rename(
            "desktop/old.txt",
            "new.txt",
        )
        self.assertTrue(rename_result["success"])
        renamed = self.root / "Desktop" / "new.txt"
        self.assertTrue(renamed.is_file())

        copy_result = file_manager.copy(
            "desktop/new.txt",
            "documents",
        )
        self.assertTrue(copy_result["success"])
        self.assertTrue((self.root / "Documents" / "new.txt").is_file())

        move_result = file_manager.move(
            "desktop/new.txt",
            "downloads",
        )
        self.assertTrue(move_result["success"])
        self.assertFalse(renamed.exists())
        self.assertTrue((self.root / "Downloads" / "new.txt").is_file())

        delete_result = file_manager.delete("downloads/new.txt")
        self.assertTrue(delete_result["success"])
        self.assertFalse((self.root / "Downloads" / "new.txt").exists())

    def test_read_write_append(self):

        write_result = file_manager.write_text_file(
            "desktop/notes.txt",
            "hello",
        )
        self.assertTrue(write_result["success"])

        read_result = file_manager.read_text_file("desktop/notes.txt")
        self.assertTrue(read_result["success"])
        self.assertIn("hello", read_result["message"])

        append_result = file_manager.append_text(
            "desktop/notes.txt",
            " world",
        )
        self.assertTrue(append_result["success"])

        updated = file_manager.read_text_file("desktop/notes.txt")
        self.assertIn("hello world", updated["message"])

    def test_search_and_info(self):

        target = self.root / "Documents" / "report.pdf"
        target.write_bytes(b"%PDF-1.4")

        found = file_manager.find_item("report", files_only=True)
        self.assertEqual(found, target)

        info = file_manager.get_file_info("documents/report.pdf")
        self.assertTrue(info["success"])
        self.assertIn("file:", info["message"])

    def test_missing_source_returns_error(self):

        result = file_manager.delete("desktop/missing.txt")
        self.assertFalse(result["success"])
        self.assertIn("not found", result["message"].lower())

    def test_unicode_and_spaces(self):

        path_value = "desktop/My Report.txt"
        result = file_manager.create_file(path_value)

        self.assertTrue(result["success"])
        self.assertTrue((self.root / "Desktop" / "My Report.txt").is_file())

    def test_resolve_path_uses_registered_folder(self):

        resolved = resolve_path("desktop/sample.txt")
        self.assertEqual(
            resolved,
            Path(self.test_folders["desktop"]) / "sample.txt",
        )

    def test_create_folder_rejects_duplicate(self):
        file_manager.create_folder("desktop/NewDir")
        result = file_manager.create_folder("desktop/NewDir")
        self.assertFalse(result["success"])
        self.assertIn("already exists", result["message"])

    def test_recursive_folder_search_matches_normalized_names(self):
        target_dir = self.root / "Documents" / "Screen Shots" / "Vacation"
        target_dir.mkdir(parents=True, exist_ok=True)

        found = file_manager.find_item("screenshots", folders_only=True)

        self.assertEqual(found, target_dir.parent)

    def test_recursive_search_operations(self):
        target_dir = self.root / "Documents" / "Nested" / "Deep"
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / "target.txt"
        target_file.write_text("deep data", encoding="utf-8")

        read_res = file_manager.read_text_file("target.txt")
        self.assertTrue(read_res["success"])
        self.assertIn("deep data", read_res["message"])

        append_res = file_manager.append_text("target.txt", " appended")
        self.assertTrue(append_res["success"])
        self.assertEqual(target_file.read_text(encoding="utf-8"), "deep data appended")

        info_res = file_manager.get_file_info("target.txt")
        self.assertTrue(info_res["success"])
        self.assertIn("file:", info_res["message"])

        copy_res = file_manager.copy("target.txt", "downloads")
        self.assertTrue(copy_res["success"])
        self.assertTrue((self.root / "Downloads" / "target.txt").is_file())

        # Clean up the copy to prevent duplicate matches during subsequent recursive searches
        delete_copy = file_manager.delete("downloads/target.txt")
        self.assertTrue(delete_copy["success"])

        move_res = file_manager.move("target.txt", "desktop")
        self.assertTrue(move_res["success"])
        self.assertFalse(target_file.exists())
        self.assertTrue((self.root / "Desktop" / "target.txt").is_file())

        delete_res = file_manager.delete("target.txt")
        self.assertTrue(delete_res["success"])
        self.assertFalse((self.root / "Desktop" / "target.txt").exists())

    def test_invalid_path_characters(self):
        create_res = file_manager.create_file("desktop/report?.txt")
        self.assertFalse(create_res["success"])
        self.assertIn("invalid characters", create_res["message"].lower())

        folder_res = file_manager.create_folder("desktop/report*dir")
        self.assertFalse(folder_res["success"])
        self.assertIn("invalid characters", folder_res["message"].lower())

    @patch("pathlib.Path.unlink")
    def test_locked_file_error(self, mock_unlink):
        error = PermissionError("Permission Denied")
        error.winerror = 32
        mock_unlink.side_effect = error

        target = self.root / "Desktop" / "locked.txt"
        target.touch()

        result = file_manager.delete("desktop/locked.txt")
        self.assertFalse(result["success"])
        self.assertIn("locked or in use", result["message"].lower())

    def test_write_text_file_dict_overwrite(self):
        target = self.root / "Desktop" / "overwrite_test.txt"
        target.write_text("original", encoding="utf-8")

        res = file_manager.write_text_file({
            "path": "desktop/overwrite_test.txt",
            "content": "new text",
            "overwrite": False
        })
        self.assertFalse(res["success"])
        self.assertIn("already exists", res["message"])

        res2 = file_manager.write_text_file({
            "path": "desktop/overwrite_test.txt",
            "content": "new text",
            "overwrite": True
        })
        self.assertTrue(res2["success"])
        self.assertEqual(target.read_text(encoding="utf-8"), "new text")

    def test_read_text_file_encoding_fallback(self):
        target = self.root / "Desktop" / "latin1.txt"
        target.write_bytes(b"\xe9\xe0\xfc")

        res = file_manager.read_text_file("desktop/latin1.txt")
        self.assertTrue(res["success"])

    def test_open_file_folder_mismatch(self):
        target_dir = self.root / "Desktop" / "MyDir"
        target_dir.mkdir()
        res = file_manager.open_file("desktop/MyDir")
        self.assertFalse(res["success"])
        self.assertIn("not a file", res["message"].lower())

        target_file = self.root / "Desktop" / "myfile.txt"
        target_file.touch()
        res2 = file_manager.open_folder("desktop/myfile.txt")
        self.assertFalse(res2["success"])
        self.assertIn("not a folder", res2["message"].lower())

    def test_delete_file_and_folder(self):
        # delete_file on file
        f = self.root / "Desktop" / "del_test.txt"
        f.touch()
        res = file_manager.delete_file("desktop/del_test.txt")
        self.assertTrue(res["success"])
        self.assertFalse(f.exists())

        # delete_file on folder (should fail)
        d = self.root / "Desktop" / "del_dir"
        d.mkdir()
        res = file_manager.delete_file("desktop/del_dir")
        self.assertFalse(res["success"])
        self.assertIn("not a file", res["message"].lower())

        # delete_folder on folder
        res = file_manager.delete_folder("desktop/del_dir")
        self.assertTrue(res["success"])
        self.assertFalse(d.exists())

        # delete_folder on file (should fail)
        f = self.root / "Desktop" / "del_test2.txt"
        f.touch()
        res = file_manager.delete_folder("desktop/del_test2.txt")
        self.assertFalse(res["success"])
        self.assertIn("not a folder", res["message"].lower())
        f.unlink()

    def test_reserved_windows_filenames(self):
        res1 = file_manager.create_file("desktop/CON")
        self.assertFalse(res1["success"])
        self.assertIn("reserved windows filename", res1["message"].lower())

        res2 = file_manager.create_file("desktop/PRN.txt")
        self.assertFalse(res2["success"])
        self.assertIn("reserved windows filename", res2["message"].lower())

    def test_best_match_tie_breaking(self):
        # Desktop (priority) vs Documents
        dt_file = self.root / "Desktop" / "duplicate.txt"
        doc_file = self.root / "Documents" / "duplicate.txt"
        dt_file.touch()
        doc_file.touch()

        found = file_manager.find_item("duplicate.txt", files_only=True)
        self.assertEqual(found, dt_file)

        # .txt (priority) vs other extension
        txt_file = self.root / "Documents" / "report.txt"
        pdf_file = self.root / "Documents" / "report.pdf"
        txt_file.touch()
        pdf_file.touch()

        found = file_manager.find_item("report", files_only=True)
        self.assertEqual(found, txt_file)

    def test_long_paths(self):
        long_dir_name = "a" * 100
        long_file_name = "b" * 100
        long_path = f"desktop/{long_dir_name}/{long_dir_name}/{long_file_name}"
        res = file_manager.create_file(long_path)
        self.assertTrue(res["success"])
        # Cleanup is handled by tearDown via the \\?\ extended-path prefix.

    def test_parent_folder_validation(self):
        parent_file = self.root / "Desktop" / "parent_file.txt"
        parent_file.touch()
        res = file_manager.create_file("desktop/parent_file.txt/child.txt")
        self.assertFalse(res["success"])
        self.assertIn("parent path is not a directory", res["message"].lower())
        parent_file.unlink()

    @patch("os.access")
    def test_permission_denied_check(self, mock_access):
        mock_access.return_value = False
        res = file_manager.create_file("desktop/perm_test.txt")
        self.assertFalse(res["success"])
        self.assertIn("permission denied", res["message"].lower())


if __name__ == "__main__":
    unittest.main()
