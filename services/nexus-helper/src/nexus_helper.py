#!/usr/bin/env python3
"""Nexus Secure Operations B005.

Root-only Linux Unix socket; no HTTP, no shell, no disk operations.
The sole mutation is an explicitly approved, fixed systemd try-restart of the
existing Nexus Recovery service. An append-only hash chain records decisions.
This is pre-auth: Nexus Core cannot access the socket until future B006 work.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import secrets
import signal
import socket
import socketserver
import stat
import struct
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

VERSION = '0.1.0-alpha.1'
PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 4096
MAX_LOG_LINE_BYTES = 4096
PLAN_TTL_SECONDS = 60
GENESIS = '0' * 64
SOCKET_PATH = '/run/nexus-helper/control.sock'
AUDIT_PATH = '/var/log/nexus-helper/audit.jsonl'
TARGET = 'nexus-recovery.service'
ACTION = 'service_try_restart'
CONSENT = 'RESTART nexus-recovery.service'
LOG = logging.getLogger('nexus-helper')


class PolicyError(ValueError):
    """An unsafe operation, incompatible configuration, or corrupted audit."""


def canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise PolicyError('duplicate_json_key')
        obj[key] = value
    return obj


def decode_request(raw: bytes) -> dict:
    if not 0 < len(raw) <= MAX_REQUEST_BYTES:
        raise PolicyError('request_size_out_of_bounds')
    try:
        item = json.loads(raw.decode('utf-8', 'strict'), object_pairs_hook=_unique_keys,
                          parse_constant=lambda v: (_ for _ in ()).throw(PolicyError('invalid_json_constant')))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise PolicyError('malformed_json') from exc
    if not isinstance(item, dict):
        raise PolicyError('request_must_be_object')
    if type(item.get('v')) is not int or item['v'] != PROTOCOL_VERSION:
        raise PolicyError('unsupported_protocol')
    if item.get('op') == 'status':
        expected = {'v', 'op'}
    elif item.get('op') == 'audit_verify':
        expected = {'v', 'op'}
    elif item.get('op') == 'plan':
        expected = {'v', 'op', 'action', 'target'}
        if item.get('action') != ACTION or item.get('target') != TARGET:
            raise PolicyError('action_not_allowlisted')
    elif item.get('op') == 'apply':
        expected = {'v', 'op', 'plan_id', 'token', 'consent'}
        for field in ('plan_id', 'token', 'consent'):
            if not isinstance(item.get(field), str) or len(item[field]) > 120:
                raise PolicyError('invalid_approval_fields')
    else:
        raise PolicyError('unknown_operation')
    if set(item) != expected:
        raise PolicyError('unknown_or_missing_fields')
    return item


def _file_parent(path: Path) -> None:
    """Service-owned root-only directory: reject symlinks, weak permissions."""
    parent = path.parent
    if not parent.is_absolute():
        raise PolicyError('path_must_be_absolute')
    if parent.is_symlink():
        raise PolicyError('symlink_directory_refused')
    if not parent.exists():
        raise PolicyError('missing_runtime_or_log_directory')
    info = os.stat(parent, follow_symlinks=False)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PolicyError('directory_must_be_private_and_owned_by_service')


class AuditLog:
    """Application-append-only, hash-chained JSONL; not root-tamper-proof WORM."""

    def __init__(self, filename: str):
        self.path = Path(filename)
        _file_parent(self.path)
        self.lock = threading.Lock()
        flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0)
        self.fd = os.open(self.path, flags, 0o600)
        info = os.fstat(self.fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                info.st_uid != os.geteuid() or info.st_mode & 0o077):
            os.close(self.fd)
            raise PolicyError('audit_file_must_be_private_regular_unlinked')
        self.last_hash = GENESIS
        self.count = 0
        try:
            self._scan()
        except Exception:
            os.close(self.fd)
            raise

    def _scan(self) -> None:
        last = GENESIS
        count = 0
        with os.fdopen(os.dup(self.fd), 'rb', closefd=True) as fp:
            fp.seek(0)
            while True:
                line = fp.readline(MAX_LOG_LINE_BYTES + 1)
                if not line:
                    break
                if not line.endswith(b'\n') or len(line) > MAX_LOG_LINE_BYTES:
                    raise PolicyError('audit_truncated_or_oversized')
                try:
                    row = json.loads(line, object_pairs_hook=_unique_keys)
                    if not isinstance(row, dict) or set(row) != {'previous', 'event', 'hash'}:
                        raise PolicyError('audit_invalid_record')
                    if row['previous'] != last or not isinstance(row['event'], dict):
                        raise PolicyError('audit_chain_broken')
                    digest = hashlib.sha256(last.encode('ascii') + b'\n' + canonical_json(row['event'])).hexdigest()
                    if not secrets.compare_digest(row['hash'], digest):
                        raise PolicyError('audit_hash_mismatch')
                    last = digest
                    count += 1
                except (UnicodeError, json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
                    raise PolicyError('audit_invalid_record') from exc
        self.last_hash, self.count = last, count

    def verify(self) -> dict:
        with self.lock:
            self._scan()
            return {'events': self.count, 'last_hash': self.last_hash, 'tamper_evident': True,
                    'root_immutable': False}

    def add(self, event: str, peer_uid: int, *, plan_id: str | None = None,
            outcome: str | None = None) -> None:
        if event not in ('peer_denied', 'bad_request', 'plan_issued', 'approval_denied',
                         'execution_requested', 'execution_succeeded', 'execution_failed'):
            raise PolicyError('invalid_audit_event')
        record = {'at_utc': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                  'event': event, 'uid': peer_uid, 'target': TARGET if plan_id is not None else None,
                  'plan_id': plan_id, 'outcome': outcome}
        with self.lock:
            # Refuse privileged action if the log changed or became corrupted.
            self._scan()
            old = self.last_hash
            digest = hashlib.sha256(old.encode('ascii') + b'\n' + canonical_json(record)).hexdigest()
            row = canonical_json({'previous': old, 'event': record, 'hash': digest}) + b'\n'
            if len(row) > MAX_LOG_LINE_BYTES:
                raise PolicyError('audit_record_oversized')
            offset = 0
            while offset < len(row):
                written = os.write(self.fd, row[offset:])
                if written <= 0:
                    raise OSError('audit_append_failed')
                offset += written
            os.fsync(self.fd)
            self.last_hash = digest
            self.count += 1

    def close(self) -> None:
        os.close(self.fd)


def peer_credentials(sock: socket.socket) -> tuple[int, int, int]:
    if not hasattr(socket, 'SO_PEERCRED'):
        raise PolicyError('linux_peer_credentials_required')
    size = struct.calcsize('3i')
    pid, uid, gid = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size))
    return pid, uid, gid


def fixed_restart():
    """No caller-controlled executable, arguments, unit, paths, or shell."""
    subprocess.run(('/usr/bin/systemctl', 'try-restart', TARGET), shell=False,
                   check=True, capture_output=True, timeout=15)


class Operations:
    def __init__(self, audit: AuditLog, execute: Callable[[], None] = fixed_restart,
                 allowed_uids: tuple[int, ...] = (0,), now: Callable[[], float] = time.monotonic):
        self.audit, self.execute, self.allowed_uids, self.now = audit, execute, allowed_uids, now
        self.lock = threading.RLock()
        self.pending: dict[str, dict] = {}

    def handle(self, raw: bytes, uid: int) -> dict:
        if uid not in self.allowed_uids:
            self.audit.add('peer_denied', uid, outcome='non_root_peer')
            return {'ok': False, 'error': 'peer_not_authorized'}
        try:
            req = decode_request(raw)
        except PolicyError as exc:
            self.audit.add('bad_request', uid, outcome=str(exc)[:80])
            return {'ok': False, 'error': str(exc)}
        op = req['op']
        if op == 'status':
            return {'ok': True, 'version': VERSION, 'mode': 'local_root_only_pre_auth',
                    'commands': [ACTION], 'disk_actions_enabled': False,
                    'core_http_integration': False, 'audit': 'hash_chained_append_only'}
        if op == 'audit_verify':
            return {'ok': True, 'audit': self.audit.verify()}
        if op == 'plan':
            return self.plan(uid)
        return self.apply(req, uid)

    def plan(self, uid: int) -> dict:
        with self.lock:
            current = self.now()
            self.pending = {key: val for key, val in self.pending.items() if val['expires'] > current}
            if len(self.pending) >= 64:
                self.audit.add('approval_denied', uid, outcome='too_many_pending_plans')
                return {'ok': False, 'error': 'too_many_pending_plans'}
            plan_id, token = secrets.token_hex(12), secrets.token_hex(32)
            self.pending[plan_id] = {'uid': uid, 'token': token, 'expires': current + PLAN_TTL_SECONDS}
            self.audit.add('plan_issued', uid, plan_id=plan_id, outcome='no_execution')
            return {'ok': True, 'plan_id': plan_id, 'token': token, 'expires_in_seconds': PLAN_TTL_SECONDS,
                    'action': ACTION, 'target': TARGET, 'consent_required': CONSENT,
                    'impact': 'Try-restart running Nexus Recovery service only; no disk writes.',
                    'dry_run': True, 'executed': False}

    def apply(self, request: dict, uid: int) -> dict:
        with self.lock:
            plan_id = request['plan_id']
            p = self.pending.get(plan_id)
            if not p or p['uid'] != uid or p['expires'] <= self.now() or not secrets.compare_digest(p['token'], request['token']) or request['consent'] != CONSENT:
                self.audit.add('approval_denied', uid, plan_id=plan_id if len(plan_id) <= 32 else None,
                               outcome='invalid_expired_or_wrong_consent')
                return {'ok': False, 'error': 'approval_invalid_or_expired'}
            # Consume before requesting any action: plan cannot replay or retry.
            del self.pending[plan_id]
            self.audit.add('execution_requested', uid, plan_id=plan_id, outcome='approved_once')
            try:
                self.execute()
            except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired) as exc:
                LOG.warning('Approved service control failed: %s', type(exc).__name__)
                self.audit.add('execution_failed', uid, plan_id=plan_id, outcome=type(exc).__name__)
                return {'ok': False, 'error': 'service_action_failed', 'executed': False}
            self.audit.add('execution_succeeded', uid, plan_id=plan_id, outcome='try_restart_sent')
            return {'ok': True, 'action': ACTION, 'target': TARGET, 'executed': True,
                    'result': 'systemctl_try_restart_returned_success'}


class HelperServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 16

    def __init__(self, path: str, operations: Operations):
        self.operations = operations
        socket_path = Path(path)
        _file_parent(socket_path)
        if socket_path.exists() or socket_path.is_symlink():
            st = os.lstat(socket_path)
            if not stat.S_ISSOCK(st.st_mode) or st.st_uid != os.geteuid():
                raise PolicyError('unsafe_existing_socket_path')
            # Only clean a stale socket that is no longer accepting connections.
            probe = socket.socket(socket.AF_UNIX)
            try:
                probe.settimeout(0.3)
                probe.connect(path)
            except ConnectionRefusedError:
                os.unlink(path)
            else:
                raise PolicyError('helper_socket_already_active')
            finally:
                probe.close()
        old = os.umask(0o077)
        try:
            super().__init__(path, HelperRequestHandler)
        finally:
            os.umask(old)
        os.chmod(path, 0o600)

    def server_close(self):
        super().server_close()
        try:
            path = Path(self.server_address)
            if path.exists() and stat.S_ISSOCK(os.lstat(path).st_mode):
                path.unlink()
        except FileNotFoundError:
            pass


class HelperRequestHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)  # Refuse stalled local clients.
        try:
            _pid, uid, _gid = peer_credentials(self.request)
            if uid not in self.server.operations.allowed_uids:
                result = self.server.operations.handle(b'', uid)
            else:
                raw = self.rfile.readline(MAX_REQUEST_BYTES + 2)
                if len(raw) > MAX_REQUEST_BYTES + 1 or not raw.endswith(b'\n'):
                    raw = b''
                result = self.server.operations.handle(raw.rstrip(b'\n'), uid)
        except (OSError, PolicyError) as exc:
            LOG.warning('Socket handler refused: %s', type(exc).__name__)
            result = {'ok': False, 'error': 'socket_error'}
        data = canonical_json(result) + b'\n'
        try:
            self.wfile.write(data)
        except OSError:
            pass


def load_config(filename: str) -> dict:
    cfg = {'socket_path': SOCKET_PATH, 'audit_path': AUDIT_PATH}
    if filename:
        value = json.loads(Path(filename).read_text(encoding='utf-8'))
        if not isinstance(value, dict) or set(value) - set(cfg):
            raise PolicyError('unsupported_configuration_keys')
        cfg.update(value)
    # B005 allows custom socket paths only in test construction, never via the
    # installed service config (avoid arbitrary privileged filesystem writes).
    if cfg != {'socket_path': SOCKET_PATH, 'audit_path': AUDIT_PATH}:
        raise PolicyError('production_helper_paths_are_fixed')
    return cfg


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Nexus Secure Operations B005 (root-only)')
    parser.add_argument('--config', default='/etc/nexus-helper/config.json')
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        LOG.error('nexus-helper must run as root (socket authentication requires Linux peer credentials)')
        return 1
    audit = None
    server = None
    try:
        cfg = load_config(args.config)
        audit = AuditLog(cfg['audit_path'])
        server = HelperServer(cfg['socket_path'], Operations(audit))
        logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
        LOG.info('Nexus B005 helper socket: %s (0600 root-only); disk operations disabled', cfg['socket_path'])
        shutdown = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: shutdown.set())
        signal.signal(signal.SIGINT, lambda *_: shutdown.set())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            shutdown.wait()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        return 0
    except (PolicyError, OSError, ValueError) as exc:
        LOG.error('Nexus helper startup refused: %s', exc)
        return 1
    finally:
        if audit is not None:
            audit.close()


if __name__ == '__main__':
    raise SystemExit(main())
