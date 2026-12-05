"""B004: read-only API, local isolation, migration integrity and capabilities."""
import copy
from contextlib import closing, contextmanager
import http.client
import importlib.util
import json
import os
import pathlib
import sqlite3
import stat
import sys
import tempfile
import threading
import unittest
from functools import partial
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / 'src'))
spec = importlib.util.spec_from_file_location('nexus_core', HERE / 'src/nexus_core.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


@contextmanager
def db(path):
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            yield connection


class ConfigAndSchema(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = pathlib.Path(self.temporary.name) / 'database' / 'state.sqlite3'

    def test_new_database_has_migrations(self):
        result = core.initialize_database(str(self.path))
        self.assertEqual(result['schema_version'], core.LATEST_SCHEMA)
        with db(self.path) as connection:
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 2)
            self.assertEqual(connection.execute('SELECT count(*) FROM schema_migrations').fetchone()[0], 2)
            self.assertEqual(connection.execute('SELECT name FROM sqlite_master WHERE name="module_preferences"').fetchone()[0], 'module_preferences')
        self.assertTrue(core.database_status(str(self.path)))

    def test_database_reinit_idempotent(self):
        core.initialize_database(str(self.path))
        with db(self.path) as conn:
            conn.execute("INSERT INTO settings VALUES('site_name','safe','2026-12-02')")
        core.initialize_database(str(self.path))
        with db(self.path) as conn:
            self.assertEqual(conn.execute('SELECT value FROM settings WHERE key="site_name"').fetchone()[0], 'safe')
            self.assertEqual(conn.execute('SELECT count(*) FROM schema_migrations').fetchone()[0], 2)

    def test_systemd_state_alias_and_direct_config_share_core_database(self):
        lib = pathlib.Path(self.temporary.name) / 'lib'
        real = lib / 'private/nexus-core'
        # Each directory needs its own mode; mkdir(parents=True) uses
        # the default mode for intermediate directories.
        lib.mkdir(mode=0o755)
        real.parent.mkdir(mode=0o700)
        real.mkdir(mode=0o700)
        alias = lib / 'nexus-core'
        alias.symlink_to('private/nexus-core')
        resolver = partial(core._runtime.database_path, lib=lib, state_directory=str(alias),
                           trusted_uid=os.geteuid(), service_uid=os.geteuid())
        config = pathlib.Path(self.temporary.name) / 'config.json'
        config.write_text(json.dumps({'database_path': str(alias / 'state.sqlite3')}))
        with patch.object(core._runtime, 'database_path', resolver):
            cfg = core.load_config(str(config))
            self.assertEqual(cfg['database_path'], str(real / 'state.sqlite3'))
            core.initialize_database(str(alias / 'state.sqlite3'))
            with db(real / 'state.sqlite3') as conn:
                conn.execute("INSERT INTO settings VALUES('retain','important','now')")
            core.initialize_database(str(real / 'state.sqlite3'))
            self.assertTrue(core.database_status(str(alias / 'state.sqlite3')))
            with db(real / 'state.sqlite3') as conn:
                self.assertEqual(conn.execute("SELECT value FROM settings WHERE key='retain'").fetchone()[0], 'important')

    def test_upgrades_v1_without_overwriting_settings(self):
        self.path.parent.mkdir()
        with db(self.path) as conn:
            for statement in core.MIGRATIONS[0][1]:
                conn.execute(statement)
            conn.execute('INSERT INTO schema_migrations VALUES(1, ?, ?)', (core.checksum(core.MIGRATIONS[0][1]), 'now'))
            conn.execute("INSERT INTO settings VALUES('retain','important','now')")
            conn.execute('PRAGMA user_version=1')
        core.initialize_database(str(self.path))
        self.assertTrue(core.database_status(str(self.path)))
        backups = list(self.path.parent.glob('*.before-v2-*'))
        self.assertEqual(len(backups), 1)
        with db(backups[0]) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 1)
        with db(self.path) as conn:
            self.assertEqual(conn.execute('SELECT value FROM settings WHERE key="retain"').fetchone()[0], 'important')
        self.assertEqual(stat.S_IMODE(os.stat(backups[0]).st_mode), 0o600)

    def test_future_schema_is_rejected(self):
        self.path.parent.mkdir()
        with db(self.path) as conn:
            conn.execute('PRAGMA user_version=99')
        with self.assertRaisesRegex(ValueError, 'newer'):
            core.initialize_database(str(self.path))
        with db(self.path) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 99)

    def test_checksum_mismatch_prevents_reuse(self):
        core.initialize_database(str(self.path))
        with db(self.path) as conn:
            conn.execute("UPDATE schema_migrations SET checksum='tampered' WHERE version=1")
        with self.assertRaisesRegex(ValueError, 'mismatched'):
            core.initialize_database(str(self.path))
        self.assertFalse(core.database_status(str(self.path)))

    def test_unknown_tables_prevent_reinitializing(self):
        self.path.parent.mkdir()
        with db(self.path) as conn:
            conn.execute('CREATE TABLE user_legacy_data(id INTEGER)')
        with self.assertRaisesRegex(ValueError, 'Unversioned'):
            core.initialize_database(str(self.path))

    def test_symlinked_database_is_rejected(self):
        target = pathlib.Path(self.temporary.name) / 'valuable.txt'
        target.write_text('do not change')
        self.path.parent.mkdir()
        self.path.symlink_to(target)
        with self.assertRaisesRegex(ValueError, 'symlinked'):
            core.initialize_database(str(self.path))
        self.assertEqual(target.read_text(), 'do not change')

    def test_database_is_private(self):
        core.initialize_database(str(self.path))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.path.parent).st_mode), 0o700)

    def test_missing_database_not_ready(self):
        self.assertFalse(core.database_status(str(self.path)))

    def test_load_config_loopback_and_unknown_keys(self):
        config = pathlib.Path(self.temporary.name) / 'config.json'
        for bad in ({'bind_host': '0.0.0.0'}, {'bind_host': '::1'}, {'bind_port': 80},
                    {'bind_port': True}, {'bind_port': '8767'}, {'unknown': 'key'},
                    {'database_path': 'relative.db'}):
            config.write_text(json.dumps(bad))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                core.load_config(str(config))
        config.write_text(json.dumps({'bind_host': '127.0.0.1', 'bind_port': 8767,
                                      'database_path': str(self.path)}))
        self.assertEqual(core.load_config(str(config))['database_path'], str(self.path))

    def test_manual_schema_mismatch_is_not_silent(self):
        core.initialize_database(str(self.path))
        with db(self.path) as conn:
            conn.execute('DELETE FROM schema_migrations WHERE version=2')
        self.assertFalse(core.database_status(str(self.path)))
        with self.assertRaises(ValueError):
            core.initialize_database(str(self.path))


class ReadOnlyAPI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(pathlib.Path(self.temp.name) / 'state.sqlite3')
        core.initialize_database(self.db)
        self.config = {'bind_host': '127.0.0.1', 'bind_port': 0, 'database_path': self.db}
        self.server = core.make_server(self.config, recovery_probe=lambda: True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.port = self.server.server_address[1]

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path, *, method='GET', host=None, body=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3)
        headers = {'Host': host or '127.0.0.1:' + str(self.config['bind_port'])}
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        contents = response.read()
        result = (response.status, contents, response.headers)
        connection.close()
        return result

    def test_health_and_readiness(self):
        for route in ('/healthz', '/readyz', '/api/v1/health'):
            with self.subTest(route=route):
                self.assertEqual(self.request(route)[0], 200)

    def test_status_is_explicitly_pre_auth(self):
        _, body, headers = self.request('/api/v1/about')
        data = json.loads(body)
        self.assertEqual(data['mode'], 'local_read_only_pre_auth')
        self.assertEqual(data['authentication'], 'not_implemented')
        self.assertEqual(data['privileged_operations'], 'disabled')
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertIsNone(headers.get('Access-Control-Allow-Origin'))

    def test_capabilities_never_promise_guardian_protection(self):
        status, body, _ = self.request('/api/v1/capabilities')
        self.assertEqual(status, 200)
        data = json.loads(body)
        modules = {x['id']: x for x in data['data']}
        self.assertEqual(modules['recovery']['state'], 'detected_unverified')
        self.assertFalse(modules['recovery']['data_verified'])
        self.assertEqual(modules['guardian']['state'], 'not_integrated')
        self.assertFalse(modules['guardian']['actions_enabled'])
        self.assertEqual(modules['core']['state'], 'ready_local_api')
        self.assertFalse(any(x['actions_enabled'] for x in modules.values()))

    def test_recovery_unavailable_reports_not_connected(self):
        modules = core.discover_capabilities(lambda: False)
        self.assertEqual(next(m['state'] for m in modules if m['id'] == 'recovery'), 'not_connected')

    def test_bad_recovery_probe_does_not_crash_core(self):
        self.assertEqual(core.discover_capabilities(lambda: (_ for _ in ()).throw(RuntimeError('offline')))[1]['state'], 'not_connected')

    def test_urbackup_prerequisites_route_is_read_only(self):
        observed = {'api_version': 'v1', 'source': 'local_dpkg_systemd_read_only',
                    'backup_engine_integrated': False, 'client_backups_verified': False}
        with patch.object(core, 'urbackup_sample', return_value=observed) as probe:
            status, body, headers = self.request('/api/v1/backup/urbackup')
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), observed)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            probe.assert_called_once_with()
            self.assertEqual(self.request('/api/v1/backup/urbackup', method='POST')[0], 405)

    def test_http_writes_denied(self):
        for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            with self.subTest(method=method):
                status, body, _ = self.request('/api/v1/capabilities', method=method, body='{}')
                self.assertEqual(status, 405)
                self.assertIn(b'read_only', body)

    def test_unknown_and_query_rejected(self):
        self.assertEqual(self.request('/not-a-route')[0], 404)
        self.assertEqual(self.request('/api/v1/capabilities?cmd=restart')[0], 400)

    def test_header_is_bounded_and_rejects_rebinding(self):
        self.assertEqual(self.request('/api/v1/about', host='evil.example:8767')[0], 403)
        self.assertEqual(self.request('/api/v1/about', host='localhost')[0], 200)
        _, _, headers = self.request('/api/v1/about')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(headers['X-Frame-Options'], 'DENY')

    def test_head_method_no_body(self):
        status, body, headers = self.request('/api/v1/about', method='HEAD')
        self.assertEqual(status, 200)
        self.assertFalse(body)
        self.assertTrue(int(headers['Content-Length']) > 0)

    def test_503_when_db_missing(self):
        os.rename(self.db, self.db + '.moved')
        self.assertEqual(self.request('/readyz')[0], 503)
        self.assertEqual(self.request('/api/v1/capabilities')[0], 503)

    def test_binding_to_any_interface_rejected(self):
        cfg = copy.deepcopy(self.config)
        cfg['bind_host'] = '0.0.0.0'
        with self.assertRaisesRegex(ValueError, 'loopback'):
            core.make_server(cfg)


if __name__ == '__main__':
    unittest.main()
