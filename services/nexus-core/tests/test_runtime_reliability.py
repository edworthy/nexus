"""Regression tests for Core runtime state and systemd observations."""
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nexus_runtime as runtime
import nexus_service_state as services


class StateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.lib = Path(temp.name) / "lib"
        self.real = self.lib / "private/nexus-core"
        # pathlib creates intermediate parents with its default mode, not
        # the leaf mode. Model systemd explicitly, independent of build umask.
        self.lib.mkdir(mode=0o755)
        self.real.parent.mkdir(mode=0o700)
        self.real.mkdir(mode=0o700)
        self.alias = self.lib / "nexus-core"
        self.alias.symlink_to("private/nexus-core")
        self.uid = os.geteuid()

    def resolve(self, path, **changes):
        args = dict(lib=self.lib, state_directory=str(self.alias),
                    trusted_uid=self.uid, service_uid=self.uid)
        args.update(changes)
        return runtime.database_path(path, **args)

    def test_exact_systemd_alias_preserves_existing_sqlite_data(self):
        db = self.real / "state.sqlite3"
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE saved (name TEXT)")
            conn.execute("INSERT INTO saved VALUES ('retained')")
        alias_path = self.resolve(self.alias / "state.sqlite3")
        direct_path = self.resolve(db)
        self.assertEqual(alias_path, direct_path)
        self.assertTrue(os.path.samefile(db, alias_path))
        with sqlite3.connect(alias_path) as conn:
            self.assertEqual(conn.execute("SELECT name FROM saved").fetchone(), ("retained",))

    def test_fresh_systemd_alias_uses_existing_directory(self):
        path = self.resolve(self.alias / "state.sqlite3")
        self.assertEqual(path, self.real / "state.sqlite3")
        self.assertFalse(path.exists())
        self.assertTrue(path.parent.is_dir())

    def test_absolute_systemd_link_also_works(self):
        self.alias.unlink()
        self.alias.symlink_to(self.real)
        self.assertEqual(self.resolve(self.alias / "state.sqlite3"), self.real / "state.sqlite3")

    def test_wrong_target_or_missing_systemd_context_refused(self):
        with self.assertRaisesRegex(ValueError, "untrusted symlinked"):
            self.resolve(self.alias / "state.sqlite3", state_directory="")
        self.alias.unlink()
        self.alias.symlink_to("elsewhere")
        with self.assertRaisesRegex(ValueError, "unexpected symlinked"):
            self.resolve(self.alias / "state.sqlite3")

    def test_wrong_uid_and_private_mode_refused(self):
        with self.assertRaises(ValueError):
            self.resolve(self.alias / "state.sqlite3", trusted_uid=self.uid + 1)
        with self.assertRaisesRegex(ValueError, "owner"):
            self.resolve(self.alias / "state.sqlite3", service_uid=self.uid + 1)
        self.real.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "permissions"):
            self.resolve(self.alias / "state.sqlite3")

    def test_writable_state_ancestors_still_refused(self):
        for directory, unsafe in ((self.lib, 0o775), (self.real.parent, 0o770)):
            original = directory.stat().st_mode & 0o777
            try:
                directory.chmod(unsafe)
                with self.subTest(directory=directory), self.assertRaisesRegex(ValueError, "permissions"):
                    self.resolve(self.alias / "state.sqlite3")
                with self.assertRaisesRegex(ValueError, "permissions"):
                    self.resolve(self.real / "state.sqlite3")
            finally:
                directory.chmod(original)

    def test_database_or_sidecar_symlinks_are_refused(self):
        for suffix in ("", "-wal", "-shm", "-journal"):
            target = self.real / ("state.sqlite3" + suffix)
            target.symlink_to(self.real / "other")
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "symlinked"):
                self.resolve(self.alias / "state.sqlite3")
            target.unlink()

    def test_generic_ancestor_symlink_and_parent_traversal_refused(self):
        other = self.lib / "other"
        other.symlink_to(self.real)
        with self.assertRaises(ValueError):
            self.resolve(other / "custom.sqlite3")
        with self.assertRaises(ValueError):
            self.resolve(self.real / ".." / "custom.sqlite3")

    def test_private_state_missing_does_not_create_another_database(self):
        self.real.rmdir()
        with self.assertRaises(FileNotFoundError):
            self.resolve(self.real / "state.sqlite3")
        self.assertFalse(self.real.exists())

    def test_existing_nonregular_database_refused(self):
        (self.real / "state.sqlite3").mkdir()
        with self.assertRaisesRegex(ValueError, "regular files"):
            self.resolve(self.alias / "state.sqlite3")


class ReadinessTests(unittest.TestCase):
    def test_notify_uses_real_unix_datagram(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "notify.sock")
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
                receiver.bind(path)
                receiver.settimeout(1)
                with patch.dict(os.environ, {"NOTIFY_SOCKET": path}):
                    runtime.notify_ready()
                self.assertTrue(receiver.recv(512).startswith(b"READY=1\n"))

    def test_readiness_validates_api_contract(self):
        connection = Mock()
        response = connection.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "application/json; charset=utf-8"
        response.read.return_value = b'{"api_version":"v1","status":"ready","schema_version":2}'
        with patch.object(runtime.http.client, "HTTPConnection", return_value=connection):
            self.assertEqual(runtime.core_health(), {"state": "ready", "schema_version": 2})
            response.read.return_value = b'{"api_version":"v1","status":"ready","schema_version":true}'
            self.assertEqual(runtime.core_health()["state"], "invalid_response")
            response.status = 503
            self.assertEqual(runtime.core_health()["state"], "not_ready")
        connection.request.assert_called_with("GET", "/api/v1/health", headers={"Host": "127.0.0.1:8767"})

    def test_unreachable_core_is_not_ready(self):
        connection = Mock()
        connection.request.side_effect = ConnectionRefusedError()
        with patch.object(runtime.http.client, "HTTPConnection", return_value=connection):
            self.assertEqual(runtime.core_health()["state"], "unreachable")
        connection.close.assert_called_once()


class ServiceTests(unittest.TestCase):
    def test_unit_records_not_positionally_guessed(self):
        raw = ("Id=nexus-auth.service\nLoadState=loaded\nActiveState=active\n\n"
               "Id=nexus-helper.service\nLoadState=not-found\nActiveState=inactive\n\n"
               "Id=nexus-core.service\nLoadState=loaded\nActiveState=failed\n\n"
               "Id=other.service\nLoadState=loaded\nActiveState=active\n")
        states = services.parse(raw)
        self.assertEqual(states, {"nexus-core": "failed", "nexus-auth": "active",
                                  "nexus-recovery": "unknown", "nexus-helper": "not_installed"})

    def test_duplicate_unit_or_fields_not_trusted(self):
        raw = "Id=nexus-core.service\nLoadState=loaded\nActiveState=active\n"
        self.assertEqual(services.parse(raw + "\n" + raw)["nexus-core"], "unknown")
        self.assertEqual(services.parse(raw + "ActiveState=failed\n")["nexus-core"], "unknown")

    def test_transport_failure_leaves_every_state_unknown(self):
        run = Mock(side_effect=subprocess.TimeoutExpired("systemctl", 1))
        self.assertEqual(set(services.observe(run=run).values()), {"unknown"})
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][-4:], list(services.UNITS))

    def test_nonzero_exit_can_contain_actual_unit_records(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 1,
            "Id=nexus-core.service\nLoadState=loaded\nActiveState=active\n", ""))
        self.assertEqual(services.observe(run=run)["nexus-core"], "active")


if __name__ == "__main__":
    unittest.main()
