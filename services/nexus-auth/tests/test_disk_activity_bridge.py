"""The fixed Core proxy preserves measured disk activity without inventing it."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('nexus_auth_disk_activity',ROOT/'src/nexus_auth.py')
auth=importlib.util.module_from_spec(spec);spec.loader.exec_module(auth)

class DiskActivityBridgeTests(unittest.TestCase):
    def test_proxy_preserves_measured_disk_rates(self):
        payload={'api_version':'v1','source':'linux_sysfs_read_only','scope':'nexus_host_block_devices_only',
                 'data_simulated':False,'status':'available','disks':[{'name':'sda',
                 'io_activity':{'status':'available','reason':'measured','read_bytes_per_second':2048,
                                'write_bytes_per_second':0,'interval_seconds':2}}]}
        response=mock.MagicMock();response.status=200;response.getheader.return_value='application/json'
        response.read.return_value=json.dumps(payload).encode()
        connection=mock.MagicMock();connection.getresponse.return_value=response
        with mock.patch.object(auth.http.client,'HTTPConnection',return_value=connection):
            self.assertEqual(auth.core_disks(),payload)
        connection.request.assert_called_once_with('GET','/api/v1/disks',headers={'Host':'127.0.0.1:8767'})

if __name__=='__main__':unittest.main()
