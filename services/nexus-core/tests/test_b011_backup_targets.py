"""B011: fake mountinfo/capacity tests; never inspect or alter actual data disks."""
import importlib.util
from pathlib import Path
import tempfile
import types
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src' / 'nexus_backup_targets.py'
SPEC = importlib.util.spec_from_file_location('nexus_backup_targets_b011', SOURCE)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def mount(mountpoint, dev='8:2', fs='ext4', options='rw', source=None, mount_root='/'):
    # mountinfo format: mount id, parent id, maj:min, root, mount, options, - fs source superopts
    if source is None:
        source = '/dev/mock-' + dev.replace(':', '_')
    return f'37 1 {dev} {mount_root} {mountpoint} {options},relatime - {fs} {source} rw\n'


class FakeFS:
    f_frsize = 4096
    f_blocks = 75000000
    f_bavail = 55000000


class B011MountTests(unittest.TestCase):
    def inventory(self, lines, *, usage=None):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'mountinfo'
            p.write_text(lines, encoding='utf-8')
            return module.inventory(p, statvfs=usage or (lambda _: FakeFS()), test_path=False)

    def test_local_data_mount_is_observed_but_never_approved(self):
        result = self.inventory(mount('/', '8:1') + mount('/srv/nexus-backups'))
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['source'], 'linux_mountinfo_statvfs_read_only')
        self.assertEqual(result['candidate_count'], 1)
        item = result['mounts'][0]
        self.assertEqual(item['mountpoint'], '/srv/nexus-backups')
        self.assertEqual(item['status'], 'candidate_unverified')
        self.assertGreater(item['available_bytes'], 10 * 1024 ** 3)
        self.assertFalse(item['eligible_for_automated_backup'])
        self.assertTrue(item['operator_must_verify_independent_disk'])
        self.assertEqual(result['smb_status'], 'not_configured')
        self.assertEqual(result['repository_status'], 'not_configured')
        self.assertFalse(result['privileged_actions'])

    def test_root_device_or_read_only_mount_never_becomes_candidate(self):
        result = self.inventory(mount('/', '8:1') + mount('/mnt/system', '8:1') +
                                mount('/media/ro', '8:3', options='ro'))
        self.assertEqual(result['candidate_count'], 0)
        reasons = {i['mountpoint']: i['reasons'] for i in result['mounts']}
        self.assertIn('same_device_as_os_root', reasons['/mnt/system'])
        self.assertIn('read_only_mount', reasons['/media/ro'])

    def test_nonlocal_fs_and_unapproved_paths_rejected(self):
        result = self.inventory(mount('/', '8:1') +
                                mount('/media/public', '0:66', fs='nfs', source='remote:/share') +
                                mount('/srv/overlay', '0:45', fs='overlay', source='overlay') +
                                mount('/etc/not-a-mount', '8:4'))
        self.assertEqual(len(result['mounts']), 2)
        self.assertEqual(result['candidate_count'], 0)
        for item in result['mounts']:
            self.assertIn('unsupported_or_nonlocal_filesystem', item['reasons'])

    def test_low_capacity_or_failed_capacity_report(self):
        low = self.inventory(mount('/', '8:1') + mount('/mnt/small'),
                             usage=lambda _: types.SimpleNamespace(
                                 f_frsize=4096, f_blocks=500, f_bavail=300))
        self.assertIn('less_than_10_gib_available', low['mounts'][0]['reasons'])
        def missing(_):
            raise OSError('unmounted or access denied')
        unavailable = self.inventory(mount('/', '8:1') + mount('/srv/unreadable'), usage=missing)
        self.assertEqual(unavailable['mounts'][0]['available_bytes'], None)
        self.assertIn('capacity_unavailable', unavailable['mounts'][0]['reasons'])

    def test_duplicate_and_missing_os_root_are_not_approved(self):
        duplicated = self.inventory(mount('/', '8:1') +
                                    mount('/srv/archive', '8:3') + mount('/srv/archive', '8:4'))
        self.assertEqual(duplicated['candidate_count'], 0)
        self.assertTrue(all('ambiguous_duplicate_mountpoint' in x['reasons']
                            for x in duplicated['mounts']))
        missing = self.inventory(mount('/mnt/archive', '8:3'))
        self.assertEqual(missing['status'], 'incomplete')
        self.assertFalse(missing['mounts'][0]['eligible_for_automated_backup'])

    def test_invalid_or_oversized_mountinfo_fails_closed(self):
        result = self.inventory('malformed\n')
        self.assertEqual(result['status'], 'incomplete')
        self.assertEqual(result['mounts'], [])
        oversized = self.inventory('x' * (module.MAX_MOUNTINFO_BYTES + 3) + '\n')
        self.assertEqual(oversized['status'], 'incomplete')
        self.assertEqual(oversized['mounts'], [])

    def test_path_escape_and_symlink_never_approved(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            target = root / 'real'
            target.mkdir()
            link = root / 'link'
            link.symlink_to(target, target_is_directory=True)
            self.assertFalse(module.no_symlink_components(link))
            self.assertFalse(module.no_symlink_components(link / 'subdir'))
        item = module.assess_mount({'mountpoint': '/srv/../etc/passwd',
                                    'fs_type': 'ext4', 'dev': '8:4',
                                    'options': ('rw',)}, {'8:1'}, test_path=False)
        self.assertEqual(item['status'], 'not_recommended')
        self.assertIn('outside_data_mount_locations', item['reasons'])

    def test_missing_or_ambiguous_root_mount_never_recommends_target(self):
        missing = self.inventory(mount('/mnt/archive', '8:3'))
        self.assertEqual(missing['status'], 'incomplete')
        self.assertEqual(missing['candidate_count'], 0)
        self.assertIn('os_root_mount_unavailable_or_ambiguous', missing['mounts'][0]['reasons'])
        doubled = self.inventory(mount('/', '8:1') + mount('/', '8:99') +
                                 mount('/srv/data', '8:3'))
        self.assertEqual(doubled['status'], 'incomplete')
        self.assertEqual(doubled['candidate_count'], 0)

    def test_bind_mount_and_btrfs_subvolume_require_manual_review(self):
        result = self.inventory(mount('/', '8:1') +
                                mount('/srv/bind', '8:4', mount_root='/backup') +
                                mount('/srv/subvol', '8:6', fs='btrfs', mount_root='/@data'))
        self.assertEqual(result['candidate_count'], 0)
        self.assertTrue(all('bind_mount_or_subvolume' in x['reasons']
                            for x in result['mounts']))

    def test_same_root_source_even_with_new_major_minor_rejected(self):
        result = self.inventory(mount('/', '8:1', source='/dev/root') +
                                mount('/mnt/backup', '8:8', source='/dev/root'))
        self.assertEqual(result['candidate_count'], 0)
        self.assertIn('same_source_as_os_root', result['mounts'][0]['reasons'])

    def test_nested_mounts_do_not_claim_safe_independent_storage(self):
        result = self.inventory(mount('/', '8:1') +
                                mount('/srv/data', '8:3') +
                                mount('/srv/data/submount', '8:4'))
        self.assertEqual(result['candidate_count'], 0)
        self.assertTrue(all('nested_mount_requires_review' in x['reasons']
                            for x in result['mounts']))

    def test_control_characters_and_truncated_mount_list_fail_closed(self):
        raw = mount('/', '8:1') + mount('/srv/with\\012newline', '8:3')
        result = self.inventory(raw)
        self.assertEqual(result['mounts'], [])
        oversized = mount('/', '8:1') + mount('/srv/foo', '8:3') * module.MAX_PARSED_MOUNTS
        truncated = self.inventory(oversized)
        self.assertEqual(truncated['status'], 'incomplete')
        self.assertEqual(truncated['mounts'], [])

    def test_cli_never_writes_and_reports_unverified_status(self):
        from unittest.mock import patch
        from io import StringIO
        report = self.inventory(mount('/', '8:1') + mount('/srv/test', '8:3'))
        out = StringIO()
        with patch.object(module, 'inventory', return_value=report), patch('sys.stdout', out):
            self.assertEqual(module.main(['--json']), 0)
        self.assertIn('candidate_unverified', out.getvalue())
        self.assertIn('"privileged_actions": false', out.getvalue())

    def test_exact_selection_keeps_all_write_and_share_actions_disabled(self):
        report = self.inventory(mount('/', '8:1') + mount('/srv/backup', '8:3'))
        result = module.review_target(report, '/srv/backup', minimum_free_gib=30)
        self.assertEqual(result['status'], 'review_required')
        self.assertEqual(result['minimum_free_gib'], 30)
        self.assertEqual(result['selected_mountpoint'], '/srv/backup')
        self.assertEqual(result['warnings'], [])
        self.assertFalse(result['eligible_for_automated_backup'])
        self.assertFalse(result['independent_physical_disk_verified'])
        self.assertFalse(result['changes_performed'])
        self.assertEqual(result['repository_status'], 'not_configured')
        self.assertEqual(result['smb_status'], 'not_configured')

    def test_explicit_free_space_target_warning(self):
        report = self.inventory(mount('/', '8:1') + mount('/mnt/backup', '8:3'))
        result = module.review_target(report, '/mnt/backup', minimum_free_gib=500)
        self.assertEqual(result['status'], 'not_recommended')
        self.assertIn('below_required_free_space', result['warnings'])
        self.assertFalse(result['eligible_for_automated_backup'])

    def test_unobserved_mount_and_incomplete_root_fail_closed(self):
        report = self.inventory(mount('/', '8:1') + mount('/srv/disk', '8:3'))
        result = module.review_target(report, '/srv/not-here')
        self.assertEqual(result['status'], 'not_recommended')
        self.assertIn('mount_not_uniquely_observed', result['warnings'])
        incomplete = self.inventory(mount('/srv/disk', '8:3'))
        result = module.review_target(incomplete, '/srv/disk')
        self.assertEqual(result['status'], 'not_recommended')
        self.assertIn('root_mount_identity_unavailable', result['warnings'])

    def test_unsafe_selection_rejected_without_read_or_writes(self):
        report = self.inventory(mount('/', '8:1') + mount('/srv/data', '8:3'))
        for target in ('/', '/etc/shadow', '/srv/../etc',
                       '/srv/data/', 'srv/data',
                       # Actual ASCII controls and literal escaped spellings
                       # must both fail before any filesystem operation.
                       '/srv/actual\nnewline', '/srv/actual\x00nul',
                       '/srv/evil\\nline', '/srv/data\\x00',
                       '/srv/disk\\040escaped', '', ' /srv/data'):
            with self.subTest(target=repr(target)), self.assertRaises(ValueError):
                module.review_target(report, target)
        for gib in (0, -1, 100001, True, 1.5):
            with self.subTest(gib=gib), self.assertRaises(ValueError):
                module.review_target(report, '/srv/data', minimum_free_gib=gib)

    def test_cli_exact_review_json_does_not_approve_target(self):
        from unittest.mock import patch
        from io import StringIO
        import json
        report = self.inventory(mount('/', '8:1') + mount('/srv/test', '8:3'))
        out = StringIO()
        with patch.object(module, 'inventory', return_value=report), patch('sys.stdout', out):
            self.assertEqual(module.main(['--target', '/srv/test',
                                          '--minimum-free-gib', '250', '--json']), 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result['status'], 'not_recommended')
        self.assertIn('below_required_free_space', result['warnings'])
        self.assertFalse(result['changes_performed'])

    def test_escaped_spaces_are_safe_to_display(self):
        mounts = self.inventory(mount('/', '8:1') +
                                mount('/media/My\\040Disk', '8:5'))
        self.assertEqual(mounts['mounts'][0]['mountpoint'], '/media/My Disk')
        # Decoded space is unambiguous and still reviewable; raw backslash
        # escape syntax is intentionally forbidden at the operator boundary.
        safe = module.review_target(mounts, '/media/My Disk')
        self.assertEqual(safe['status'], 'review_required')
        self.assertFalse(safe['eligible_for_automated_backup'])


if __name__ == '__main__':
    unittest.main()
