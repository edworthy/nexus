"""B011 Auth forwards only one read-only Core endpoint and validates the response."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
import unittest

SRC = Path(__file__).resolve().parents[1] / 'src/nexus_auth.py'
SPEC = importlib.util.spec_from_file_location('nexus_auth_b011_proxy', SRC)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

PAYLOAD = {
    'api_version': 'v1',
    'source': 'linux_mountinfo_statvfs_read_only',
    'scope': 'nexus_host_local_mounts',
    'data_simulated': False, 'privileged_actions': False,
    'repository_status': 'not_configured', 'smb_status': 'not_configured',
    'mounts': [{'mountpoint': '/srv/backups', 'filesystem': 'ext4',
                'status': 'candidate_unverified', 'reasons': [],
                'eligible_for_automated_backup': False,
                'operator_must_verify_independent_disk': True}],
}


class Response:
    status = 200

    def __init__(self, body):
        self.body = body

    def read(self, limit):
        return self.body[:limit]

    def getheader(self, key, default=''):
        return 'application/json; charset=utf-8' if key == 'Content-Type' else default


class Connection:
    def __init__(self, host, port, timeout=2.0, body=None):
        if (host, port) != (module.CORE_HOST, module.CORE_PORT):
            raise AssertionError('Core proxy must use fixed local server')
        self.body = body or b'{}'
        self.closed = False

    def request(self, method, path, headers):
        assert method == 'GET'
        assert path == '/api/v1/backup/targets'
        assert headers == {'Host': '127.0.0.1:8767'}

    def getresponse(self):
        return Response(self.body)

    def close(self):
        self.closed = True


class B011ProxyTests(unittest.TestCase):
    def proxy(self, data):
        body = json.dumps(data).encode('utf-8')
        connections = []
        def connect(host, port, timeout=2.0):
            conn = Connection(host, port, timeout, body=body)
            connections.append(conn)
            return conn
        with patch.object(module.http.client, 'HTTPConnection', connect):
            result = module.core_backup_targets()
        self.assertEqual(len(connections), 1)
        self.assertTrue(connections[0].closed)
        return result

    def test_unverified_mount_is_passed_through(self):
        data = self.proxy(PAYLOAD)
        self.assertEqual(data['mounts'][0]['mountpoint'], '/srv/backups')

    def test_remote_or_simulated_source_is_rejected(self):
        for changes in ({'source': 'not_linux'}, {'scope': 'remote'},
                        {'data_simulated': True}, {'privileged_actions': True},
                        {'repository_status': 'configured'}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.proxy({**PAYLOAD, **changes}))

    def test_auto_approved_or_bad_mount_is_rejected(self):
        for key, value in [('eligible_for_automated_backup', True),
                           ('operator_must_verify_independent_disk', False)]:
            item = dict(PAYLOAD['mounts'][0])
            item[key] = value
            self.assertIsNone(self.proxy({**PAYLOAD, 'mounts': [item]}))
        self.assertIsNone(self.proxy({**PAYLOAD, 'mounts': [None]}))
        self.assertIsNone(self.proxy({**PAYLOAD, 'mounts': [PAYLOAD['mounts'][0]] * 129}))


if __name__ == '__main__':
    unittest.main()
