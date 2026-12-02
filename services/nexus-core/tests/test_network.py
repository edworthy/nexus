"""B009 fixed-kernel RX/TX counters and read-only, durable host traffic history."""
from contextlib import closing
import http.client
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

SRC = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(SRC))
import nexus_network as net
spec = importlib.util.spec_from_file_location('nexus_core_network', SRC / 'nexus_core.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


class Clock:
    def __init__(self):
        self.t = 100.0
        self.wall = 1800000000.0
    def monotonic(self): return self.t
    def time(self): return self.wall
    def advance(self, sec):
        self.t += sec
        self.wall += sec


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.proc = self.root / 'proc'
        self.sys = self.root / 'sys'
        (self.proc / 'net').mkdir(parents=True)
        (self.proc / 'sys/kernel/random').mkdir(parents=True)
        (self.proc / 'sys/kernel/random/boot_id').write_text('01234567-89ab-cdef-0123-456789abcdef\n')
        self.nic = self.sys / 'class/net'
        (self.nic / 'eth0').mkdir(parents=True)
        (self.nic / 'eth0/device').symlink_to('/not-present-device')
        (self.nic / 'br0/bridge').mkdir(parents=True)
        (self.nic / 'eth0.100').mkdir(parents=True)
        (self.nic / 'eth0.100/uevent').write_text('DEVTYPE=vlan\n')
        (self.nic / 'veth0').mkdir(parents=True)
        self.clock = Clock()
        self.db = self.root / 'private/network.sqlite3'
        self.set_counts({'lo':(200,300),'eth0':(1000000,2000000),
                         'br0':(1000000,2000000),'eth0.100':(500000,500000),'veth0':(900,300)})
        self.monitor = self.make_monitor()

    def make_monitor(self):
        return net.NetworkMonitor(self.db,proc=self.proc,sys=self.sys,
                                  monotonic=self.clock.monotonic,wall=self.clock.time)

    def set_counts(self,counters):
        text='Inter-|   Receive                                                |  Transmit\n face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n'
        for name,(rx,tx) in counters.items():
            text+=f'{name:>8}: {rx} 0 0 0 0 0 0 0 {tx} 0 0 0 0 0 0 0\n'
        (self.proc/'net/dev').write_text(text)

    def next(self,counters,interval=10):
        self.clock.advance(interval);self.set_counts(counters);return self.monitor.sample()

    def test_parse_linux_fields_and_reject_loopback(self):
        found=net.parse_net_dev((self.proc/'net/dev').read_text())
        self.assertNotIn('lo',found)
        self.assertEqual(found['eth0'],(1000000,2000000))
        self.assertEqual(net.parse_net_dev('bad\nheaders\ninjected name: 1 2\n'),{})

    def test_initial_sample_is_warming_up_not_zero(self):
        sample=self.monitor.sample()
        self.assertEqual(sample['status'],'warming_up')
        self.assertIsNone(sample['physical_totals']['rx_mbps'])
        self.assertFalse(sample['data_simulated'])

    def test_rates_use_monotonic_deltas_in_mbps(self):
        self.monitor.sample()
        result=self.next({'lo':(400,500),'eth0':(11000000,7000000),
                          'br0':(11000000,7000000),'eth0.100':(3000000,1000000),'veth0':(1000,700)})
        self.assertEqual(result['physical_totals']['rx_mbps'],8.0)
        self.assertEqual(result['physical_totals']['tx_mbps'],4.0)
        eth=next(x for x in result['interfaces'] if x['name']=='eth0')
        self.assertEqual(eth['kind'],'physical')
        self.assertTrue(eth['physical_total'])
        self.assertEqual(next(x for x in result['interfaces'] if x['name']=='br0')['kind'],'bridge')
        self.assertFalse(next(x for x in result['interfaces'] if x['name']=='br0')['physical_total'])
        self.assertFalse(next(x for x in result['interfaces'] if x['name']=='eth0.100')['physical_total'])

    def test_persistent_five_minute_and_hourly_history(self):
        self.monitor.sample()
        self.next({'eth0':(11000000,7000000)})
        for p,sec in [('24h',300),('7d',3600)]:
            data=self.monitor.history(p)
            self.assertEqual(data['status'],'available')
            self.assertEqual(data['resolution_seconds'],sec)
            self.assertEqual(len(data['points']),1)
            self.assertEqual(data['points'][0]['rx_bytes'],10000000)
            self.assertEqual(data['points'][0]['tx_bytes'],5000000)
            self.assertEqual(data['points'][0]['observed_seconds'],10)
        again=self.make_monitor()
        self.assertEqual(again.history('24h')['points'],self.monitor.history('24h')['points'])
        self.assertIsNone(again.sample()['physical_totals']['rx_mbps'])
        self.assertEqual(again.history('24h')['points'][0]['rx_bytes'],10000000)

    def test_second_sample_in_bucket_accumulates_bytes(self):
        self.monitor.sample()
        self.next({'eth0':(2000000,4000000)})
        self.next({'eth0':(4000000,7000000)})
        data=self.monitor.history('24h')['points']
        self.assertEqual(len(data),1)
        self.assertEqual(data[0]['rx_bytes'],3000000)
        self.assertEqual(data[0]['observed_seconds'],20)

    def test_counter_reset_and_device_disappearance_no_spike(self):
        self.monitor.sample()
        self.next({'eth0':(2000000,4000000)})
        reset=self.next({'eth0':(500,700)})
        self.assertEqual(reset['status'],'warming_up')
        self.assertEqual(self.monitor.history('24h')['points'][0]['rx_bytes'],1000000)
        vanished=self.next({'br0':(200,100)})
        self.assertEqual(vanished['status'],'warming_up')
        rejoined=self.next({'eth0':(100,200)})
        self.assertIsNone(rejoined['physical_totals']['rx_mbps'])

    def test_large_suspend_gap_is_not_false_historical_traffic(self):
        self.monitor.sample()
        self.next({'eth0':(2000000,3000000)},interval=600)
        self.assertEqual(self.monitor.history('24h')['status'],'collecting')
        self.assertIsNone(self.monitor.live()['physical_totals']['rx_mbps'])

    def test_clock_jump_is_not_misattributed(self):
        self.monitor.sample()
        self.clock.t+=10
        self.clock.wall-=3600
        self.set_counts({'eth0':(2000000,3000000)})
        result=self.monitor.sample()
        self.assertEqual(result['physical_totals']['status'],'available')
        self.assertEqual(self.monitor.history('24h')['points'],[])

    def test_reboot_id_resets_baseline(self):
        self.monitor.sample()
        (self.proc/'sys/kernel/random/boot_id').write_text('ffffffff-ffff-ffff-ffff-ffffffffffff')
        result=self.next({'eth0':(2000000,3000000)})
        self.assertEqual(result['status'],'warming_up')
        self.assertEqual(self.monitor.history('24h')['points'],[])

    def test_stale_data_never_advertised_live(self):
        self.monitor.sample()
        self.next({'eth0':(2000000,4000000)})
        self.clock.advance(46)
        stale=self.monitor.live()
        self.assertEqual(stale['status'],'stale')
        self.assertIsNone(stale['physical_totals']['rx_mbps'])
        self.assertTrue(all(x['rx_mbps'] is None for x in stale['interfaces']))

    def test_missing_proc_file_is_unavailable(self):
        (self.proc/'net/dev').unlink()
        self.assertEqual(self.monitor.sample()['status'],'unavailable')
        self.assertEqual(self.monitor.history('7d')['status'],'collecting')

    def test_does_not_collect_ips_or_mac_addresses_or_destinations(self):
        sample=self.monitor.sample()
        result=json.dumps(sample)
        for banned in ('mac_address','ip_address','10.0.0.1','source_ip','destination_ip','http_url'):
            self.assertNotIn(banned,result)
        self.assertEqual(sample['web_destinations'],'not_collected')
        self.assertEqual(sample['client_attribution'],'not_available_without_gateway')

    def test_db_private_and_rejects_symlink(self):
        self.assertEqual(self.db.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.db.parent.stat().st_mode & 0o777,0o700)
        attack=self.root/'target.txt';attack.write_text('IMPORTANT')
        p=self.root/'fake.sqlite3';p.symlink_to(attack)
        with self.assertRaisesRegex(ValueError,'symlink'):
            net.NetworkMonitor(p)
        self.assertEqual(attack.read_text(),'IMPORTANT')

    def test_rejects_future_and_legacy_database(self):
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('PRAGMA user_version=2')
        with self.assertRaisesRegex(ValueError,'newer'):
            self.make_monitor()

    def test_history_rejects_arbitrary_period(self):
        for bad in ('../../../../etc/passwd','30d','all','24h?path=etc'):
            with self.assertRaises(ValueError): self.monitor.history(bad)

    def test_history_retention_not_unbounded(self):
        self.monitor.sample()
        self.next({'eth0':(2000000,4000000)})
        self.clock.advance(86400*9)
        self.monitor.sample()
        self.next({'eth0':(3000000,5000000)})
        with closing(sqlite3.connect(self.db)) as c:
            count=c.execute('SELECT count(*) FROM buckets').fetchone()[0]
        self.assertLessEqual(count,8)
        self.assertTrue(len(self.monitor.history('7d')['points'])<=168)


class CoreNetworkRoutes(Fixtures):
    def setUp(self):
        super().setUp()
        self.config={'bind_host':'127.0.0.1','bind_port':0,'database_path':str(self.root/'state.sqlite3')}
        core.initialize_database(self.config['database_path'])
        self.server=core.make_server(self.config,network=self.monitor)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)

    def get(self,path,method='GET'):
        with closing(http.client.HTTPConnection('127.0.0.1',self.server.server_address[1],timeout=3)) as c:
            c.request(method,path,headers={'Host':'127.0.0.1:0'})
            resp=c.getresponse();return resp.status,json.loads(resp.read())

    def test_fixed_read_only_routes(self):
        code,value=self.get('/api/v1/network/live')
        self.assertEqual(code,200)
        self.assertEqual(value['scope'],'nexus_host_interfaces_only')
        self.assertEqual(value['status'],'warming_up')
        for p in ('24h','7d'):
            self.assertEqual(self.get('/api/v1/network/history/'+p)[0],200)

    def test_unusable_network_history_does_not_disable_other_core_apis(self):
        import sqlite3
        self.stop()
        db = self.root/'network-history.sqlite3'
        with closing(sqlite3.connect(db)) as conn:
            conn.execute('PRAGMA user_version=55')
        # Preserve corrupted history; serve explicit unavailable instead.
        server = core.make_server(self.config)
        self.server = server
        self.thread = threading.Thread(target=server.serve_forever, daemon=True)
        self.thread.start()
        code,data=self.get('/api/v1/network/live')
        self.assertEqual(code,200)
        self.assertEqual(data['status'],'unavailable')
        self.assertEqual(data['history_recording'],'unavailable')
        self.assertEqual(self.get('/api/v1/health')[0],200)

    def test_query_writes_and_bad_urls_rejected(self):
        self.assertEqual(self.get('/api/v1/network/history/24h?interface=/etc/passwd')[0],400)
        self.assertEqual(self.get('/api/v1/network/history/30d')[0],404)
        self.assertEqual(self.get('/api/v1/network/live',method='POST')[0],405)
        self.assertEqual(self.get('/api/v1/network/live',method='PUT')[0],405)
        self.assertEqual(self.get('/api/v1/network/live?host=example.com')[0],400)


if __name__=='__main__':unittest.main()
