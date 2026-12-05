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

    def test_unreadable_sysfs_is_unavailable_not_an_empty_inventory(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'class/block').mkdir(parents=True)
            with mock.patch.object(Path,'iterdir',side_effect=PermissionError('fixture')):
                report=module.inventory(root)
            self.assertEqual(report['status'],'unavailable')
            self.assertEqual(report['disks'],[])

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


class B010UdevSmartTests(unittest.TestCase):
    def _fixture(self, root: Path, name='sda', dev='8:0', wwid='wwn-xyz'):
        disk = root / 'sys/class/block' / name
        (disk / 'device').mkdir(parents=True)
        (disk / 'queue').mkdir(exist_ok=True)
        (disk / 'holders').mkdir()
        (disk / 'device/wwid').write_text(wwid)
        (disk / 'dev').write_text(dev)
        (disk / 'size').write_text('2048')
        (disk / 'removable').write_text('0')
        (disk / 'ro').write_text('0')
        (disk / 'queue/rotational').write_text('0')
        return disk

    def test_udev_uuid_and_mountinfo_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            disk = self._fixture(root)
            part = disk / 'sda1'
            part.mkdir()
            (part / 'partition').write_text('1')
            (part / 'size').write_text('512')
            (part / 'dev').write_text('8:1')
            udev = root / 'udev'
            udev.mkdir()
            (udev / 'b8:1').write_text('E:ID_FS_TYPE=ext4\nE:ID_FS_UUID=UUID-123\nE:ID_PART_ENTRY_UUID=PART-ONE\n')
            proc = root / 'proc/self'
            proc.mkdir(parents=True)
            (proc / 'mountinfo').write_text('25 1 8:1 / /backups rw - ext4 /dev/sda1 rw\n')
            result = module.inventory(root / 'sys', udev_root=udev, proc_root=root / 'proc',
                                       smart_snapshot=root / 'missing.json')
            actual = result['disks'][0]
            self.assertEqual(actual['assignment'], 'mounted')
            self.assertEqual(actual['partitions'][0]['filesystem'], 'ext4')
            self.assertEqual(actual['partitions'][0]['filesystem_uuid'], 'UUID-123')
            self.assertEqual(actual['partitions'][0]['partition_uuid'], 'PART-ONE')
            self.assertEqual(actual['partitions'][0]['mountpoints'], ['/backups'])
            self.assertFalse(actual['eligible_for_pool'])

    def test_duplicate_identifiers_have_no_stable_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root, 'sda', '8:0', 'duplicated')
            self._fixture(root, 'sdb', '8:16', 'duplicated')
            report = module.inventory(root / 'sys', udev_root=root / 'udev',
                                      proc_root=root / 'proc', smart_snapshot=root / 'missing.json')
            self.assertEqual(report['device_count'], 2)
            for item in report['disks']:
                self.assertIsNone(item['stable_id'])
                self.assertEqual(item['identity_status'], 'duplicate_reported_id')

    def test_duplicate_secondary_serial_blocks_both_drives(self):
        import json
        import time
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first=self._fixture(root,'sda','8:0','wwn-first')
            second=self._fixture(root,'sdb','8:16','wwn-second')
            (first/'device/serial').write_text('SameSerial')
            (second/'device/serial').write_text('sameserial')
            snapshot=root/'smart.json'
            snapshot.write_text(json.dumps({'schema_version':1,'source':'smartctl_read_only','generated_at_epoch':time.time(),
                'devices':[{'name':'sda','sysfs_dev':'8:0','stable_id':'wwid:wwn-first',
                            'status':'available','health':'passed','temperature_c':34,'reason':'smartctl_reported'}]}))
            snapshot.chmod(0o644)
            report=module.inventory(root/'sys',udev_root=root/'udev',proc_root=root/'proc',smart_snapshot=snapshot,require_root_snapshot=False)
            for disk in report['disks']:
                self.assertIsNone(disk['stable_id'])
                self.assertEqual(disk['identity_status'],'duplicate_reported_id')
                self.assertIn('serial',disk['identity_conflicts'])
                self.assertEqual(disk['smart']['health'],'unknown')

    def test_serial_collision_detected_when_only_one_disk_has_wwid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            first=self._fixture(root,'sda','8:0','wwn-first')
            second=self._fixture(root,'sdb','8:16','')
            (first/'device/serial').write_text('shared-serial')
            (second/'device/serial').write_text('shared-serial')
            report=module.inventory(root/'sys',udev_root=root/'udev',proc_root=root/'proc',smart_snapshot=root/'none')
            self.assertTrue(all(d['identity_status']=='duplicate_reported_id' and d['stable_id'] is None for d in report['disks']))

    def test_equivalent_wwid_spellings_collide(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self._fixture(root,'sda','8:0','eui.50014EE2ABCDEF12')
            self._fixture(root,'sdb','8:16','wwn-0x50014ee2abcdef12')
            report=module.inventory(root/'sys',udev_root=root/'udev',proc_root=root/'proc',smart_snapshot=root/'none')
            for disk in report['disks']:
                self.assertEqual(disk['identity_status'],'duplicate_reported_id')
                self.assertIn('wwid',disk['identity_conflicts'])

    def test_placeholder_identifiers_are_not_stable_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            disk=self._fixture(root,'sda','8:0','0x0000000000000000')
            (disk/'device/serial').write_text('UNKNOWN')
            row=module.inventory(root/'sys',udev_root=root/'udev',proc_root=root/'proc',smart_snapshot=root/'none')['disks'][0]
            self.assertIsNone(row['stable_id'])
            self.assertEqual(row['identity_status'],'unavailable')

    def test_truncated_inventory_never_asserts_uniqueness(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,name in enumerate(('sda','sdb','sdc')):
                self._fixture(root,name,f'8:{i*16}',f'wwn-device-{i}')
            with mock.patch.object(module,'MAX_DISKS',2):
                report=module.inventory(root/'sys',udev_root=root/'udev',proc_root=root/'proc',smart_snapshot=root/'none')
            self.assertTrue(report['inventory_truncated'])
            self.assertEqual(len(report['disks']),2)
            self.assertTrue(all(d['stable_id'] is None and d['identity_status']=='inventory_incomplete' for d in report['disks']))

    def test_nonfinite_snapshot_time_never_reports_smart_health(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self._fixture(root)
            snapshot=root/'smart.json'
            payload={'schema_version':1,'source':'smartctl_read_only','generated_at_epoch':float('nan'),
                     'devices':[{'name':'sda','sysfs_dev':'8:0','stable_id':'wwid:wwn-xyz',
                                 'status':'available','health':'passed','temperature_c':34,'reason':'smartctl_reported'}]}
            snapshot.write_text(json.dumps(payload));snapshot.chmod(0o644)
            report=module.inventory(root/'sys',udev_root=root/'udev',proc_root=root/'proc',smart_snapshot=snapshot,require_root_snapshot=False)
            self.assertEqual(report['smart_monitoring'],'unavailable')
            self.assertEqual(report['disks'][0]['smart']['health'],'unknown')

    def test_candidate_is_never_authorised_for_pool(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            (root / 'proc/self').mkdir(parents=True)
            (root / 'proc/self/mountinfo').write_text('')
            report = module.inventory(root / 'sys', udev_root=root / 'udev',
                                      proc_root=root / 'proc', smart_snapshot=root / 'none')
            disk = report['disks'][0]
            self.assertEqual(disk['assignment'], 'candidate_unassigned_unverified')
            self.assertFalse(disk['eligible_for_pool'])

    def test_smart_snapshot_matches_sysfs_major_minor_and_expires(self):
        import json
        import time
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            snapshot = root / 'smart.json'
            payload = {'schema_version': 1, 'source': 'smartctl_read_only',
                       'generated_at_epoch': int(time.time()),
                       'devices': [{'name': 'sda', 'sysfs_dev': '8:0', 'stable_id': 'wwid:wwn-xyz', 'status': 'available',
                                    'health': 'passed', 'temperature_c': 34, 'reason': 'smartctl_reported'}]}
            snapshot.write_text(json.dumps(payload))
            # The real SMART writer explicitly sets mode 0644. A developer's
            # umask may be 0002, which otherwise creates an unsafe 0664 test
            # file that the security-conscious inventory correctly ignores.
            snapshot.chmod(0o644)
            kwargs = dict(udev_root=root / 'udev', proc_root=root / 'proc',
                          smart_snapshot=snapshot, require_root_snapshot=False)
            disk = module.inventory(root / 'sys', **kwargs)['disks'][0]
            self.assertEqual(disk['smart']['health'], 'passed')
            self.assertEqual(disk['smart']['temperature_c'], 34)
            payload['devices'][0]['stable_id'] = 'wwid:another-disk'
            snapshot.write_text(json.dumps(payload))
            self.assertEqual(module.inventory(root / 'sys', **kwargs)['disks'][0]['smart']['health'], 'unknown')
            payload['devices'][0]['stable_id'] = 'wwid:wwn-xyz'
            payload['devices'][0]['sysfs_dev'] = '8:99'
            snapshot.write_text(json.dumps(payload))
            self.assertEqual(module.inventory(root / 'sys', **kwargs)['disks'][0]['smart']['health'], 'unknown')
            payload['devices'][0]['sysfs_dev'] = '8:0'
            payload['generated_at_epoch'] -= 1500
            snapshot.write_text(json.dumps(payload))
            self.assertEqual(module.inventory(root / 'sys', **kwargs)['smart_monitoring'], 'stale')
            self.assertEqual(module.inventory(root / 'sys', **kwargs)['disks'][0]['smart']['health'], 'unknown')

    def test_insecure_snapshot_permission_is_ignored(self):
        import json
        import time
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            snapshot = root / 'smart.json'
            snapshot.write_text(json.dumps({'schema_version': 1, 'source': 'smartctl_read_only',
                'generated_at_epoch': int(time.time()), 'devices': []}))
            for unsafe_mode in (0o664, 0o666):
                # Group-writable snapshots remain untrusted even during tests
                # which deliberately waive the root-owner requirement.
                snapshot.chmod(unsafe_mode)
                report = module.inventory(root / 'sys', smart_snapshot=snapshot,
                    require_root_snapshot=False)
                with self.subTest(mode=oct(unsafe_mode)):
                    self.assertEqual(report['smart_monitoring'], 'unavailable')


class B010ProbeTests(unittest.TestCase):
    def test_conflicting_and_incomplete_identity_do_not_invoke_smartctl(self):
        from unittest import mock
        spec=importlib.util.spec_from_file_location('nexus_disk_probe_collision',SOURCE.with_name('nexus_disk_probe.py'))
        probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)
        inventory={'disks':[{'name':'sda','sysfs_dev':'8:0','stable_id':None},
                            {'name':'sdb','sysfs_dev':'8:16','stable_id':None}]}
        with mock.patch.object(probe.DISKS,'inventory',return_value=inventory):
            checker=mock.Mock(side_effect=AssertionError('SMART must not be invoked'))
            result=probe.sample(probe=checker)
        checker.assert_not_called()
        self.assertTrue(all(row['reason']=='identity_not_validated' for row in result['devices']))

    def test_safe_explicit_smartctl_argv_only(self):
        import os
        import stat
        import types
        import importlib.util
        probe_file = SOURCE.with_name('nexus_disk_probe.py')
        spec = importlib.util.spec_from_file_location('nexus_disk_probe_b010', probe_file)
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        commands = []
        def fake_run(args, **kwargs):
            commands.append(args)
            self.assertFalse(kwargs.get('shell', False))
            return types.SimpleNamespace(stdout=b'{"smart_status":{"passed":true},"temperature":{"current":32}}')
        fake_stat = lambda _: types.SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(8, 0))
        actual = probe.probe_one('sda', '8:0', run=fake_run, stat_fn=fake_stat)
        self.assertEqual(actual['health'], 'passed')
        self.assertEqual(actual['temperature_c'], 32)
        self.assertEqual(commands, [['/usr/sbin/smartctl', '-j', '-H', '-A', '-n', 'standby,0', '/dev/sda']])
        commands.clear()
        self.assertEqual(probe.probe_one('sda', '8:1', run=fake_run, stat_fn=fake_stat)['reason'], 'device_mismatch')
        self.assertEqual(commands, [])

    def test_standby_and_missing_health_never_show_green(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('nexus_disk_probe_b010_2', SOURCE.with_name('nexus_disk_probe.py'))
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        self.assertEqual(probe.decode_smart({'power_mode': 'STANDBY', 'smart_status': {'passed': True}})['health'], 'unknown')
        self.assertEqual(probe.decode_smart({'temperature': {'current': 37}})['health'], 'unknown')
        self.assertEqual(probe.decode_smart({'smart_status': {'passed': False}})['health'], 'failed')

if __name__ == '__main__':
    unittest.main()
