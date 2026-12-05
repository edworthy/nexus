"""B008: deterministic kernel fixture, no root, no real host writes."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock
from contextlib import closing
import http.client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import nexus_telemetry as t
spec = importlib.util.spec_from_file_location('nexus_core_b008', ROOT / 'src/nexus_core.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


class VFS:
    f_frsize=4096
    f_blocks=1000
    f_bfree=600
    f_bavail=550


class SyntheticLinux(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.proc=self.root/'proc'
        self.sys=self.root/'sys'
        self.proc.mkdir()
        self.sys.mkdir()
        (self.proc/'stat').write_text('cpu  200 10 80 710 0 0 0 0 0 0\n')
        (self.proc/'meminfo').write_text('MemTotal: 10000 kB\nMemAvailable: 3500 kB\nSwapTotal: 2000 kB\nSwapFree: 1500 kB\n')
        (self.proc/'uptime').write_text('1234.7 987.6\n')
        (self.root/'os-release').write_text('PRETTY_NAME="Nexus test Linux"\n')
        self.probed=[]
        def probe(unit):
            self.probed.append(unit)
            return 'active' if unit=='nexus-core.service' else 'inactive'
        self.reader=t.LinuxTelemetry(proc=self.proc,sys=self.sys,statvfs=lambda path:VFS(),service_probe=probe,os_release=self.root/'os-release')

    def test_cpu_uses_deltas_not_cumulative(self):
        first=self.reader.cpu()
        self.assertEqual(first['status'],'warming_up')
        self.assertIsNone(first['usage_percent'])
        (self.proc/'stat').write_text('cpu  240 10 100 790 0 0 0 0 0 0\n')
        second=self.reader.cpu()
        self.assertEqual(second['status'],'available')
        self.assertEqual(second['usage_percent'],42.9)

    def test_cpu_reset_does_not_fabricate_zero(self):
        self.reader.cpu()
        (self.proc/'stat').write_text('cpu  1 0 0 2 0 0 0 0\n')
        self.assertEqual(self.reader.cpu()['status'],'warming_up')
        self.assertIsNone(self.reader.cpu()['usage_percent'])

    def test_cpu_malformed_unavailable_and_recovery(self):
        (self.proc/'stat').write_text('wrong\n')
        self.assertEqual(self.reader.cpu()['status'],'unavailable')
        (self.proc/'stat').write_text('cpu  200 10 80 710 0 0 0 0\n')
        self.assertEqual(self.reader.cpu()['status'],'warming_up')

    def test_memory_uses_memavailable_and_swap(self):
        result=self.reader.memory()
        self.assertEqual(result['total_bytes'],10240000)
        self.assertEqual(result['used_bytes'],6656000)
        self.assertEqual(result['usage_percent'],65.0)
        self.assertEqual(result['swap_used_bytes'],512000)

    def test_invalid_memory_unavailable(self):
        (self.proc/'meminfo').write_text('MemTotal: 1000 kB\nMemAvailable: 2000 kB\n')
        self.assertEqual(self.reader.memory()['status'],'unavailable')
        self.assertIsNone(self.reader.memory()['used_bytes'])

    def test_uptime_rounded(self):
        self.assertEqual(self.reader.uptime()['seconds'],1235)
        (self.proc/'uptime').write_text('NaN unknown\n')
        self.assertEqual(self.reader.uptime()['status'],'unavailable')

    def test_root_fs_only_and_reserved_blocks(self):
        disk=self.reader.filesystem()
        self.assertEqual(disk['path'],'/')
        self.assertEqual(disk['used_bytes'],400*4096)
        self.assertEqual(disk['available_bytes'],550*4096)
        self.assertEqual(disk['status'],'available')

    def test_missing_statvfs_is_unavailable(self):
        self.reader.statvfs=lambda _: (_ for _ in ()).throw(OSError('no storage'))
        self.assertEqual(self.reader.filesystem()['status'],'unavailable')

    def test_hwmon_sensor_and_invalid_values(self):
        dev=self.sys/'class/hwmon/hwmon0'
        dev.mkdir(parents=True)
        (dev/'name').write_text('coretemp')
        (dev/'temp1_label').write_text('Package id 0')
        (dev/'temp1_input').write_text('54750')
        (dev/'temp2_input').write_text('900000')
        sensor=self.reader.temperatures()
        self.assertEqual(sensor['status'],'available')
        self.assertEqual(sensor['readings'],[{'label':'Package id 0','celsius':54.8,'source':'hwmon'}])

    def test_fallback_thermal_and_nonfinite_rejected(self):
        zone=self.sys/'class/thermal/thermal_zone0'
        zone.mkdir(parents=True)
        (zone/'type').write_text('x86_pkg_temp')
        (zone/'temp').write_text('48000')
        self.assertEqual(self.reader.temperatures()['readings'][0]['celsius'],48)
        (zone/'temp').write_text('nan')
        self.assertEqual(self.reader.temperatures()['status'],'unavailable')

    def test_sensor_labels_bounded_and_control_chars_removed(self):
        dev=self.sys/'class/hwmon/hwmon0';dev.mkdir(parents=True)
        (dev/'name').write_text('x'*200+'\n')
        (dev/'temp1_input').write_text('10000')
        self.assertEqual(len(self.reader.temperatures()['readings'][0]['label']),64)

    def test_service_allowlist(self):
        self.assertRaises(ValueError,t.probe_unit,'anything.service')
        statuses=self.reader.services()
        self.assertEqual(len(statuses),4)
        self.assertEqual(statuses['nexus-core'],'active')
        self.assertEqual(self.probed,list(t.UNIT_NAMES))

    def test_probed_systemctl_failure_is_unknown(self):
        self.reader.service_probe=lambda unit:'unexpected'
        self.assertEqual(set(self.reader.services().values()),{'unknown'})

    def test_debian_point_release_observed(self):
        (self.root/'os-release').write_text('ID=debian\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n')
        (self.root/'debian_version').write_text('13.8\n')
        self.assertEqual(self.reader.system()['debian_version'],'13.8')
        (self.root/'debian_version').write_text('trixie/sid\n')
        self.assertIsNone(self.reader.system()['debian_version'])

    def test_hardware_failure_does_not_remove_other_metrics(self):
        with mock.patch.object(t._host_hardware, 'graphics', side_effect=OSError('fixture sensor failed')):
            result=self.reader.sample()
        self.assertIsNone(result['graphics'])
        self.assertIn('graphics', result['unavailable'])
        self.assertEqual(result['memory']['status'],'available')

    def test_thread_and_device_details_are_integrated_and_measured(self):
        now=[10.0]
        self.reader.thread_sampler.clock=lambda:now[0]
        stat=self.proc/'stat'
        stat.write_text('cpu 10 0 10 80 0 0 0 0\ncpu0 10 0 10 80 0 0 0 0\n')
        cpu=self.sys/'devices/system/cpu/cpu0/cpufreq';cpu.mkdir(parents=True)
        (cpu/'scaling_cur_freq').write_text('3200000')
        device=self.sys/'class/drm/card0/device';device.mkdir(parents=True)
        (device/'vendor').write_text('0x1002');(device/'device').write_text('0x1636')
        driver=self.root/'amdgpu';driver.mkdir();(device/'driver').symlink_to(driver)
        hwmon=device/'hwmon/hwmon0';hwmon.mkdir(parents=True)
        (hwmon/'name').write_text('amdgpu');(hwmon/'power1_average').write_text('7500000')
        first=self.reader.sample()
        self.assertEqual(first['cpu_threads']['threads'][0]['status'],'warming_up')
        self.assertEqual(first['graphics'][0]['sensors']['reported_soc_power_w'],7.5)
        self.assertIsNone(first['graphics'][0]['sensors']['gpu_temperature_celsius'])
        now[0]+=5
        stat.write_text('cpu 20 0 10 90 0 0 0 0\ncpu0 20 0 10 90 0 0 0 0\n')
        second=self.reader.sample()
        self.assertEqual(second['cpu_threads']['threads'][0]['usage_percent'],50.0)
        self.assertEqual(second['cpu_threads']['threads'][0]['scaling_khz'],3200000)

    def test_detail_failures_do_not_remove_host_or_graphics(self):
        fake_gpu={'device':'card0','driver':'amdgpu'}
        with mock.patch.object(t._host_hardware,'graphics',return_value=[fake_gpu]), \
             mock.patch.object(self.reader.thread_sampler,'sample',side_effect=OSError('fixture')), \
             mock.patch.object(t._host_detail,'gpu_sensors',side_effect=OSError('fixture')):
            report=self.reader.sample()
        self.assertEqual(report['cpu_threads']['status'],'unavailable')
        self.assertIsNone(report['graphics'][0]['sensors'])
        self.assertEqual(report['memory']['status'],'available')

    def test_bounded_thread_details_fit_the_authenticated_proxy_limit(self):
        rows=[{'cpu':i,'usage_percent':50.0,'status':'available','scaling_khz':3200000,
               'governor':'g'*64,'driver':'d'*64} for i in range(128)]
        detail={'status':'available','threads':rows,'truncated':True,'frequency_source':'scaling_cur_freq'}
        with mock.patch.object(self.reader.thread_sampler,'sample',return_value=detail):
            report=self.reader.sample()
        self.assertLessEqual(len(json.dumps(report).encode('utf-8')),65536)

    def test_collector_returns_no_mock_data(self):
        result=self.reader.sample()
        self.assertFalse(result['data_simulated'])
        self.assertFalse(result['privileged_actions'])
        self.assertEqual(result['scope'],'nexus_host_only')
        self.assertIn('temperatures',result['unavailable'])
        self.assertNotIn('hostname',result)
        self.assertEqual(result['system']['os'],'Nexus test Linux')
        self.assertNotIn('nodename',result['system'])
        self.assertIn('hardware',result)
        self.assertEqual(result['graphics'],[])

    def test_support_bundle_never_exposes_raw_sensor_id(self):
        fake=self.reader.sample()
        fake['temperatures']['readings']=[{'label':'Serial 0123456789','celsius':50,'source':'hwmon'}]
        fake['hardware']={'product':'Private fixture machine'}
        fake['graphics']=[{'name':'Private fixture GPU'}]
        bundle=t.support_bundle(fake)
        self.assertNotIn('hardware',bundle['telemetry'])
        self.assertNotIn('graphics',bundle['telemetry'])
        self.assertNotIn('cpu_threads',bundle['telemetry'])
        text=json.dumps(bundle)
        self.assertNotIn('0123456789',text)
        self.assertEqual(bundle['format'],'nexus-redacted-support-bundle-v1')
        self.assertFalse(bundle['contains_secrets'])
        self.assertEqual(fake['temperatures']['readings'][0]['label'],'Serial 0123456789')


class CoreAPI(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        core.initialize_database(str(base/'state.sqlite3'))
        self.config={'bind_host':'127.0.0.1','bind_port':0,'database_path':str(base/'state.sqlite3')}
        self.metrics={ 'api_version':'v1','source':'linux_kernel_read_only','scope':'nexus_host_only',
            'sampled_at':'test', 'cpu':{'status':'warming_up','usage_percent':None},
            'temperatures':{'status':'unavailable','readings':[]},'data_simulated':False,'privileged_actions':False}
        class Fake:
            def sample(inner):return self.metrics
        self.server=core.make_server(self.config,recovery_probe=lambda:False,telemetry=Fake())
        self.port=self.server.server_address[1]
        thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(lambda:(self.server.shutdown(),self.server.server_close(),thread.join(timeout=2)))

    def request(self,path,method='GET',host='127.0.0.1:0'):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=3)
        c.request(method,path,headers={'Host':host})
        r=c.getresponse()
        status,body,heads=r.status,r.read(),r.headers
        c.close()
        return status,json.loads(body),heads

    def test_metric_endpoint_is_read_only_json_and_no_store(self):
        status,payload,headers=self.request('/api/v1/metrics')
        self.assertEqual(status,200)
        self.assertEqual(payload,self.metrics)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertIsNone(headers.get('Access-Control-Allow-Origin'))
        self.assertEqual(self.request('/api/v1/metrics','POST')[0],405)

    def test_diagnostics_use_redacted_bundle(self):
        code,data,_=self.request('/api/v1/diagnostics')
        self.assertEqual(code,200)
        self.assertEqual(data['format'],'nexus-redacted-support-bundle-v1')
        self.assertNotIn('hostnames',data)

    def test_remote_host_and_query_denied(self):
        self.assertEqual(self.request('/api/v1/metrics?host=other')[0],400)
        self.assertEqual(self.request('/api/v1/metrics',host='evil.example')[0],403)

    def test_metrics_fail_closed_when_database_unavailable(self):
        os.unlink(self.config['database_path'])
        self.assertEqual(self.request('/api/v1/metrics')[0],503)


if __name__=='__main__':unittest.main()
