"""Alpha3-52: defend the local-only pairing boundary (no real backend)."""
from pathlib import Path
import importlib.util
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(SRC))
import client_pair as pairing

EMPTY = '{"internet_connected": false, "internet_status": "no_server", "servers": []}'
ONLINE = '{"internet_connected": true, "internet_status": "connected", "servers": [{"name": "backup.home", "internet_connection": true}]}'


def reply(value, code=0):
    return type('Result', (), {'returncode': code, 'stdout': value, 'stderr': ''})()


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.payload = {'server': 'backup.home', 'port': 55415,
                        'client_name': 'LinuxLaptop', 'auth_key': 'serverAuthKey001'}

    def test_accept_private_ip_and_hostname(self):
        self.assertEqual(pairing.valid_server('192.168.100.10'), '192.168.100.10')
        self.assertEqual(pairing.valid_server('Backup.Home'), 'backup.home')
        self.assertEqual(pairing.validate_pair_request(self.payload).port, 55415)

    def test_reject_untrusted_hosts_and_urls(self):
        for host in ('localhost', '127.0.0.1', 'http://backup', 'example.org:55415',
                     'some host', '--help', '0.0.0.0', '1.2.3.4/24', '255.255.255.255'):
            with self.subTest(host=host), self.assertRaises(pairing.PairError):
                pairing.valid_server(host)

    def test_reject_wrong_port_clientname_and_secret(self):
        for field, value in [('port', 55414), ('port', True), ('port', 0),
                             ('port', 65536), ('client_name', '-bad'),
                             ('client_name', 'with space'), ('auth_key', 'x'),
                             ('auth_key', 'key\npassword'), ('auth_key', None)]:
            with self.subTest(field=field, value=value), self.assertRaises(pairing.PairError):
                pairing.validate_pair_request({**self.payload, field: value})

    def test_reject_extra_keys(self):
        with self.assertRaises(pairing.PairError):
            pairing.validate_pair_request({**self.payload, 'command': '/bin/sh'})

    def test_reject_stale_unreadable_or_connected_client_before_any_write(self):
        for status in ('invalid', ONLINE, '{"internet_connected": false, "internet_status": "initializing", "servers": []}', '{"internet_connected": false, "internet_status": "connecting_failed", "servers": []}',
                       '{"internet_connected": false, "internet_status": "connected_local", "servers": [{"name": "different", "internet_connection": false}]}'):
            calls = []
            def fake(cli, argv, timeout=8):
                calls.append(argv)
                return reply(status)
            with self.subTest(status=status), self.assertRaises(pairing.PairError):
                pairing.apply_pairing(pairing.validate_pair_request(self.payload), cli='/usr/bin/urbackupclientctl', runner=fake)
            self.assertEqual(calls, [('status',)])

    def test_success_uses_single_fixed_allowlist_and_never_returns_secret(self):
        calls = []
        results = [reply(EMPTY), reply(''), reply(ONLINE)]
        def fake(cli, argv, timeout=8):
            calls.append((cli, argv))
            return results.pop(0)
        req = pairing.validate_pair_request(self.payload)
        result = pairing.apply_pairing(req, cli='/usr/bin/urbackupclientctl', runner=fake)
        self.assertEqual([v[1][0] for v in calls], ['status', 'set-settings', 'status'])
        self.assertEqual(calls[1][1], ('set-settings', '-k', 'internet_mode_enabled', '-v', 'true',
            '-k', 'internet_server', '-v', 'backup.home', '-k', 'internet_server_port', '-v', '55415',
            '-k', 'computername', '-v', 'LinuxLaptop', '-k', 'internet_authkey', '-v', 'serverAuthKey001'))
        self.assertTrue(result['connection_reported'])
        self.assertFalse(result['backup_completed'])
        self.assertFalse(result['server_identity_independently_verified'])
        self.assertNotIn('serverAuthKey001', json.dumps(result))

    def test_no_server_list_cannot_claim_connection_despite_connected_flag(self):
        misleading = '{"internet_connected": true, "internet_status": "connected", "servers": []}'
        results = [reply(EMPTY), reply(''), reply(misleading)]
        result = pairing.apply_pairing(pairing.validate_pair_request(self.payload),
            cli='/usr/bin/urbackupclientctl', runner=lambda *a, **kw: results.pop(0))
        self.assertEqual(result['status'], 'settings_submitted_unverified')
        self.assertFalse(result['connection_reported'])

    def test_timeout_or_error_never_retries_or_claims_connected(self):
        calls = []
        def fake(cli, argv, timeout=8):
            calls.append(argv)
            if argv[0] == 'set-settings':
                raise pairing.ClientError('timeout')
            return reply(EMPTY)
        result = pairing.apply_pairing(pairing.validate_pair_request(self.payload),
            cli='/usr/bin/urbackupclientctl', runner=fake)
        self.assertEqual(result['status'], 'outcome_unverified')
        self.assertEqual(len(calls), 2)
        self.assertNotIn('serverAuthKey001', json.dumps(result))

    def test_helper_is_privilege_guarded_and_never_accepts_key_in_argv(self):
        spec = importlib.util.spec_from_file_location('nexus_pair_helper', SRC / 'pair_server.py')
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        with patch.object(helper.os, 'geteuid', return_value=1000):
            self.assertEqual(helper.main(['--pair']), 2)
        with patch.object(helper.os, 'geteuid', return_value=0), patch.dict(os.environ, {'PKEXEC_UID': '1000'}):
            self.assertEqual(helper.main(['--pair', self.payload['auth_key']]), 2)


if __name__ == '__main__':
    unittest.main()
