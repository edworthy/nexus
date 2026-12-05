"""B011 independent-service Samba runtime boundary tests, no service activation."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tempfile
import json
import unittest

HERE = Path(__file__).resolve().parents[1] / "src"
SPEC = importlib.util.spec_from_file_location("_nexus_runtime_test", HERE / "nexus_smb_runtime.py")
live = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(live)


class SMBRuntimeTests(unittest.TestCase):

    def test_readiness_missing_samba_is_not_approval(self):
        with patch.object(live.os.path, "isfile", return_value=False), \
             patch.object(live, "status", return_value={
                 "status": "inactive", "configured": False,
                 "active": False, "shares": []}):
            report = live.readiness()
        self.assertEqual(report["status"], "missing_dependencies")
        self.assertFalse(report["ready_to_activate"])
        self.assertFalse(report["changes_performed"])
        self.assertEqual(report["share_names"], [])
        self.assertIn({"id": "binary_smbd", "state": "missing"}, report["checks"])

    def test_readiness_available_does_not_claim_verified_clients(self):
        with patch.object(live.os.path, "isfile", return_value=True), \
             patch.object(live.os, "access", return_value=True), \
             patch.object(live, "status", return_value={
                 "status": "active", "configured": True,
                 "active": True, "shares": ["PrivateBackups"]}):
            report = live.readiness()
        self.assertEqual(report["status"], "prerequisites_observed")
        self.assertEqual(report["share_names"], ["PrivateBackups"])
        self.assertFalse(report["ready_to_activate"])
        self.assertFalse(report["filesystem_access_verified"])
        self.assertFalse(report["client_read_write_verified"])

    def test_lan_binding_accepts_only_interface_assigned_rfc1918(self):
        observed = [{"ifname": "eth0", "addr_info": [{"family": "inet",
                     "local": "192.168.101.10"}]}]
        self.assertEqual(live.validate_lan("eth0", "192.168.101.10", addresses=observed),
                         "192.168.101.10")
        for ip in ("127.0.0.1", "169.254.2.4", "8.8.8.8", "0.0.0.0", "::1"):
            with self.subTest(ip=ip), self.assertRaises(live.SmbError):
                live.validate_lan("eth0", ip, addresses=observed)
        with self.assertRaises(live.SmbError):
            live.validate_lan("eth0", "192.168.100.10", addresses=observed)
        with self.assertRaises(live.SmbError):
            live.validate_lan("eth0;sh", "192.168.101.10", addresses=observed)

    def test_standalone_samba_config_private_smb3_and_guest_denied(self):
        entry = [{"name": "PrivateBackups", "path": "/srv/data", "user": "backupuser",
                  "access": "read-only"}]
        result = live.render_config(entry, interface="eth0", address="192.168.101.10")
        for expected in ("server min protocol = SMB3_00", "map to guest = Never",
                         "smb encrypt = required", "server signing = mandatory",
                         "bind interfaces only = yes", "interfaces = 192.168.101.10/32",
                         "guest ok = no", "valid users = backupuser",
                         "read only = yes", "follow symlinks = no"):
            self.assertIn(expected, result)
        self.assertNotIn("read only = no", result)
        self.assertNotIn("include = /etc/samba/", result)

    def test_multiple_shares_deterministic_and_no_duplicate_names(self):
        first = {"name": "OneDisk", "path": "/srv/one", "user": "backupuser", "access": "read-only"}
        second = {"name": "TwoDisk", "path": "/srv/two", "user": "backupuser", "access": "read-write"}
        result = live.render_config([second, first], interface="eth0", address="10.23.0.2")
        self.assertLess(result.index("[OneDisk]"), result.index("[TwoDisk]"))
        self.assertIn("read only = no", result)
        with self.assertRaises(live.SmbError):
            live.render_config([first, {**first, "name": "onedisk"}],
                               interface="eth0", address="10.23.0.2")
        with self.assertRaises(live.SmbError):
            live.render_config([first] * 17, interface="eth0", address="10.23.0.2")

    def test_physical_root_disk_overlap_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            sysfs = Path(d) / "dev"
            sysfs.mkdir()
            physical = Path(d) / "devices/pci/block/sdb"
            physical.mkdir(parents=True)
            (sysfs / "8:1").symlink_to(physical)
            (sysfs / "8:2").symlink_to(physical)
            self.assertEqual(live.disk_parent("8:1", sysfs=sysfs), "sdb")
            self.assertEqual(live.disk_parent("8:2", sysfs=sysfs), "sdb")
            with self.assertRaises(live.SmbError):
                live.disk_parent("0:1", sysfs=sysfs)
            virtual = Path(d) / "devices/virtual/block/loop1"
            virtual.mkdir(parents=True)
            (sysfs / "7:1").symlink_to(virtual)
            with self.assertRaises(live.SmbError):
                live.disk_parent("7:1", sysfs=sysfs)

    def test_wrong_confirmation_causes_zero_calls(self):
        with patch.object(live, "_staged", side_effect=AssertionError("unwanted call")):
            with self.assertRaises(live.SmbError):
                live.prepare("PrivateBackups", "eth0", "10.0.0.10", expected="YES")

    def test_unprivileged_prepare_and_activation_denied(self):
        with patch.object(live.os, "geteuid", return_value=1000):
            with self.assertRaises(live.SmbError):
                live.prepare("PrivateBackups", "eth0", "10.0.0.10",
                             expected="PREPARE PrivateBackups RO")
            with self.assertRaises(live.SmbError):
                live.activate("ENABLE NEXUS SMB ON PRIVATE LAN")

    def test_activation_refuses_unprepared_config(self):
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "_load_manifest", return_value=None):
            with self.assertRaises(live.SmbError):
                live.activate("ENABLE NEXUS SMB ON PRIVATE LAN")

    def test_credential_and_acl_verification(self):
        data = {"shares": [{"name": "PrivateBackups", "user": "backupuser"}]}
        user = SimpleNamespace(pw_uid=999, pw_shell="/usr/sbin/nologin")
        access = SimpleNamespace(user_name=lambda name: name,
                                 check_acl=lambda _: {"mounted_root_has_entry": True})
        for flags, allowed in (("U", True), ("UX", True), ("UD", False),
                               ("UN", False), ("UL", False), ("W", False)):
            output = f"Unix username: backupuser\nAccount Flags: [{flags} ]\n"
            with self.subTest(flags=flags), \
                 patch.object(live.pwd, "getpwnam", return_value=user), \
                 patch.object(live, "_load_neighbor", return_value=access), \
                 patch.object(live, "run", return_value=output) as run:
                if allowed:
                    live.verify_access(data)
                else:
                    with self.assertRaises(live.SmbError):
                        live.verify_access(data)
                run.assert_called_once_with(["/usr/bin/pdbedit",
                    "--configfile=" + str(live.CONFIG), "-L", "-v", "-u", "backupuser"])

    def test_access_rejects_missing_or_wrong_account_and_acl(self):
        data = {"shares": [{"name": "PrivateBackups", "user": "backupuser"}]}
        user = SimpleNamespace(pw_uid=999, pw_shell="/usr/sbin/nologin")
        access = SimpleNamespace(user_name=lambda name: name,
                                 check_acl=lambda _: {"mounted_root_has_entry": False})
        for output in ("", "Unix username: other\nAccount Flags: [U]\n",
                       "Unix username: backupuser\nAccount Flags: [U]\n"):
            with self.subTest(output=output), \
                 patch.object(live.pwd, "getpwnam", return_value=user), \
                 patch.object(live, "_load_neighbor", return_value=access), \
                 patch.object(live, "run", return_value=output):
                with self.assertRaises(live.SmbError):
                    live.verify_access(data)

    def test_activation_rejects_failed_start_preflight(self):
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "_load_manifest", return_value={"shares": []}), \
             patch.object(live, "verify_installed", side_effect=live.SmbError("ACL")), \
             patch.object(live, "run") as run:
            with self.assertRaises(live.SmbError):
                live.activate("ENABLE NEXUS SMB ON PRIVATE LAN")
            run.assert_not_called()

    def test_guard_stops_service_on_invalid_listener_or_malformed_manifest(self):
        for error in (live.SmbError("listener"), KeyError("manifest")):
            with self.subTest(error=error), \
                 patch.object(live.os, "geteuid", return_value=0), \
                 patch.object(live, "verify_installed", return_value={
                     "shares": 1, "bind_address": "10.0.0.8"}), \
                 patch.object(live, "verify_listeners", side_effect=error), \
                 patch.object(live, "shutdown_smb") as stop:
                with self.assertRaisesRegex(live.SmbError, "Guard stopped"):
                    live.guard()
                stop.assert_called_once_with()

    def test_guard_does_not_claim_successful_shutdown_if_stop_failed(self):
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "verify_installed", side_effect=KeyError("manifest")), \
             patch.object(live, "shutdown_smb", side_effect=live.SmbError("stop failed")):
            with self.assertRaisesRegex(live.SmbError, "shutdown is not confirmed"):
                live.guard()

    def test_shutdown_attempts_all_operations_after_failure(self):
        calls = []
        def invoke(argv, **kwargs):
            calls.append(argv[1:])
            if len(calls) == 1:
                raise live.SmbError("stop failed")
            return ""
        with patch.object(live, "run", side_effect=invoke):
            with self.assertRaisesRegex(live.SmbError, "not be fully confirmed"):
                live.shutdown_smb()
        self.assertEqual(calls, [
            ["stop", live.SERVICE], ["stop", "nexus-smb-guard.timer"],
            ["disable", live.SERVICE], ["disable", "nexus-smb-guard.timer"]])

    def test_activation_requires_exact_consent(self):
        with patch.object(live, "_load_manifest", side_effect=AssertionError("unexpected")):
            with patch.object(live.os, "geteuid", return_value=0):
                with self.assertRaises(live.SmbError):
                    live.activate("ENABLE SMB")

    def test_rollback_refuses_unapproved_command(self):
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "_ensure_inactive", side_effect=AssertionError("unexpected")):
            with self.assertRaises(live.SmbError):
                live.rollback("ROLLBACK")

    def test_disabled_service_requires_explicit_confirmation(self):
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "run", side_effect=AssertionError("unexpected")):
            with self.assertRaises(live.SmbError):
                live.disable("STOP")

    def test_status_has_no_credentials_or_host_paths(self):
        with patch.object(live, "_load_manifest", return_value=None), \
             patch.object(live.subprocess, "run", return_value=SimpleNamespace(returncode=1)):
            result = live.status()
        self.assertEqual(result["status"], "inactive")
        self.assertEqual(result["shares"], [])
        self.assertFalse(result["active"])
        self.assertFalse(result["configured"])



    def test_legacy_manifest_cannot_start_or_rollback(self):
        legacy = {"version": 1, "shares": [{"disk_at_preparation": "sdb"}]}
        with self.assertRaisesRegex(live.SmbError, "Legacy"):
            live._validate_manifest_storage(legacy)
        live._validate_manifest_storage(legacy, allow_legacy=True)
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "_ensure_inactive"), \
             patch.object(live, "_private_dir"), \
             patch.object(live, "PREVIOUS", SimpleNamespace(exists=lambda: True)), \
             patch.object(live, "_read_private", return_value=json.dumps(legacy).encode()), \
             patch.object(live, "_atomic_file") as write:
            with self.assertRaisesRegex(live.SmbError, "Legacy"):
                live.rollback("ROLL BACK NEXUS SMB CONFIG")
            write.assert_not_called()

    def test_verify_installed_uses_persistent_identity_and_guard_stops_on_change(self):
        identity = {"wwn": "500123456789abcd", "serial": "TEST", "model": "Disk",
                    "filesystem_uuid": "a1234567-1234-4321-9876-123456789abc",
                    "filesystem_type": "ext4"}
        entry = {"path": "/srv/data", "name": "PrivateBackups", "user": "backupuser",
                 "minimum_free_gib": 10, "storage_identity": identity}
        data = {"version": 2, "interface": "eth0", "bind_address": "10.0.0.8",
                "shares": [entry]}
        planner = SimpleNamespace(_mount_module=lambda: SimpleNamespace(inventory=lambda: {}),
                                  plan_share=lambda *a, **kw: {"status": "manual_review_required"})
        original_loader = live._load_neighbor

        def load(filename, name):
            if filename == "nexus_smb_plan.py":
                return planner
            return original_loader(filename, name)

        with patch.object(live, "_load_manifest", return_value=data), \
             patch.object(live, "validate_lan"), \
             patch.object(live, "_load_neighbor", side_effect=load), \
             patch.object(live, "check_disk_independence", return_value={
                 "target_disk": "sdc", "storage_identity": identity}) as disk, \
             patch.object(live, "verify_access"), patch.object(live, "run"), \
             patch.object(live, "shutdown_smb") as stop, \
             patch.object(live.os, "geteuid", return_value=0):
            self.assertTrue(live.verify_installed()["verified"])
            disk.return_value = {"target_disk": "sdb", "storage_identity": {
                **identity, "serial": "REPLACEMENT"}}
            with self.assertRaisesRegex(live.SmbError, "identity changed"):
                live.verify_installed()
            with self.assertRaisesRegex(live.SmbError, "Guard stopped"):
                live.guard()
            stop.assert_called_once_with()

    def test_missing_manifest_identity_blocks_storage_probe(self):
        with patch.object(live, "check_disk_independence") as disk:
            with self.assertRaisesRegex(live.SmbError, "offline revalidation"):
                live.verify_prepared_storage({"path": "/srv/data", "disk_at_preparation": "sdb"})
            disk.assert_not_called()


if __name__ == "__main__":
    unittest.main()
