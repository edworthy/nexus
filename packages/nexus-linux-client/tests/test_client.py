"""Headless safety and success tests: no UrBackup daemon or GTK required."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import client_core as core

EXAMPLE = """PATH                   NAME       FLAGS
---------------------- ---------- ---------------------------------
/home/demo/Documents   Documents  symlinks_optional,share_hashes
/home/demo/My Photos   Photos     symlinks_optional,share_hashes
"""


class FolderValidation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "testuser"
        self.home.mkdir()
        (self.home / "Documents").mkdir()
        (self.home / "My Photos").mkdir()

    def test_approved_home_folder_and_spaces(self):
        chosen = self.home / "My Photos"
        self.assertEqual(core.validate_folder(str(chosen), self.home), chosen)

    def test_refuse_home_itself_and_system_paths(self):
        for selected in (str(self.home), "/etc", "/root", "/tmp", "../Documents"):
            with self.subTest(selected=selected), self.assertRaises(core.ClientError):
                core.validate_folder(selected, self.home)

    def test_refuse_hidden_paths_and_symlinks(self):
        (self.home / ".ssh").mkdir()
        (self.home / "Alias").symlink_to(self.home / "Documents")
        for selected in (self.home / ".ssh", self.home / "Alias"):
            with self.subTest(selected=selected), self.assertRaises(core.ClientError):
                core.validate_folder(str(selected), self.home)

    def test_refuse_parent_traversal_and_nonexistent_path(self):
        for selected in (str(self.home) + "/Documents/../Other",
                         str(self.home / "Missing"), str(self.home) + "//Documents"):
            with self.subTest(selected=selected), self.assertRaises(core.ClientError):
                core.validate_folder(selected, self.home)

    def test_parse_cli_table_without_assuming_backup_success(self):
        self.assertEqual(core.parse_folders(EXAMPLE),
                         ("/home/demo/Documents", "/home/demo/My Photos"))
        self.assertEqual(core.parse_folders("PATH NAME FLAGS\n----- ---- -----\n"), ())

    def test_refuse_unrecognised_or_oversized_output(self):
        for output in ("some diagnostics", "PATH NAME FLAGS\n/unsafe only\n", "X" * (core.MAX_OUTPUT + 1)):
            with self.subTest(output=output[:10]), self.assertRaises(core.ClientError):
                core.parse_folders(output)

    def test_registration_uses_exact_argv_and_verified_readback(self):
        chosen = str(self.home / "Documents")
        before = "PATH NAME FLAGS\n----- ---- -----\n"
        after = f"PATH NAME FLAGS\n----- ---- -----\n{chosen}  documents  flags\n"
        values = [before, "", after]
        seen = []

        def fake(cli, argv, timeout=8):
            seen.append([cli, *argv])
            return type("Result", (), {"returncode": 0, "stdout": values.pop(0)})()

        with patch.object(core, "command", side_effect=fake):
            result = core.register_folder(chosen, self.home, cli="/usr/bin/urbackupclientctl")
        self.assertEqual(seen, [
            ["/usr/bin/urbackupclientctl", "list-backupdirs"],
            ["/usr/bin/urbackupclientctl", "add-backupdir", "--path", chosen],
            ["/usr/bin/urbackupclientctl", "list-backupdirs"]])
        self.assertEqual(result["status"], "folder_listed")
        self.assertTrue(result["folder_listed"])
        self.assertFalse(result["backup_completed"])
        self.assertFalse(result["server_verified"])

    def test_registration_never_claims_backup_on_failed_readback(self):
        chosen = str(self.home / "Documents")
        seen = []

        def fake(cli, argv, timeout=8):
            seen.append(argv)
            if argv[0] == "list-backupdirs":
                return type("Result", (), {"returncode": 1, "stdout": ""})()
            return type("Result", (), {"returncode": 0, "stdout": ""})()

        with patch.object(core, "command", side_effect=fake):
            result = core.register_folder(chosen, self.home, cli="/usr/bin/urbackupclientctl")
        self.assertEqual(result["status"], "submitted_unverified")
        self.assertFalse(result["folder_listed"])
        self.assertFalse(result["backup_completed"])
        self.assertEqual(len(seen), 3)

    def test_duplicate_folder_does_not_write_again(self):
        chosen = str(self.home / "Documents")
        seen = []

        def fake(cli, argv, timeout=8):
            seen.append(argv)
            return type("Result", (), {"returncode": 0,
                "stdout": f"PATH NAME FLAGS\n---- ---- ----\n{chosen}  Documents  flags\n"})()

        with patch.object(core, "command", side_effect=fake):
            result = core.register_folder(chosen, self.home, cli="/usr/bin/urbackupclientctl")
        self.assertEqual(result["status"], "already_listed")
        self.assertEqual(seen, [("list-backupdirs",)])

    def test_failed_write_never_reports_verified(self):
        chosen = str(self.home / "Documents")
        def fake(cli, argv, timeout=8):
            return type("Result", (), {"returncode": 1 if argv[0] == "add-backupdir" else 0,
                "stdout": "PATH NAME FLAGS\n---- ---- ----\n"})()
        with patch.object(core, "command", side_effect=fake), self.assertRaises(core.ClientError):
            core.register_folder(chosen, self.home, cli="/usr/bin/urbackupclientctl")

    def test_compact_urbackup_table_with_spaces_is_parsed_without_guessing(self):
        table = ("PATH NAME FLAGS\n----- ---- -----\n"
                 "/home/demo/My Photos  Photos  one_filesystem,share_hashes\n")
        self.assertEqual(core.parse_folders(table), ("/home/demo/My Photos",))
        with self.assertRaises(core.ClientError):
            core.parse_folders("PATH NAME FLAGS\n/unsafe only\n")

    def test_empty_servers_with_internet_connected_keeps_connection_report(self):
        def fake(cli, argv, timeout=8):
            data = ('{"servers": [], "internet_connected": true, "internet_status": "connected"}'
                    if argv[0] == 'status' else 'PATH NAME FLAGS\n')
            return type("Result", (), {"returncode": 0, "stdout": data})()
        with patch.object(core, "cli_path", return_value="/usr/bin/urbackupclientctl"), \
                patch.object(core, "command", side_effect=fake):
            status = core.probe()
        self.assertEqual(status.reported_servers, 0)
        self.assertTrue(status.connected_reported)
        self.assertEqual(status.internet_status, "connected")

    def test_status_without_client_is_fail_closed(self):
        with patch.object(core, "cli_path", return_value=None):
            state = core.probe()
        self.assertFalse(state.installed)
        self.assertFalse(state.folder_list_readable)
        self.assertIsNone(state.reported_servers)

    def test_client_detects_empty_server_list_honestly(self):
        def fake(cli, argv, timeout=8):
            output = '{"servers": [], "internet_connected": false}' if argv[0] == "status" else "PATH NAME FLAGS\n"
            return type("Result", (), {"returncode": 0, "stdout": output})()
        with patch.object(core, "cli_path", return_value="/usr/bin/urbackupclientctl"), patch.object(core, "command", side_effect=fake):
            state = core.probe()
        self.assertTrue(state.installed)
        self.assertEqual(state.reported_servers, 0)
        self.assertFalse(state.connected_reported)
        self.assertTrue(state.folder_list_readable)


class PrivilegedHelper(unittest.TestCase):
    def test_helper_refuses_unprivileged_and_missing_pkexec_user(self):
        spec = importlib.util.spec_from_file_location("nexus_folder_helper", SRC / "add_folder.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        with patch.object(helper.os, "geteuid", return_value=1000):
            self.assertEqual(helper.main(["--path", "/home/user/Documents"]), 2)
        with patch.object(helper.os, "geteuid", return_value=0), patch.dict(os.environ, {"PKEXEC_UID": ""}):
            self.assertEqual(helper.main(["--path", "/home/user/Documents"]), 2)
        with patch.object(helper.os, "geteuid", return_value=0), patch.dict(os.environ, {"PKEXEC_UID": "1000"}):
            self.assertEqual(helper.main(["--other", "/home/user/Documents"]), 2)


if __name__ == "__main__":
    unittest.main()
