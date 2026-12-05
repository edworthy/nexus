#!/usr/bin/env python3
"""B006: local HTTPS owner setup and session gateway for Project Nexus.

No helper calls, disk operations, WAN binding, default owner or remote admin.
The B004 Core API remains read-only and is queried at a fixed loopback address.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import hmac
import http.client
from importlib.util import module_from_spec, spec_from_file_location
import ipaddress
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import ssl
import stat
import subprocess
import threading
import time
from urllib.parse import urlsplit

VERSION = '0.1.0-alpha.1'
API = 'v1'
COOKIE_NAME = '__Host-nexus_session'
SESSION_AGE = 8 * 60 * 60
SETUP_AGE = 15 * 60
MAX_JSON = 8192
HASH_ITERATIONS = 600000
MIN_PASSWORD = 14
MAX_PASSWORD = 1024
USERNAME = re.compile(r'^[A-Za-z][A-Za-z0-9_.-]{2,31}$')
SESSION_FORMAT = re.compile(r'^[A-Za-z0-9_-]{32,150}$')
CONFIG = {'bind_host': '127.0.0.1', 'bind_port': 8768}
LOG = logging.getLogger('nexus-auth')
# No user-supplied executable, URL, command or service target is accepted.
CORE_HOST, CORE_PORT = '127.0.0.1', 8767
# B007: Optional, root-owned, prebuilt React assets. Never accept a client path on disk.
WEB_ROOT = Path('/usr/share/nexus-web')
WEB_MAX_BYTES = 4 * 1024 * 1024
WEB_ASSET = re.compile(r'^[A-Za-z0-9_-]+\.(?:js|css)


class AuthError(ValueError):
    pass


def utc_time():
    return int(time.time())


def load_config(path=None):
    value = CONFIG.copy()
    if path is not None:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data, dict) or set(data) - set(CONFIG):
            raise AuthError('Unknown configuration keys')
        value.update(data)
    if value['bind_host'] != '127.0.0.1':
        raise AuthError('B006 must bind to loopback; LAN requires a later security review')
    if type(value['bind_port']) is not int or not 1024 <= value['bind_port'] <= 65535:
        raise AuthError('Invalid HTTPS port')
    return value


def regular_private(path, *, allow_missing=False):
    if path.is_symlink():
        raise AuthError('Refusing symlink in private auth state')
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        if allow_missing:
            return
        raise AuthError('Required private file missing') from None
    if not stat.S_ISREG(mode) or stat.S_IMODE(mode) & 0o077:
        raise AuthError('Private auth state must be a regular 0600 file')


def private_dir(directory):
    directory = Path(directory).resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not directory.is_dir() or stat.S_IMODE(directory.stat().st_mode) & 0o077:
        raise AuthError('State directory must be owner-only (0700)')
    return directory


def database_path(directory):
    return Path(directory) / 'auth.sqlite3'


def connect(path):
    regular_private(path)
    con = sqlite3.connect(str(path), timeout=10)
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=10000')
    return con


def init_database(directory):
    directory = private_dir(directory)
    path = database_path(directory)
    regular_private(path, allow_missing=True)
    if not path.exists():
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        os.close(fd)
    with closing(connect(path)) as db:
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > 1:
            raise AuthError('Refusing to downgrade future auth schema')
        if version == 0:
            preexisting = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            if preexisting:
                raise AuthError('Refusing unversioned existing account database')
            with db:
                db.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, role TEXT NOT NULL CHECK(role IN (\'owner\',\'viewer\')), salt TEXT NOT NULL, hash TEXT NOT NULL, iterations INTEGER NOT NULL CHECK(iterations >= 600000), created_at INTEGER NOT NULL)')
                db.execute("CREATE UNIQUE INDEX owner_once ON users(role) WHERE role='owner'")
                db.execute('CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, csrf_token TEXT NOT NULL, expires INTEGER NOT NULL, created_at INTEGER NOT NULL)')
                db.execute('CREATE TABLE auth_events (id INTEGER PRIMARY KEY, timestamp INTEGER NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL, subject TEXT NOT NULL)')
                db.execute('PRAGMA user_version=1')
        elif not all(db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone() for name in ('users', 'sessions', 'owner_once', 'auth_events')):
            raise AuthError('Auth schema incomplete; refusing to reset')
        if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise AuthError('Auth database failed integrity check')
    os.chmod(path, 0o600)
    return path


def _hash_password(password, salt=None):
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD or '\x00' in password:
        raise AuthError('Password must be 14 to 1024 characters')
    salt = salt or secrets.token_bytes(24)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, HASH_ITERATIONS)
    return salt.hex(), digest.hex()


def verify_password(password, salt, expected, iterations):
    if not isinstance(password, str) or len(password) > MAX_PASSWORD:
        return False
    if iterations < HASH_ITERATIONS:
        return False
    try:
        received = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), iterations)
        return hmac.compare_digest(received, bytes.fromhex(expected))
    except (ValueError, TypeError, OverflowError):
        return False


def _dummy_password_check(password):
    # Avoid large username-existence differences when login fails.
    candidate = password if isinstance(password, str) and len(password) <= MAX_PASSWORD else ''
    hashlib.pbkdf2_hmac('sha256', candidate.encode('utf-8'), b'\x00' * 24, HASH_ITERATIONS)


def owner_exists(path):
    with closing(connect(path)) as db:
        return bool(db.execute("SELECT 1 FROM users WHERE role='owner'").fetchone())


def _safe_write_exclusive(path, content):
    regular_private(path, allow_missing=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'w', encoding='ascii') as out:
        out.write(content)
        out.flush()
        os.fsync(out.fileno())


def create_bootstrap(directory, path, *, now=None):
    """Root may read token from private state dir; never expose in API/logs."""
    now = utc_time() if now is None else now
    token_file = Path(directory) / 'bootstrap.token'
    if owner_exists(path):
        if token_file.exists():
            token_file.unlink()
        return None
    if token_file.exists():
        regular_private(token_file)
        try:
            record = json.loads(token_file.read_text(encoding='ascii'))
            if set(record) == {'token', 'expires'} and isinstance(record['token'], str) and record['expires'] > now and record['expires'] <= now + SETUP_AGE:
                return token_file
        except (ValueError, KeyError, TypeError):
            pass
        token_file.unlink()
    _safe_write_exclusive(token_file, json.dumps({'token': secrets.token_urlsafe(36), 'expires': now + SETUP_AGE}))
    return token_file


def _session(db, user_id, now):
    token = secrets.token_urlsafe(36)
    csrf = secrets.token_urlsafe(36)
    db.execute('INSERT INTO sessions(token_hash,user_id,csrf_token,expires,created_at) VALUES(?,?,?,?,?)',
               (hashlib.sha256(token.encode('ascii')).hexdigest(), user_id, csrf, now + SESSION_AGE, now))
    return token, csrf


def _allowed_name(name):
    if not isinstance(name, str) or not USERNAME.fullmatch(name):
        raise AuthError('Username must use 3 to 32 ASCII letters, digits, underscore, dot or hyphen')
    return name


class Store:
    """Single-node, lock-serialized auth store. No recovery from erased user secrets."""
    def __init__(self, directory, *, clock=utc_time):
        self.dir = private_dir(directory)
        self.path = init_database(self.dir)
        self.clock = clock
        self.lock = threading.RLock()
        self.failures = {}
        create_bootstrap(self.dir, self.path, now=self.clock())

    def healthy(self):
        try:
            with self.lock, closing(connect(self.path)) as db:
                if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                    return False
                db.execute('SELECT id FROM users LIMIT 1').fetchone()
                db.execute('SELECT token_hash FROM sessions LIMIT 1').fetchone()
                db.execute('SELECT id FROM auth_events LIMIT 1').fetchone()
                return True
        except (OSError, sqlite3.Error, AuthError):
            return False

    def setup_status(self):
        with self.lock:
            return not owner_exists(self.path)

    def _event(self, db, action, actor, subject):
        # Operational history only: not hash-chained/immutable, and never secrets.
        db.execute('INSERT INTO auth_events(timestamp,action,actor,subject) VALUES(?,?,?,?)',
                   (self.clock(), action, actor, subject))

    def audit_history(self):
        with self.lock, closing(connect(self.path)) as db:
            return [{'timestamp': row[0], 'action': row[1], 'actor': row[2], 'subject': row[3]}
                    for row in db.execute('SELECT timestamp,action,actor,subject FROM auth_events ORDER BY id DESC LIMIT 100')]

    def _failure_key(self, user, address):
        return (str(address), str(user).lower()[:64])

    def _throttle(self, key, *, success):
        t = self.clock()
        if len(self.failures) >= 4096:
            self.failures = {k: v for k, v in self.failures.items() if t - v[1] < 300}
            if key not in self.failures and len(self.failures) >= 4096:
                raise AuthError('rate_limited')
        count, since = self.failures.get(key, (0, t))
        if t - since >= 300:
            count, since = 0, t
        if not success and count >= 5:
            raise AuthError('rate_limited')
        if success:
            self.failures.pop(key, None)
        else:
            self.failures[key] = (count + 1, since)

    def enroll(self, username, password, bootstrap, peer='127.0.0.1'):
        with self.lock:
            self._throttle(self._failure_key('setup', peer), success=False)
            _allowed_name(username)
            token_file = self.dir / 'bootstrap.token'
            if not isinstance(bootstrap, str) or not token_file.exists() or owner_exists(self.path):
                raise AuthError('invalid_bootstrap')
            regular_private(token_file)
            record = json.loads(token_file.read_text(encoding='ascii'))
            if self.clock() > record['expires'] or not hmac.compare_digest(bootstrap, record['token']):
                raise AuthError('invalid_bootstrap')
            salt, digest = _hash_password(password)
            with closing(connect(self.path)) as db:
                with db:
                    cursor = db.execute('INSERT INTO users(username,role,salt,hash,iterations,created_at) VALUES(?,?,?,?,?,?)',
                                        (username, 'owner', salt, digest, HASH_ITERATIONS, self.clock()))
                    token, csrf = _session(db, cursor.lastrowid, self.clock())
                    self._event(db, 'owner_enrolled', username, username)
            token_file.unlink()
            self._throttle(self._failure_key('setup', peer), success=True)
            return token, csrf

    def login(self, username, password, peer='127.0.0.1'):
        with self.lock:
            key = self._failure_key(username, peer)
            self._throttle(key, success=False)
            with closing(connect(self.path)) as db:
                account = db.execute('SELECT id,salt,hash,iterations FROM users WHERE username=?', (username,)).fetchone() if isinstance(username, str) else None
                if account is None:
                    _dummy_password_check(password)
                    raise AuthError('invalid_credentials')
                if not verify_password(password, *account[1:]):
                    raise AuthError('invalid_credentials')
                with db:
                    token, csrf = _session(db, account[0], self.clock())
                    self._event(db, 'login', username, username)
            self._throttle(key, success=True)
            return token, csrf

    def current_user(self, token):
        if not isinstance(token, str) or not SESSION_FORMAT.fullmatch(token):
            return None
        with self.lock, closing(connect(self.path)) as db:
            key = hashlib.sha256(token.encode('utf-8')).hexdigest()
            row = db.execute('SELECT users.id,users.username,users.role,sessions.csrf_token,sessions.expires FROM sessions JOIN users ON users.id=sessions.user_id WHERE sessions.token_hash=? AND sessions.expires>?', (key, self.clock())).fetchone()
            return {'id': row[0], 'username': row[1], 'role': row[2], 'csrf': row[3], 'expires': row[4]} if row else None

    def revoke(self, token):
        with self.lock, closing(connect(self.path)) as db:
            key = hashlib.sha256(token.encode('ascii')).hexdigest()
            actor = db.execute('SELECT users.username FROM sessions JOIN users ON sessions.user_id=users.id WHERE sessions.token_hash=?', (key,)).fetchone()
            with db:
                db.execute('DELETE FROM sessions WHERE token_hash=?', (key,))
                if actor:
                    self._event(db, 'logout', actor[0], actor[0])

    def add_viewer(self, username, password, *, actor='local_test'):
        _allowed_name(username)
        salt, digest = _hash_password(password)
        with self.lock, closing(connect(self.path)) as db:
            with db:
                db.execute('INSERT INTO users(username,role,salt,hash,iterations,created_at) VALUES(?,?,?,?,?,?)',
                           (username, 'viewer', salt, digest, HASH_ITERATIONS, self.clock()))
                self._event(db, 'viewer_created', actor, username)

    def list_users(self):
        with self.lock, closing(connect(self.path)) as db:
            return [{'username': row[0], 'role': row[1]} for row in db.execute('SELECT username,role FROM users ORDER BY id')]

    def remove_viewer(self, username, *, actor='local_test'):
        with self.lock, closing(connect(self.path)) as db:
            with db:
                result = db.execute("DELETE FROM users WHERE username=? AND role='viewer'", (username,))
                if result.rowcount:
                    self._event(db, 'viewer_revoked', actor, username)
                return result.rowcount == 1

    def authorize_setup_action(self, user, password, peer, action):
        with self.lock, closing(connect(self.path)) as db:
            key = self._failure_key('setup-action-' + user['username'], peer)
            self._throttle(key, success=False)
            row = db.execute("SELECT salt,hash,iterations FROM users WHERE id=? AND role='owner'", (user['id'],)).fetchone()
            if row is None or not verify_password(password, *row):
                raise AuthError('invalid_credentials')
            self._throttle(key, success=True)
            with db:
                self._event(db, 'setup_action_authorized', user['username'], action)

    def rotate_password(self, user, current, new_password):
        salt, digest = _hash_password(new_password)
        with self.lock, closing(connect(self.path)) as db:
            row = db.execute('SELECT salt,hash,iterations FROM users WHERE id=?', (user['id'],)).fetchone()
            if row is None or not verify_password(current, *row):
                raise AuthError('invalid_credentials')
            with db:
                db.execute('UPDATE users SET salt=?, hash=?, iterations=? WHERE id=?', (salt, digest, HASH_ITERATIONS, user['id']))
                db.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
                self._event(db, 'password_changed', user['username'], user['username'])


def _certificate(directory, lan_address=None, dns_names=()):
    if lan_address is not None:
        lan_address = str(ipaddress.IPv4Address(lan_address))
    subject = '/CN=' + (lan_address or 'localhost')
    san = 'subjectAltName=IP:' + lan_address if lan_address else 'subjectAltName=DNS:localhost,IP:127.0.0.1'
    if dns_names:
        if lan_address is None or tuple(dns_names) != lan_module().hostname_aliases():
            raise AuthError('Invalid LAN hostname certificate names')
        san += ''.join(',DNS:' + name for name in dns_names)
    cert, key = directory / 'https.crt', directory / 'https.key'
    if cert.exists() != key.exists():
        raise AuthError('TLS key or certificate missing; refusing partial overwrite')
    if not cert.exists():
        if not lan_module().clock_plausible():
            raise AuthError('System clock predates release; correct time before generating TLS identity')
        # No shell, user-provided subject or remote CA; private local development identity only.
        previous_umask = os.umask(0o077)
        try:
            process = subprocess.run([
            '/usr/bin/openssl', 'req', '-x509', '-newkey', 'rsa:3072', '-sha256', '-nodes',
            '-days', '365', '-keyout', str(key), '-out', str(cert),
            '-subj', subject, '-addext', san,
            ], capture_output=True, check=False, timeout=30)
        finally:
            os.umask(previous_umask)
        if process.returncode:
            raise AuthError('Could not generate local TLS certificate')
        os.chmod(key, 0o600)
        os.chmod(cert, 0o600)
    regular_private(key)
    regular_private(cert)
    report = lan_module().certificate_report(cert, lan_address or '127.0.0.1', names=dns_names)
    if report['state'] != 'valid':
        raise AuthError('TLS certificate verification refused: ' + report['state'])
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.options |= ssl.OP_NO_COMPRESSION
    ctx.load_cert_chain(str(cert), str(key))
    return ctx


def core_capabilities():
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=0.7)
    try:
        connection.request('GET', '/api/v1/capabilities', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        data = response.read(65537)
        if response.status != 200 or len(data) > 65536 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core unavailable')
        payload = json.loads(data)
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise OSError('Core returned invalid capabilities')
        return payload
    except (ConnectionError, OSError, TimeoutError, ValueError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_telemetry(path):
    """Fixed loopback GET. No caller-controlled URL or arbitrary proxying."""
    if path not in ('/api/v1/metrics', '/api/v1/diagnostics'):
        raise ValueError('Core telemetry endpoint not allowlisted')
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=1.5)
    try:
        connection.request('GET', path, headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(65537)
        if response.status != 200 or len(body) > 65536 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core telemetry unavailable')
        result = json.loads(body)
        if not isinstance(result, dict):
            raise ValueError('Unexpected Core response')
        if path.endswith('/metrics'):
            if result.get('source') != 'linux_kernel_read_only' or result.get('data_simulated') is not False or result.get('scope') != 'nexus_host_only':
                raise ValueError('Untrusted telemetry contract')
        else:
            if (result.get('format') != 'nexus-redacted-support-bundle-v1' or
                result.get('contains_secrets') is not False or result.get('contains_network_identifiers') is not False):
                raise ValueError('Unsafe support bundle contract')
        return result
    except (OSError, TimeoutError, ValueError, json.JSONDecodeError, ConnectionError):
        return None
    finally:
        connection.close()


def core_network(path):
    """Fixed-loopback network collector proxy; never accepts external endpoints."""
    routes = ('/api/v1/network/live', '/api/v1/network/history/24h',
              '/api/v1/network/history/7d')
    if path not in routes:
        raise ValueError('Network route is not allowlisted')
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=1.5)
    try:
        connection.request('GET', path, headers={'Host':'127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(65537)
        if response.status != 200 or len(body) > 65536 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core network unavailable')
        result = json.loads(body)
        if not isinstance(result, dict) or result.get('api_version') != 'v1':
            raise ValueError('Untrusted network contract')
        if (result.get('source') != 'linux_proc_net_dev' or
            result.get('scope') != 'nexus_host_interfaces_only' or
            result.get('data_simulated') is not False):
            raise ValueError('Network source is not verified kernel counters')
        if path.endswith('/live') and not isinstance(result.get('interfaces'), list):
            raise ValueError('Network interface list invalid')
        if not path.endswith('/live') and not isinstance(result.get('points'), list):
            raise ValueError('Network history invalid')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_disks():
    """Proxy a single read-only, fixed-loopback disk inventory endpoint."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/disks', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(131073)
        if response.status != 200 or len(body) > 131072 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core disk inventory unavailable')
        result = json.loads(body)
        if (not isinstance(result, dict) or result.get('api_version') != 'v1' or
            result.get('source') != 'linux_sysfs_read_only' or
            result.get('scope') != 'nexus_host_block_devices_only' or
            result.get('data_simulated') is not False or not isinstance(result.get('disks'), list)):
            raise ValueError('Unexpected disk inventory source')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_backup_targets():
    """Allowlisted, read-only proxy for observed local mountpoint candidates."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/backup/targets', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(65537)
        if (response.status != 200 or len(body) > 65536 or
                not response.getheader('Content-Type', '').startswith('application/json')):
            raise OSError('Core mountpoint preflight unavailable')
        result = json.loads(body)
        if (not isinstance(result, dict) or result.get('api_version') != 'v1' or
                result.get('source') != 'linux_mountinfo_statvfs_read_only' or
                result.get('scope') != 'nexus_host_local_mounts' or
                result.get('data_simulated') is not False or
                result.get('privileged_actions') is not False or
                result.get('repository_status') != 'not_configured' or
                result.get('smb_status') != 'not_configured' or
                not isinstance(result.get('mounts'), list) or len(result['mounts']) > 128):
            raise ValueError('Untrusted Core mountpoint preflight source')
        for mount in result['mounts']:
            if (not isinstance(mount, dict) or
                    mount.get('eligible_for_automated_backup') is not False or
                    mount.get('operator_must_verify_independent_disk') is not True):
                raise ValueError('Unverified destination was marked as approved')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_urbackup_status():
    """Read-only fixed-loopback UrBackup prerequisite status, not backup management."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/backup/urbackup',
                           headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        raw = response.read(8193)
        if (response.status != 200 or len(raw) > 8192 or
                not response.getheader('Content-Type', '').startswith('application/json')):
            raise OSError('UrBackup discovery unavailable')
        result = json.loads(raw)
        expected = {'api_version', 'source', 'scope', 'data_simulated', 'package',
                    'package_status', 'service_unit', 'service_status',
                    'service_active', 'service_enabled', 'backup_engine_integrated',
                    'backup_repository_verified', 'client_backups_verified',
                    'restore_verified', 'privileged_actions', 'note', 'local_web_port'}
        known_states = ('active', 'inactive', 'failed', 'activating', 'deactivating')
        unknown_states = ('not_found', 'unavailable', 'ambiguous')
        if (not isinstance(result, dict) or set(result) != expected or
                result.get('api_version') != 'v1' or
                result.get('source') != 'local_dpkg_systemd_read_only' or
                result.get('scope') != 'nexus_host_only' or
                result.get('data_simulated') is not False or
                result.get('package') != 'urbackup-server' or
                result.get('package_status') not in ('installed', 'not_installed', 'unavailable') or
                result.get('service_status') not in known_states + unknown_states or
                result.get('backup_engine_integrated') is not False or
                result.get('backup_repository_verified') is not False or
                result.get('client_backups_verified') is not False or
                result.get('restore_verified') is not False or
                result.get('privileged_actions') is not False or
                not isinstance(result.get('note'), str) or len(result['note']) > 512):
            raise ValueError('Untrusted UrBackup discovery source')
        service = result['service_status']
        unit = result['service_unit']
        active = result['service_active']
        enabled = result['service_enabled']
        if service in known_states:
            if (unit not in ('urbackupsrv.service', 'urbackup-server.service') or
                    active is not (service == 'active') or
                    enabled not in (True, False, None)):
                raise ValueError('Inconsistent UrBackup service state')
        elif unit is not None or active is not None or enabled is not None:
            raise ValueError('Uncertain UrBackup service was presented as verified')
        web = result.get('local_web_port')
        if (not isinstance(web, dict) or
                set(web) != {'host', 'port', 'status', 'transport',
                             'service_identity_verified', 'client_status_read'} or
                web.get('host') != '127.0.0.1' or type(web.get('port')) is not int or
                web['port'] != 55414 or
                web.get('status') not in ('not_checked', 'not_reachable', 'reachable_unverified') or
                web.get('transport') != 'tcp_connect_only' or
                web.get('service_identity_verified') is not False or
                web.get('client_status_read') is not False or
                ((service != 'active' or result['package_status'] != 'installed')
                 and web['status'] != 'not_checked') or
                (service == 'active' and result['package_status'] == 'installed'
                 and web['status'] == 'not_checked')):
            raise ValueError('Untrusted UrBackup web reachability report')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_smb_status():
    """Fixed-loopback, read-only status; never expose root SMB operations."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/smb/status', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        raw = response.read(8193)
        if (response.status != 200 or len(raw) > 8192 or
                not response.getheader('Content-Type', '').startswith('application/json')):
            raise OSError('SMB service state unavailable')
        result = json.loads(raw)
        staged = result.get('staged_previews') if isinstance(result, dict) else None
        staged_status = staged.get('status') if isinstance(staged, dict) else None
        staged_shares = staged.get('shares') if isinstance(staged, dict) else None
        staged_count = staged.get('count') if isinstance(staged, dict) else None
        staged_fields = {'status', 'count', 'shares', 'preview_contents_read',
                         'active', 'privileged_actions', 'note'}
        staged_valid = (
            isinstance(staged, dict) and set(staged) == staged_fields and
            staged_status in ('empty', 'present', 'unavailable', 'unsafe') and
            isinstance(staged_shares, list) and len(staged_shares) <= 16 and
            all(isinstance(name, str) and
                re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{2,31}', name, re.ASCII) and
                name.lower() not in {'global', 'homes', 'printers', 'print$', 'ipc$', 'admin$'}
                for name in staged_shares) and
            len(set(staged_shares)) == len(staged_shares) and
            len({name.casefold() for name in staged_shares}) == len(staged_shares) and
            staged.get('preview_contents_read') is False and
            staged.get('active') is False and
            staged.get('privileged_actions') is False and
            isinstance(staged.get('note'), str) and len(staged['note']) <= 512 and
            ((staged_status == 'empty' and type(staged_count) is int and staged_count == 0 and not staged_shares) or
             (staged_status == 'present' and type(staged_count) is int and
              staged_count == len(staged_shares) and staged_count > 0) or
             (staged_status in ('unavailable', 'unsafe') and staged_count is None and not staged_shares))
        )
        if (not isinstance(result, dict) or
                result.get('api_version') != 'v1' or
                result.get('source') != 'systemd_read_only' or
                result.get('status') not in ('active', 'inactive', 'unavailable') or
                result.get('privileged_actions') is not False or
                result.get('firewall_verified') is not False or
                result.get('windows_linux_access_verified') is not False or
                result.get('backup_restore_verified') is not False or
                result.get('configured_shares') != 'unverified' or
                result.get('enabled') not in (True, False, None) or
                not staged_valid):
            raise ValueError('Untrusted SMB state source')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def lan_module():
    spec = spec_from_file_location('_nexus_lan_policy', Path(__file__).with_name('nexus_lan.py'))
    if spec is None or spec.loader is None:
        raise AuthError('LAN policy module missing')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def installed_build():
    spec = spec_from_file_location('_nexus_build_info', Path(__file__).with_name('nexus_build_info.py'))
    if spec is None or spec.loader is None:
        raise AuthError('Build observer module unavailable')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.report()


def broker_request(payload, *, timeout=70):
    """Fixed Unix socket only; never forward HTTP URLs, headers or credentials."""
    raw = json.dumps(payload, separators=(',', ':')).encode() + b'\n'
    if len(raw) > 8192:
        raise AuthError('setup_request_too_large')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(timeout)
        conn.connect('/run/nexus-setup.sock')
        conn.sendall(raw)
        with conn.makefile('rb') as reply:
            data = reply.readline(65537)
    if len(data) > 65536 or not data.endswith(b'\n'):
        raise AuthError('setup_reply_invalid')
    result = json.loads(data)
    if not isinstance(result, dict) or type(result.get('ok')) is not bool:
        raise AuthError('setup_reply_invalid')
    return result


def observed_service_fallback(metrics):
    # Only the authenticated owner's live metrics may use the existing setup
    # socket; never expose arbitrary systemd state or extend viewer privileges.
    services = metrics.get('services')
    allowed = ('nexus-core', 'nexus-auth', 'nexus-recovery', 'nexus-helper')
    if not isinstance(services, dict) or not any(services.get(name) == 'unknown' for name in allowed):
        return metrics
    try:
        reply = broker_request({'action': 'service-status', 'arguments': {}, 'confirm': ''}, timeout=2.0)
        values = reply.get('services')
        if reply.get('ok') is True and isinstance(values, dict):
            states = {'active', 'inactive', 'failed', 'activating', 'deactivating', 'reloading', 'maintenance', 'not_installed'}
            metrics = dict(metrics)
            metrics['services'] = dict(services)
            for name in allowed:
                if services.get(name) == 'unknown' and values.get(name) in states:
                    metrics['services'][name] = values[name]
    except (OSError, ValueError, TypeError):
        pass
    return metrics


def make_server(config, store, *, tls_context, lan_policy=None, lan_names=()):
    host = config['bind_host']
    if tls_context is None or (lan_policy is None and host != '127.0.0.1') or (
            lan_policy is not None and host != lan_policy.get('address')):
        raise AuthError('Nexus Auth requires an explicitly approved HTTPS address')
    port = config['bind_port']
    if lan_policy is not None:
        policy_module = lan_module()
        if not policy_module.peer_allowed(lan_policy, host):
            raise AuthError('Invalid private LAN listener')

    def allowed_peer(peer):
        if lan_policy is None:
            return peer == '127.0.0.1'
        if not policy_module.peer_allowed(lan_policy, peer):
            return False
        try:
            return policy_module.read_policy() == lan_policy
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            return False

    class Handler(BaseHTTPRequestHandler):
        server_version = 'NexusAuth/' + VERSION
        sys_version = ''

        def log_message(self, fmt, *args):
            # Never log URLs/headers: onboarding tokens and passwords are secrets.
            LOG.info('local HTTPS request completed from %s', self.client_address[0])

        def respond(self, code, value, *, cookie=None, clear_cookie=False, head=False):
            body = json.dumps(value, separators=(',', ':'), sort_keys=True).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'")
            self.send_header('Strict-Transport-Security', 'max-age=3600')
            if cookie:
                self.send_header('Set-Cookie', f'{COOKIE_NAME}={cookie}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_AGE}')
            if clear_cookie:
                self.send_header('Set-Cookie', f'{COOKIE_NAME}=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def serve_console(self, path, *, head=False):
            """Serve ONLY the compiled, public login shell. All data remains API gated.

            The index/assets are not private: account data is never compiled into JS.
            Package paths are fixed and root owned, with no directory traversal.
            """
            if path in ('/console/', '/console/index.html'):
                target = WEB_ROOT / 'index.html'
                content_type = 'text/html; charset=utf-8'
            elif path.startswith('/console/assets/'):
                leaf = path[len('/console/assets/'):]
                if not WEB_ASSET.fullmatch(leaf):
                    return self.respond(404, {'error': 'not_found'}, head=head)
                target = WEB_ROOT / 'assets' / leaf
                content_type = ('text/javascript; charset=utf-8' if leaf.endswith('.js')
                                else 'text/css; charset=utf-8')
            else:
                return self.respond(404, {'error': 'not_found'}, head=head)
            try:
                if WEB_ROOT.is_symlink() or target.parent.is_symlink():
                    raise OSError('symlinked asset directory')
                flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                fd = os.open(target, flags)
                with os.fdopen(fd, 'rb') as content:
                    metadata = os.fstat(content.fileno())
                    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > WEB_MAX_BYTES:
                        raise OSError('invalid asset')
                    data = content.read(WEB_MAX_BYTES + 1)
                    if len(data) > WEB_MAX_BYTES:
                        raise OSError('asset too large')
            except (OSError, ValueError):
                return self.respond(404, {'error': 'console_not_installed'}, head=head)
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Strict-Transport-Security', 'max-age=3600')
            self.send_header('Content-Security-Policy',
                "default-src 'none'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
                "base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            if not head:
                self.wfile.write(data)

        def session(self):
            raw = self.headers.get('Cookie', '')
            if len(raw) > 4096:
                return None, None
            jar = cookies.SimpleCookie()
            try:
                jar.load(raw)
                token = jar[COOKIE_NAME].value if COOKIE_NAME in jar else None
            except cookies.CookieError:
                return None, None
            return (store.current_user(token), token) if token else (None, None)

        def request_body(self):
            if self.headers.get('Transfer-Encoding'):
                raise AuthError('invalid_request')
            if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                raise AuthError('json_required')
            length = self.headers.get('Content-Length')
            if not length or not length.isdecimal() or not 0 < int(length) <= MAX_JSON:
                raise AuthError('invalid_content_length')
            text = self.rfile.read(int(length))
            def pairs(xs):
                result = {}
                for k, v in xs:
                    if k in result:
                        raise AuthError('duplicate_json_key')
                    result[k] = v
                return result
            payload = json.loads(text, object_pairs_hook=pairs)
            if not isinstance(payload, dict):
                raise AuthError('object_required')
            return payload

        def post(self, path, payload):
            peer = self.client_address[0]
            if path == '/api/v1/auth/enroll':
                if set(payload) != {'username', 'password', 'bootstrap'}:
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    session, _csrf = store.enroll(payload['username'], payload['password'], payload['bootstrap'], peer)
                    return self.respond(201, {'status': 'owner_created'}, cookie=session)
                except (AuthError, sqlite3.IntegrityError, KeyError, TypeError, ValueError):
                    return self.respond(403, {'error': 'enrollment_denied'})
            if path == '/api/v1/auth/login':
                if set(payload) != {'username', 'password'}:
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    session, _csrf = store.login(payload['username'], payload['password'], peer)
                    return self.respond(200, {'status': 'authenticated'}, cookie=session)
                except AuthError as exc:
                    return self.respond(429 if str(exc) == 'rate_limited' else 401, {'error': 'invalid_credentials_or_throttled'})
            user, token = self.session()
            if not user:
                return self.respond(401, {'error': 'authentication_required'})
            supplied = self.headers.get('X-CSRF-Token', '')
            if not supplied or not hmac.compare_digest(supplied, user['csrf']):
                return self.respond(403, {'error': 'csrf_denied'})
            if path == '/api/v1/private/backup/urbackup/clients':
                # Explicit owner action. No passwords or UrBackup sessions saved.
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                if (set(payload) != {'username', 'password'} or
                        not all(isinstance(payload[key], str)
                                for key in ('username', 'password'))):
                    return self.respond(400, {'error': 'invalid_fields'})
                observed = core_urbackup_status()
                if (not isinstance(observed, dict) or
                        observed.get('package_status') != 'installed' or
                        observed.get('service_status') != 'active' or
                        observed.get('local_web_port', {}).get('status') != 'reachable_unverified'):
                    return self.respond(503, {'error': 'urbackup_local_service_unverified'})
                if not _urbackup_lookup_slots.acquire(blocking=False):
                    return self.respond(429, {'error': 'urbackup_lookup_busy'})
                try:
                    report = urbackup_client_lookup(payload['username'], payload['password'])
                    return self.respond(200, report)
                except _ub_clients.ClientAuthenticationError:
                    return self.respond(403, {'error': 'urbackup_login_denied'})
                except (_ub_clients.ClientStatusError, OSError, TimeoutError, ValueError):
                    return self.respond(503, {'error': 'urbackup_clients_unavailable'})
                finally:
                    _urbackup_lookup_slots.release()
            if path == '/api/v1/auth/logout':
                if payload:
                    return self.respond(400, {'error': 'invalid_fields'})
                store.revoke(token)
                return self.respond(200, {'status': 'logged_out'}, clear_cookie=True)
            if path == '/api/v1/auth/password':
                if set(payload) != {'current_password', 'new_password'}:
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    store.rotate_password(user, payload['current_password'], payload['new_password'])
                except AuthError:
                    return self.respond(403, {'error': 'password_change_denied'})
                return self.respond(200, {'status': 'password_updated'}, clear_cookie=True)
            if path == '/api/v1/admin/setup/action':
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                origin = self.headers.get('Origin', '')
                if origin != 'https://' + self.headers.get('Host', ''):
                    return self.respond(403, {'error': 'invalid_origin'})
                if set(payload) != {'action', 'arguments', 'confirm', 'current_password'} or not isinstance(payload['action'], str):
                    return self.respond(400, {'error': 'invalid_fields'})
                if payload['action'] not in {'hostname', 'network-review', 'backup-review', 'rdp-install', 'rdp-enable',
                                              'rdp-disable', 'gnome-rdp-install', 'gnome-rdp-prepare', 'gnome-rdp-enable',
                                              'gnome-rdp-disable', 'power-always-on', 'power-allow-os-sleep', 'wol-enable', 'wol-disable',
                                              'hardware-profile', 'hardware-governor',
                                              'smart-install', 'smart-enable', 'smart-disable', 'finish'}:
                    return self.respond(400, {'error': 'invalid_action'})
                if payload['action'] not in {'network-review', 'backup-review', 'finish'}:
                    try:
                        store.authorize_setup_action(user, payload['current_password'], peer, payload['action'])
                    except AuthError:
                        return self.respond(403, {'error': 'owner_reauthentication_required'})
                try:
                    result = broker_request({'action': payload['action'], 'arguments': payload['arguments'],
                                             'confirm': payload['confirm']})
                    return self.respond(202 if result['ok'] else 409, result)
                except (OSError, ValueError, TypeError):
                    return self.respond(503, {'error': 'setup_controller_unavailable'})
            if path == '/api/v1/admin/users':
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                if set(payload) != {'username', 'password', 'role'} or payload['role'] != 'viewer':
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    store.add_viewer(payload['username'], payload['password'], actor=user['username'])
                except (AuthError, sqlite3.IntegrityError):
                    return self.respond(400, {'error': 'invalid_account'})
                return self.respond(201, {'status': 'viewer_created'})
            if path.startswith('/api/v1/admin/users/') and path.endswith('/revoke'):
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                if payload:
                    return self.respond(400, {'error': 'invalid_fields'})
                username = path[len('/api/v1/admin/users/'):-len('/revoke')]
                if not USERNAME.fullmatch(username):
                    return self.respond(404, {'error': 'not_found'})
                removed = store.remove_viewer(username, actor=user['username'])
                return self.respond(200 if removed else 404, {'status': 'viewer_revoked' if removed else 'not_found'})
            return self.respond(405, {'error': 'action_not_permitted'})

        def dispatch(self, method, *, head=False):
            host = self.headers.get('Host', '').lower()
            if not allowed_peer(self.client_address[0]):
                return self.respond(403, {'error': 'invalid_peer'}, head=head)
            allowed = ({'localhost', '127.0.0.1', f'localhost:{port}', f'127.0.0.1:{port}'}
                       if lan_policy is None else {f'{name}:{port}' for name in (lan_policy['address'], *lan_names)})
            if host not in allowed:
                return self.respond(403, {'error': 'invalid_host'}, head=head)
            origin = self.headers.get('Origin')
            allowed_origins = ({f'https://localhost:{port}', f'https://127.0.0.1:{port}'}
                               if lan_policy is None else {'https://' + host})
            if ((origin and origin not in allowed_origins) or
                    (lan_policy is not None and method == 'POST' and origin not in allowed_origins)):
                return self.respond(403, {'error': 'invalid_origin'}, head=head)
            location = urlsplit(self.path)
            path = location.path
            if (not self.path.startswith('/') or self.path.startswith('//') or
                    location.scheme or location.netloc or location.fragment or
                    '%2f' in path.lower() or '%5c' in path.lower()):
                return self.respond(400, {'error': 'invalid_route'}, head=head)
            # Drop query strings only on public browser navigation. Never accept
            # query parameters on APIs, state-changing requests or static assets.
            if method in ('GET', 'HEAD') and (path in ('/', '/console') or
                    (path == '/console/' and location.query)):
                self.send_response(303)
                self.send_header('Location', '/console/')
                self.send_header('Content-Length', '0')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return
            if location.query:
                return self.respond(400, {'error': 'invalid_route'}, head=head)
            # Public static HTML/JS is a login shell; API state stays session-protected.
            if method in ('GET', 'HEAD') and path.startswith('/console/'):
                return self.serve_console(path, head=head)
            if method in ('GET', 'HEAD'):
                if path == '/healthz':
                    return self.respond(200, {'status': 'alive'}, head=head)
                if path == '/readyz':
                    ready = store.healthy()
                    return self.respond(200 if ready else 503, {'status': 'ready' if ready else 'not_ready'}, head=head)
                if not store.healthy():
                    return self.respond(503, {'error': 'state_unavailable'}, head=head)
                if path == '/api/v1/auth/status':
                    return self.respond(200, {'setup_required': store.setup_status(), 'https': True, 'remote_access': lan_policy is not None}, head=head)
                user, _ = self.session()
                if not user:
                    return self.respond(401, {'error': 'authentication_required'}, head=head)
                if path == '/api/v1/auth/me':
                    return self.respond(200, {'username': user['username'], 'role': user['role'], 'csrf': user['csrf'], 'expires': user['expires']}, head=head)
                if path in ('/api/v1/admin/setup/status', '/api/v1/admin/hardware/status'):
                    if user['role'] != 'owner':
                        return self.respond(403, {'error': 'owner_required'}, head=head)
                    try:
                        result = broker_request({'action': 'hardware-status' if path == '/api/v1/admin/hardware/status' else 'status', 'arguments': {}, 'confirm': ''})
                        return self.respond(200 if result['ok'] else 503, result, head=head)
                    except (OSError, ValueError, TypeError):
                        return self.respond(503, {'error': 'setup_controller_unavailable'}, head=head)
                if path == '/api/v1/admin/users':
                    return self.respond(200, {'users': store.list_users()}, head=head) if user['role'] == 'owner' else self.respond(403, {'error': 'owner_required'}, head=head)
                if path == '/api/v1/admin/audit':
                    return self.respond(200, {'events': store.audit_history(), 'immutable': False}, head=head) if user['role'] == 'owner' else self.respond(403, {'error': 'owner_required'}, head=head)
                if path == '/api/v1/private/capabilities':
                    capabilities = core_capabilities()
                    return self.respond(200, capabilities, head=head) if capabilities is not None else self.respond(503, {'error': 'core_unavailable'}, head=head)
                if path in ('/api/v1/private/network/live',
                            '/api/v1/private/network/history/24h',
                            '/api/v1/private/network/history/7d'):
                    target = '/api/v1/network/' + path.split('/private/network/', 1)[1]
                    report = core_network(target)
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error':'network_unavailable'}, head=head)
                if path == '/api/v1/private/disks':
                    report = core_disks()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'disk_inventory_unavailable'}, head=head)
                if path == '/api/v1/private/smb/status':
                    report = core_smb_status()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'smb_status_unavailable'}, head=head)
                if path == '/api/v1/private/backup/urbackup':
                    report = core_urbackup_status()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'urbackup_status_unavailable'}, head=head)
                if path == '/api/v1/private/backup/targets':
                    report = core_backup_targets()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'backup_targets_unavailable'}, head=head)
                if path == '/api/v1/private/build':
                    try:
                        return self.respond(200, installed_build(), head=head)
                    except (OSError, ValueError, ImportError):
                        return self.respond(503, {'error': 'build_info_unavailable'}, head=head)
                if path == '/api/v1/private/metrics':
                    metrics = core_telemetry('/api/v1/metrics')
                    if metrics is not None and user['role'] == 'owner':
                        metrics = observed_service_fallback(metrics)
                    return self.respond(200, metrics, head=head) if metrics is not None else self.respond(503, {'error': 'metrics_unavailable'}, head=head)
                if path == '/api/v1/private/diagnostics':
                    if user['role'] != 'owner':
                        return self.respond(403, {'error': 'owner_required'}, head=head)
                    report = core_telemetry('/api/v1/diagnostics')
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'diagnostics_unavailable'}, head=head)
                return self.respond(404, {'error': 'not_found'}, head=head)
            if method == 'POST':
                if not store.healthy():
                    return self.respond(503, {'error': 'state_unavailable'}, head=head)
                try:
                    body = self.request_body()
                except (AuthError, ValueError, UnicodeError, json.JSONDecodeError):
                    return self.respond(400, {'error': 'invalid_json_request'})
                return self.post(path, body)
            return self.respond(405, {'error': 'method_not_allowed'}, head=head)

        def do_GET(self):
            self.dispatch('GET')

        def do_HEAD(self):
            self.dispatch('HEAD', head=True)

        def do_POST(self):
            self.dispatch('POST')

        def do_PUT(self):
            self.dispatch('PUT')

        do_PATCH = do_PUT
        do_DELETE = do_PUT

    class SecureServer(ThreadingHTTPServer):
        daemon_threads = True
        slots = threading.BoundedSemaphore(24)

        def process_request(self, request, client_address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                self.slots.release()
                raise

        def verify_request(self, request, client_address):
            return (client_address[0] == '127.0.0.1' if lan_policy is None
                    else policy_module.peer_allowed(lan_policy, client_address[0]))

        def process_request_thread(self, request, client_address):
            try:
                request.settimeout(10)
                try:
                    connection = tls_context.wrap_socket(request, server_side=True)
                except (OSError, ssl.SSLError):
                    self.shutdown_request(request)
                    return
                super().process_request_thread(connection, client_address)
            finally:
                self.slots.release()

    return SecureServer((config['bind_host'], port), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Nexus B006 local HTTPS authentication gateway')
    ap.add_argument('--config', default='/etc/nexus-auth/config.json')
    ap.add_argument('--state-dir', default=os.environ.get('STATE_DIRECTORY', '/var/lib/nexus-auth'))
    args = ap.parse_args(argv)
    try:
        cfg = load_config(args.config)
        state = Store(args.state_dir)
        tls = _certificate(state.dir)
        server = make_server(cfg, state, tls_context=tls)
        logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
        LOG.info('Nexus Auth loopback HTTPS on port %d.', cfg['bind_port'])
        servers = [server]
        try:
            policy = lan_module().read_policy()
            if policy:
                lan_dir = private_dir(state.dir / ('lan-' + policy['address']))
                lan_tls = _certificate(lan_dir, policy['address'])
                names = lan_module().hostname_aliases()
                if names:
                    try:
                        # Keep the existing IP certificate unchanged. Hostname
                        # connections receive a separate, exact-SAN SNI identity.
                        name_dir = private_dir(state.dir / ('lan-' + policy['address'] + '-' + names[0]))
                        named_tls = _certificate(name_dir, policy['address'], names)
                        def select_name(connection, server_name, _context):
                            if server_name and server_name.lower() in names:
                                connection.context = named_tls
                        lan_tls.set_servername_callback(select_name)
                    except (ValueError, OSError, subprocess.SubprocessError, ssl.SSLError) as exc:
                        LOG.warning('Hostname TLS identity unavailable; IP console retained: %s', exc if isinstance(exc, AuthError) else type(exc).__name__)
                        names = ()
                servers.append(make_server({**cfg, 'bind_host': policy['address']}, state,
                                           tls_context=lan_tls, lan_policy=policy, lan_names=names))
                LOG.info('Explicit private LAN HTTPS listener active.')
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError, ssl.SSLError) as exc:
            LOG.warning('LAN listener refused; local console remains available: %s', exc if isinstance(exc, (AuthError, ValueError)) else type(exc).__name__)
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        threads = [threading.Thread(target=item.serve_forever, daemon=True) for item in servers]
        for thread in threads:
            thread.start()
        try:
            stop.wait()
        finally:
            for item in servers:
                item.shutdown()
                item.server_close()
            for thread in threads:
                thread.join(timeout=2)
        return 0
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError, ssl.SSLError) as exc:
        LOG.error('Nexus Auth startup error: %s', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
)
# B012: fixed localhost one-shot UrBackup status adapter. Credentials never
# enter the Nexus database, Core process, audit events or diagnostics.
_ub_clients_path = Path(__file__).with_name('nexus_urbackup_clients.py')
_ub_clients_spec = spec_from_file_location('_nexus_urbackup_clients', _ub_clients_path)
if _ub_clients_spec is None or _ub_clients_spec.loader is None:
    raise RuntimeError('UrBackup client adapter missing')
_ub_clients = module_from_spec(_ub_clients_spec)
_ub_clients_spec.loader.exec_module(_ub_clients)
urbackup_client_lookup = _ub_clients.fetch_clients
_urbackup_lookup_slots = threading.BoundedSemaphore(2)



class AuthError(ValueError):
    pass


def utc_time():
    return int(time.time())


def load_config(path=None):
    value = CONFIG.copy()
    if path is not None:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data, dict) or set(data) - set(CONFIG):
            raise AuthError('Unknown configuration keys')
        value.update(data)
    if value['bind_host'] != '127.0.0.1':
        raise AuthError('B006 must bind to loopback; LAN requires a later security review')
    if type(value['bind_port']) is not int or not 1024 <= value['bind_port'] <= 65535:
        raise AuthError('Invalid HTTPS port')
    return value


def regular_private(path, *, allow_missing=False):
    if path.is_symlink():
        raise AuthError('Refusing symlink in private auth state')
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        if allow_missing:
            return
        raise AuthError('Required private file missing') from None
    if not stat.S_ISREG(mode) or stat.S_IMODE(mode) & 0o077:
        raise AuthError('Private auth state must be a regular 0600 file')


def private_dir(directory):
    directory = Path(directory).resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not directory.is_dir() or stat.S_IMODE(directory.stat().st_mode) & 0o077:
        raise AuthError('State directory must be owner-only (0700)')
    return directory


def database_path(directory):
    return Path(directory) / 'auth.sqlite3'


def connect(path):
    regular_private(path)
    con = sqlite3.connect(str(path), timeout=10)
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=10000')
    return con


def init_database(directory):
    directory = private_dir(directory)
    path = database_path(directory)
    regular_private(path, allow_missing=True)
    if not path.exists():
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        os.close(fd)
    with closing(connect(path)) as db:
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > 1:
            raise AuthError('Refusing to downgrade future auth schema')
        if version == 0:
            preexisting = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            if preexisting:
                raise AuthError('Refusing unversioned existing account database')
            with db:
                db.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, role TEXT NOT NULL CHECK(role IN (\'owner\',\'viewer\')), salt TEXT NOT NULL, hash TEXT NOT NULL, iterations INTEGER NOT NULL CHECK(iterations >= 600000), created_at INTEGER NOT NULL)')
                db.execute("CREATE UNIQUE INDEX owner_once ON users(role) WHERE role='owner'")
                db.execute('CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, csrf_token TEXT NOT NULL, expires INTEGER NOT NULL, created_at INTEGER NOT NULL)')
                db.execute('CREATE TABLE auth_events (id INTEGER PRIMARY KEY, timestamp INTEGER NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL, subject TEXT NOT NULL)')
                db.execute('PRAGMA user_version=1')
        elif not all(db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone() for name in ('users', 'sessions', 'owner_once', 'auth_events')):
            raise AuthError('Auth schema incomplete; refusing to reset')
        if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise AuthError('Auth database failed integrity check')
    os.chmod(path, 0o600)
    return path


def _hash_password(password, salt=None):
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD or '\x00' in password:
        raise AuthError('Password must be 14 to 1024 characters')
    salt = salt or secrets.token_bytes(24)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, HASH_ITERATIONS)
    return salt.hex(), digest.hex()


def verify_password(password, salt, expected, iterations):
    if not isinstance(password, str) or len(password) > MAX_PASSWORD:
        return False
    if iterations < HASH_ITERATIONS:
        return False
    try:
        received = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), iterations)
        return hmac.compare_digest(received, bytes.fromhex(expected))
    except (ValueError, TypeError, OverflowError):
        return False


def _dummy_password_check(password):
    # Avoid large username-existence differences when login fails.
    candidate = password if isinstance(password, str) and len(password) <= MAX_PASSWORD else ''
    hashlib.pbkdf2_hmac('sha256', candidate.encode('utf-8'), b'\x00' * 24, HASH_ITERATIONS)


def owner_exists(path):
    with closing(connect(path)) as db:
        return bool(db.execute("SELECT 1 FROM users WHERE role='owner'").fetchone())


def _safe_write_exclusive(path, content):
    regular_private(path, allow_missing=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'w', encoding='ascii') as out:
        out.write(content)
        out.flush()
        os.fsync(out.fileno())


def create_bootstrap(directory, path, *, now=None):
    """Root may read token from private state dir; never expose in API/logs."""
    now = utc_time() if now is None else now
    token_file = Path(directory) / 'bootstrap.token'
    if owner_exists(path):
        if token_file.exists():
            token_file.unlink()
        return None
    if token_file.exists():
        regular_private(token_file)
        try:
            record = json.loads(token_file.read_text(encoding='ascii'))
            if set(record) == {'token', 'expires'} and isinstance(record['token'], str) and record['expires'] > now and record['expires'] <= now + SETUP_AGE:
                return token_file
        except (ValueError, KeyError, TypeError):
            pass
        token_file.unlink()
    _safe_write_exclusive(token_file, json.dumps({'token': secrets.token_urlsafe(36), 'expires': now + SETUP_AGE}))
    return token_file


def _session(db, user_id, now):
    token = secrets.token_urlsafe(36)
    csrf = secrets.token_urlsafe(36)
    db.execute('INSERT INTO sessions(token_hash,user_id,csrf_token,expires,created_at) VALUES(?,?,?,?,?)',
               (hashlib.sha256(token.encode('ascii')).hexdigest(), user_id, csrf, now + SESSION_AGE, now))
    return token, csrf


def _allowed_name(name):
    if not isinstance(name, str) or not USERNAME.fullmatch(name):
        raise AuthError('Username must use 3 to 32 ASCII letters, digits, underscore, dot or hyphen')
    return name


class Store:
    """Single-node, lock-serialized auth store. No recovery from erased user secrets."""
    def __init__(self, directory, *, clock=utc_time):
        self.dir = private_dir(directory)
        self.path = init_database(self.dir)
        self.clock = clock
        self.lock = threading.RLock()
        self.failures = {}
        create_bootstrap(self.dir, self.path, now=self.clock())

    def healthy(self):
        try:
            with self.lock, closing(connect(self.path)) as db:
                if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                    return False
                db.execute('SELECT id FROM users LIMIT 1').fetchone()
                db.execute('SELECT token_hash FROM sessions LIMIT 1').fetchone()
                db.execute('SELECT id FROM auth_events LIMIT 1').fetchone()
                return True
        except (OSError, sqlite3.Error, AuthError):
            return False

    def setup_status(self):
        with self.lock:
            return not owner_exists(self.path)

    def _event(self, db, action, actor, subject):
        # Operational history only: not hash-chained/immutable, and never secrets.
        db.execute('INSERT INTO auth_events(timestamp,action,actor,subject) VALUES(?,?,?,?)',
                   (self.clock(), action, actor, subject))

    def audit_history(self):
        with self.lock, closing(connect(self.path)) as db:
            return [{'timestamp': row[0], 'action': row[1], 'actor': row[2], 'subject': row[3]}
                    for row in db.execute('SELECT timestamp,action,actor,subject FROM auth_events ORDER BY id DESC LIMIT 100')]

    def _failure_key(self, user, address):
        return (str(address), str(user).lower()[:64])

    def _throttle(self, key, *, success):
        t = self.clock()
        if len(self.failures) >= 4096:
            self.failures = {k: v for k, v in self.failures.items() if t - v[1] < 300}
            if key not in self.failures and len(self.failures) >= 4096:
                raise AuthError('rate_limited')
        count, since = self.failures.get(key, (0, t))
        if t - since >= 300:
            count, since = 0, t
        if not success and count >= 5:
            raise AuthError('rate_limited')
        if success:
            self.failures.pop(key, None)
        else:
            self.failures[key] = (count + 1, since)

    def enroll(self, username, password, bootstrap, peer='127.0.0.1'):
        with self.lock:
            self._throttle(self._failure_key('setup', peer), success=False)
            _allowed_name(username)
            token_file = self.dir / 'bootstrap.token'
            if not isinstance(bootstrap, str) or not token_file.exists() or owner_exists(self.path):
                raise AuthError('invalid_bootstrap')
            regular_private(token_file)
            record = json.loads(token_file.read_text(encoding='ascii'))
            if self.clock() > record['expires'] or not hmac.compare_digest(bootstrap, record['token']):
                raise AuthError('invalid_bootstrap')
            salt, digest = _hash_password(password)
            with closing(connect(self.path)) as db:
                with db:
                    cursor = db.execute('INSERT INTO users(username,role,salt,hash,iterations,created_at) VALUES(?,?,?,?,?,?)',
                                        (username, 'owner', salt, digest, HASH_ITERATIONS, self.clock()))
                    token, csrf = _session(db, cursor.lastrowid, self.clock())
                    self._event(db, 'owner_enrolled', username, username)
            token_file.unlink()
            self._throttle(self._failure_key('setup', peer), success=True)
            return token, csrf

    def login(self, username, password, peer='127.0.0.1'):
        with self.lock:
            key = self._failure_key(username, peer)
            self._throttle(key, success=False)
            with closing(connect(self.path)) as db:
                account = db.execute('SELECT id,salt,hash,iterations FROM users WHERE username=?', (username,)).fetchone() if isinstance(username, str) else None
                if account is None:
                    _dummy_password_check(password)
                    raise AuthError('invalid_credentials')
                if not verify_password(password, *account[1:]):
                    raise AuthError('invalid_credentials')
                with db:
                    token, csrf = _session(db, account[0], self.clock())
                    self._event(db, 'login', username, username)
            self._throttle(key, success=True)
            return token, csrf

    def current_user(self, token):
        if not isinstance(token, str) or not SESSION_FORMAT.fullmatch(token):
            return None
        with self.lock, closing(connect(self.path)) as db:
            key = hashlib.sha256(token.encode('utf-8')).hexdigest()
            row = db.execute('SELECT users.id,users.username,users.role,sessions.csrf_token,sessions.expires FROM sessions JOIN users ON users.id=sessions.user_id WHERE sessions.token_hash=? AND sessions.expires>?', (key, self.clock())).fetchone()
            return {'id': row[0], 'username': row[1], 'role': row[2], 'csrf': row[3], 'expires': row[4]} if row else None

    def revoke(self, token):
        with self.lock, closing(connect(self.path)) as db:
            key = hashlib.sha256(token.encode('ascii')).hexdigest()
            actor = db.execute('SELECT users.username FROM sessions JOIN users ON sessions.user_id=users.id WHERE sessions.token_hash=?', (key,)).fetchone()
            with db:
                db.execute('DELETE FROM sessions WHERE token_hash=?', (key,))
                if actor:
                    self._event(db, 'logout', actor[0], actor[0])

    def add_viewer(self, username, password, *, actor='local_test'):
        _allowed_name(username)
        salt, digest = _hash_password(password)
        with self.lock, closing(connect(self.path)) as db:
            with db:
                db.execute('INSERT INTO users(username,role,salt,hash,iterations,created_at) VALUES(?,?,?,?,?,?)',
                           (username, 'viewer', salt, digest, HASH_ITERATIONS, self.clock()))
                self._event(db, 'viewer_created', actor, username)

    def list_users(self):
        with self.lock, closing(connect(self.path)) as db:
            return [{'username': row[0], 'role': row[1]} for row in db.execute('SELECT username,role FROM users ORDER BY id')]

    def remove_viewer(self, username, *, actor='local_test'):
        with self.lock, closing(connect(self.path)) as db:
            with db:
                result = db.execute("DELETE FROM users WHERE username=? AND role='viewer'", (username,))
                if result.rowcount:
                    self._event(db, 'viewer_revoked', actor, username)
                return result.rowcount == 1

    def authorize_setup_action(self, user, password, peer, action):
        with self.lock, closing(connect(self.path)) as db:
            key = self._failure_key('setup-action-' + user['username'], peer)
            self._throttle(key, success=False)
            row = db.execute("SELECT salt,hash,iterations FROM users WHERE id=? AND role='owner'", (user['id'],)).fetchone()
            if row is None or not verify_password(password, *row):
                raise AuthError('invalid_credentials')
            self._throttle(key, success=True)
            with db:
                self._event(db, 'setup_action_authorized', user['username'], action)

    def rotate_password(self, user, current, new_password):
        salt, digest = _hash_password(new_password)
        with self.lock, closing(connect(self.path)) as db:
            row = db.execute('SELECT salt,hash,iterations FROM users WHERE id=?', (user['id'],)).fetchone()
            if row is None or not verify_password(current, *row):
                raise AuthError('invalid_credentials')
            with db:
                db.execute('UPDATE users SET salt=?, hash=?, iterations=? WHERE id=?', (salt, digest, HASH_ITERATIONS, user['id']))
                db.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
                self._event(db, 'password_changed', user['username'], user['username'])


def _certificate(directory, lan_address=None, dns_names=()):
    if lan_address is not None:
        lan_address = str(ipaddress.IPv4Address(lan_address))
    subject = '/CN=' + (lan_address or 'localhost')
    san = 'subjectAltName=IP:' + lan_address if lan_address else 'subjectAltName=DNS:localhost,IP:127.0.0.1'
    if dns_names:
        if lan_address is None or tuple(dns_names) != lan_module().hostname_aliases():
            raise AuthError('Invalid LAN hostname certificate names')
        san += ''.join(',DNS:' + name for name in dns_names)
    cert, key = directory / 'https.crt', directory / 'https.key'
    if cert.exists() != key.exists():
        raise AuthError('TLS key or certificate missing; refusing partial overwrite')
    if not cert.exists():
        if not lan_module().clock_plausible():
            raise AuthError('System clock predates release; correct time before generating TLS identity')
        # No shell, user-provided subject or remote CA; private local development identity only.
        previous_umask = os.umask(0o077)
        try:
            process = subprocess.run([
            '/usr/bin/openssl', 'req', '-x509', '-newkey', 'rsa:3072', '-sha256', '-nodes',
            '-days', '365', '-keyout', str(key), '-out', str(cert),
            '-subj', subject, '-addext', san,
            ], capture_output=True, check=False, timeout=30)
        finally:
            os.umask(previous_umask)
        if process.returncode:
            raise AuthError('Could not generate local TLS certificate')
        os.chmod(key, 0o600)
        os.chmod(cert, 0o600)
    regular_private(key)
    regular_private(cert)
    report = lan_module().certificate_report(cert, lan_address or '127.0.0.1', names=dns_names)
    if report['state'] != 'valid':
        raise AuthError('TLS certificate verification refused: ' + report['state'])
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.options |= ssl.OP_NO_COMPRESSION
    ctx.load_cert_chain(str(cert), str(key))
    return ctx


def core_capabilities():
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=0.7)
    try:
        connection.request('GET', '/api/v1/capabilities', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        data = response.read(65537)
        if response.status != 200 or len(data) > 65536 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core unavailable')
        payload = json.loads(data)
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise OSError('Core returned invalid capabilities')
        return payload
    except (ConnectionError, OSError, TimeoutError, ValueError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_telemetry(path):
    """Fixed loopback GET. No caller-controlled URL or arbitrary proxying."""
    if path not in ('/api/v1/metrics', '/api/v1/diagnostics'):
        raise ValueError('Core telemetry endpoint not allowlisted')
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=1.5)
    try:
        connection.request('GET', path, headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(65537)
        if response.status != 200 or len(body) > 65536 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core telemetry unavailable')
        result = json.loads(body)
        if not isinstance(result, dict):
            raise ValueError('Unexpected Core response')
        if path.endswith('/metrics'):
            if result.get('source') != 'linux_kernel_read_only' or result.get('data_simulated') is not False or result.get('scope') != 'nexus_host_only':
                raise ValueError('Untrusted telemetry contract')
        else:
            if (result.get('format') != 'nexus-redacted-support-bundle-v1' or
                result.get('contains_secrets') is not False or result.get('contains_network_identifiers') is not False):
                raise ValueError('Unsafe support bundle contract')
        return result
    except (OSError, TimeoutError, ValueError, json.JSONDecodeError, ConnectionError):
        return None
    finally:
        connection.close()


def core_network(path):
    """Fixed-loopback network collector proxy; never accepts external endpoints."""
    routes = ('/api/v1/network/live', '/api/v1/network/history/24h',
              '/api/v1/network/history/7d')
    if path not in routes:
        raise ValueError('Network route is not allowlisted')
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=1.5)
    try:
        connection.request('GET', path, headers={'Host':'127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(65537)
        if response.status != 200 or len(body) > 65536 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core network unavailable')
        result = json.loads(body)
        if not isinstance(result, dict) or result.get('api_version') != 'v1':
            raise ValueError('Untrusted network contract')
        if (result.get('source') != 'linux_proc_net_dev' or
            result.get('scope') != 'nexus_host_interfaces_only' or
            result.get('data_simulated') is not False):
            raise ValueError('Network source is not verified kernel counters')
        if path.endswith('/live') and not isinstance(result.get('interfaces'), list):
            raise ValueError('Network interface list invalid')
        if not path.endswith('/live') and not isinstance(result.get('points'), list):
            raise ValueError('Network history invalid')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_disks():
    """Proxy a single read-only, fixed-loopback disk inventory endpoint."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/disks', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(131073)
        if response.status != 200 or len(body) > 131072 or not response.getheader('Content-Type', '').startswith('application/json'):
            raise OSError('Core disk inventory unavailable')
        result = json.loads(body)
        if (not isinstance(result, dict) or result.get('api_version') != 'v1' or
            result.get('source') != 'linux_sysfs_read_only' or
            result.get('scope') != 'nexus_host_block_devices_only' or
            result.get('data_simulated') is not False or not isinstance(result.get('disks'), list)):
            raise ValueError('Unexpected disk inventory source')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_backup_targets():
    """Allowlisted, read-only proxy for observed local mountpoint candidates."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/backup/targets', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        body = response.read(65537)
        if (response.status != 200 or len(body) > 65536 or
                not response.getheader('Content-Type', '').startswith('application/json')):
            raise OSError('Core mountpoint preflight unavailable')
        result = json.loads(body)
        if (not isinstance(result, dict) or result.get('api_version') != 'v1' or
                result.get('source') != 'linux_mountinfo_statvfs_read_only' or
                result.get('scope') != 'nexus_host_local_mounts' or
                result.get('data_simulated') is not False or
                result.get('privileged_actions') is not False or
                result.get('repository_status') != 'not_configured' or
                result.get('smb_status') != 'not_configured' or
                not isinstance(result.get('mounts'), list) or len(result['mounts']) > 128):
            raise ValueError('Untrusted Core mountpoint preflight source')
        for mount in result['mounts']:
            if (not isinstance(mount, dict) or
                    mount.get('eligible_for_automated_backup') is not False or
                    mount.get('operator_must_verify_independent_disk') is not True):
                raise ValueError('Unverified destination was marked as approved')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_urbackup_status():
    """Read-only fixed-loopback UrBackup prerequisite status, not backup management."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/backup/urbackup',
                           headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        raw = response.read(8193)
        if (response.status != 200 or len(raw) > 8192 or
                not response.getheader('Content-Type', '').startswith('application/json')):
            raise OSError('UrBackup discovery unavailable')
        result = json.loads(raw)
        expected = {'api_version', 'source', 'scope', 'data_simulated', 'package',
                    'package_status', 'service_unit', 'service_status',
                    'service_active', 'service_enabled', 'backup_engine_integrated',
                    'backup_repository_verified', 'client_backups_verified',
                    'restore_verified', 'privileged_actions', 'note', 'local_web_port'}
        known_states = ('active', 'inactive', 'failed', 'activating', 'deactivating')
        unknown_states = ('not_found', 'unavailable', 'ambiguous')
        if (not isinstance(result, dict) or set(result) != expected or
                result.get('api_version') != 'v1' or
                result.get('source') != 'local_dpkg_systemd_read_only' or
                result.get('scope') != 'nexus_host_only' or
                result.get('data_simulated') is not False or
                result.get('package') != 'urbackup-server' or
                result.get('package_status') not in ('installed', 'not_installed', 'unavailable') or
                result.get('service_status') not in known_states + unknown_states or
                result.get('backup_engine_integrated') is not False or
                result.get('backup_repository_verified') is not False or
                result.get('client_backups_verified') is not False or
                result.get('restore_verified') is not False or
                result.get('privileged_actions') is not False or
                not isinstance(result.get('note'), str) or len(result['note']) > 512):
            raise ValueError('Untrusted UrBackup discovery source')
        service = result['service_status']
        unit = result['service_unit']
        active = result['service_active']
        enabled = result['service_enabled']
        if service in known_states:
            if (unit not in ('urbackupsrv.service', 'urbackup-server.service') or
                    active is not (service == 'active') or
                    enabled not in (True, False, None)):
                raise ValueError('Inconsistent UrBackup service state')
        elif unit is not None or active is not None or enabled is not None:
            raise ValueError('Uncertain UrBackup service was presented as verified')
        web = result.get('local_web_port')
        if (not isinstance(web, dict) or
                set(web) != {'host', 'port', 'status', 'transport',
                             'service_identity_verified', 'client_status_read'} or
                web.get('host') != '127.0.0.1' or type(web.get('port')) is not int or
                web['port'] != 55414 or
                web.get('status') not in ('not_checked', 'not_reachable', 'reachable_unverified') or
                web.get('transport') != 'tcp_connect_only' or
                web.get('service_identity_verified') is not False or
                web.get('client_status_read') is not False or
                ((service != 'active' or result['package_status'] != 'installed')
                 and web['status'] != 'not_checked') or
                (service == 'active' and result['package_status'] == 'installed'
                 and web['status'] == 'not_checked')):
            raise ValueError('Untrusted UrBackup web reachability report')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def core_smb_status():
    """Fixed-loopback, read-only status; never expose root SMB operations."""
    connection = http.client.HTTPConnection(CORE_HOST, CORE_PORT, timeout=2.0)
    try:
        connection.request('GET', '/api/v1/smb/status', headers={'Host': '127.0.0.1:8767'})
        response = connection.getresponse()
        raw = response.read(8193)
        if (response.status != 200 or len(raw) > 8192 or
                not response.getheader('Content-Type', '').startswith('application/json')):
            raise OSError('SMB service state unavailable')
        result = json.loads(raw)
        staged = result.get('staged_previews') if isinstance(result, dict) else None
        staged_status = staged.get('status') if isinstance(staged, dict) else None
        staged_shares = staged.get('shares') if isinstance(staged, dict) else None
        staged_count = staged.get('count') if isinstance(staged, dict) else None
        staged_fields = {'status', 'count', 'shares', 'preview_contents_read',
                         'active', 'privileged_actions', 'note'}
        staged_valid = (
            isinstance(staged, dict) and set(staged) == staged_fields and
            staged_status in ('empty', 'present', 'unavailable', 'unsafe') and
            isinstance(staged_shares, list) and len(staged_shares) <= 16 and
            all(isinstance(name, str) and
                re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{2,31}', name, re.ASCII) and
                name.lower() not in {'global', 'homes', 'printers', 'print$', 'ipc$', 'admin$'}
                for name in staged_shares) and
            len(set(staged_shares)) == len(staged_shares) and
            len({name.casefold() for name in staged_shares}) == len(staged_shares) and
            staged.get('preview_contents_read') is False and
            staged.get('active') is False and
            staged.get('privileged_actions') is False and
            isinstance(staged.get('note'), str) and len(staged['note']) <= 512 and
            ((staged_status == 'empty' and type(staged_count) is int and staged_count == 0 and not staged_shares) or
             (staged_status == 'present' and type(staged_count) is int and
              staged_count == len(staged_shares) and staged_count > 0) or
             (staged_status in ('unavailable', 'unsafe') and staged_count is None and not staged_shares))
        )
        if (not isinstance(result, dict) or
                result.get('api_version') != 'v1' or
                result.get('source') != 'systemd_read_only' or
                result.get('status') not in ('active', 'inactive', 'unavailable') or
                result.get('privileged_actions') is not False or
                result.get('firewall_verified') is not False or
                result.get('windows_linux_access_verified') is not False or
                result.get('backup_restore_verified') is not False or
                result.get('configured_shares') != 'unverified' or
                result.get('enabled') not in (True, False, None) or
                not staged_valid):
            raise ValueError('Untrusted SMB state source')
        return result
    except (OSError, TimeoutError, ValueError, ConnectionError, json.JSONDecodeError):
        return None
    finally:
        connection.close()


def lan_module():
    spec = spec_from_file_location('_nexus_lan_policy', Path(__file__).with_name('nexus_lan.py'))
    if spec is None or spec.loader is None:
        raise AuthError('LAN policy module missing')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def installed_build():
    spec = spec_from_file_location('_nexus_build_info', Path(__file__).with_name('nexus_build_info.py'))
    if spec is None or spec.loader is None:
        raise AuthError('Build observer module unavailable')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.report()


def broker_request(payload, *, timeout=70):
    """Fixed Unix socket only; never forward HTTP URLs, headers or credentials."""
    raw = json.dumps(payload, separators=(',', ':')).encode() + b'\n'
    if len(raw) > 8192:
        raise AuthError('setup_request_too_large')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(timeout)
        conn.connect('/run/nexus-setup.sock')
        conn.sendall(raw)
        with conn.makefile('rb') as reply:
            data = reply.readline(65537)
    if len(data) > 65536 or not data.endswith(b'\n'):
        raise AuthError('setup_reply_invalid')
    result = json.loads(data)
    if not isinstance(result, dict) or type(result.get('ok')) is not bool:
        raise AuthError('setup_reply_invalid')
    return result


def observed_service_fallback(metrics):
    # Only the authenticated owner's live metrics may use the existing setup
    # socket; never expose arbitrary systemd state or extend viewer privileges.
    services = metrics.get('services')
    allowed = ('nexus-core', 'nexus-auth', 'nexus-recovery', 'nexus-helper')
    if not isinstance(services, dict) or not any(services.get(name) == 'unknown' for name in allowed):
        return metrics
    try:
        reply = broker_request({'action': 'service-status', 'arguments': {}, 'confirm': ''}, timeout=2.0)
        values = reply.get('services')
        if reply.get('ok') is True and isinstance(values, dict):
            states = {'active', 'inactive', 'failed', 'activating', 'deactivating', 'reloading', 'maintenance', 'not_installed'}
            metrics = dict(metrics)
            metrics['services'] = dict(services)
            for name in allowed:
                if services.get(name) == 'unknown' and values.get(name) in states:
                    metrics['services'][name] = values[name]
    except (OSError, ValueError, TypeError):
        pass
    return metrics


def make_server(config, store, *, tls_context, lan_policy=None, lan_names=()):
    host = config['bind_host']
    if tls_context is None or (lan_policy is None and host != '127.0.0.1') or (
            lan_policy is not None and host != lan_policy.get('address')):
        raise AuthError('Nexus Auth requires an explicitly approved HTTPS address')
    port = config['bind_port']
    if lan_policy is not None:
        policy_module = lan_module()
        if not policy_module.peer_allowed(lan_policy, host):
            raise AuthError('Invalid private LAN listener')

    def allowed_peer(peer):
        if lan_policy is None:
            return peer == '127.0.0.1'
        if not policy_module.peer_allowed(lan_policy, peer):
            return False
        try:
            return policy_module.read_policy() == lan_policy
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            return False

    class Handler(BaseHTTPRequestHandler):
        server_version = 'NexusAuth/' + VERSION
        sys_version = ''

        def log_message(self, fmt, *args):
            # Never log URLs/headers: onboarding tokens and passwords are secrets.
            LOG.info('local HTTPS request completed from %s', self.client_address[0])

        def respond(self, code, value, *, cookie=None, clear_cookie=False, head=False):
            body = json.dumps(value, separators=(',', ':'), sort_keys=True).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'")
            self.send_header('Strict-Transport-Security', 'max-age=3600')
            if cookie:
                self.send_header('Set-Cookie', f'{COOKIE_NAME}={cookie}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_AGE}')
            if clear_cookie:
                self.send_header('Set-Cookie', f'{COOKIE_NAME}=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def serve_console(self, path, *, head=False):
            """Serve ONLY the compiled, public login shell. All data remains API gated.

            The index/assets are not private: account data is never compiled into JS.
            Package paths are fixed and root owned, with no directory traversal.
            """
            if path in ('/console/', '/console/index.html'):
                target = WEB_ROOT / 'index.html'
                content_type = 'text/html; charset=utf-8'
            elif path.startswith('/console/assets/'):
                leaf = path[len('/console/assets/'):]
                if not WEB_ASSET.fullmatch(leaf):
                    return self.respond(404, {'error': 'not_found'}, head=head)
                target = WEB_ROOT / 'assets' / leaf
                content_type = ('text/javascript; charset=utf-8' if leaf.endswith('.js')
                                else 'text/css; charset=utf-8')
            else:
                return self.respond(404, {'error': 'not_found'}, head=head)
            try:
                if WEB_ROOT.is_symlink() or target.parent.is_symlink():
                    raise OSError('symlinked asset directory')
                flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                fd = os.open(target, flags)
                with os.fdopen(fd, 'rb') as content:
                    metadata = os.fstat(content.fileno())
                    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > WEB_MAX_BYTES:
                        raise OSError('invalid asset')
                    data = content.read(WEB_MAX_BYTES + 1)
                    if len(data) > WEB_MAX_BYTES:
                        raise OSError('asset too large')
            except (OSError, ValueError):
                return self.respond(404, {'error': 'console_not_installed'}, head=head)
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Strict-Transport-Security', 'max-age=3600')
            self.send_header('Content-Security-Policy',
                "default-src 'none'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
                "base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            if not head:
                self.wfile.write(data)

        def session(self):
            raw = self.headers.get('Cookie', '')
            if len(raw) > 4096:
                return None, None
            jar = cookies.SimpleCookie()
            try:
                jar.load(raw)
                token = jar[COOKIE_NAME].value if COOKIE_NAME in jar else None
            except cookies.CookieError:
                return None, None
            return (store.current_user(token), token) if token else (None, None)

        def request_body(self):
            if self.headers.get('Transfer-Encoding'):
                raise AuthError('invalid_request')
            if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                raise AuthError('json_required')
            length = self.headers.get('Content-Length')
            if not length or not length.isdecimal() or not 0 < int(length) <= MAX_JSON:
                raise AuthError('invalid_content_length')
            text = self.rfile.read(int(length))
            def pairs(xs):
                result = {}
                for k, v in xs:
                    if k in result:
                        raise AuthError('duplicate_json_key')
                    result[k] = v
                return result
            payload = json.loads(text, object_pairs_hook=pairs)
            if not isinstance(payload, dict):
                raise AuthError('object_required')
            return payload

        def post(self, path, payload):
            peer = self.client_address[0]
            if path == '/api/v1/auth/enroll':
                if set(payload) != {'username', 'password', 'bootstrap'}:
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    session, _csrf = store.enroll(payload['username'], payload['password'], payload['bootstrap'], peer)
                    return self.respond(201, {'status': 'owner_created'}, cookie=session)
                except (AuthError, sqlite3.IntegrityError, KeyError, TypeError, ValueError):
                    return self.respond(403, {'error': 'enrollment_denied'})
            if path == '/api/v1/auth/login':
                if set(payload) != {'username', 'password'}:
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    session, _csrf = store.login(payload['username'], payload['password'], peer)
                    return self.respond(200, {'status': 'authenticated'}, cookie=session)
                except AuthError as exc:
                    return self.respond(429 if str(exc) == 'rate_limited' else 401, {'error': 'invalid_credentials_or_throttled'})
            user, token = self.session()
            if not user:
                return self.respond(401, {'error': 'authentication_required'})
            supplied = self.headers.get('X-CSRF-Token', '')
            if not supplied or not hmac.compare_digest(supplied, user['csrf']):
                return self.respond(403, {'error': 'csrf_denied'})
            if path == '/api/v1/auth/logout':
                if payload:
                    return self.respond(400, {'error': 'invalid_fields'})
                store.revoke(token)
                return self.respond(200, {'status': 'logged_out'}, clear_cookie=True)
            if path == '/api/v1/auth/password':
                if set(payload) != {'current_password', 'new_password'}:
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    store.rotate_password(user, payload['current_password'], payload['new_password'])
                except AuthError:
                    return self.respond(403, {'error': 'password_change_denied'})
                return self.respond(200, {'status': 'password_updated'}, clear_cookie=True)
            if path == '/api/v1/admin/setup/action':
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                origin = self.headers.get('Origin', '')
                if origin != 'https://' + self.headers.get('Host', ''):
                    return self.respond(403, {'error': 'invalid_origin'})
                if set(payload) != {'action', 'arguments', 'confirm', 'current_password'} or not isinstance(payload['action'], str):
                    return self.respond(400, {'error': 'invalid_fields'})
                if payload['action'] not in {'hostname', 'network-review', 'backup-review', 'rdp-install', 'rdp-enable',
                                              'rdp-disable', 'gnome-rdp-install', 'gnome-rdp-prepare', 'gnome-rdp-enable',
                                              'gnome-rdp-disable', 'power-always-on', 'power-allow-os-sleep', 'wol-enable', 'wol-disable',
                                              'hardware-profile', 'hardware-governor',
                                              'smart-install', 'smart-enable', 'smart-disable', 'finish'}:
                    return self.respond(400, {'error': 'invalid_action'})
                if payload['action'] not in {'network-review', 'backup-review', 'finish'}:
                    try:
                        store.authorize_setup_action(user, payload['current_password'], peer, payload['action'])
                    except AuthError:
                        return self.respond(403, {'error': 'owner_reauthentication_required'})
                try:
                    result = broker_request({'action': payload['action'], 'arguments': payload['arguments'],
                                             'confirm': payload['confirm']})
                    return self.respond(202 if result['ok'] else 409, result)
                except (OSError, ValueError, TypeError):
                    return self.respond(503, {'error': 'setup_controller_unavailable'})
            if path == '/api/v1/admin/users':
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                if set(payload) != {'username', 'password', 'role'} or payload['role'] != 'viewer':
                    return self.respond(400, {'error': 'invalid_fields'})
                try:
                    store.add_viewer(payload['username'], payload['password'], actor=user['username'])
                except (AuthError, sqlite3.IntegrityError):
                    return self.respond(400, {'error': 'invalid_account'})
                return self.respond(201, {'status': 'viewer_created'})
            if path.startswith('/api/v1/admin/users/') and path.endswith('/revoke'):
                if user['role'] != 'owner':
                    return self.respond(403, {'error': 'owner_required'})
                if payload:
                    return self.respond(400, {'error': 'invalid_fields'})
                username = path[len('/api/v1/admin/users/'):-len('/revoke')]
                if not USERNAME.fullmatch(username):
                    return self.respond(404, {'error': 'not_found'})
                removed = store.remove_viewer(username, actor=user['username'])
                return self.respond(200 if removed else 404, {'status': 'viewer_revoked' if removed else 'not_found'})
            return self.respond(405, {'error': 'action_not_permitted'})

        def dispatch(self, method, *, head=False):
            host = self.headers.get('Host', '').lower()
            if not allowed_peer(self.client_address[0]):
                return self.respond(403, {'error': 'invalid_peer'}, head=head)
            allowed = ({'localhost', '127.0.0.1', f'localhost:{port}', f'127.0.0.1:{port}'}
                       if lan_policy is None else {f'{name}:{port}' for name in (lan_policy['address'], *lan_names)})
            if host not in allowed:
                return self.respond(403, {'error': 'invalid_host'}, head=head)
            origin = self.headers.get('Origin')
            allowed_origins = ({f'https://localhost:{port}', f'https://127.0.0.1:{port}'}
                               if lan_policy is None else {'https://' + host})
            if ((origin and origin not in allowed_origins) or
                    (lan_policy is not None and method == 'POST' and origin not in allowed_origins)):
                return self.respond(403, {'error': 'invalid_origin'}, head=head)
            location = urlsplit(self.path)
            path = location.path
            if (not self.path.startswith('/') or self.path.startswith('//') or
                    location.scheme or location.netloc or location.fragment or
                    '%2f' in path.lower() or '%5c' in path.lower()):
                return self.respond(400, {'error': 'invalid_route'}, head=head)
            # Drop query strings only on public browser navigation. Never accept
            # query parameters on APIs, state-changing requests or static assets.
            if method in ('GET', 'HEAD') and (path in ('/', '/console') or
                    (path == '/console/' and location.query)):
                self.send_response(303)
                self.send_header('Location', '/console/')
                self.send_header('Content-Length', '0')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return
            if location.query:
                return self.respond(400, {'error': 'invalid_route'}, head=head)
            # Public static HTML/JS is a login shell; API state stays session-protected.
            if method in ('GET', 'HEAD') and path.startswith('/console/'):
                return self.serve_console(path, head=head)
            if method in ('GET', 'HEAD'):
                if path == '/healthz':
                    return self.respond(200, {'status': 'alive'}, head=head)
                if path == '/readyz':
                    ready = store.healthy()
                    return self.respond(200 if ready else 503, {'status': 'ready' if ready else 'not_ready'}, head=head)
                if not store.healthy():
                    return self.respond(503, {'error': 'state_unavailable'}, head=head)
                if path == '/api/v1/auth/status':
                    return self.respond(200, {'setup_required': store.setup_status(), 'https': True, 'remote_access': lan_policy is not None}, head=head)
                user, _ = self.session()
                if not user:
                    return self.respond(401, {'error': 'authentication_required'}, head=head)
                if path == '/api/v1/auth/me':
                    return self.respond(200, {'username': user['username'], 'role': user['role'], 'csrf': user['csrf'], 'expires': user['expires']}, head=head)
                if path in ('/api/v1/admin/setup/status', '/api/v1/admin/hardware/status'):
                    if user['role'] != 'owner':
                        return self.respond(403, {'error': 'owner_required'}, head=head)
                    try:
                        result = broker_request({'action': 'hardware-status' if path == '/api/v1/admin/hardware/status' else 'status', 'arguments': {}, 'confirm': ''})
                        return self.respond(200 if result['ok'] else 503, result, head=head)
                    except (OSError, ValueError, TypeError):
                        return self.respond(503, {'error': 'setup_controller_unavailable'}, head=head)
                if path == '/api/v1/admin/users':
                    return self.respond(200, {'users': store.list_users()}, head=head) if user['role'] == 'owner' else self.respond(403, {'error': 'owner_required'}, head=head)
                if path == '/api/v1/admin/audit':
                    return self.respond(200, {'events': store.audit_history(), 'immutable': False}, head=head) if user['role'] == 'owner' else self.respond(403, {'error': 'owner_required'}, head=head)
                if path == '/api/v1/private/capabilities':
                    capabilities = core_capabilities()
                    return self.respond(200, capabilities, head=head) if capabilities is not None else self.respond(503, {'error': 'core_unavailable'}, head=head)
                if path in ('/api/v1/private/network/live',
                            '/api/v1/private/network/history/24h',
                            '/api/v1/private/network/history/7d'):
                    target = '/api/v1/network/' + path.split('/private/network/', 1)[1]
                    report = core_network(target)
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error':'network_unavailable'}, head=head)
                if path == '/api/v1/private/disks':
                    report = core_disks()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'disk_inventory_unavailable'}, head=head)
                if path == '/api/v1/private/smb/status':
                    report = core_smb_status()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'smb_status_unavailable'}, head=head)
                if path == '/api/v1/private/backup/urbackup':
                    report = core_urbackup_status()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'urbackup_status_unavailable'}, head=head)
                if path == '/api/v1/private/backup/targets':
                    report = core_backup_targets()
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'backup_targets_unavailable'}, head=head)
                if path == '/api/v1/private/build':
                    try:
                        return self.respond(200, installed_build(), head=head)
                    except (OSError, ValueError, ImportError):
                        return self.respond(503, {'error': 'build_info_unavailable'}, head=head)
                if path == '/api/v1/private/metrics':
                    metrics = core_telemetry('/api/v1/metrics')
                    if metrics is not None and user['role'] == 'owner':
                        metrics = observed_service_fallback(metrics)
                    return self.respond(200, metrics, head=head) if metrics is not None else self.respond(503, {'error': 'metrics_unavailable'}, head=head)
                if path == '/api/v1/private/diagnostics':
                    if user['role'] != 'owner':
                        return self.respond(403, {'error': 'owner_required'}, head=head)
                    report = core_telemetry('/api/v1/diagnostics')
                    return self.respond(200, report, head=head) if report is not None else self.respond(503, {'error': 'diagnostics_unavailable'}, head=head)
                return self.respond(404, {'error': 'not_found'}, head=head)
            if method == 'POST':
                if not store.healthy():
                    return self.respond(503, {'error': 'state_unavailable'}, head=head)
                try:
                    body = self.request_body()
                except (AuthError, ValueError, UnicodeError, json.JSONDecodeError):
                    return self.respond(400, {'error': 'invalid_json_request'})
                return self.post(path, body)
            return self.respond(405, {'error': 'method_not_allowed'}, head=head)

        def do_GET(self):
            self.dispatch('GET')

        def do_HEAD(self):
            self.dispatch('HEAD', head=True)

        def do_POST(self):
            self.dispatch('POST')

        def do_PUT(self):
            self.dispatch('PUT')

        do_PATCH = do_PUT
        do_DELETE = do_PUT

    class SecureServer(ThreadingHTTPServer):
        daemon_threads = True
        slots = threading.BoundedSemaphore(24)

        def process_request(self, request, client_address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except BaseException:
                self.slots.release()
                raise

        def verify_request(self, request, client_address):
            return (client_address[0] == '127.0.0.1' if lan_policy is None
                    else policy_module.peer_allowed(lan_policy, client_address[0]))

        def process_request_thread(self, request, client_address):
            try:
                request.settimeout(10)
                try:
                    connection = tls_context.wrap_socket(request, server_side=True)
                except (OSError, ssl.SSLError):
                    self.shutdown_request(request)
                    return
                super().process_request_thread(connection, client_address)
            finally:
                self.slots.release()

    return SecureServer((config['bind_host'], port), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Nexus B006 local HTTPS authentication gateway')
    ap.add_argument('--config', default='/etc/nexus-auth/config.json')
    ap.add_argument('--state-dir', default=os.environ.get('STATE_DIRECTORY', '/var/lib/nexus-auth'))
    args = ap.parse_args(argv)
    try:
        cfg = load_config(args.config)
        state = Store(args.state_dir)
        tls = _certificate(state.dir)
        server = make_server(cfg, state, tls_context=tls)
        logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
        LOG.info('Nexus Auth loopback HTTPS on port %d.', cfg['bind_port'])
        servers = [server]
        try:
            policy = lan_module().read_policy()
            if policy:
                lan_dir = private_dir(state.dir / ('lan-' + policy['address']))
                lan_tls = _certificate(lan_dir, policy['address'])
                names = lan_module().hostname_aliases()
                if names:
                    try:
                        # Keep the existing IP certificate unchanged. Hostname
                        # connections receive a separate, exact-SAN SNI identity.
                        name_dir = private_dir(state.dir / ('lan-' + policy['address'] + '-' + names[0]))
                        named_tls = _certificate(name_dir, policy['address'], names)
                        def select_name(connection, server_name, _context):
                            if server_name and server_name.lower() in names:
                                connection.context = named_tls
                        lan_tls.set_servername_callback(select_name)
                    except (ValueError, OSError, subprocess.SubprocessError, ssl.SSLError) as exc:
                        LOG.warning('Hostname TLS identity unavailable; IP console retained: %s', exc if isinstance(exc, AuthError) else type(exc).__name__)
                        names = ()
                servers.append(make_server({**cfg, 'bind_host': policy['address']}, state,
                                           tls_context=lan_tls, lan_policy=policy, lan_names=names))
                LOG.info('Explicit private LAN HTTPS listener active.')
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError, ssl.SSLError) as exc:
            LOG.warning('LAN listener refused; local console remains available: %s', exc if isinstance(exc, (AuthError, ValueError)) else type(exc).__name__)
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        threads = [threading.Thread(target=item.serve_forever, daemon=True) for item in servers]
        for thread in threads:
            thread.start()
        try:
            stop.wait()
        finally:
            for item in servers:
                item.shutdown()
                item.server_close()
            for thread in threads:
                thread.join(timeout=2)
        return 0
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError, ssl.SSLError) as exc:
        LOG.error('Nexus Auth startup error: %s', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
