"""B010: fake-sysfs tests never access actual host disks."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src/nexus_disks.py'
SPEC = importlib.util.spec_from_file_location('nexus_disks_b010', SOURCE)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

class DiskInventoryTests(unittest.TestCase):
    def test_empty_sysfs(self):
        with tempfile.TemporaryDirectory() as directory:
            report = module.inventory(Path(directory))
            self.assertEqual(report['status'], 'unavailable')
            self.assertEqual(report['disks'], [])
            self.assertFalse(report['privileged_operations'])

    def test_fake_devices_have_explicit_unknown_smart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            disk = root / 'class/block/sda'
            (disk / 'device').mkdir(parents=True)
            (disk / 'queue').mkdir()
            (disk / 'size').write_text('2048\n')
            (disk / 'device/wwid').write_text('wwn-123\n')
            (disk / 'device/model').write_text('SampleDisk\n')
            (disk / 'queue/rotational').write_text('1\n')
            partition = disk / 'sda1'
            partition.mkdir()
            (partition / 'partition').write_text('1\n')
            (partition / 'size').write_text('512\n')
            report = module.inventory(root)
            self.assertEqual(report['status'], 'available')
            self.assertEqual(report['device_count'], 1)
            entry = report['disks'][0]
            self.assertEqual(entry['stable_id'], 'wwid:wwn-123')
            self.assertEqual(entry['capacity_bytes'], 1048576)
            self.assertEqual(entry['partitions'][0]['size_bytes'], 262144)
            self.assertEqual(entry['smart']['health'], 'unknown')
            self.assertFalse(entry['eligible_for_pool'])

    def test_unsupported_names_and_id_injection_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('sdb', 'dm-0', 'loop0'):
                device = root / 'class/block' / name / 'device'
                device.mkdir(parents=True)
                (device / 'serial').write_text('bad serial with spaces\n')
            report = module.inventory(root)
            self.assertEqual(report['device_count'], 1)
            self.assertIsNone(report['disks'][0]['stable_id'])

if __name__ == '__main__':
    unittest.main()
