"""B011 backup repository tests; never touch physical disks."""
import importlib.util
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

SRC = Path(__file__).resolve().parents[1] / "src/nexus_smb_repository.py"
SPEC = importlib.util.spec_from_file_location("nexus_smb_repository_test", SRC)
repo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(repo)


class RepositoryTests(unittest.TestCase):
    def test_name_validation_never_calls_disk_checker(self):
        with patch.object(repo, "runtime", side_effect=AssertionError("disk probed")):
            for name in ("a", "../etc", "backup;rm", "name\ncmd", "x" * 50):
                with self.subTest(name=name), self.assertRaises(repo.RepositoryError):
                    repo._check("/srv/backups", 100, identifier=name)

    def test_no_unconfirmed_directory_creation(self):
        with patch.object(repo.os, "geteuid", return_value=0), \
             patch.object(repo, "_check", side_effect=AssertionError("disk probed")):
            with self.assertRaises(repo.RepositoryError):
                repo.prepare("/srv/backups", "PrivateBackups", 100, "YES")

    def test_nonroot_rejected_before_mount_observation(self):
        with patch.object(repo.os, "geteuid", return_value=1000), \
             patch.object(repo, "_check", side_effect=AssertionError("disk probed")):
            with self.assertRaises(repo.RepositoryError):
                repo.prepare("/srv/backups", "PrivateBackups", 100,
                             "CREATE EMPTY REPOSITORY PrivateBackups")

    def test_minimum_space_enforced_before_directory_operations(self):
        with patch.object(repo, "runtime", side_effect=AssertionError("disk probed")):
            for limit in (0, 1, 9, -1, 100001, True, "100"):
                with self.subTest(limit=limit), self.assertRaises(repo.RepositoryError):
                    repo._check("/srv/backups", limit, identifier="PrivateBackups")

    def test_root_empty_repo_lifecycle_when_running_in_disposable_root_test(self):
        if repo.os.geteuid() != 0:
            self.skipTest("Positive root-only filesystem lifecycle tested in disposable Debian container")
        with tempfile.TemporaryDirectory() as d:
            mount = Path(d) / "mounted"
            mount.mkdir()
            with patch.object(repo, "_check", return_value={"target_disk": "sdb", "storage_identity": {"wwn": "500123456789abcd",
                 "serial": "TEST", "model": "Test Disk", "filesystem_uuid": "a1234567-1234-4321-9876-123456789abc",
                 "filesystem_type": "ext4"}}):
                staged = repo.prepare(str(mount), "PrivateBackups", 100,
                                      "CREATE EMPTY REPOSITORY PrivateBackups")
                self.assertEqual(staged["status"], "prepared_empty_unverified")
                self.assertEqual(len(list((mount / "PrivateBackups").iterdir())), 1)
                observed = repo.inspect(str(mount), "PrivateBackups")
                self.assertFalse(observed["ready_for_urbackup"])
                (mount / "PrivateBackups" / "test-user-file").write_text("do not delete")
                with self.assertRaises(repo.RepositoryError):
                    repo.discard_empty(str(mount), "PrivateBackups",
                                      "DISCARD EMPTY REPOSITORY PrivateBackups")
                self.assertTrue((mount / "PrivateBackups" / "test-user-file").is_file())

    def test_discard_requires_explicit_confirmation(self):
        with patch.object(repo.os, "geteuid", return_value=0), \
             patch.object(repo, "inspect", side_effect=AssertionError("disk accessed")):
            with self.assertRaises(repo.RepositoryError):
                repo.discard_empty("/srv/backups", "PrivateBackups", "YES")


if __name__ == "__main__":
    unittest.main()
