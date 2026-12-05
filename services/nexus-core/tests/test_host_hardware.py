"""Disposable sysfs fixtures; no access to real GPUs or device nodes."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import nexus_host_hardware as hardware


class HostHardwareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.sys = self.base / 'sys'
        self.proc = self.base / 'proc'
        self.proc.mkdir()
        self.drm = self.sys / 'class/drm'
        self.drm.mkdir(parents=True)
        self.ids = self.base / 'pci.ids'
        self.ids.write_text('1002  AMD\n\t1636  Renoir Radeon Graphics\n8086  Intel\n\t1234  Test Graphics\n')
        mock = patch.object(hardware, 'PCI_IDS', (self.ids,))
        mock.start()
        self.addCleanup(mock.stop)

    def card(self, name='card0', vendor='0x1002', device='0x1636', driver='amdgpu'):
        path = self.drm / name / 'device'
        path.mkdir(parents=True)
        (path / 'vendor').write_text(vendor)
        (path / 'device').write_text(device)
        module = self.base / 'drivers' / driver
        module.mkdir(parents=True, exist_ok=True)
        (path / 'driver').symlink_to(module)
        return path

    def test_actual_identity_not_serial(self):
        (self.proc / 'cpuinfo').write_text('vendor_id : AuthenticAMD\nmodel name : AMD Ryzen 5 4600H\nSerial : forbidden\n')
        dmi = self.sys / 'class/dmi/id'
        dmi.mkdir(parents=True)
        (dmi / 'sys_vendor').write_text('Fixture vendor\n')
        (dmi / 'product_name').write_text('Fixture mini PC\n')
        (dmi / 'product_serial').write_text('forbidden')
        self.assertEqual(hardware.identity(self.proc, self.sys), {'cpu_model': 'AMD Ryzen 5 4600H', 'cpu_vendor': 'AMD', 'manufacturer': 'Fixture vendor', 'product': 'Fixture mini PC'})

    def test_absent_identity_remains_unknown(self):
        self.assertEqual(hardware.identity(self.proc, self.sys), {'cpu_model': None, 'cpu_vendor': None, 'manufacturer': None, 'product': None})
        self.assertEqual(hardware.graphics(self.sys), [])

    def test_processor_vendor_not_inferred_from_model_or_graphics(self):
        for text, expected in (
            ('vendor_id: GenuineIntel\nmodel name: Intel Core\n', 'Intel'),
            ('model name: AMD Ryzen\nvendor_id: AuthenticAMD\n', 'AMD'),
            ('vendor_id: GenuineIntel\nvendor_id: GenuineIntel\n', 'Intel'),
            ('model name: AMD Ryzen\n', None),
            ('vendor_id: OtherCPU\nmodel name: Intel Core\n', None),
            ('vendor_id: AuthenticAMD\nvendor_id: GenuineIntel\n', None),
        ):
            with self.subTest(text=text):
                (self.proc / 'cpuinfo').write_text(text)
                self.assertEqual(hardware.identity(self.proc, self.sys)['cpu_vendor'], expected)

    def test_amd_gpu_busy_and_vram(self):
        card = self.card()
        (card / 'gpu_busy_percent').write_text('23\n')
        (card / 'mem_info_vram_total').write_text('536870912')
        (card / 'mem_info_vram_used').write_text('134217728')
        row = hardware.graphics(self.sys)[0]
        self.assertEqual(row['name'], 'AMD Renoir Radeon Graphics')
        self.assertEqual(row['driver'], 'amdgpu')
        self.assertEqual(row['usage_percent'], 23)
        self.assertEqual(row['reported_vram_used_bytes'], 134217728)
        self.assertEqual(row['load_source'], 'drm_gpu_busy_percent')

    def test_real_zero_distinct_from_unavailable(self):
        card = self.card()
        path = card / 'gpu_busy_percent'
        self.assertIsNone(hardware.graphics(self.sys)[0]['usage_percent'])
        for raw in ('101', '-1', 'NaN', 'unknown', ''):
            path.write_text(raw)
            row = hardware.graphics(self.sys)[0]
            self.assertEqual(row['status'], 'unavailable')
            self.assertIsNone(row['usage_percent'])
        path.write_text('0')
        row = hardware.graphics(self.sys)[0]
        self.assertEqual((row['status'], row['usage_percent']), ('available', 0))

    def test_multiple_cards_and_connectors(self):
        first = self.card()
        second = self.card('card1', '0x8086', '0x1234', 'i915')
        (first / 'gpu_busy_percent').write_text('11')
        (self.drm / 'card0-HDMI-A-1').mkdir()
        duplicate = self.drm / 'card2'
        duplicate.mkdir()
        (duplicate / 'device').symlink_to(first)
        rows = hardware.graphics(self.sys)
        self.assertEqual([row['device'] for row in rows], ['card0', 'card1'])
        self.assertEqual(rows[1]['name'], 'Intel Test Graphics')
        self.assertIsNone(rows[1]['usage_percent'])

    def test_invalid_vram_and_missing_name(self):
        card = self.card(device='0x9999')
        (card / 'mem_info_vram_total').write_text('1024')
        (card / 'mem_info_vram_used').write_text('1025')
        row = hardware.graphics(self.sys)[0]
        self.assertEqual(row['name'], 'AMD graphics 0x9999')
        self.assertIsNone(row['reported_vram_used_bytes'])

    def test_bounded_card_list(self):
        for index in range(12):
            self.card('card' + str(index))
        self.assertEqual(len(hardware.graphics(self.sys)), hardware.MAX_GPUS)


if __name__ == '__main__':
    unittest.main()
