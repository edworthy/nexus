"""Fixture-based, offline safety checks for the one-package minimal Suite ISO."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'qa/verify_suite_iso.py'
SPEC = spec_from_file_location('verify_suite_iso', SOURCE)
mod = module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

MODULES = {
    'nexus-recovery': '0.1.0-3',
    'nexus-core': '0.1.0-4',
    'nexus-helper': '0.1.0-1',
    'nexus-auth': '0.1.0-5',
    'nexus-web': '0.1.0-4',
    'nexus-welcome': '0.1.0-3',
}
VERSIONS = '''
NEXUS_SUITE_VERSION=0.1.0~alpha3-2
NEXUS_RECOVERY_VERSION=0.1.0-3
NEXUS_CORE_VERSION=0.1.0-4
NEXUS_HELPER_VERSION=0.1.0-1
NEXUS_AUTH_VERSION=0.1.0-5
NEXUS_WEB_VERSION=0.1.0-4
NEXUS_WELCOME_DEV_VERSION=0.1.0-3
'''
RELEASE = '''NEXUS_BUNDLE="suite"
NEXUS_INSTALL_PROFILE="gnome"
NEXUS_SUITE_VERSION="0.1.0~alpha3-2"
DEBIAN_CODENAME="trixie"
'''
POLICY = json.dumps({'policies': {'Homepage': {
    'URL':'https://127.0.0.1:8768/console/', 'StartPage':'homepage', 'Locked':False},
    'OverrideFirstRunPage':'', 'OverridePostUpdatePage':''}})


def statuses(extra: str = '') -> str:
    items = {x: '1.0' for x in mod.REQUIRED}
    items['nexus-suite'] = '0.1.0~alpha3-2'
    return '\n\n'.join(
        f'Package: {name}\nStatus: install ok installed\nVersion: {version}'
        for name, version in items.items()
    ) + extra


class SuiteISOTests(unittest.TestCase):
    def verify(self, status=None, release=RELEASE, policy=POLICY, components=None):
        return mod.verify(status or statuses(), release, VERSIONS,
                          policy, json.dumps(components if components is not None else MODULES))

    def test_complete_single_package_image(self):
        report = self.verify()
        self.assertEqual(report['suite_version'], '0.1.0~alpha3-2')
        self.assertFalse(report['installed_debian_boot_and_calamares_verified'])
        self.assertTrue(report['no_split_nexus_packages'])
        self.assertEqual(len(report['module_versions']), 6)

    def test_no_incomplete_or_wrong_suite(self):
        for wrong in (
            statuses().replace('nexus-suite', 'not-nexus-suite'),
            statuses().replace('0.1.0~alpha3-2', '0.1.0~alpha3-1'),
            statuses().replace('install ok installed', 'deinstall ok config-files'),
        ):
            with self.subTest(status=wrong[:90]), self.assertRaises(ValueError):
                self.verify(status=wrong)

    def test_old_component_packages_are_forbidden(self):
        for name in mod.SPLIT:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.verify(statuses() + f'\n\nPackage: {name}\nStatus: install ok installed\nVersion: 1\n')

    def test_no_office_second_browser_or_dev_bundles(self):
        for name in ('libreoffice-writer', 'epiphany-browser', 'chromium', 'nodejs',
                     'npm', 'task-gnome-desktop', 'abiword'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.verify(statuses() + f'\n\nPackage: {name}\nStatus: install ok installed\nVersion: 1\n')

    def test_firefox_policy_is_local_and_not_locked(self):
        for bad in (None, '{}',
                    POLICY.replace('127.0.0.1', 'some.host'),
                    POLICY.replace('"Locked": false', '"Locked": true')):
            if bad is None:
                bad = ''
            with self.subTest(bad=bad[:35]), self.assertRaises(ValueError):
                self.verify(policy=bad)

    def test_missing_or_modified_component_fails(self):
        for component in MODULES:
            missing = dict(MODULES)
            missing.pop(component)
            with self.subTest(component=component), self.assertRaises(ValueError):
                self.verify(components=missing)
            mismatch = dict(MODULES)
            mismatch[component] = 'other'
            with self.subTest(component=component+'-version'), self.assertRaises(ValueError):
                self.verify(components=mismatch)

    def test_wrong_iso_descriptor_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(release=RELEASE.replace('NEXUS_BUNDLE="suite"', 'NEXUS_BUNDLE="development"'))


if __name__ == '__main__':
    unittest.main()
