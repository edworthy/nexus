"""Maintenance recovery, VPN policy and release coordination regressions."""
from pathlib import Path
import importlib.util
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_alpha3_79_maintenance import m, plan, HOOK

ROOT = Path(__file__).resolve().parents[3]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


qa = load('packages/nexus-suite/qa/verify_alpha3_79.py', 'release_qa')
lan = load('services/nexus-auth/src/nexus_lan.py', 'release_lan')


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.record = m.empty()
        self.record.update(state='reboot_pending', stage='reboot_requested', boot_before='old', started=100)
        self.addCleanup(patch.stopall)
        patch.object(m, 'read', return_value=self.record).start()
        patch.object(m, 'save', side_effect=lambda r, **updates: r.update(updates)).start()
        patch.object(m, 'boot_id', return_value='new').start()
        patch.object(m.time, 'time', return_value=5000).start()
        self.uptime = patch.object(m, 'boot_uptime', return_value=5).start()
        self.unit = patch.object(m, 'unit', return_value=('loaded', 'activating', 'enabled')).start()
        self.health = patch.object(m, 'healthy_packages').start()
        self.execute = patch.object(m, 'execute').start()

    def test_slow_reboot_uses_new_boot_grace(self):
        self.assertEqual(m.reconcile(False)['stage'], 'waiting_for_recovery')
        self.assertEqual(self.record['state'], 'reboot_pending')
        self.health.assert_not_called()
        self.unit.return_value = ('loaded', 'active', 'enabled')
        self.assertEqual(m.reconcile(False)['stage'], 'recovered')
        self.health.assert_called_once_with(timeout=10)
        self.execute.assert_not_called()

    def test_temporary_apt_failure_waits_without_claiming_success(self):
        self.unit.return_value = ('loaded', 'active', 'enabled')
        self.health.side_effect = subprocess.CalledProcessError(100, 'apt-get check')
        self.assertEqual(m.reconcile(False)['state'], 'reboot_pending')
        self.uptime.return_value = 601
        self.assertEqual(m.reconcile(False)['state'], 'failed')
        self.execute.assert_not_called()

    def test_confirmed_dpkg_problem_fails_immediately(self):
        self.unit.return_value = ('loaded', 'active', 'enabled')
        self.health.side_effect = m.Refused('dpkg_audit_requires_attention')
        self.assertEqual(m.reconcile(False)['state'], 'failed')

    def test_no_new_boot_or_backward_clock_does_not_replay(self):
        self.record['boot_before'] = 'new'
        self.record['started'] = 6000
        self.assertEqual(m.reconcile(False)['state'], 'interrupted')
        self.health.assert_not_called()
        self.execute.assert_not_called()

    def test_hook_configure_old_version_and_direction_are_bound(self):
        for raw in (HOOK.replace('example 1:1.0-1 amd64 none < 1:2.0-1 amd64 none **CONFIGURE**',
                                 'example 9.9 amd64 none < 1:2.0-1 amd64 none **CONFIGURE**'),
                    HOOK.replace('sample-data - - none < 3.1+dfsg-1 all none **CONFIGURE**',
                                 'sample-data - all none < 3.1+dfsg-1 all none **CONFIGURE**'),
                    HOOK.replace('sample-data - - none < 3.1+dfsg-1 all none **CONFIGURE**',
                                 'sample-data - - none = 3.1+dfsg-1 all none **CONFIGURE**')):
            with self.assertRaises(m.Refused):
                m.validate_hook(raw, plan())


class NetworkPolicyTests(unittest.TestCase):
    def test_routed_private_vpn_and_lan_only(self):
        policy = {'address': '192.168.100.161', 'network': '192.168.100.0/24', 'interface': 'eth0'}
        for allowed in (True, False):
            with patch.object(lan, '_read_policy_details', return_value=(policy, allowed)):
                self.assertTrue(lan.management_peer_allowed(policy, '192.168.100.10'))
                for peer in ('192.168.101.10', '10.8.0.2', '100.64.10.5'):
                    self.assertEqual(lan.management_peer_allowed(policy, peer), allowed)
                for peer in ('8.8.8.8', '192.168.100.255', '192.168.100.0', '::1', 'invalid'):
                    self.assertFalse(lan.management_peer_allowed(policy, peer))
        with patch.object(lan, '_read_policy_details', return_value=(dict(policy, address='192.168.100.162'), True)):
            self.assertFalse(lan.management_peer_allowed(policy, '10.8.0.2'))
        with patch.object(lan, '_read_policy_details', side_effect=OSError('unavailable')):
            self.assertFalse(lan.management_peer_allowed(policy, '192.168.100.10'))


class ReleaseManifestTests(unittest.TestCase):
    def test_manifest_is_not_frozen_to_alpha3_79(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            manifest = checkout / 'installer/packaging/versions.env'
            manifest.parent.mkdir(parents=True)
            values = {key: '0.1.0-99' for key in qa.MODULES.values()}
            values.update(NEXUS_SUITE_VERSION='0.1.0~alpha3-99', NEXUS_LINUX_CLIENT_VERSION='0.1.0-99')
            valid = ''.join(f'{key}={value}\n' for key, value in values.items())
            manifest.write_text(valid)
            self.assertEqual(qa.versions(checkout), values)
            for bad in ('NEXUS_SUITE_VERSION=0.1.0~alpha3-80\n', 'BAD=../escape\n'):
                manifest.write_text(valid + bad)
                with self.assertRaises(ValueError):
                    qa.versions(checkout)
            manifest.write_text('NEXUS_SUITE_VERSION=0.1.0~alpha3-99\n')
            with self.assertRaises(ValueError):
                qa.versions(checkout)


if __name__ == '__main__':
    unittest.main()
