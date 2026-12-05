"""B011 SMB user/password/ACL tests: no host account or share mutation."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "src/nexus_smb_access.py"
SPEC = importlib.util.spec_from_file_location("_nexus_smb_access_test", SOURCE)
access = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(access)


class SMBAccessTests(unittest.TestCase):
    def test_system_and_invalid_account_names_rejected(self):
        for name in ("root", "guest", "nobody", "www-data", "a", "BadName",
                     "../root", "user;cmd", "name\nother", "u" * 35):
            with self.subTest(name=name), self.assertRaises(access.AccessError):
                access.user_name(name)
        self.assertEqual(access.user_name("backupuser"), "backupuser")

    def test_confirmations_are_required_before_password_handling(self):
        fake = SimpleNamespace(require_root=lambda: None)
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_manifest_share", return_value={"user": "backupuser"}), \
             patch.object(access, "_run", side_effect=AssertionError("command invoked")):
            with self.assertRaises(access.AccessError):
                access.account_add("PrivateBackups", create_unix=False,
                                   confirmation="YES", password="passwordpassword")

    def test_password_goes_only_to_stdin_not_argv_or_return(self):
        fake = SimpleNamespace(require_root=lambda: None, CONFIG=Path("/etc/nexus-smb/smb.conf"))
        local = SimpleNamespace(pw_uid=999, pw_shell="/usr/sbin/nologin")
        calls = []
        def capture(argv, **kwargs):
            calls.append((argv, kwargs.get("secret")))
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_manifest_share", return_value={"user": "backupuser"}), \
             patch.object(access.pwd, "getpwnam", return_value=local), \
             patch.object(access, "ensure_private_passdb"), \
             patch.object(access, "_run", side_effect=capture):
            result = access.account_add("PrivateBackups", create_unix=False,
                                        confirmation="CREATE PRIVATE SMB USER backupuser",
                                        password="very-long-password-123")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("very-long-password-123", " ".join(calls[0][0]))
        self.assertEqual(calls[0][1], "very-long-password-123\n" * 2)
        self.assertNotIn("very-long-password-123", str(result))

    def test_interactive_user_creation_is_opt_in(self):
        fake = SimpleNamespace(require_root=lambda: None, CONFIG=Path("/etc/nexus-smb/smb.conf"))
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_manifest_share", return_value={"user": "backupuser"}), \
             patch.object(access.pwd, "getpwnam", side_effect=KeyError("not found")), \
             patch.object(access, "_run", side_effect=AssertionError("would create user")):
            with self.assertRaises(access.AccessError):
                access.account_add("PrivateBackups", create_unix=False,
                                   confirmation="CREATE PRIVATE SMB USER backupuser",
                                   password="very-long-password-123")

    def test_password_lengths_and_controls_rejected(self):
        fake = SimpleNamespace(require_root=lambda: None)
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_manifest_share", return_value={"user": "backupuser"}):
            for value in ("short", "password\nnewline", "x" * 129, "nul\x00nul"):
                with self.subTest(value=repr(value)), self.assertRaises(access.AccessError):
                    access.account_add("PrivateBackups", create_unix=True,
                                       confirmation="CREATE PRIVATE SMB USER backupuser",
                                       password=value)

    def test_acl_does_not_touch_tree_recursively(self):
        fake = SimpleNamespace(require_root=lambda: None)
        entry = {"user": "backupuser", "path": "/srv/backups",
                 "access": "read-only", "name": "PrivateBackups"}
        invoked = []
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_acl_target", return_value=entry), \
             patch.object(access, "_run", side_effect=lambda argv, **kwargs: invoked.append(argv)):
            result = access.acl_grant("PrivateBackups",
                       "GRANT backupuser READ-ONLY ON PrivateBackups")
            self.assertEqual(result["recursive"], False)
        self.assertEqual(invoked, [["/usr/bin/setfacl", "-m",
                                    "u:backupuser:r-x", "--", "/srv/backups"]])

    def test_write_access_requires_explicit_scope(self):
        fake = SimpleNamespace(require_root=lambda: None)
        entry = {"user": "backupuser", "path": "/srv/backups", "access": "read-write"}
        invoked = []
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_acl_target", return_value=entry), \
             patch.object(access, "_run", side_effect=lambda argv, **kwargs: invoked.append(argv)):
            result = access.acl_grant("PrivateBackups",
                        "GRANT backupuser READ-WRITE ON PrivateBackups")
        self.assertEqual(result["mode"], "rwx")
        self.assertNotIn("-R", invoked[0])

    def test_revoke_does_not_delete_account_or_existing_files(self):
        fake = SimpleNamespace(require_root=lambda: None)
        entry = {"user": "backupuser", "path": "/srv/backups"}
        invoked = []
        with patch.object(access, "runtime", return_value=fake), \
             patch.object(access, "_acl_target", return_value=entry), \
             patch.object(access, "_run", side_effect=lambda argv, **kwargs: invoked.append(argv)):
            access.acl_revoke("PrivateBackups",
                             "REVOKE backupuser FROM PrivateBackups")
        self.assertEqual(invoked, [["/usr/bin/setfacl", "-x", "u:backupuser",
                                    "--", "/srv/backups"]])

    def test_acl_effective_mask_must_permit_required_bits(self):
        entry = {"user": "backupuser", "path": "/srv/backups",
                 "access": "read-write"}
        for acl, passing in (("user:backupuser:rwx  #effective:r--", False),
                             ("user:backupuser:rwx  #effective:rwx", True)):
            fake = SimpleNamespace(stdout=acl + "\n")
            with self.subTest(effective=acl), \
                 patch.object(access, "_acl_target", return_value=entry), \
                 patch.object(access.subprocess, "run", return_value=fake):
                result = access.check_acl("PrivateBackups")
                self.assertEqual(result["mounted_root_has_entry"], passing)

    def test_acl_target_revalidates_independent_physical_disk(self):
        fake = SimpleNamespace(verify_prepared_storage=lambda _: (_ for _ in ()).throw(
            ValueError("OS disk")))
        with patch.object(access, "_manifest_share", return_value={
                "path": "/srv/backups", "user": "backupuser"}), \
             patch.object(access, "runtime", return_value=fake):
            with self.assertRaises(ValueError):
                access._acl_target("PrivateBackups")


if __name__ == "__main__":
    unittest.main()
