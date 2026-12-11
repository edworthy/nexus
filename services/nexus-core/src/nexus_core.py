#!/usr/bin/env python3
"""Nexus Core B004: local-only, read-only pre-auth API with guarded SQLite migrations.

This bootstrap remains unprivileged with no write endpoints. B008 reads only fixed Linux counters and sensors.
No disk management, backup writes, network provisioning, or mutable HTTP API.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import ipaddress
import json
import logging
import os
import signal
import sqlite3
import stat
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import urlopen
# The Debian unit runs Python with -I: script directories are deliberately not
# on sys.path. Load the read-only companion from this fixed package location.
from importlib.util import module_from_spec, spec_from_file_location
_runtime_spec = spec_from_file_location('_nexus_runtime', Path(__file__).with_name('nexus_runtime.py'))
_runtime = module_from_spec(_runtime_spec)
_runtime_spec.loader.exec_module(_runtime)
_telemetry_file = Path(__file__).with_name('nexus_telemetry.py')
_telemetry_spec = spec_from_file_location('_nexus_telemetry', _telemetry_file)
if _telemetry_spec is None or _telemetry_spec.loader is None:
    raise RuntimeError('Nexus telemetry module missing')
_telemetry_module = module_from_spec(_telemetry_spec)
_telemetry_spec.loader.exec_module(_telemetry_module)
LinuxTelemetry = _telemetry_module.LinuxTelemetry
support_bundle = _telemetry_module.support_bundle
_network_path = Path(__file__).with_name('nexus_network.py')
_network_spec = spec_from_file_location('_nexus_network', _network_path)
if _network_spec is None or _network_spec.loader is None:
    raise RuntimeError('Nexus network module missing')
_network_module = module_from_spec(_network_spec)
_network_spec.loader.exec_module(_network_module)
NetworkMonitor = _network_module.NetworkMonitor
DisabledNetworkMonitor = _network_module.DisabledNetworkMonitor
_disk_path = Path(__file__).with_name('nexus_disks.py')
_disk_spec = spec_from_file_location('_nexus_disks', _disk_path)
if _disk_spec is None or _disk_spec.loader is None:
    raise RuntimeError('Nexus disk inventory module missing')
_disk_module = module_from_spec(_disk_spec)
_disk_spec.loader.exec_module(_disk_module)
disk_inventory = _disk_module.inventory
_backup_path = Path(__file__).with_name('nexus_backup_targets.py')
_backup_spec = spec_from_file_location('_nexus_backup_targets', _backup_path)
if _backup_spec is None or _backup_spec.loader is None:
    raise RuntimeError('Nexus backup target inspection module missing')
_backup_module = module_from_spec(_backup_spec)
_backup_spec.loader.exec_module(_backup_module)
backup_targets_inventory = _backup_module.inventory
_smb_status_path = Path(__file__).with_name('nexus_smb_status.py')
_smb_status_spec = spec_from_file_location('_nexus_smb_status', _smb_status_path)
if _smb_status_spec is None or _smb_status_spec.loader is None:
    raise RuntimeError('Nexus SMB status module missing')
_smb_status_module = module_from_spec(_smb_status_spec)
_smb_status_spec.loader.exec_module(_smb_status_module)
smb_status_sample = _smb_status_module.sample
_urbackup_path = Path(__file__).with_name('nexus_urbackup.py')
_urbackup_spec = spec_from_file_location('_nexus_urbackup', _urbackup_path)
if _urbackup_spec is None or _urbackup_spec.loader is None:
    raise RuntimeError('Nexus UrBackup discovery module missing')
_urbackup_module = module_from_spec(_urbackup_spec)
_urbackup_spec.loader.exec_module(_urbackup_module)
urbackup_sample = _urbackup_module.sample

VERSION = '0.1.0-alpha.1'
API_VERSION = 'v1'
LATEST_SCHEMA = 2
LOG = logging.getLogger('nexus-core')
# Auth's fixed read-only disk proxy accepts at most this many response bytes.
DISK_PROXY_LIMIT = 131072
DEFAULT_CONFIG = {
    'bind_host': '127.0.0.1',
    'bind_port': 8767,
    'database_path': '/var/lib/nexus-core/state.sqlite3',
}
# Tables are for future configuration/module state, not an authenticated API yet.
MIGRATIONS = (
    (1, (
        'CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)',
        'CREATE TABLE settings (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL, updated_at TEXT NOT NULL)',
    )),
    (2, (
        'CREATE TABLE module_preferences (module_id TEXT PRIMARY KEY NOT NULL, enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0, 1)), updated_at TEXT NOT NULL)',
    )),
)
CAPABILITIES = (
    ('core', 'Nexus Core', 'Local versioned API, module discovery and settings schema'),
    ('recovery', 'Network Recovery', 'Existing separate recovery service; restore not verified'),
    ('backup', 'UrBackup', 'Backup engine not integrated'),
    ('storage', 'Drive Extender', 'Local ext4/XFS preparation and reviewed mergerfs setup; importing and pool recovery are not verified'),
    ('guardian', 'Guardian', 'Dry-run planner exists in source, no verified replication'),
    ('network_flows', 'Network Insights', 'Gateway flow collector not integrated'),
    ('applications', 'Applications', 'Owner-controlled optional Docker/Compose and loopback-only OwnTone service; privileged adapters stay outside the web process'),
    ('virtualisation', 'Virtual Machines', 'KVM control not implemented'),
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def checksum(statements: tuple[str, ...]) -> str:
    return hashlib.sha256('\n'.join(statements).encode('utf-8')).hexdigest()


def load_config(filename: str | None = None) -> dict:
    result = DEFAULT_CONFIG.copy()
    if filename:
        value = json.loads(Path(filename).read_text(encoding='utf-8'))
        if not isinstance(value, dict) or set(value) - set(DEFAULT_CONFIG):
            raise ValueError('Unknown Nexus Core configuration keys')
        result.update(value)
    # No remote API until B006 authentication, HTTPS and CSRF protections.
    if result['bind_host'] != '127.0.0.1':
        raise ValueError('Nexus Core must bind to 127.0.0.1 until authentication is implemented')
    port = result['bind_port']
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('bind_port must be an unprivileged integer')
    db = result['database_path']
    if not isinstance(db, str) or not db or not Path(db).is_absolute() or '\x00' in db:
        raise ValueError('database_path must be an absolute filesystem path')
    result['database_path'] = str(_runtime.database_path(db))
    return result


def _assert_path(path: Path) -> None:
    _runtime.validate_database_path(path)


def _open_db(path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    path = _runtime.database_path(path)
    _assert_path(path)
    if readonly:
        uri = 'file:' + quote(str(path), safe='/') + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    else:
        conn = sqlite3.connect(str(path), timeout=5.0)
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=FULL')
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=5000')
    return conn


def verify_schema(conn: sqlite3.Connection) -> int:
    version = int(conn.execute('PRAGMA user_version').fetchone()[0])
    if version > LATEST_SCHEMA:
        raise ValueError('Database schema is newer than this Nexus Core; refusing downgrade')
    if version == 0:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if names:
            raise ValueError('Unversioned existing tables; refusing to overwrite')
        return 0
    try:
        record = dict(conn.execute('SELECT version, checksum FROM schema_migrations'))
    except sqlite3.OperationalError as exc:
        raise ValueError('Schema migration ledger is missing') from exc
    for v, statements in MIGRATIONS:
        if v <= version and record.get(v) != checksum(statements):
            raise ValueError('Migration history missing or checksum mismatched at version ' + str(v))
    if any(v > version for v in record):
        raise ValueError('Migration ledger references a future version')
    return version


def initialize_database(database_path: str) -> dict:
    path = _runtime.database_path(database_path)
    _assert_path(path)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    _assert_path(path)
    if not path.exists():
        # Atomically create private DB inode before SQLite writes data.
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(fd)
    with closing(_open_db(path)) as conn:
        version = verify_schema(conn)
        # Backup an existing schema before upgrading. sqlite backup is consistent
        # even if WAL exists. It is not a substitute for off-host backups.
        if 0 < version < LATEST_SCHEMA:
            timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            name = path.with_name(path.name + '.before-v' + str(LATEST_SCHEMA) + '-' + timestamp)
            if name.exists() or name.is_symlink():
                raise ValueError('Refusing to overwrite a previous migration backup')
            with closing(sqlite3.connect(str(name))) as backup_conn:
                conn.backup(backup_conn)
            os.chmod(name, 0o600)
        for target, sql in MIGRATIONS:
            if target <= version:
                continue
            conn.execute('BEGIN IMMEDIATE')
            try:
                for stmt in sql:
                    conn.execute(stmt)
                conn.execute('INSERT INTO schema_migrations (version, checksum, applied_at) VALUES (?, ?, ?)',
                             (target, checksum(sql), now_utc()))
                conn.execute('PRAGMA user_version=' + str(target))
                conn.execute('COMMIT')
            except (sqlite3.Error, OSError):
                conn.execute('ROLLBACK')
                raise
        checked = verify_schema(conn)
        if checked != LATEST_SCHEMA:
            raise ValueError('Migration did not reach expected schema version')
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return {'schema_version': LATEST_SCHEMA, 'database': str(path), 'status': 'ready'}


def database_status(database_path: str) -> bool:
    try:
        with closing(_open_db(Path(database_path), readonly=True)) as conn:
            return verify_schema(conn) == LATEST_SCHEMA and conn.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
    except (ValueError, OSError, sqlite3.Error):
        return False


def probe_recovery() -> bool:
    # Fixed loopback endpoint: never use a user-selected target URL (SSRF).
    try:
        with urlopen('http://127.0.0.1:8765/api/v1/status', timeout=0.4) as response:
            if response.status != 200 or response.headers.get_content_type() != 'application/json':
                return False
            data = json.loads(response.read(32 * 1024))
            return isinstance(data, dict) and data.get('recovery_tested') is False and 'images_approved' in data
    except (URLError, HTTPError, TimeoutError, ValueError, json.JSONDecodeError, OSError):
        return False


def discover_capabilities(recovery_probe=None) -> list[dict]:
    probe = recovery_probe if recovery_probe is not None else probe_recovery
    try:
        recovery_reachable = bool(probe())
    except Exception:
        recovery_reachable = False
    items = []
    for identifier, title, description in CAPABILITIES:
        state = ('ready_local_api' if identifier == 'core'
                 else 'detected_unverified' if identifier == 'recovery' and recovery_reachable
                 else 'not_connected' if identifier == 'recovery' else 'not_integrated')
        items.append({'id': identifier, 'name': title, 'state': state,
                      'description': description, 'actions_enabled': False,
                      'data_verified': identifier == 'core'})
    return items


def make_server(config: dict, recovery_probe=None, telemetry=None, network=None, disk_activity=None) -> ThreadingHTTPServer:
    if config['bind_host'] != '127.0.0.1':
        raise ValueError('Nexus Core API is loopback-only until B006')
    db = str(_runtime.database_path(config['database_path']))
    port = config['bind_port']
    collector = telemetry if telemetry is not None else LinuxTelemetry()
    disk_activity_monitor = disk_activity if disk_activity is not None else _disk_module.DiskActivitySampler()
    if network is not None:
        network_monitor = network
    else:
        try:
            history_path = _runtime.validate_database_path(Path(db).with_name('network-history.sqlite3'))
            network_monitor = NetworkMonitor(history_path)
        except (OSError, ValueError, sqlite3.Error) as exc:
            LOG.warning('Network history unavailable; Core remains read-only and available: %s', exc)
            network_monitor = DisabledNetworkMonitor()

    class Handler(BaseHTTPRequestHandler):
        server_version = 'NexusCore/' + VERSION
        sys_version = ''

        def log_message(self, fmt, *args):
            LOG.info('%s %s', self.address_string(), fmt % args)

        def respond(self, status, body: bytes, content_type: str, *, head: bool = False) -> None:
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Content-Security-Policy', "default-src 'none'")
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def json_result(self, status, value, *, head=False):
            self.respond(status, json.dumps(value, separators=(',', ':'), sort_keys=True).encode('utf-8'),
                         'application/json; charset=utf-8', head=head)

        def do_GET(self):
            self.route(head=False)

        def do_HEAD(self):
            self.route(head=True)

        def route(self, *, head=False):
            # Host validation limits browser DNS rebinding against unauthenticated
            # local-only endpoints. No CORS or authorization bypass is enabled.
            host = self.headers.get('Host', '')
            if host and host not in ('localhost', '127.0.0.1',
                                     'localhost:' + str(port), '127.0.0.1:' + str(port)):
                return self.json_result(403, {'error': 'host_not_allowed'}, head=head)
            url = urlsplit(self.path)
            if url.query or url.fragment:
                return self.json_result(400, {'error': 'unexpected_query'}, head=head)
            if url.path == '/healthz':
                return self.respond(200, b'OK\n', 'text/plain; charset=utf-8', head=head)
            if url.path == '/readyz':
                ready = database_status(db)
                return self.json_result(200 if ready else 503, {'status': 'ready' if ready else 'not_ready'}, head=head)
            if url.path == '/api/v1/health':
                ready = database_status(db)
                return self.json_result(200 if ready else 503,
                                        {'api_version': API_VERSION, 'status': 'ready' if ready else 'not_ready',
                                         'schema_version': LATEST_SCHEMA if ready else None}, head=head)
            if url.path == '/api/v1/about':
                return self.json_result(200, {'api_version': API_VERSION, 'service': 'nexus-core',
                                             'version': VERSION, 'schema_version': LATEST_SCHEMA,
                                             'mode': 'local_read_only_pre_auth',
                                             'authentication': 'not_implemented',
                                             'privileged_operations': 'disabled'}, head=head)
            if url.path in ('/api/v1/metrics', '/api/v1/diagnostics'):
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                try:
                    metrics = collector.sample()
                except (OSError, ValueError, RuntimeError):
                    return self.json_result(503, {'error': 'telemetry_unavailable'}, head=head)
                return self.json_result(200, metrics if url.path.endswith('/metrics') else support_bundle(metrics), head=head)
            if url.path in ('/api/v1/network/live', '/api/v1/network/history/24h',
                            '/api/v1/network/history/7d'):
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                try:
                    result = (network_monitor.live() if url.path.endswith('/live') else
                              network_monitor.history(url.path.rsplit('/', 1)[-1]))
                except (OSError, ValueError, RuntimeError, sqlite3.Error):
                    return self.json_result(503, {'error': 'network_unavailable'}, head=head)
                return self.json_result(200, result, head=head)
            if url.path == '/api/v1/disks':
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                try:
                    report = disk_inventory()
                except (OSError, ValueError):
                    return self.json_result(503, {'error': 'disk_inventory_unavailable'}, head=head)
                try:
                    disk_activity_monitor.attach(report)
                except (OSError, ValueError, RuntimeError):
                    # Optional counters must never hide the disk inventory.
                    LOG.warning('Disk activity unavailable; inventory remains readable')
                    try:
                        disk_activity_monitor.reset()
                    except (AttributeError, OSError, RuntimeError):
                        pass
                    for disk in report.get('disks', []):
                        disk['io_activity'] = _disk_module._io_state('unavailable', 'collector_error')
                # Optional activity must not push an otherwise valid inventory
                # beyond the authenticated proxy's response-size limit.
                body = json.dumps(report, separators=(',', ':'), sort_keys=True).encode('utf-8')
                if len(body) > DISK_PROXY_LIMIT:
                    for disk in report.get('disks', []):
                        disk.pop('io_activity', None)
                    try:
                        disk_activity_monitor.reset()
                    except (AttributeError, OSError, RuntimeError):
                        pass
                    report['io_activity_status'] = 'omitted_large_inventory'
                    body = json.dumps(report, separators=(',', ':'), sort_keys=True).encode('utf-8')
                    if len(body) > DISK_PROXY_LIMIT:
                        report.pop('io_activity_status', None)
                        body = json.dumps(report, separators=(',', ':'), sort_keys=True).encode('utf-8')
                return self.respond(200, body, 'application/json; charset=utf-8', head=head)
            if url.path == '/api/v1/backup/urbackup':
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                try:
                    report = urbackup_sample()
                except (OSError, ValueError, RuntimeError):
                    return self.json_result(503, {'error': 'urbackup_status_unavailable'}, head=head)
                return self.json_result(200, report, head=head)
            if url.path == '/api/v1/backup/targets':
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                try:
                    report = backup_targets_inventory()
                except (OSError, ValueError, RuntimeError):
                    return self.json_result(503, {'error': 'backup_targets_unavailable'}, head=head)
                return self.json_result(200, report, head=head)
            if url.path == '/api/v1/smb/status':
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                return self.json_result(200, smb_status_sample(), head=head)
            if url.path == '/api/v1/capabilities':
                if not database_status(db):
                    return self.json_result(503, {'error': 'database_unavailable'}, head=head)
                return self.json_result(200, {'api_version': API_VERSION,
                                              'data': discover_capabilities(recovery_probe)}, head=head)
            return self.json_result(404, {'error': 'not_found'}, head=head)

        def do_POST(self):
            self.respond(405, b'{"error":"read_only"}', 'application/json; charset=utf-8')

        do_PUT = do_POST
        do_PATCH = do_POST
        do_DELETE = do_POST

    server = ThreadingHTTPServer((config['bind_host'], port), Handler)
    server.daemon_threads = True
    server.network_monitor = network_monitor
    return server


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Nexus Core B004: local-only read-only API')
    parser.add_argument('--config', default='/etc/nexus-core/config.json')
    parser.add_argument('--init-db-only', action='store_true', help='Initialize/validate SQLite and exit')
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        result = initialize_database(cfg['database_path'])
        if args.init_db_only:
            print(json.dumps(result, sort_keys=True))
            return 0
        logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
        if not database_status(cfg['database_path']):
            raise ValueError('Core database failed readiness verification')
        server = make_server(cfg)
        LOG.info('Nexus Core bound to http://127.0.0.1:%d; authentication and writes disabled', cfg['bind_port'])
        stopped = threading.Event()

        def shutdown(_sig, _frame):
            stopped.set()

        signal.signal(signal.SIGINT, shutdown)
        signal.signal(signal.SIGTERM, shutdown)
        server.network_monitor.start()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            if cfg['bind_port'] == _runtime.SERVICE_PORT and _runtime.core_health(timeout=3)['state'] != 'ready':
                raise OSError('Core local API failed readiness verification')
            _runtime.notify_ready()
            stopped.wait()
        finally:
            server.shutdown()
            server.server_close()
            server.network_monitor.stop()
            thread.join(timeout=2)
        return 0
    except ValueError as exc:
        LOG.error('Nexus Core configuration/state validation failed: %s', exc)
        return _runtime.CONFIG_EXIT
    except (OSError, sqlite3.Error) as exc:
        LOG.error('Nexus Core startup failed: %s', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
