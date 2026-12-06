"""Alpha3-56: no-overwrite file recovery tests, with disposable home folders."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from safe_restore import SafeRestoreError, copy_downloaded_file, MAX_RESTORE_BYTES


class SafeRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "user"
        self.downloads = self.home / "Downloads"
        self.recovered = self.home / "NexusRestores"
        self.downloads.mkdir(parents=True)
        self.recovered.mkdir()
        self.source = self.downloads / "data version 2.txt"
        self.source.write_bytes(b"restored from disposable sample\n")

    def test_safe_copy_creates_new_private_file_and_never_changes_source(self):
        before = self.source.read_bytes()
        result = copy_downloaded_file(str(self.source), str(self.recovered), self.home)
        output = self.recovered / self.source.name
        self.assertEqual(output.read_bytes(), before)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(result["sha256"], hashlib.sha256(before).hexdigest())
        self.assertEqual(result["bytes_copied"], len(before))
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertTrue(result["source_untouched"])
        self.assertFalse(result["overwrote_existing"])
        self.assertFalse(result["backup_origin_verified"])
        self.assertFalse(result["restore_verified"])
        self.assertEqual(list(self.recovered.iterdir()), [output])

    def test_existing_target_is_untouched_and_staging_files_are_removed(self):
        target = self.recovered / self.source.name
        target.write_bytes(b"preexisting critical data")
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(self.recovered), self.home)
        self.assertEqual(target.read_bytes(), b"preexisting critical data")
        self.assertEqual(list(self.recovered.iterdir()), [target])
        self.assertEqual(self.source.read_bytes(), b"restored from disposable sample\n")

    def test_target_symlink_is_never_followed_or_replaced(self):
        outside = self.home / "keep-me.txt"
        outside.write_bytes(b"keep existing file")
        (self.recovered / self.source.name).symlink_to(outside)
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(self.recovered), self.home)
        self.assertEqual(outside.read_bytes(), b"keep existing file")
        self.assertTrue((self.recovered / self.source.name).is_symlink())

    def test_refuse_symlinked_source_and_target_directory(self):
        alias = self.downloads / "alias.txt"
        alias.symlink_to(self.source)
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(alias), str(self.recovered), self.home)
        link = self.home / "RecoveryAlias"
        link.symlink_to(self.recovered, target_is_directory=True)
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(link), self.home)
        self.assertEqual(list(self.recovered.iterdir()), [])

    def test_refuse_parent_traversal_hidden_home_or_system_target(self):
        targets = (str(self.home), "/tmp", str(self.home / "Downloads" / ".." / "NexusRestores"))
        for target in targets:
            with self.subTest(target=target), self.assertRaises(SafeRestoreError):
                copy_downloaded_file(str(self.source), target, self.home)
        hidden = self.home / ".hidden"
        hidden.mkdir()
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(hidden), self.home)
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(self.downloads), self.home)

    def test_refuse_empty_and_oversized_files(self):
        self.source.write_bytes(b"")
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(self.recovered), self.home)
        with self.source.open("wb") as handle:
            handle.truncate(MAX_RESTORE_BYTES + 1)  # Sparse file, no huge allocation.
        with self.assertRaises(SafeRestoreError):
            copy_downloaded_file(str(self.source), str(self.recovered), self.home)
        self.assertEqual(list(self.recovered.iterdir()), [])

    def test_zip_is_copied_as_bytes_not_extracted_or_followed(self):
        import io
        import zipfile
        self.source.unlink()
        self.source = self.downloads / "archive.zip"
        with zipfile.ZipFile(self.source, "w") as archive:
            archive.writestr("../../should-not-extract.txt", "test")
        result = copy_downloaded_file(str(self.source), str(self.recovered), self.home)
        self.assertTrue(result["copy_created"])
        self.assertEqual((self.recovered / "archive.zip").read_bytes(), self.source.read_bytes())
        self.assertFalse((self.home / "should-not-extract.txt").exists())


if __name__ == "__main__":
    unittest.main()
