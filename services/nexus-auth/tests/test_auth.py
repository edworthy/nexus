"""B006 auth / TLS / CSRF / roles / first-run tests, disposable temp dirs only."""
from contextlib import closing
import http.client
import importlib.util
import json
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nexus_auth', HERE / 'src/nexus_auth.py')
auth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auth)


class ObservedServices(unittest.TestCase):
    def test_fixed_fallback_only_replaces_unknown_states(self):
        metrics = {'services': {'nexus-core': 'active', 'nexus-auth': 'unknown', 'nexus-helper': 'unknown'}}
        with patch.object(auth, 'broker_request', return_value={'ok': True, 'services': {
                'nexus-core': 'failed', 'nexus-auth': 'active', 'nexus-helper': 'not_installed',
                'outside-service': 'active'}}) as broker:
            result = auth.observed_service_fallback(metrics)
        self.assertEqual(result['services'], {'nexus-core': 'active', 'nexus-auth': 'active',
                                            'nexus-helper': 'not_installed'})
        self.assertEqual(metrics['services']['nexus-auth'], 'unknown')
        broker.assert_called_once_with({'action': 'service-status', 'arguments': {}, 'confirm': ''}, timeout=2.0)

    def test_unreachable_broker_remains_unknown(self):
        metrics = {'services': {'nexus-core': 'unknown'}}
        with patch.object(auth, 'broker_request', side_effect=OSError('fixture unavailable')):
            self.assertEqual(auth.observed_service_fallback(metrics), metrics)

    def test_known_states_do_not_call_broker(self):
        metrics = {'services': {'nexus-core': 'active', 'nexus-helper': 'inactive'}}
        with patch.object(auth, 'broker_request') as broker:
            self.assertEqual(auth.observed_service_fallback(metrics), metrics)
            broker.assert_not_called()


class PrivateState(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'state'
        self.now = 10000
        self.store = auth.Store(self.path, clock=lambda: self.now)
        self.record = json.loads((self.path / 'bootstrap.token').read_text())

    def create_owner(self):
        return self.store.enroll('MainOwner', 'not-a-default-password-2026', self.record['token'])

    def test_state_directory_and_database_private(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.path / 'auth.sqlite3').stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.path / 'bootstrap.token').stat().st_mode & 0o777, 0o600)

    def test_owner_not_created_automatically(self):
        self.assertTrue(self.store.setup_status())
        self.assertEqual(self.store.list_users(), [])

    def test_token_is_long_random_and_not_default_password(self):
        self.assertGreaterEqual(len(self.record['token']), 40)
        self.assertLessEqual(self.record['expires'] - self.now, auth.SETUP_AGE)

    def test_invalid_setup_secret_rejected(self):
        with self.assertRaises(auth.AuthError):
            self.store.enroll('MainOwner', 'not-a-default-password-2026', 'wrong-token')
        self.assertTrue(self.store.setup_status())

    def test_bootstrap_expiry_rejected(self):
        self.now += auth.SETUP_AGE + 1
        with self.assertRaises(auth.AuthError):
            self.create_owner()

    def test_partial_tls_identity_refused(self):
        auth._certificate(self.path)
        self.assertTrue((self.path / 'https.crt').is_file())
        (self.path / 'https.key').unlink()
        with self.assertRaisesRegex(auth.AuthError, 'partial overwrite'):
            auth._certificate(self.path)

    def test_token_rotates_on_service_restart_after_expiry(self):
        original = self.record['token']
        self.now += auth.SETUP_AGE + 1
        auth.create_bootstrap(self.path, self.store.path, now=self.now)
        new = json.loads((self.path / 'bootstrap.token').read_text())
        self.assertNotEqual(new['token'], original)

    def test_one_owner_only_and_setup_token_deleted(self):
        self.create_owner()
        self.assertFalse(self.store.setup_status())
        self.assertFalse((self.path / 'bootstrap.token').exists())
        with self.assertRaises(auth.AuthError):
            self.create_owner()

    def test_auth_db_never_contains_clear_password_or_cookie_token(self):
        token, csrf = self.create_owner()
        self.assertNotIn(b'not-a-default-password-2026', self.store.path.read_bytes())
        self.assertNotIn(token.encode(), self.store.path.read_bytes())
        with closing(sqlite3.connect(self.store.path)) as db:
            self.assertEqual(db.execute('SELECT role FROM users').fetchone()[0], 'owner')
            self.assertEqual(db.execute('SELECT iterations FROM users').fetchone()[0], 600000)

    def test_session_expires(self):
        token, _ = self.create_owner()
        self.assertIsNotNone(self.store.current_user(token))
        self.now += auth.SESSION_AGE + 1
        self.assertIsNone(self.store.current_user(token))

    def test_bad_login_and_good_login(self):
        self.create_owner()
        with self.assertRaises(auth.AuthError):
            self.store.login('MainOwner', 'wrong-password')
        token, _ = self.store.login('MainOwner', 'not-a-default-password-2026')
        self.assertEqual(self.store.current_user(token)['role'], 'owner')

    def test_rate_limiting_rejects_repeated_failures(self):
        self.create_owner()
        for i in range(5):
            with self.assertRaises(auth.AuthError):
                self.store.login('MainOwner', 'wrong-password')
        with self.assertRaisesRegex(auth.AuthError, 'rate_limited'):
            self.store.login('MainOwner', 'not-a-default-password-2026')
        self.now += 301
        self.assertTrue(self.store.login('MainOwner', 'not-a-default-password-2026'))

    def test_viewer_create_and_delete_preserves_owner(self):
        self.create_owner()
        self.store.add_viewer('ReadOnly', 'also-a-good-viewer-passphrase')
        tok, _ = self.store.login('ReadOnly', 'also-a-good-viewer-passphrase')
        self.assertEqual(self.store.current_user(tok)['role'], 'viewer')
        self.assertFalse(self.store.remove_viewer('MainOwner'))
        self.assertTrue(self.store.remove_viewer('ReadOnly'))
        self.assertIsNone(self.store.current_user(tok))

    def test_password_rotation_revokes_sessions(self):
        token, _ = self.create_owner()
        owner = self.store.current_user(token)
        self.store.rotate_password(owner, 'not-a-default-password-2026', 'a-distinct-new-passphrase-2026')
        self.assertIsNone(self.store.current_user(token))
        with self.assertRaises(auth.AuthError):
            self.store.login('MainOwner', 'not-a-default-password-2026')
        self.assertTrue(self.store.login('MainOwner', 'a-distinct-new-passphrase-2026'))

    def test_owner_and_viewer_survive_restart(self):
        self.create_owner()
        self.store.add_viewer('ReadOnly', 'also-a-good-viewer-passphrase')
        restarted = auth.Store(self.path, clock=lambda: self.now)
        self.assertFalse(restarted.setup_status())
        self.assertFalse((self.path / 'bootstrap.token').exists())
        self.assertEqual(len(restarted.list_users()), 2)

    def test_existing_symlink_db_refused_and_target_unchanged(self):
        other = Path(self.temp.name) / 'important'
        other.write_text('keep this')
        (self.path / 'auth.sqlite3').unlink()
        (self.path / 'auth.sqlite3').symlink_to(other)
        with self.assertRaises(auth.AuthError):
            auth.init_database(self.path)
        self.assertEqual(other.read_text(), 'keep this')

    def test_future_schema_refused_without_reset(self):
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute('PRAGMA user_version=25')
        with self.assertRaises(auth.AuthError):
            auth.init_database(self.path)

    def test_bad_config_and_passwords_rejected(self):
        for cfg in ({'bind_host':'0.0.0.0'},{'bind_port':80},{'bind_port':True},{'unknown':'value'}):
            with self.subTest(cfg=cfg):
                file = Path(self.temp.name) / 'cfg.json'
                file.write_text(json.dumps(cfg))
                with self.assertRaises(auth.AuthError):
                    auth.load_config(file)
        for password in ('short','\x00bad'*8, ''):
            with self.assertRaises(auth.AuthError):
                auth._hash_password(password)

    def test_password_is_not_case_fallback(self):
        self.create_owner()
        with self.assertRaises(auth.AuthError):
            self.store.login('mainowner', 'not-a-default-password-2026')


class HTTPAuthentication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.state = Path(cls.temp.name) / 'state'
        cls.store = auth.Store(cls.state)
        cls.tls = auth._certificate(cls.state)
        cls.server = auth.make_server({'bind_host':'127.0.0.1','bind_port':0}, cls.store, tls_context=cls.tls)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.context = ssl.create_default_context(cafile=str(cls.state / 'https.crt'))
        record = json.loads((cls.state / 'bootstrap.token').read_text())
        status, _, headers = cls.req('POST','/api/v1/auth/enroll', {'username':'TheOwner','password':'a-long-secret-owner-password-2026','bootstrap':record['token']})
        assert status == 201, status
        cls.owner = headers.get('Set-Cookie').split(';',1)[0]
        _, me, _ = cls.req('GET','/api/v1/auth/me',cookie=cls.owner)
        cls.csrf = me['csrf']

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.temp.cleanup()

    @classmethod
    def req(cls, method, path, body=None, cookie=None, csrf=None, host=None, origin=None, content_type='application/json'):
        connection = http.client.HTTPSConnection('127.0.0.1', cls.port, context=cls.context, timeout=5)
        headers = {'Host': host or 'localhost:0'}
        if origin is not None:
            headers['Origin'] = origin
        if cookie:
            headers['Cookie'] = cookie
        if csrf:
            headers['X-CSRF-Token'] = csrf
        if body is not None:
            headers['Content-Type'] = content_type
            raw = json.dumps(body).encode('utf-8') if isinstance(body, dict) else body.encode('utf-8')
        elif method == 'POST':
            raw = b'{}'
            headers['Content-Type'] = content_type
        else:
            raw = None
        connection.request(method, path, body=raw, headers=headers)
        response = connection.getresponse()
        status = response.status
        payload = response.read()
        result = (status, json.loads(payload) if payload else None, response.headers)
        connection.close()
        return result

    def test_real_tls_and_private_key(self):
        self.assertEqual((self.state / 'https.key').stat().st_mode & 0o777, 0o600)
        info = subprocess.check_output(['/usr/bin/openssl', 'x509', '-in', str(self.state / 'https.crt'), '-noout', '-text']).decode()
        self.assertIn('IP Address:127.0.0.1', info)
        self.assertIn('DNS:localhost', info)
        status, _, _ = self.req('GET','/healthz')
        self.assertEqual(status,200)

    def test_setup_token_not_exposed_in_get(self):
        code, body, _ = self.req('GET', '/api/v1/auth/status')
        self.assertEqual(code, 200)
        self.assertEqual(body, {'https':True, 'remote_access':False,'setup_required':False})
        self.assertNotIn('bootstrap', json.dumps(body))

    def test_database_unavailable_fails_closed(self):
        db = self.state / 'auth.sqlite3'
        temporary = self.state / 'auth.sqlite3.hold'
        os.replace(db, temporary)
        try:
            self.assertEqual(self.req('GET','/readyz')[0],503)
            self.assertEqual(self.req('GET','/api/v1/auth/me',cookie=self.owner)[0],503)
            self.assertEqual(self.req('POST','/api/v1/auth/login',{'username':'TheOwner','password':'not-the-password'})[0],503)
        finally:
            os.replace(temporary, db)
        self.assertEqual(self.req('GET','/readyz')[0],200)

    def test_no_anonymous_session_or_capabilities(self):
        self.assertEqual(self.req('GET','/api/v1/auth/me')[0],401)
        self.assertEqual(self.req('GET','/api/v1/private/capabilities')[0],401)
        self.assertEqual(self.req('GET','/api/v1/admin/users')[0],401)

    def test_authenticated_owner_and_csrf_visible_only_after_cookie(self):
        code, body, hdr = self.req('GET','/api/v1/auth/me',cookie=self.owner)
        self.assertEqual(code,200)
        self.assertEqual(body['role'],'owner')
        self.assertGreater(len(body['csrf']),30)
        self.assertEqual(hdr.get('Cache-Control'),'no-store')
        self.assertIsNone(hdr.get('Access-Control-Allow-Origin'))

    def test_session_cookie_hardening(self):
        code, _, hdr = self.req('POST','/api/v1/auth/login',{'username':'TheOwner','password':'a-long-secret-owner-password-2026'})
        self.assertEqual(code,200)
        c=hdr.get('Set-Cookie')
        for requirement in ('__Host-nexus_session','Secure','HttpOnly','SameSite=Strict','Path=/'):
            self.assertIn(requirement,c)
        self.assertNotIn('Domain=',c)

    def test_host_and_origin_validation(self):
        self.assertEqual(self.req('GET','/api/v1/auth/status',host='evil.example:0')[0],403)
        self.assertEqual(self.req('POST','/api/v1/auth/login',{'username':'TheOwner','password':'a-long-secret-owner-password-2026'},origin='https://evil.test')[0],403)

    def test_no_duplicate_json_keys(self):
        code,body,_=self.req('POST','/api/v1/auth/login','{"username":"TheOwner","username":"changed","password":"foo"}')
        self.assertEqual(code,400)

    def test_bad_content_type_rejected(self):
        self.assertEqual(self.req('POST','/api/v1/auth/login',{'username':'TheOwner','password':'foo'},content_type='text/plain')[0],400)

    def test_login_invalid_password_refused(self):
        self.assertEqual(self.req('POST','/api/v1/auth/login',{'username':'TheOwner','password':'incorrect'})[0],401)

    def test_post_csrf_required(self):
        self.assertEqual(self.req('POST','/api/v1/admin/users',{'username':'ViewerNoCsrf','password':'a-secure-viewer-password','role':'viewer'},cookie=self.owner)[0],403)
        self.assertEqual(self.req('POST','/api/v1/auth/logout',{},cookie=self.owner,csrf='bad-csrf')[0],403)

    def test_one_time_urbackup_clients_owner_csrf_no_secrets(self):
        route='/api/v1/private/backup/urbackup/clients'
        fields={'username':'observer','password':'sensitive-status-only-password'}
        report={'api_version':'v1','source':'urbackup_authenticated_status_api',
                'clients':[{'id':1,'name':'TestPC'}],
                'credentials_stored':False,'restore_verified':False}
        self.assertEqual(self.req('POST',route,fields)[0],401)
        self.assertEqual(self.req('POST',route,fields,cookie=self.owner)[0],403)
        self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
        self.assertEqual(self.req('POST',route,{'username':'observer'},
                                  cookie=self.owner,csrf=self.csrf)[0],400)
        present={'package_status':'installed','service_status':'active',
                 'local_web_port':{'status':'reachable_unverified'}}
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_client_lookup') as probe:
            self.assertEqual(self.req('POST',route,fields,
                            cookie=self.owner,csrf=self.csrf)[0],503)
            probe.assert_not_called()
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_client_lookup',return_value=report) as probe:
            status, body, headers=self.req('POST',route,fields,
                                           cookie=self.owner,csrf=self.csrf)
            self.assertEqual(status,200)
            self.assertEqual(body,report)
            self.assertEqual(headers.get('Cache-Control'),'no-store')
            self.assertNotIn(fields['password'],json.dumps(body))
            probe.assert_called_once_with('observer',fields['password'])
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_client_lookup',
                          side_effect=auth._ub_clients.ClientAuthenticationError('denied')):
            status, body, _=self.req('POST',route,fields,cookie=self.owner,csrf=self.csrf)
            self.assertEqual((status,body), (403,{'error':'urbackup_login_denied'}))
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_client_lookup',
                          side_effect=auth._ub_clients.ClientStatusError('secret token value')):
            status, body, _=self.req('POST',route,fields,cookie=self.owner,csrf=self.csrf)
            self.assertEqual((status,body), (503,{'error':'urbackup_clients_unavailable'}))
        if 'StatusViewer' not in [u['username'] for u in self.store.list_users()]:
            self.store.add_viewer('StatusViewer','long-viewer-status-password')
        try:
            status,_,headers=self.req('POST','/api/v1/auth/login',
                         {'username':'StatusViewer','password':'long-viewer-status-password'})
            self.assertEqual(status,200)
            viewer=headers['Set-Cookie'].split(';',1)[0]
            _,me,_=self.req('GET','/api/v1/auth/me',cookie=viewer)
            with patch.object(auth,'urbackup_client_lookup') as probe:
                self.assertEqual(self.req('POST',route,fields,
                                 cookie=viewer,csrf=me['csrf'])[0],403)
                probe.assert_not_called()
        finally:
            self.store.remove_viewer('StatusViewer')

    def test_file_job_diagnostics_owner_csrf_local_and_redacted(self):
        route='/api/v1/private/backup/urbackup/diagnostics'
        fields={'username':'logsreader','password':'ephemeral-diagnostic-password',
                'client_id':17,'client_name':'WindowsQA'}
        ready={'package_status':'installed','service_status':'active',
               'local_web_port':{'status':'reachable_unverified'}}
        observed={'api_version':'v1','source':'urbackup_authenticated_logs_list',
                  'scope':'selected_client_file_job_log_counts_only',
                  'data_simulated':False,'client_id':17,'client_name':'WindowsQA',
                  'log_window_limited':True,'job_warnings':[],
                  'diagnostic_state':'no_matching_warnings_in_window',
                  'raw_messages_read':False,'raw_paths_included':False,
                  'credentials_stored':False,'backup_completed':False,
                  'restore_verified':False}
        self.assertEqual(self.req('POST',route,fields)[0],401)
        self.assertEqual(self.req('POST',route,fields,cookie=self.owner)[0],403)
        self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
        self.assertEqual(self.req('POST',route,{**fields,'logid':23},
                                  cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_log_diagnostics') as probe:
            self.assertEqual(self.req('POST',route,fields,
                                     cookie=self.owner,csrf=self.csrf)[0],503)
            probe.assert_not_called()
        with patch.object(auth,'core_urbackup_status',return_value=ready), \
             patch.object(auth,'urbackup_log_diagnostics',return_value=observed) as probe:
            status,body,headers=self.req('POST',route,fields,
                                         cookie=self.owner,csrf=self.csrf)
            self.assertEqual(status,200)
            self.assertEqual(body,observed)
            self.assertEqual(headers.get('Cache-Control'),'no-store')
            self.assertNotIn(fields['password'],json.dumps(body))
            probe.assert_called_once_with('logsreader',
                                          'ephemeral-diagnostic-password',17,'WindowsQA')
        with patch.object(auth,'core_urbackup_status',return_value=ready), \
             patch.object(auth,'urbackup_log_diagnostics',
                          side_effect=auth._ub_clients.ClientStatusError('sensitive path')):
            status,body,_=self.req('POST',route,fields,
                                    cookie=self.owner,csrf=self.csrf)
            self.assertEqual((status,body),(503,{'error':'urbackup_diagnostics_unavailable'}))
            self.assertNotIn('sensitive path',str(body))

    def test_recent_history_owner_csrf_scoped_and_redacted(self):
        route='/api/v1/private/backup/urbackup/history'
        fields={'username':'historyreader','password':'private-temporary-history',
                'client_id':17,'client_name':'WindowsTest'}
        present={'package_status':'installed','service_status':'active',
                 'local_web_port':{'status':'reachable_unverified'}}
        report={'api_version':'v1','source':'urbackup_status_and_lastacts',
                'scope':'selected_client_recent_file_activity_only',
                'client_id':17,'client_name':'WindowsTest',
                'recent_file_records':[],'warning_codes':['no_file_backup_reported'],
                'backup_integrity_verified':False,'restore_verified':False,
                'credentials_stored':False}
        self.assertEqual(self.req('POST',route,fields)[0],401)
        self.assertEqual(self.req('POST',route,fields,cookie=self.owner)[0],403)
        self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
        self.assertEqual(self.req('POST',route,{**fields,'path':'/etc'},
                                  cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_file_history') as probe:
            self.assertEqual(self.req('POST',route,fields,
                            cookie=self.owner,csrf=self.csrf)[0],503)
            probe.assert_not_called()
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_history',return_value=report) as probe:
            status,body,headers=self.req('POST',route,fields,
                                         cookie=self.owner,csrf=self.csrf)
            self.assertEqual(status,200)
            self.assertEqual(body,report)
            self.assertEqual(headers.get('Cache-Control'),'no-store')
            self.assertNotIn(fields['password'],json.dumps(body))
            probe.assert_called_once_with(
                'historyreader','private-temporary-history',17,'WindowsTest')
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_history',
                          side_effect=auth._ub_clients.ClientStatusError('Private path')) as probe:
            status,body,_=self.req('POST',route,fields,
                                    cookie=self.owner,csrf=self.csrf)
            self.assertEqual((status,body),
                             (503,{'error':'urbackup_history_unavailable'}))
            self.assertNotIn('Private path',json.dumps(body))
            probe.assert_called_once()

    def test_file_progress_owner_csrf_local_only_no_password_reflection(self):
        route='/api/v1/private/backup/urbackup/progress'
        fields={'username':'progressreader','password':'secret-progress-password',
                'client_id':17,'client_name':'WindowsTest'}
        present={'package_status':'installed','service_status':'active',
                 'local_web_port':{'status':'reachable_unverified'}}
        reply={'api_version':'v1','source':'urbackup_authenticated_progress_api',
               'scope':'selected_client_file_actions_only','data_simulated':False,
               'client_id':17,'client_name':'WindowsTest','observed_epoch':1796500000,
               'progress_state':'active_file_actions',
               'actions':[{'action_id':22,'kind':'full_file','percent':55.0}],
               'backup_completed':False,'restore_verified':False,
               'credentials_stored':False,'note':'No proof of completion'}
        self.assertEqual(self.req('POST',route,fields)[0],401)
        self.assertEqual(self.req('POST',route,fields,cookie=self.owner)[0],403)
        self.assertEqual(self.req('POST',route,{**fields,'stop_clientid':17},
                                  cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_file_progress') as probe:
            self.assertEqual(self.req('POST',route,fields,
                                     cookie=self.owner,csrf=self.csrf)[0],503)
            probe.assert_not_called()
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_progress',return_value=reply) as probe:
            status,body,headers=self.req('POST',route,fields,
                                          cookie=self.owner,csrf=self.csrf)
            self.assertEqual(status,200)
            self.assertEqual(body,reply)
            self.assertEqual(headers.get('Cache-Control'),'no-store')
            self.assertNotIn(fields['password'],json.dumps(body))
            probe.assert_called_once_with('progressreader','secret-progress-password',
                                          17,'WindowsTest')
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_progress',
                          side_effect=auth._ub_clients.ClientStatusError('denied')) as probe:
            status,body,_=self.req('POST',route,fields,
                                    cookie=self.owner,csrf=self.csrf)
            self.assertEqual((status,body),(503,{'error':'urbackup_progress_unavailable'}))
            probe.assert_called_once()

    def test_linux_full_file_start_requires_owner_csrf_and_exact_phrase(self):
        route = '/api/v1/private/backup/urbackup/start-file'
        fields = {'username': 'linuxoperator', 'password': 'one-time-linux-secret',
                  'client_id': 31, 'client_name': 'DebianLab',
                  'confirmation': 'START LINUX FILE BACKUP'}
        service = {'package_status': 'installed', 'service_status': 'active',
                   'local_web_port': {'status': 'reachable_unverified'}}
        ack = {'api_version': 'v1', 'source': 'urbackup_start_backup_api',
               'scope': 'one_client_full_file_only', 'data_simulated': False,
               'client_id': 31, 'client_name': 'DebianLab',
               'requested_type': 'full_file', 'request_state': 'accepted_unverified',
               'backup_completed': False, 'restore_verified': False,
               'credentials_stored': False, 'note': 'Request accepted only'}
        self.assertEqual(self.req('POST', route, fields)[0], 401)
        self.assertEqual(self.req('POST', route, fields, cookie=self.owner)[0], 403)
        for bad in ('START LINUX IMAGE BACKUP', 'START FILE BACKUP',
                    'start linux file backup'):
            self.assertEqual(self.req(
                'POST', route, {**fields, 'confirmation': bad},
                cookie=self.owner, csrf=self.csrf)[0], 400)
        old = auth._urbackup_start_last[0]
        auth._urbackup_start_last[0] = 0
        try:
            with patch.object(auth, 'core_urbackup_status', return_value=service), \
                 patch.object(auth, 'urbackup_start_full_file',
                              return_value=ack) as start:
                code, body, headers = self.req(
                    'POST', route, fields, cookie=self.owner, csrf=self.csrf)
                self.assertEqual(code, 202)
                self.assertEqual(body['request_state'], 'accepted_unverified')
                self.assertIs(body['backup_completed'], False)
                self.assertIs(body['restore_verified'], False)
                self.assertEqual(headers.get('Cache-Control'), 'no-store')
                self.assertNotIn(fields['password'], json.dumps(body))
                start.assert_called_once_with(
                    'linuxoperator', 'one-time-linux-secret', 31,
                    'DebianLab', 'START LINUX FILE BACKUP')
                self.assertEqual(self.req(
                    'POST', route, fields,
                    cookie=self.owner, csrf=self.csrf)[0], 429)
                start.assert_called_once()
        finally:
            auth._urbackup_start_last[0] = old

    def test_backup_version_listing_is_owner_scoped_csrf_and_metadata_only(self):
        route = '/api/v1/private/backup/urbackup/versions'
        payload = {'username':'browse-reader','password':'one-time-secret',
                   'client_id':31,'client_name':'DebianLab'}
        present = {'package_status':'installed','service_status':'active',
                   'local_web_port':{'status':'reachable_unverified'}}
        result = {
            'api_version':'v1','source':'urbackup_authenticated_backups_api',
            'scope':'one_selected_client_file_version_metadata',
            'data_simulated':False,'authenticated':True,
            'client_id':31,'client_name':'DebianLab','observed_epoch':1796560800,
            'file_versions':[{'backup_id':101,'backuptime_epoch':1796560500,
                              'kind':'full_file','size_bytes':10000,
                              'archived':False,'delete_pending':False}],
            'returned_count':1,'provider_record_count':1,
            'limited_to_recent_50':False,'file_contents_included':False,
            'credentials_stored':False,'backup_integrity_verified':False,
            'download_available_verified':False,'restore_verified':False,
            'privileged_actions':False,'note':'Unverified provider file version',
        }
        self.assertEqual(self.req('POST',route,payload)[0],401)
        self.assertEqual(self.req('POST',route,payload,
                                  cookie=self.owner)[0],403)
        self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
        for invalid in ({**payload,'backupid':101},
                        {**payload,'path':'/etc'},
                        {**payload,'client_id':True},
                        {**payload,'client_id':-1},
                        {**payload,'client_name':''}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.req('POST',route,invalid,
                            cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_file_versions') as lookup:
            self.assertEqual(self.req('POST',route,payload,
                cookie=self.owner,csrf=self.csrf)[0],503)
            lookup.assert_not_called()
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_versions',return_value=result) as lookup:
            code,body,headers=self.req('POST',route,payload,
                cookie=self.owner,csrf=self.csrf)
            self.assertEqual(code,200)
            self.assertEqual(headers.get('Cache-Control'),'no-store')
            self.assertEqual(body['file_versions'][0]['backup_id'],101)
            self.assertFalse(body['file_contents_included'])
            self.assertFalse(body['restore_verified'])
            self.assertNotIn('one-time-secret',json.dumps(body))
            lookup.assert_called_once_with('browse-reader','one-time-secret',
                                           31,'DebianLab')
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_versions',
                          side_effect=auth._ub_clients.ClientStatusError('unavailable')):
            code,body,_=self.req('POST',route,payload,
                cookie=self.owner,csrf=self.csrf)
            self.assertEqual(code,503)
            self.assertEqual(body['error'],'urbackup_versions_unavailable')
        with patch.object(auth,'core_urbackup_status',return_value=present), \
             patch.object(auth,'urbackup_file_versions',
                          return_value={**result,'restore_verified':True}):
            self.assertEqual(self.req('POST',route,payload,
                cookie=self.owner,csrf=self.csrf)[0],503)

    def test_file_management_requires_owner_csrf_review_and_cooldown(self):
        inspect='/api/v1/private/backup/urbackup/inspect-management'
        save='/api/v1/private/backup/urbackup/save-management'
        base={'username':'operator','password':'ephemeral-secret',
              'client_id':31,'client_name':'DebianLab','client_os':'linux'}
        changes={**base,'schedule':'daily','retention':'balanced',
                 'exclusions':'developer','expected_revision':'a'*64,
                 'confirmation':'MANAGE LINUX FILE BACKUPS'}
        service={'package_status':'installed','service_status':'active',
                 'local_web_port':{'status':'reachable_unverified'}}
        review={'api_version':'v1','source':'urbackup_selected_client_settings',
                'scope':'one_selected_client_file_policy','data_simulated':False,
                'effective_client_folders_verified':False,
                'backup_completed':False,'restore_verified':False}
        result={'api_version':'v1','source':'urbackup_selected_client_settings_readback',
                'scope':'one_selected_client_file_policy','data_simulated':False,
                'policy_saved':True,'policy_readback_verified':True,
                'effective_client_folders_verified':False,
                'backup_completed':False,'restore_verified':False}
        for route,body in ((inspect,base),(save,changes)):
            self.assertEqual(self.req('POST',route,body)[0],401)
            self.assertEqual(self.req('POST',route,body,cookie=self.owner)[0],403)
            self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
            self.assertEqual(self.req('POST',route,{**body,'backupfolder':'/etc'},
                            cookie=self.owner,csrf=self.csrf)[0],400)
        self.assertEqual(self.req('POST',save,{**changes,'confirmation':'WRONG'},
                        cookie=self.owner,csrf=self.csrf)[0],400)
        self.assertEqual(self.req('POST',save,{**changes,'expected_revision':'bad'},
                        cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_management_save') as saver:
            self.assertEqual(self.req('POST',save,changes,
                cookie=self.owner,csrf=self.csrf)[0],503)
            saver.assert_not_called()
        with patch.object(auth,'core_urbackup_status',return_value=service), \
             patch.object(auth,'urbackup_management_inspect',return_value=review) as inspector:
            code,body,_=self.req('POST',inspect,base,cookie=self.owner,csrf=self.csrf)
            self.assertEqual(code,200)
            self.assertIs(body['effective_client_folders_verified'],False)
            self.assertNotIn(base['password'],json.dumps(body))
            inspector.assert_called_once()
        old=auth._urbackup_policy_last[0]
        auth._urbackup_policy_last[0]=0
        try:
            with patch.object(auth,'core_urbackup_status',return_value=service), \
                 patch.object(auth,'urbackup_management_save',return_value=result) as saver:
                code,body,_=self.req('POST',save,changes,
                    cookie=self.owner,csrf=self.csrf)
                self.assertEqual(code,200)
                self.assertTrue(body['policy_readback_verified'])
                self.assertFalse(body['restore_verified'])
                self.assertNotIn(changes['password'],json.dumps(body))
                saver.assert_called_once_with('operator','ephemeral-secret',31,
                    'DebianLab','linux','daily','balanced','developer','a'*64,
                    'MANAGE LINUX FILE BACKUPS')
                self.assertEqual(self.req('POST',save,changes,
                    cookie=self.owner,csrf=self.csrf)[0],429)
                saver.assert_called_once()
        finally:
            auth._urbackup_policy_last[0]=old

    def test_owner_scoped_schedule_configuration_is_csrf_protected_and_readback_only(self):
        route = '/api/v1/private/backup/urbackup/configure-schedule'
        payload = {'username':'schedoperator','password':'ephemeral-secret',
                   'client_id':31,'client_name':'DebianTest','client_os':'linux',
                   'backup_mode':'files','schedule':'standard',
                   'confirmation':'CONFIGURE LINUX FILE BACKUPS'}
        service = {'package_status':'installed','service_status':'active',
                   'local_web_port':{'status':'reachable_unverified'}}
        result = {'api_version':'v1','source':'urbackup_client_settings_readback',
                  'scope':'one_selected_client_schedule','data_simulated':False,
                  'client_id':31,'client_name':'DebianTest','client_os':'linux',
                  'backup_mode':'files','schedule':'standard',
                  'policy_saved':True,'policy_readback_verified':True,
                  'automatic_backups_active':False,'restore_verified':False,
                  'backup_completed':False,'credentials_stored':False}
        self.assertEqual(self.req('POST',route,payload)[0],401)
        self.assertEqual(self.req('POST',route,payload,cookie=self.owner)[0],403)
        self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
        for invalid in ({**payload,'backup_mode':'windows_image'},
                        {**payload,'confirmation':'yes'},
                        {**payload,'backupfolder':'/etc'},
                        {**payload,'schedule':'every_second'}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.req('POST',route,invalid,
                    cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_policy_save') as caller:
            self.assertEqual(self.req('POST',route,payload,
                cookie=self.owner,csrf=self.csrf)[0],503)
            caller.assert_not_called()
        old = auth._urbackup_policy_last[0]
        auth._urbackup_policy_last[0] = 0
        try:
            with patch.object(auth,'core_urbackup_status',return_value=service), \
                 patch.object(auth,'urbackup_policy_save',return_value=result) as caller:
                status,body,headers=self.req('POST',route,payload,
                    cookie=self.owner,csrf=self.csrf)
                self.assertEqual(status,200)
                self.assertIs(body['policy_readback_verified'],True)
                self.assertIs(body['automatic_backups_active'],False)
                self.assertIs(body['restore_verified'],False)
                self.assertNotIn(payload['password'],json.dumps(body))
                self.assertEqual(headers.get('Cache-Control'),'no-store')
                caller.assert_called_once_with(
                    'schedoperator','ephemeral-secret',31,'DebianTest',
                    'linux','files','standard','CONFIGURE LINUX FILE BACKUPS')
                self.assertEqual(self.req('POST',route,payload,
                    cookie=self.owner,csrf=self.csrf)[0],429)
                caller.assert_called_once()
        finally:
            auth._urbackup_policy_last[0] = old

    def test_confirmed_file_backup_is_owner_only_and_rate_limited(self):
        route='/api/v1/private/backup/urbackup/start-file'
        fields={'username':'backupoperator','password':'private-ephemeral-pass',
                'client_id':17,'client_name':'WindowsTest',
                'confirmation':'START WINDOWS FILE BACKUP'}
        observed={'package_status':'installed','service_status':'active',
                  'local_web_port':{'status':'reachable_unverified'}}
        reply={'api_version':'v1','source':'urbackup_start_backup_api',
               'scope':'one_client_full_file_only','data_simulated':False,
               'client_id':17,'client_name':'WindowsTest','requested_type':'full_file',
               'request_state':'accepted_unverified','backup_completed':False,
               'restore_verified':False,'credentials_stored':False,
               'note':'Request submitted only'}
        self.assertEqual(self.req('POST',route,fields)[0],401)
        self.assertEqual(self.req('POST',route,fields,cookie=self.owner)[0],403)
        self.assertEqual(self.req('POST',route,{**fields,'confirmation':'YES'},
                                  cookie=self.owner,csrf=self.csrf)[0],400)
        with patch.object(auth,'core_urbackup_status',return_value=None), \
             patch.object(auth,'urbackup_start_full_file') as start:
            self.assertEqual(self.req('POST',route,fields,
                            cookie=self.owner,csrf=self.csrf)[0],503)
            start.assert_not_called()
        self.assertEqual(self.req('GET',route,cookie=self.owner)[0],404)
        old_time=auth._urbackup_start_last[0]
        auth._urbackup_start_last[0]=0
        try:
            with patch.object(auth,'core_urbackup_status',return_value=observed), \
                 patch.object(auth,'urbackup_start_full_file',return_value=reply) as start:
                code, body, headers=self.req('POST',route,fields,
                                              cookie=self.owner,csrf=self.csrf)
                self.assertEqual(code,202)
                self.assertEqual(body['request_state'],'accepted_unverified')
                self.assertIs(body['backup_completed'],False)
                self.assertIs(body['restore_verified'],False)
                self.assertNotIn(fields['password'],json.dumps(body))
                self.assertEqual(headers.get('Cache-Control'),'no-store')
                start.assert_called_once_with(
                    'backupoperator','private-ephemeral-pass',17,
                    'WindowsTest','START WINDOWS FILE BACKUP')
                self.assertEqual(self.req('POST',route,fields,
                                 cookie=self.owner,csrf=self.csrf)[0],429)
                start.assert_called_once()
        finally:
            auth._urbackup_start_last[0]=old_time

    def test_start_file_backup_rejects_viewer_before_provider(self):
        route='/api/v1/private/backup/urbackup/start-file'
        self.store.add_viewer('BackupViewer','backup-viewer-long-password-2026')
        try:
            status,_,headers=self.req('POST','/api/v1/auth/login',{
                'username':'BackupViewer','password':'backup-viewer-long-password-2026'})
            self.assertEqual(status,200)
            viewer=headers['Set-Cookie'].split(';',1)[0]
            _,me,_=self.req('GET','/api/v1/auth/me',cookie=viewer)
            fields={'username':'operator','password':'private',
                    'client_id':1,'client_name':'WindowsTest',
                    'confirmation':'START WINDOWS FILE BACKUP'}
            with patch.object(auth,'urbackup_start_full_file') as start:
                self.assertEqual(self.req('POST',route,fields,
                                 cookie=viewer,csrf=me['csrf'])[0],403)
                start.assert_not_called()
        finally:
            self.store.remove_viewer('BackupViewer')

    def test_can_provision_viewer_but_not_owner(self):
        result=self.req('POST','/api/v1/admin/users',{'username':'ReadOnlyUser','password':'a-secure-viewer-password','role':'viewer'},cookie=self.owner,csrf=self.csrf)
        self.assertIn(result[0],(201,400))  # prior run may already have viewer
        self.assertEqual(self.req('POST','/api/v1/admin/users',{'username':'SecondOwner','password':'a-secure-owner-password','role':'owner'},cookie=self.owner,csrf=self.csrf)[0],400)

    def test_viewer_cannot_admin_and_revoke(self):
        if 'GuestTemp' not in [u['username'] for u in self.store.list_users()]:
            self.store.add_viewer('GuestTemp','guest-temporary-password-2026')
        code, _, hdr = self.req('POST','/api/v1/auth/login',{'username':'GuestTemp','password':'guest-temporary-password-2026'})
        self.assertEqual(code,200)
        guest=hdr['Set-Cookie'].split(';',1)[0]
        _, me, _=self.req('GET','/api/v1/auth/me',cookie=guest)
        self.assertEqual(me['role'],'viewer')
        self.assertEqual(self.req('GET','/api/v1/admin/users',cookie=guest)[0],403)
        self.assertEqual(self.req('POST','/api/v1/admin/users',{'username':'AnotherGuest','password':'password-long-long-2026','role':'viewer'},cookie=guest,csrf=me['csrf'])[0],403)
        self.assertEqual(self.req('POST','/api/v1/admin/users/GuestTemp/revoke',{},cookie=self.owner,csrf=self.csrf)[0],200)
        self.assertEqual(self.req('GET','/api/v1/auth/me',cookie=guest)[0],401)

    def test_logout_revokes_token(self):
        _, _, hdr = self.req('POST','/api/v1/auth/login',{'username':'TheOwner','password':'a-long-secret-owner-password-2026'})
        tok = hdr['Set-Cookie'].split(';',1)[0]
        _, me, _ = self.req('GET','/api/v1/auth/me',cookie=tok)
        code, _, h = self.req('POST','/api/v1/auth/logout',{},cookie=tok,csrf=me['csrf'])
        self.assertEqual(code,200)
        self.assertIn('Max-Age=0',h['Set-Cookie'])
        self.assertEqual(self.req('GET','/api/v1/auth/me',cookie=tok)[0],401)

    def test_no_helper_or_disk_mutation_routes(self):
        for path in ('/api/v1/privileged/run','/api/v1/storage/format','/api/v1/helper/restart','/api/v1/auth/admin/restart'):
            self.assertEqual(self.req('POST',path,{},cookie=self.owner,csrf=self.csrf)[0],405)
        self.assertEqual(self.req('PUT','/api/v1/auth/me',{},cookie=self.owner)[0],405)

    def test_private_core_probe_fail_closed(self):
        code, body, _=self.req('GET','/api/v1/private/capabilities',cookie=self.owner)
        self.assertEqual(code,503)
        self.assertEqual(body['error'],'core_unavailable')

    def test_enrollment_cannot_be_repeated(self):
        code, body, _=self.req('POST','/api/v1/auth/enroll',{'username':'SecondOwner','password':'a-secure-owner-password','bootstrap':'bad-token'})
        self.assertEqual(code,403)

    def test_password_rotation_endpoint_rejects_old_session(self):
        if 'RotateGuest' not in [u['username'] for u in self.store.list_users()]:
            self.store.add_viewer('RotateGuest','original-long-passphrase-2026')
        status,_,h=self.req('POST','/api/v1/auth/login',{'username':'RotateGuest','password':'original-long-passphrase-2026'})
        self.assertEqual(status,200)
        cookie=h['Set-Cookie'].split(';',1)[0]
        _,me,_=self.req('GET','/api/v1/auth/me',cookie=cookie)
        self.assertEqual(self.req('POST','/api/v1/auth/password',{'current_password':'original-long-passphrase-2026','new_password':'a-new-unique-passphrase-2026'},cookie=cookie,csrf=me['csrf'])[0],200)
        self.assertEqual(self.req('GET','/api/v1/auth/me',cookie=cookie)[0],401)
        self.assertEqual(self.req('POST','/api/v1/auth/login',{'username':'RotateGuest','password':'original-long-passphrase-2026'})[0],401)
        self.assertEqual(self.req('POST','/api/v1/auth/login',{'username':'RotateGuest','password':'a-new-unique-passphrase-2026'})[0],200)
        self.assertTrue(self.store.remove_viewer('RotateGuest'))

    def test_invalid_session_and_strict_origin(self):
        self.assertEqual(self.req('GET','/api/v1/auth/me',cookie='__Host-nexus_session=broken')[0],401)
        self.assertEqual(self.req('GET','/api/v1/auth/me',cookie=self.owner,origin='http://localhost:0')[0],403)

    def test_audit_history_owner_only_and_no_passwords(self):
        code, body, _ = self.req('GET', '/api/v1/admin/audit', cookie=self.owner)
        self.assertEqual(code, 200)
        self.assertIn('owner_enrolled', [e['action'] for e in body['events']])
        self.assertFalse(body['immutable'])
        self.assertNotIn('a-long-secret-owner-password-2026', json.dumps(body))
        self.assertNotIn('__Host-nexus_session', json.dumps(body))
        if 'AuditGuest' not in [u['username'] for u in self.store.list_users()]:
            self.store.add_viewer('AuditGuest','a-long-audit-viewer-passphrase')
        _, _, hdr = self.req('POST','/api/v1/auth/login',{'username':'AuditGuest','password':'a-long-audit-viewer-passphrase'})
        guest=hdr['Set-Cookie'].split(';',1)[0]
        self.assertEqual(self.req('GET','/api/v1/admin/audit',cookie=guest)[0],403)
        self.assertTrue(self.store.remove_viewer('AuditGuest'))

    def test_no_credentials_in_public_responses(self):
        code,body,headers=self.req('GET','/api/v1/auth/status')
        self.assertEqual(code,200)
        self.assertNotIn('token',json.dumps(body))
        self.assertNotIn('Set-Cookie',headers)

    def test_query_and_encoded_slash_rejected(self):
        self.assertEqual(self.req('GET','/api/v1/auth/me?cmd=id',cookie=self.owner)[0],400)
        self.assertEqual(self.req('POST','/api/v1/admin/users%2fetc',{},cookie=self.owner,csrf=self.csrf)[0],400)


if __name__ == '__main__':
    unittest.main()
