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

    def test_activate_rejects_unverified_acl_before_service_control(self):
        data = {"shares": [{"name": "PrivateBackups", "user": "backupuser"}],
                "interface": "eth0", "bind_address": "10.0.0.8"}
        access = SimpleNamespace(check_acl=lambda _: {"mounted_root_has_entry": False})
        user = SimpleNamespace(pw_uid=999, pw_shell="/usr/sbin/nologin")
        with patch.object(live.os, "geteuid", return_value=0), \
             patch.object(live, "_load_manifest", return_value=data), \
             patch.object(live, "verify_installed", return_value={"verified": True}), \
             patch.object(live.subprocess, "run", return_value=SimpleNamespace(returncode=1)), \
             patch.object(live.pwd, "getpwnam", return_value=user), \
             patch.object(live, "_load_neighbor", return_value=access), \
             patch.object(live, "run", return_value="backupuser:1000:Guest"):
            with self.assertRaises(live.SmbError):
                live.activate("ENABLE NEXUS SMB ON PRIVATE LAN")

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


if __name__ == "__main__":
    unittest.main()
