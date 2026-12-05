"""Read-only block I/O observations using disposable fake sysfs files."""
from copy import deepcopy
import http.client
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'src' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

storage = load('activity_storage_test', 'nexus_disks.py')
core = load('activity_core_test', 'nexus_core.py')


class ActivityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / 'class/block/sda'
        (self.path / 'queue').mkdir(parents=True)
        (self.path / 'device').mkdir()
        (self.path / 'dev').write_text('8:0')
        (self.path / 'device/wwid').write_text('disk-one')
        (self.path / 'device/serial').write_text('serial-one')
        (self.path / 'queue/iostats').write_text('1')
        (self.path / 'queue/logical_block_size').write_text('4096')
        self.now = 100.0
        self.sampler = storage.DiskActivitySampler(self.root, lambda: self.now, udev_root=self.root/'udev')
        self.disk = {'name':'sda', 'sysfs_dev':'8:0', 'stable_id':'wwid:disk-one',
                     'wwid':'disk-one', 'serial':'serial-one', 'identity_status':'unique_reported', 'capacity_bytes':1000000}
        self.report = {'status':'available', 'disks':[self.disk], 'inventory_truncated':False}
        self.write_stats(100, 200)

    def write_stats(self, read, write):
        (self.path / 'stat').write_text(f'1 0 {read} 0 1 0 {write} 0 0 0 0\n')

    def sample(self, report=None):
        result = self.sampler.attach(deepcopy(self.report if report is None else report))
        return result['disks'][0]['io_activity'] if result['disks'] else None

    def test_rates_use_512_byte_sectors_and_keep_measured_zero(self):
        self.assertEqual(self.sample()['status'], 'warming_up')
        self.now += 2
        self.write_stats(108, 200)
        result = self.sample()
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['read_bytes_per_second'], 2048.0)
        self.assertEqual(result['write_bytes_per_second'], 0.0)
        self.assertEqual(result['interval_seconds'], 2.0)

    def test_short_interval_keeps_the_original_baseline(self):
        self.sample(); self.now += .5; self.write_stats(102, 202)
        self.assertEqual(self.sample()['reason'], 'short_interval')
        self.now += 1.5; self.write_stats(108, 204)
        result = self.sample()
        self.assertEqual(result['read_bytes_per_second'], 2048.0)
        self.assertEqual(result['write_bytes_per_second'], 1024.0)

    def test_counter_reset_gap_and_clock_rollback_warm_up(self):
        self.sample(); self.now += 3; self.write_stats(1, 2)
        self.assertEqual(self.sample()['reason'], 'counter_reset')
        self.now += 121; self.write_stats(2, 3)
        self.assertEqual(self.sample()['reason'], 'sample_gap')
        self.now -= 2; self.write_stats(3, 4)
        self.assertEqual(self.sample()['reason'], 'sample_gap')

    def test_reset_within_short_interval_cannot_reuse_old_baseline(self):
        self.sample(); self.now += .5; self.write_stats(1, 2)
        self.assertEqual(self.sample()['reason'], 'counter_reset')
        self.now += 2; self.write_stats(101, 202)
        result=self.sample()
        self.assertEqual(result['read_bytes_per_second'], 25600.0)
        self.assertEqual(result['write_bytes_per_second'], 51200.0)

    def test_identity_change_conflict_and_disappearance_clear_baselines(self):
        self.sample(); self.now += 5
        changed = deepcopy(self.report); changed['disks'][0]['stable_id'] = 'wwid:replacement'
        changed['disks'][0]['wwid'] = 'replacement'; (self.path / 'device/wwid').write_text('replacement')
        self.write_stats(101, 201)
        self.assertEqual(self.sample(changed)['reason'], 'first_sample')
        changed['disks'][0]['identity_status'] = 'duplicate_reported_id'
        self.assertEqual(self.sample(changed)['status'], 'unavailable')
        changed['disks'][0]['identity_status'] = 'unique_reported'; self.now += 5
        self.assertEqual(self.sample(changed)['reason'], 'first_sample')
        self.sampler.attach({'status':'available', 'disks':[]}); self.now += 5
        self.assertEqual(self.sample(changed)['reason'], 'first_sample')

    def test_changed_secondary_serial_invalidates_a_stale_report(self):
        self.sample(); self.now += 5
        (self.path / 'device/serial').write_text('replacement-serial')
        self.assertEqual(self.sample()['reason'],'device_changed')
        updated=deepcopy(self.report);updated['disks'][0]['serial']='replacement-serial'
        self.now += 5
        self.assertEqual(self.sample(updated)['reason'],'first_sample')

    def test_udev_only_identifiers_can_be_rechecked(self):
        (self.path / 'device/wwid').unlink();(self.path / 'device/serial').unlink()
        udev=self.root/'udev';udev.mkdir()
        (udev/'b8:0').write_text('E:ID_WWN=disk-one\nE:ID_SERIAL_SHORT=serial-one\n')
        self.assertEqual(self.sample()['reason'],'first_sample')
        self.now += 2;self.write_stats(108,204)
        self.assertEqual(self.sample()['read_bytes_per_second'],2048.0)

    def test_truncated_inventory_and_device_mismatch_are_not_measured(self):
        truncated = {**self.report, 'inventory_truncated':True}
        self.assertEqual(self.sample(truncated)['reason'], 'identity_unavailable')
        (self.path / 'dev').write_text('8:16')
        self.assertEqual(self.sample()['reason'], 'device_changed')
        (self.path / 'dev').write_text('8:0'); self.now += 5
        self.assertEqual(self.sample()['reason'], 'first_sample')

    def test_inconsistent_identity_is_unavailable(self):
        inconsistent=deepcopy(self.report)
        inconsistent['disks'][0]['wwid']=None
        self.assertEqual(self.sample(inconsistent)['reason'],'identity_unavailable')

    def test_missing_disabled_or_invalid_counters_are_unavailable(self):
        self.sample(); self.now += 5
        (self.path / 'queue/iostats').write_text('0')
        self.assertEqual(self.sample()['reason'], 'accounting_disabled')
        (self.path / 'queue/iostats').unlink()
        self.assertEqual(self.sample()['reason'], 'accounting_unavailable')
        (self.path / 'queue/iostats').write_text('1')
        (self.path / 'stat').write_text('1 2 bad')
        self.assertEqual(self.sample()['reason'], 'counter_unavailable')
        self.write_stats(102, 202); self.now += 5
        self.assertEqual(self.sample()['reason'], 'first_sample')

    def test_missing_inventory_resets_state(self):
        self.sample()
        self.sampler.attach({'status':'unavailable', 'disks':[]})
        self.now += 5; self.write_stats(110, 210)
        self.assertEqual(self.sample()['reason'], 'first_sample')


class RouteTests(unittest.TestCase):
    setUp = ActivityTests.setUp
    write_stats = ActivityTests.write_stats
    def run_route(self, monitor, second=False):
        database = self.root / 'state.sqlite3'
        core.initialize_database(str(database))
        cfg={'bind_host':'127.0.0.1','bind_port':0,'database_path':str(database)}
        server=core.make_server(cfg, network=object(), disk_activity=monitor)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join(timeout=2)))
        def request():
            connection=http.client.HTTPConnection('127.0.0.1',server.server_address[1],timeout=3)
            connection.request('GET','/api/v1/disks',headers={'Host':'127.0.0.1:0'})
            response=connection.getresponse(); result=(response.status,json.loads(response.read()))
            connection.close();return result
        with mock.patch.object(core,'disk_inventory',side_effect=lambda:deepcopy(self.report)):
            first=request()
            if second:
                self.now += 2;self.write_stats(108,204)
                return first,request()
            return first

    def test_endpoint_returns_observed_deltas(self):
        first,second=self.run_route(self.sampler,second=True)
        self.assertEqual(first[0],200)
        self.assertEqual(first[1]['disks'][0]['io_activity']['status'],'warming_up')
        self.assertEqual(second[0],200)
        self.assertEqual(second[1]['disks'][0]['io_activity']['read_bytes_per_second'],2048.0)

    def test_optional_collector_failure_does_not_hide_inventory(self):
        monitor=mock.Mock()
        monitor.attach.side_effect=ValueError('fixture')
        status,report=self.run_route(monitor)
        self.assertEqual(status,200)
        self.assertEqual(report['disks'][0]['io_activity']['reason'],'collector_error')
        monitor.reset.assert_called_once()

    def test_activity_is_omitted_when_it_would_exceed_proxy_limit(self):
        self.report={'status':'available','disks':[{'name':f'disk{i}','padding':'x'*930} for i in range(128)]}
        baseline=json.dumps(self.report,separators=(',',':'),sort_keys=True).encode()
        self.assertLess(len(baseline),core.DISK_PROXY_LIMIT)
        monitor=mock.Mock()
        def attach(report):
            for disk in report['disks']:
                disk['io_activity']=storage._io_state('available','measured',read=100.0,write=0.0,interval=30.0)
        monitor.attach.side_effect=attach
        status,report=self.run_route(monitor)
        self.assertEqual(status,200)
        self.assertEqual(report['io_activity_status'],'omitted_large_inventory')
        self.assertTrue(all('io_activity' not in disk for disk in report['disks']))
        self.assertLessEqual(len(json.dumps(report,separators=(',',':'),sort_keys=True).encode()),core.DISK_PROXY_LIMIT)
        monitor.reset.assert_called_once()


if __name__ == '__main__':
    unittest.main()
