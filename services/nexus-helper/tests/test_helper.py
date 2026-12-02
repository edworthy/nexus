"""B005 restricted privileged-helper protocol tests; no real systemctl actions."""
import importlib.util
import json
import os
import pathlib
import socket
import stat
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nexus_helper', ROOT / 'src/nexus_helper.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


def msg(value):
    return json.dumps(value, separators=(',', ':')).encode('utf-8')


def plan_request():
    return {'v': 1, 'op': 'plan', 'action': helper.ACTION, 'target': helper.TARGET}


def apply_request(plan, **changes):
    req = {'v': 1, 'op': 'apply', 'plan_id': plan['plan_id'],
           'token': plan['token'], 'consent': helper.CONSENT}
    req.update(changes)
    return req


class TestProtocol(unittest.TestCase):
    def test_status_and_audit_are_typed_and_strict(self):
        for op in ('status', 'audit_verify'):
            self.assertEqual(helper.decode_request(msg({'v': 1, 'op': op}))['op'], op)
        for raw in (b'{}', b'[]', b'', b'{', b'{"v":true,"op":"status"}',
                    b'{"v":1,"op":"status","script":"rm -rf /"}',
                    b'{"v":1,"op":"status","op":"plan"}',
                    b'{"v":1,"op":"status","extra":0}',
                    b'{"v":1,"op":"os.system"}', b'\xff',
                    b'{"v":1,"op":"status","n":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(helper.PolicyError):
                helper.decode_request(raw)

    def test_all_disk_network_and_generic_commands_denied(self):
        for action, target in (
            ('disk_format', '/dev/sda'), ('disk_mount', 'wwn-disk'),
            ('pool_remove', '/srv/nexus/storage'), ('command', '/bin/bash'),
            ('exec', 'systemctl --user'), ('service_try_restart', 'ssh.service'),
            ('service_stop', helper.TARGET), ('service_try_restart', '/dev/sda'),
        ):
            with self.subTest(action=action, target=target), self.assertRaises(helper.PolicyError):
                helper.decode_request(msg({'v': 1, 'op': 'plan', 'action': action, 'target': target}))

    def test_request_max_size(self):
        with self.assertRaises(helper.PolicyError):
            helper.decode_request(b'x' * (helper.MAX_REQUEST_BYTES + 1))

    def test_apply_required_fields_exact(self):
        for payload in ({'v': 1, 'op': 'apply', 'token': 'abc'},
                        {'v': 1, 'op': 'apply', 'plan_id': 123, 'token': 'a', 'consent': 'b'},
                        {'v': 1, 'op': 'apply', 'plan_id': 'x', 'token': 'y', 'consent': 'z', 'shell': 'foo'}):
            with self.subTest(payload=payload), self.assertRaises(helper.PolicyError):
                helper.decode_request(msg(payload))

    def test_recovery_command_has_fixed_executable_and_no_shell(self):
        with patch.object(helper.subprocess, 'run') as invoke:
            helper.fixed_restart()
            cmd = invoke.call_args.args[0]
            self.assertEqual(cmd, ('/usr/bin/systemctl', 'try-restart', 'nexus-recovery.service'))
            self.assertFalse(invoke.call_args.kwargs['shell'])
            self.assertEqual(invoke.call_args.kwargs['timeout'], 15)

    def test_production_config_is_fixed(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'config.json'
            p.write_text('{"socket_path":"/tmp/open.sock"}')
            with self.assertRaises(helper.PolicyError):
                helper.load_config(str(p))
            p.write_text('{"socket_path":"/run/nexus-helper/control.sock","audit_path":"/var/log/nexus-helper/audit.jsonl"}')
            self.assertEqual(helper.load_config(str(p))['audit_path'], helper.AUDIT_PATH)
            p.write_text('{"allowed_uids":[1000]}')
            with self.assertRaises(helper.PolicyError):
                helper.load_config(str(p))


class HelperFixtures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = pathlib.Path(self.tmp.name)
        self.log_path = self.directory / 'audit.jsonl'
        self.audit = helper.AuditLog(str(self.log_path))
        self.addCleanup(self.audit.close)
        self.exec_count = 0
        self.clock = 1000.0
        def mock_execute():
            self.exec_count += 1
        self.service = helper.Operations(self.audit, execute=mock_execute,
                                         allowed_uids=(os.geteuid(),), now=lambda: self.clock)
        self.uid = os.geteuid()

    def ask(self, value, *, uid=None):
        return self.service.handle(msg(value), self.uid if uid is None else uid)

    def test_root_only_peer_default(self):
        normal = helper.Operations(self.audit, execute=lambda: None)
        res = normal.handle(msg({'v': 1, 'op': 'status'}), uid=1000)
        self.assertEqual(res['error'], 'peer_not_authorized')
        self.assertEqual(self.exec_count, 0)
        self.assertTrue(self.audit.verify()['tamper_evident'])

    def test_plan_is_dry_run_with_no_execution(self):
        p = self.ask(plan_request())
        self.assertTrue(p['dry_run'])
        self.assertFalse(p['executed'])
        self.assertEqual(p['action'], 'service_try_restart')
        self.assertEqual(p['consent_required'], 'RESTART nexus-recovery.service')
        self.assertEqual(self.exec_count, 0)

    def test_signed_token_and_exact_consent_required(self):
        p = self.ask(plan_request())
        bad = self.ask(apply_request(p, consent='yes'))
        self.assertFalse(bad['ok'])
        self.assertEqual(self.exec_count, 0)
        good = self.ask(apply_request(p))
        self.assertTrue(good['ok'])
        self.assertEqual(self.exec_count, 1)

    def test_expired_plan_is_not_executed(self):
        p = self.ask(plan_request())
        self.clock += helper.PLAN_TTL_SECONDS + 0.1
        self.assertEqual(self.ask(apply_request(p))['error'], 'approval_invalid_or_expired')
        self.assertEqual(self.exec_count, 0)

    def test_token_is_single_use(self):
        p = self.ask(plan_request())
        self.assertTrue(self.ask(apply_request(p))['ok'])
        self.assertFalse(self.ask(apply_request(p))['ok'])
        self.assertEqual(self.exec_count, 1)

    def test_wrong_token_denied(self):
        p = self.ask(plan_request())
        self.assertFalse(self.ask(apply_request(p, token='0' * 64))['ok'])
        self.assertTrue(self.ask(apply_request(p))['ok'])
        self.assertEqual(self.exec_count, 1)

    def test_wrong_peer_uid_denied(self):
        p = self.ask(plan_request())
        bad = self.ask(apply_request(p), uid=self.uid + 123)
        self.assertFalse(bad['ok'])
        self.assertEqual(self.exec_count, 0)
        self.assertTrue(self.ask(apply_request(p))['ok'])

    def test_exhaust_pending_plans(self):
        for _ in range(64):
            self.assertTrue(self.ask(plan_request())['ok'])
        self.assertEqual(self.ask(plan_request())['error'], 'too_many_pending_plans')
        self.clock += 61
        self.assertTrue(self.ask(plan_request())['ok'])

    def test_exec_failure_is_logged_and_not_replayed(self):
        def failure():
            raise subprocess.CalledProcessError(1, ['/usr/bin/systemctl'])
        self.service.execute = failure
        p = self.ask(plan_request())
        self.assertEqual(self.ask(apply_request(p))['error'], 'service_action_failed')
        self.assertFalse(self.ask(apply_request(p))['ok'])
        self.assertGreaterEqual(self.audit.verify()['events'], 4)

    def test_no_approval_token_leaked_into_audit(self):
        p = self.ask(plan_request())
        self.ask(apply_request(p))
        log = self.log_path.read_text()
        self.assertNotIn(p['token'], log)
        self.assertIn('execution_succeeded', log)
        self.assertNotIn('rm -rf', log)

    def test_audit_hash_chain_persists(self):
        self.ask(plan_request())
        self.ask({'v': 1, 'op': 'audit_verify'})
        result = self.audit.verify()
        self.assertGreater(result['events'], 0)
        self.assertEqual(len(result['last_hash']), 64)
        self.assertFalse(result['root_immutable'])
        other = helper.AuditLog(str(self.log_path))
        self.assertEqual(other.verify(), result)
        other.close()

    def test_corrupted_audit_fails_closed(self):
        self.ask(plan_request())
        data = self.log_path.read_text()
        self.log_path.write_text(data.replace('plan_issued', 'plan_forged'))
        with self.assertRaises(helper.PolicyError):
            self.audit.verify()
        with self.assertRaises(helper.PolicyError):
            helper.AuditLog(str(self.log_path))

    def test_log_modified_during_runtime_blocks_execution(self):
        p = self.ask(plan_request())
        text = self.log_path.read_text()
        self.log_path.write_text(text.replace('plan_issued', 'plan_forged'))
        with self.assertRaises(helper.PolicyError):
            self.ask(apply_request(p))
        self.assertEqual(self.exec_count, 0)

    def test_truncated_audit_fails_closed(self):
        self.ask(plan_request())
        with self.log_path.open('ab') as stream:
            stream.write(b'broken unfinished')
        with self.assertRaises(helper.PolicyError):
            self.audit.verify()

    def test_symlinked_audit_file_is_refused(self):
        marker = self.directory / 'keep.txt'
        marker.write_text('important')
        symlink = self.directory / 'link.jsonl'
        symlink.symlink_to(marker)
        with self.assertRaises(OSError):
            helper.AuditLog(str(symlink))
        self.assertEqual(marker.read_text(), 'important')

    def test_group_readable_audit_rejected(self):
        target = self.directory / 'loose.jsonl'
        target.write_text('')
        target.chmod(0o640)
        with self.assertRaises(helper.PolicyError):
            helper.AuditLog(str(target))

    def test_audit_directory_must_not_be_group_accessible(self):
        base = self.directory / 'loose'
        base.mkdir(mode=0o755)
        with self.assertRaises(helper.PolicyError):
            helper.AuditLog(str(base / 'log'))

    def test_real_af_unix_roundtrip_and_socket_permissions(self):
        path = str(self.directory / 'test.sock')
        server = helper.HelperServer(path, self.service)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.connect(path)
                sock.sendall(msg({'v': 1, 'op': 'status'}) + b'\n')
                got = json.loads(sock.makefile('rb').readline())
                self.assertTrue(got['ok'])
                self.assertFalse(got['disk_actions_enabled'])
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.connect(path)
                sock.sendall(msg(plan_request()) + b'\n')
                p = json.loads(sock.makefile('rb').readline())
                self.assertTrue(p['ok'])
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=2)
        self.assertFalse(os.path.lexists(path))

    def test_symlinked_socket_path_refused(self):
        target = self.directory / 'target'
        target.write_text('not a socket')
        path = self.directory / 'test.sock'
        path.symlink_to(target)
        with self.assertRaises(helper.PolicyError):
            helper.HelperServer(str(path), self.service)
        self.assertEqual(target.read_text(), 'not a socket')


if __name__ == '__main__':
    unittest.main()
