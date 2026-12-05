"""Persistent disk identity fixtures only; no physical storage writes."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

SRC = Path(__file__).resolve().parents[1] / "src/nexus_smb_identity.py"
SPEC = importlib.util.spec_from_file_location("_nexus_smb_identity_test", SRC)
identity = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(identity)
UUID = "a1234567-1234-4321-9876-123456789abc"
OTHER = "b1234567-1234-4321-9876-123456789abc"


def row(name, kind, dev, **fields):
    return {"kname": name, "type": kind, "maj:min": dev, "wwn": None,
            "serial": None, "model": None, "uuid": None, "fstype": None, **fields}


def fixture(name="sdb", dev="8:16", part="8:17", **fields):
    disk = {"wwn": "0x500123456789abcd", "serial": "SERIAL-123", "model": "Test Disk", **fields}
    return [row(name, "disk", dev, **disk),
            row(name + "1", "part", part, uuid=UUID, fstype="ext4")]


def observed(rows, name="sdb", dev="8:17", fs="ext4", probe=(UUID, "ext4")):
    return identity.identify(rows, name, dev, fs, probe)


class PersistentIdentityTests(unittest.TestCase):
    def test_device_name_reuse_rejects_replacement_even_with_cloned_uuid(self):
        before = observed(fixture())
        after = observed(fixture(wwn="0x500123456789abce", serial="OTHER-123"))
        with self.assertRaises(identity.IdentityError):
            identity.verify(before, after)

    def test_renaming_and_major_minor_change_preserve_identity(self):
        identity.verify(observed(fixture()),
                        observed(fixture("sdc", "8:32", "8:33"), "sdc", "8:33"))

    def test_serial_and_model_fallback_and_missing_identifiers(self):
        before = observed(fixture(wwn=None))
        self.assertIsNone(before["wwn"])
        identity.verify(before, observed(fixture(wwn="unknown")))
        for fields in ({"wwn": None, "serial": None}, {"wwn": None, "model": None},
                       {"wwn": "0x0000000000000000", "serial": "unknown"}):
            with self.subTest(fields=fields), self.assertRaises(identity.IdentityError):
                observed(fixture(**fields))
        with self.assertRaises(identity.IdentityError):
            identity.verify(observed(fixture()), before)

    def test_filesystem_reformatted_or_missing_uuid_rejected(self):
        before = observed(fixture())
        rows = fixture()
        rows[1]["uuid"] = OTHER
        with self.assertRaises(identity.IdentityError):
            identity.verify(before, observed(rows, probe=(OTHER, "ext4")))
        for missing in (None, "", "00000000-0000-0000-0000-000000000000"):
            rows[1]["uuid"] = missing
            with self.assertRaises(identity.IdentityError):
                observed(rows, probe=(missing, "ext4"))

    def test_filesystem_type_change_and_stale_cache_rejected(self):
        rows = fixture()
        with self.assertRaises(identity.IdentityError):
            observed(rows, probe=(OTHER, "ext4"))
        rows[1]["fstype"] = "xfs"
        with self.assertRaises(identity.IdentityError):
            identity.verify(observed(fixture()), observed(rows, fs="xfs", probe=(UUID, "xfs")))
        with self.assertRaises(identity.IdentityError):
            observed(rows, fs="btrfs", probe=(UUID, "btrfs"))

    def test_duplicate_wwn_serial_and_filesystem_uuid_fail_closed(self):
        for other in (row("sdc", "disk", "8:32", wwn="eui.500123456789abcd"),
                      row("sdc", "disk", "8:32", serial="SERIAL-123"),
                      row("sdc1", "part", "8:33", uuid=UUID.upper())):
            with self.subTest(other=other), self.assertRaises(identity.IdentityError):
                observed(fixture() + [other])

    def test_legacy_or_malformed_identity_refused(self):
        for old in (None, "sdb", {"disk_at_preparation": "sdb"},
                    {**observed(fixture()), "filesystem_uuid": None}):
            with self.subTest(old=old), self.assertRaises(identity.IdentityError):
                identity.verify(old, observed(fixture()))

    def test_inventory_validation_and_direct_signature_probe(self):
        run = Mock(return_value=json.dumps({"blockdevices": fixture()}))
        self.assertEqual(identity.read_inventory(run), fixture())
        for invalid in ("{}", "[]", "broken", json.dumps({"blockdevices": fixture() * 2})):
            run.return_value = invalid
            with self.assertRaises(identity.IdentityError):
                identity.read_inventory(run)
        run.return_value = f"DEVNAME=/dev/sdb1\nUUID={UUID}\nTYPE=ext4\n"
        self.assertEqual(identity.probe_filesystem(run, "/dev/block/8:17"), (UUID, "ext4"))
        run.assert_called_with(["/usr/sbin/blkid", "-p", "-s", "UUID", "-s", "TYPE",
                                "-o", "export", "/dev/block/8:17"])
        for invalid in ("TYPE=ext4\n", f"UUID={UUID}\nUUID={OTHER}\nTYPE=ext4\n"):
            run.return_value = invalid
            with self.assertRaises(identity.IdentityError):
                identity.probe_filesystem(run, "/dev/block/8:17")


if __name__ == "__main__":
    unittest.main()
