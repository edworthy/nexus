"""B001 structural and VM command-line checks (no ISO/network required)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installer/qa'))
import verify_iso
import boot_smoke


class IsoQATests(unittest.TestCase):
    def test_bios_and_uefi_boot_catalog(self):
        text = ('El Torito boot img :   1  BIOS  y   none   0x0000\n'
                'El Torito boot img :   2  UEFI  y   none   0x0000\n')
        self.assertEqual(verify_iso.check_boot_catalog(text), {'bios_boot_entry': True, 'uefi_boot_entry': True})

    def test_no_uefi_is_blocking(self):
        text = 'El Torito boot img : 1 BIOS y none\n'
        self.assertFalse(verify_iso.check_boot_catalog(text)['uefi_boot_entry'])

    def test_live_kernel_and_squashfs(self):
        text = "filesystem.squashfs\nvmlinuz-6.12.0-amd64\ninitrd.img-6.12.0-amd64\n"
        self.assertTrue(all(verify_iso.check_live_files(text).values()))
        self.assertFalse(verify_iso.check_live_files('filesystem.squashfs\n')['live_kernel'])

    def test_verifier_marks_unproven_install(self):
        with tempfile.TemporaryDirectory() as td:
            iso = pathlib.Path(td, 'fake.iso')
            with iso.open('wb') as f:
                f.truncate(verify_iso.MIN_BYTES + 4096)
            boot = 'El Torito boot img : 1 BIOS y none\nEl Torito boot img : 2 UEFI y none\n'
            live = 'filesystem.squashfs\nvmlinuz\ninitrd.img\n'
            with mock.patch.object(verify_iso, 'xorriso', side_effect=[boot, live]):
                report = verify_iso.verify(iso)
            self.assertTrue(report['bios_boot_entry'])
            self.assertTrue(report['uefi_boot_entry'])
            self.assertFalse(report['calamares_install_test_passed'])
            self.assertIn('structural_only', report['validation_level'])

    def test_missing_bios_or_live_root_causes_failure(self):
        with tempfile.TemporaryDirectory() as td:
            iso = pathlib.Path(td, 'fake.iso')
            with iso.open('wb') as f:
                f.truncate(verify_iso.MIN_BYTES + 4096)
            with mock.patch.object(verify_iso, 'xorriso', return_value='El Torito boot img : 1 UEFI y none'):
                with self.assertRaises(verify_iso.VerifyError):
                    verify_iso.verify(iso)
            valid_boot = 'El Torito boot img : 1 BIOS y none\nEl Torito boot img : 2 UEFI y none'
            with mock.patch.object(verify_iso, 'xorriso', side_effect=[valid_boot, 'vmlinuz\ninitrd']):
                with self.assertRaises(verify_iso.VerifyError):
                    verify_iso.verify(iso)

    def test_firmware_args_are_disposable(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(boot_smoke.firmware_args('bios', pathlib.Path(td)), [])
            with self.assertRaises(boot_smoke.SmokeError):
                boot_smoke.firmware_args('arm', pathlib.Path(td))

    def test_ppm_samples_and_unknown_boot_status(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td, 'screen.ppm')
            pixels = (bytes([0,0,0]) + bytes([0,0,255])) * (200*120 // 2)
            p.write_bytes(b'P6\n200 120\n255\n' + pixels)
            report = boot_smoke.image_sample(p)
            self.assertEqual((report['width'],report['height']), (200,120))
            self.assertEqual(report['distinct_sample_colors'],2)

    def test_builder_demands_verified_iso(self):
        contents = (ROOT / 'installer/build-iso.sh').read_text()
        self.assertIn('--verify-iso', contents)
        self.assertIn('ISO checksum missing', contents)
        self.assertIn('Docker returned without a complete ISO', contents)
        self.assertIn('--bootloaders "syslinux grub-efi"', contents)

if __name__ == '__main__':
    unittest.main()
