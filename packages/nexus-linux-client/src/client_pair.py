"""Locally approved UrBackup internet-client pairing (not Nexus Auth).

UrBackup's internet client uses a server-generated shared key and default TCP
port 55415. No untrusted server response may cause local privileged actions.
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import json
import re
from typing import Callable

from client_core import ClientError, MAX_OUTPUT, cli_path, command


class PairError(ValueError):
    """A safe error message; never includes the supplied authentication key."""


@dataclass(frozen=True)
class PairRequest:
    server: str
    port: int
    client_name: str
    auth_key: str


def valid_server(value: object) -> str:
    if not isinstance(value, str) or len(value) > 253 or not value:
        raise PairError('Enter the server hostname or IPv4 address.')
    if value != value.strip() or '://' in value or '/' in value or ':' in value:
        raise PairError('Enter only the hostname or IPv4 address, without a URL or port.')
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.version != 4 or ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_reserved:
            raise PairError('Select a real Nexus server IPv4 address.')
        return str(ip)
    if value.lower() in ('localhost', 'localhost.localdomain'):
        raise PairError('Use the Nexus server address, not localhost.')
    if len(value) > 253 or not all(
        0 < len(part) <= 63 and re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?', part)
        for part in value.split('.')
    ):
        raise PairError('Server hostname contains invalid characters.')
    return value.lower()


def validate_pair_request(raw: object) -> PairRequest:
    if not isinstance(raw, dict) or set(raw) != {'server', 'port', 'client_name', 'auth_key'}:
        raise PairError('Unexpected pairing request fields.')
    server = valid_server(raw['server'])
    port = raw['port']
    if type(port) is not int or not 1024 <= port <= 65535 or port == 55414:
        raise PairError('Enter the UrBackup internet-client port (normally 55415).')
    name = raw['client_name']
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', name):
        raise PairError('Use the exact simple client name from UrBackup server setup.')
    key = raw['auth_key']
    if not isinstance(key, str) or not 8 <= len(key) <= 256 or not re.fullmatch(r'[!-~]+', key):
        raise PairError('Paste the client authentication key created by UrBackup.')
    return PairRequest(server, port, name, key)


def parse_status(raw: str) -> dict[str, object]:
    if len(raw) > MAX_OUTPUT:
        raise PairError('Client status output is too large.')
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise PairError('UrBackup did not return valid client status.') from exc
    if (not isinstance(data, dict) or type(data.get('internet_connected')) is not bool
            or not isinstance(data.get('internet_status'), str)
            or not isinstance(data.get('servers'), list) or len(data['servers']) > 32
            or not all(isinstance(s, dict) and isinstance(s.get('name'), str)
                       and type(s.get('internet_connection')) is bool for s in data['servers'])):
        raise PairError('UrBackup client status has unexpected fields.')
    return data


def connection_report(status: dict[str, object], host: str) -> bool:
    """Only provider-reported online state, not independent backup proof."""
    return (status['internet_connected'] is True and
            status['internet_status'] == 'connected' and
            any(s['internet_connection'] is True and s['name'].lower() == host
                for s in status['servers']))


def pairing_status(data: dict[str, object]) -> dict[str, object]:
    """Sanitised, public client state. Never return a key or settings payload."""
    state = str(data['internet_status'])
    servers = data['servers']
    return {'internet_status': state, 'internet_connected': data['internet_connected'],
            'reported_server_count': len(servers),
            'reported_server_names': [s['name'][:128] for s in servers],
            'backup_completed': False, 'restore_verified': False,
            'server_identity_independently_verified': False}


def apply_pairing(request: PairRequest, *, cli: str | None = None,
                  runner: Callable = command) -> dict[str, object]:
    """One bounded local UrBackup settings write, with provider status readback.

    Avoid replacing an existing online server. No automatic retries because
    failed acknowledgements can leave a partially configured client.
    """
    executable = cli or cli_path()
    if executable is None or executable not in (
            '/usr/local/bin/urbackupclientctl', '/usr/bin/urbackupclientctl',
            '/usr/local/sbin/urbackupclientctl', '/usr/sbin/urbackupclientctl'):
        raise PairError('Official UrBackup client CLI is not available.')
    try:
        before = runner(executable, ('status',))
        if before.returncode != 0:
            raise PairError('UrBackup client status could not be checked before pairing.')
        status_before = parse_status(before.stdout)
    except ClientError as exc:
        raise PairError('UrBackup client status is not available before pairing.') from exc
    if status_before['internet_connected'] is True or status_before['servers']:
        raise PairError('An existing server is reported. Automatic replacement is blocked.')
    # A connection failure may reflect existing settings; this first release
    # only provisions a client which explicitly reports no Internet server.
    if status_before['internet_status'] not in ('no_server', 'wait_local', 'initializing'):
        raise PairError('Client already has a connection configuration or an unknown state.')
    arguments = ('set-settings',
                 '-k', 'internet_mode_enabled', '-v', 'true',
                 '-k', 'internet_server', '-v', request.server,
                 '-k', 'internet_server_port', '-v', str(request.port),
                 '-k', 'computername', '-v', request.client_name,
                 '-k', 'internet_authkey', '-v', request.auth_key)
    try:
        saved = runner(executable, arguments, timeout=25)
    except ClientError:
        # A timed-out write might have applied settings. Never retry blindly.
        return {'status': 'outcome_unverified', 'connection_reported': False,
                'backup_completed': False, 'restore_verified': False}
    if saved.returncode != 0:
        return {'status': 'outcome_unverified', 'connection_reported': False,
                'backup_completed': False, 'restore_verified': False}
    try:
        after = runner(executable, ('status',))
        if after.returncode != 0:
            raise PairError('Status readback unavailable.')
        observed = parse_status(after.stdout)
    except (ClientError, PairError):
        return {'status': 'settings_submitted_unverified', 'connection_reported': False,
                'backup_completed': False, 'restore_verified': False}
    online = connection_report(observed, request.server)
    return {'status': 'connection_reported' if online else 'settings_submitted_unverified',
            'connection_reported': online, 'server_identity_independently_verified': False,
            'backup_completed': False, 'restore_verified': False}
