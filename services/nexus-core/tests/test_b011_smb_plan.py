"""B011 SMB planning is a dry run; no Samba, users or filesystem modifications."""
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src/nexus_smb_plan.py'
SPEC = spec_from_file_location('nexus_smb_plan_b011', SOURCE)
planner = module_from_spec(SPEC)
SPEC.loader.exec_module(planner)

BASE = {
    'api_version': 'v1',
    'source': 'linux_mountinfo_statvfs_read_only',
    'scope': 'nexus_host_local_mounts',
    'status': 'available',
    'data_simulated': False,
    'privileged_actions': False,
    'repository_status': 'not_configured',
    'smb_status': 'not_configured',
    'mounts': [{
        'mountpoint': '/srv/private-backups',
        'filesystem': 'ext4',
        'device': '8:3',
        'available_bytes': 256 * 1024 ** 3,
        'status': 'candidate_unverified',
        'reasons': [],
        'eligible_for_automated_backup': False,
        'operator_must_verify_independent_disk': True,
    }],
}


def plan(report=None, **kwargs):
    return planner.plan_share(
        BASE if report is None else report, target='/srv/private-backups',
        share_name='PrivateBackups', username='backupuser', **kwargs
    )


class B011SambaPlanTests(unittest.TestCase):
    def test_safe_candidate_is_still_only_manual_review(self):
        result = plan()
        self.assertEqual(result['status'], 'manual_review_required')
        self.assertEqual(result['kind'], 'b011_smb_share_dry_run')
        self.assertFalse(result['automatic_configuration_approved'])
        self.assertFalse(result['independent_physical_disk_verified'])
        self.assertFalse(result['changes_performed'])
        self.assertFalse(result['samba_config_modified'])
        self.assertFalse(result['samba_service_enabled'])
        self.assertFalse(result['user_created'])
        self.assertFalse(result['backup_repository_created'])
        self.assertEqual(result['warnings'], [])
        self.assertEqual(result['minimum_free_gib'], 10)

    def test_share_preview_private_guest_disabled_read_only_only(self):
        settings = plan()['preview_policy']
        self.assertEqual(settings['access'], 'named_user_only')
        self.assertFalse(settings['guest_access'])
        self.assertTrue(settings['read_only'])
        self.assertFalse(settings['browseable'])
        self.assertFalse(settings['follow_symlinks'])
        self.assertEqual(settings['share_path'], '/srv/private-backups')

    def test_full_or_missing_space_fails_closed(self):
        result = plan(minimum_free_gib=500)
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('below_required_free_space', result['warnings'])
        empty = {**BASE, 'mounts': [{**BASE['mounts'][0], 'available_bytes': None}]}
        result = plan(empty)
        self.assertIn('capacity_unavailable', result['warnings'])

    def test_read_only_and_root_device_rejections_carry_through(self):
        for reason in ('read_only_mount', 'same_device_as_os_root', 'bind_mount_or_subvolume'):
            report = {**BASE, 'mounts': [{**BASE['mounts'][0],
                       'status': 'not_recommended', 'available_bytes': None,
                       'reasons': [reason]}]}
            result = plan(report)
            with self.subTest(reason=reason):
                self.assertEqual(result['status'], 'blocked')
                self.assertIn(reason, result['warnings'])

    def test_unobserved_or_ambiguous_mount_fails_closed(self):
        for entries in ([], BASE['mounts'] + BASE['mounts']):
            with self.subTest(count=len(entries)):
                result = plan({**BASE, 'mounts': entries})
                self.assertEqual(result['status'], 'blocked')
                self.assertIn('mount_not_uniquely_observed', result['warnings'])

    def test_root_mount_unavailable_fails_closed(self):
        result = plan({**BASE, 'status': 'incomplete'})
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('root_mount_identity_unavailable', result['warnings'])

    def test_unsafe_share_names_rejected_without_side_effects(self):
        for value in ('global', 'Homes', 'printers', 'ADMIN$', 'a', 'a b',
                      '../share', '[root]', 'X' * 33, 'share\nnew', 'shäre', 'name;cmd'):
            with self.subTest(name=value), self.assertRaises(ValueError):
                planner.plan_share(BASE, target='/srv/private-backups',
                                   share_name=value, username='backupuser')

    def test_unsafe_or_privileged_user_names_rejected(self):
        for value in ('root', 'nobody', 'www-data', 'guest', 'Root',
                      'a', 'my user', 'u;cmd', '../etc', 'user\nfoo', 'backup$'):
            with self.subTest(user=value), self.assertRaises(ValueError):
                planner.plan_share(BASE, target='/srv/private-backups',
                                   share_name='PrivateBackups', username=value)

    def test_unsafe_target_and_minimum_space_rejected(self):
        for target in ('/', '/etc', '/srv/../etc', 'srv/backup',
                       '/srv/path\\n', '/srv/path\x00', '/srv/private-backups/'):
            with self.subTest(target=repr(target)), self.assertRaises(ValueError):
                planner.plan_share(BASE, target=target,
                                   share_name='PrivateBackups', username='backupuser')
        for limit in (0, 100001, True, 0.5, '10'):
            with self.subTest(limit=repr(limit)), self.assertRaises(ValueError):
                plan(minimum_free_gib=limit)

    def test_fake_or_privileged_core_report_rejected(self):
        for key, value in (('source', 'mock'), ('scope', 'remote'),
                           ('data_simulated', True), ('privileged_actions', True),
                           ('smb_status', 'ready'), ('repository_status', 'ready')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                plan({**BASE, key: value})
        with self.assertRaises(ValueError):
            plan({**BASE, 'mounts': BASE['mounts'] * 129})

    def test_forged_automatic_approval_is_never_accepted(self):
        forged = {**BASE, 'mounts': [{**BASE['mounts'][0],
                 'eligible_for_automated_backup': True}]}
        with self.assertRaises(ValueError):
            plan(forged)
        # Malformed, non-object entries are equally rejected before review.
        with self.assertRaises(ValueError):
            plan({**BASE, 'mounts': [None]})
        with self.assertRaises(ValueError):
            plan({**BASE, 'mounts': [{**BASE['mounts'][0],
                 'operator_must_verify_independent_disk': False}]})

    def test_cli_json_dry_run_and_blocked_exit(self):
        local = planner._mount_module()
        module = SimpleNamespace(inventory=lambda: BASE, review_target=local.review_target)
        for minimum, code in ((10, 0), (400, 2)):
            output = StringIO()
            with patch.object(planner, '_mount_module', return_value=module), patch('sys.stdout', output):
                actual = planner.main(['--target', '/srv/private-backups',
                                       '--share', 'PrivateBackups',
                                       '--user', 'backupuser',
                                       '--minimum-free-gib', str(minimum), '--json'])
            parsed = json.loads(output.getvalue())
            with self.subTest(minimum=minimum):
                self.assertEqual(actual, code)
                self.assertFalse(parsed['changes_performed'])
                self.assertEqual(parsed['status'], 'blocked' if code else 'manual_review_required')

    def test_cli_displays_review_warning_never_deployed(self):
        local = planner._mount_module()
        module = SimpleNamespace(inventory=lambda: BASE, review_target=local.review_target)
        output = StringIO()
        with patch.object(planner, '_mount_module', return_value=module), patch('sys.stdout', output):
            self.assertEqual(planner.main([
                '--target', '/srv/private-backups', '--share', 'PrivateBackups',
                '--user', 'backupuser'
            ]), 0)
        self.assertIn('NO changes made', output.getvalue())
        self.assertIn('Not created: Samba share', output.getvalue())


if __name__ == '__main__':
    unittest.main()
