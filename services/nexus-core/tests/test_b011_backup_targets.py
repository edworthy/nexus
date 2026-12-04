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


def mount(mountpoint, dev='8:2', fs='ext4', options='rw', source='/dev/sdb1'):
    # mountinfo format: mount id, parent id, maj:min, root, mount, options, - fs source superopts
    return f'37 1 {dev} / {mountpoint} {options},relatime - {fs} {source} rw\n'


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

    def test_escaped_spaces_are_safe_to_display(self):
        mounts = self.inventory(mount('/', '8:1') +
                                mount('/media/My\\040Disk', '8:5'))
        self.assertEqual(mounts['mounts'][0]['mountpoint'], '/media/My Disk')


if __name__ == '__main__':
    unittest.main()
