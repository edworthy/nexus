"""Read-only validation of mounted/installed package metadata extracted from ISO."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'qa/verify_dev_packages.py'
SPEC = spec_from_file_location('verify_dev_packages', SOURCE)
module = module_from_spec(SPEC)
SPEC.loader.exec_module(module)

VERSIONS = '\n'.join([
    'NEXUS_RECOVERY_VERSION=0.1.0-3',
    'NEXUS_CORE_VERSION=0.1.0-4',
    'NEXUS_HELPER_VERSION=0.1.0-1',
    'NEXUS_AUTH_VERSION=0.1.0-5',
    'NEXUS_WEB_VERSION=0.1.0-4',
    'NEXUS_WELCOME_VERSION=0.1.0-1',
    'NEXUS_WELCOME_DEV_VERSION=0.1.0-2',
    'NEXUS_HEADLESS_VERSION=0.1.0-1',
])
BASE = {
    'nexus-recovery':'0.1.0-3',
    'nexus-core':'0.1.0-4',
    'nexus-helper':'0.1.0-1',
    'nexus-auth':'0.1.0-5',
    'nexus-web':'0.1.0-4',
}
def fixture(profile='gnome'):
    content = []
    for name, version in {**BASE, ('nexus-welcome' if profile=='gnome' else 'nexus-headless'):('0.1.0-2' if profile=='gnome' else '0.1.0-1')}.items():
        content.append(f'Package: {name}\nStatus: install ok installed\nVersion: {version}\n')
    return '\n'.join(content)

def release(profile='gnome'):
    return f'NEXUS_BUNDLE="development"\nNEXUS_INSTALL_PROFILE="{profile}"\nDEBIAN_CODENAME="trixie"\nDEBIAN_BASELINE="13.8.0"\n'

class DevelopmentPackageChecks(unittest.TestCase):
    def test_gnome_expected_packages(self):
        r = module.inspect(fixture(),release(),VERSIONS,'gnome')
        self.assertTrue(r['all_expected_packages_installed_in_live_image'])
        self.assertFalse(r['installed_system_boot_verified'])
        self.assertEqual(len(r['package_versions']),6)

    def test_headless_expected_packages(self):
        r = module.inspect(fixture('headless'),release('headless'),VERSIONS,'headless')
        self.assertEqual(r['profile'],'headless')

    def test_missing_disguised_removed_or_outdated_is_rejected(self):
        raw = fixture()
        for status in (raw.replace('nexus-web','other-web'),
                       raw.replace('install ok installed','deinstall ok config-files'),
                       raw.replace('0.1.0-4','0.1.0-99')):
            with self.assertRaises(ValueError):
                module.inspect(status,release(),VERSIONS,'gnome')

    def test_profile_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            module.inspect(fixture('gnome'),release('gnome'),VERSIONS,'headless')
        with self.assertRaises(ValueError):
            module.inspect(fixture('gnome'),release('headless'),VERSIONS,'gnome')

if __name__ == '__main__':
    unittest.main()
