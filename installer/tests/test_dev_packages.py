"""Read-only validation of mounted/installed package metadata extracted from ISO."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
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
    'NEXUS_WELCOME_DEV_VERSION=0.1.0-3',
    'NEXUS_HEADLESS_VERSION=0.1.0-1',
])
BASE = {
    'nexus-recovery':'0.1.0-3',
    'nexus-core':'0.1.0-4',
    'nexus-helper':'0.1.0-1',
    'nexus-auth':'0.1.0-5',
    'nexus-web':'0.1.0-4',
}
POLICY = json.dumps({'policies': {'Homepage': {
    'URL': 'https://127.0.0.1:8768/console/',
    'StartPage': 'homepage', 'Locked': False},
    'OverrideFirstRunPage':'', 'OverridePostUpdatePage':''}})
DESKTOP = {'firefox-esr':'140', 'gdm3':'48', 'gnome-shell':'48',
           'gnome-session':'48', 'calamares':'3.3'}
def fixture(profile='gnome'):
    content = []
    expected = {**BASE,
                ('nexus-welcome' if profile == 'gnome' else 'nexus-headless'):
                ('0.1.0-3' if profile == 'gnome' else '0.1.0-1')}
    if profile == 'gnome':
        expected.update(DESKTOP)
    for name, version in expected.items():
        content.append(f'Package: {name}\nStatus: install ok installed\nVersion: {version}\n')
    return '\n'.join(content)

def release(profile='gnome'):
    return f'NEXUS_BUNDLE="development"\nNEXUS_INSTALL_PROFILE="{profile}"\nDEBIAN_CODENAME="trixie"\nDEBIAN_BASELINE="13.8.0"\n'

class DevelopmentPackageChecks(unittest.TestCase):
    def test_gnome_expected_packages(self):
        r = module.inspect(fixture(),release(),VERSIONS,'gnome',POLICY)
        self.assertTrue(r['all_expected_packages_installed_in_live_image'])
        self.assertFalse(r['installed_system_boot_verified'])
        self.assertEqual(len(r['package_versions']),6)
        self.assertEqual(r['firefox_homepage'], 'https://127.0.0.1:8768/console/')
        self.assertTrue(r['minimal_gnome_browser_policy_verified'])

    def test_headless_expected_packages(self):
        r = module.inspect(fixture('headless'),release('headless'),VERSIONS,'headless')
        self.assertEqual(r['profile'],'headless')

    def test_missing_disguised_removed_or_outdated_is_rejected(self):
        raw = fixture()
        for status in (raw.replace('nexus-web','other-web'),
                       raw.replace('install ok installed','deinstall ok config-files'),
                       raw.replace('0.1.0-4','0.1.0-99')):
            with self.assertRaises(ValueError):
                module.inspect(status,release(),VERSIONS,'gnome',POLICY)

    def test_office_or_second_browser_rejected(self):
        for unwanted in ('libreoffice-writer', 'abiword', 'epiphany-browser', 'chromium', 'task-gnome-desktop'):
            with self.subTest(package=unwanted):
                status = fixture() + f'\nPackage: {unwanted}\nStatus: install ok installed\nVersion: 1\n'
                with self.assertRaises(ValueError):
                    module.inspect(status, release(), VERSIONS, 'gnome', POLICY)

    def test_firefox_policy_missing_or_wrong_rejected(self):
        for wrong in (None, '{}', json.dumps({'policies': {'Homepage': {
                'URL': 'https://example.com', 'StartPage': 'homepage', 'Locked': False}}}),
                json.dumps({'policies': {'Homepage': {'URL': 'https://127.0.0.1:8768/console/',
                         'StartPage': 'none', 'Locked': False}}})):
            with self.assertRaises(ValueError):
                module.inspect(fixture(), release(), VERSIONS, 'gnome', wrong)

    def test_headless_browser_rejected(self):
        status = fixture('headless') + '\nPackage: firefox-esr\nStatus: install ok installed\nVersion: 140\n'
        with self.assertRaises(ValueError):
            module.inspect(status, release('headless'), VERSIONS, 'headless')

    def test_profile_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            module.inspect(fixture('gnome'),release('gnome'),VERSIONS,'headless')
        with self.assertRaises(ValueError):
            module.inspect(fixture('gnome'),release('headless'),VERSIONS,'gnome',POLICY)

if __name__ == '__main__':
    unittest.main()
