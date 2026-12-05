"""Core's fixed systemd state layout and local readiness checks.

The sole permitted directory alias is systemd's own root-owned default.
Never follow an arbitrary configured link or relax the private state mode.
"""
from pathlib import Path
import http.client
import json
import os
import socket
import stat

LIB = Path("/var/lib")
NAME = "nexus-core"
FILENAME = "state.sqlite3"
CONFIG_EXIT = 78
SERVICE_PORT = 8767


def _directory(path, owner=None, private=False):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("Refusing symlinked or non-directory database ancestor")
    if owner is not None and info.st_uid != owner:
        raise ValueError("Unexpected state directory owner")
    if (private and info.st_mode & 0o077) or (owner is not None and info.st_mode & 0o022):
        raise ValueError("Unsafe state directory permissions")


def validate_database_path(path):
    """Check each existing component and SQLite sidecars without resolving links."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Database path must be absolute and normalized")
    for ancestor in reversed(path.parents):
        try:
            _directory(ancestor)
        except FileNotFoundError:
            continue
    for file in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm"), Path(str(path) + "-journal")):
        try:
            info = file.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Refusing to open a symlinked database path")
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Database and sidecars must be regular files")
    return path


def database_path(value, *, lib=LIB, state_directory=None, trusted_uid=0, service_uid=None):
    """Canonicalize only the documented systemd alias, preserving the same inode.

    The injectable layout and UID parameters are for isolated tests. The
    production caller uses the fixed /var/lib layout and process credentials.
    """
    path = Path(value)
    alias = lib / NAME
    real = lib / "private" / NAME
    if service_uid is None:
        service_uid = os.geteuid()
    if state_directory is None:
        state_directory = os.environ.get("STATE_DIRECTORY", "")
    if path == alias / FILENAME and alias.is_symlink():
        # systemd sets STATE_DIRECTORY to the public path inside this unit.
        # A different config, environment, destination or owner is not accepted.
        if state_directory != str(alias) or alias.lstat().st_uid != trusted_uid:
            raise ValueError("Refusing untrusted symlinked database state directory")
        if os.readlink(alias) not in ("private/" + NAME, str(real)):
            raise ValueError("Refusing unexpected symlinked database destination")
        _directory(lib, trusted_uid)
        _directory(real.parent, trusted_uid)
        _directory(real, service_uid, private=True)
        return validate_database_path(real / FILENAME)
    if path == real / FILENAME:
        # Support the exact direct-path workaround, without moving data or
        # creating a different directory if systemd's state is unavailable.
        _directory(lib, trusted_uid)
        _directory(real.parent, trusted_uid)
        _directory(real, service_uid, private=True)
    return validate_database_path(path)


def core_health(timeout=1.0):
    """Fixed local-only readiness probe. Never follow redirects or expose body."""
    connection = http.client.HTTPConnection("127.0.0.1", SERVICE_PORT, timeout=timeout)
    try:
        connection.request("GET", "/api/v1/health", headers={"Host": "127.0.0.1:8767"})
        response = connection.getresponse()
        body = response.read(4097)
        if response.status == 503:
            return {"state": "not_ready", "schema_version": None}
        if response.status != 200 or len(body) > 4096 or not response.getheader("Content-Type", "").startswith("application/json"):
            return {"state": "invalid_response", "schema_version": None}
        payload = json.loads(body)
        if not isinstance(payload, dict) or payload.get("api_version") != "v1" or payload.get("status") != "ready":
            return {"state": "invalid_response", "schema_version": None}
        version = payload.get("schema_version")
        if type(version) is not int or version <= 0:
            return {"state": "invalid_response", "schema_version": None}
        return {"state": "ready", "schema_version": version}
    except (ValueError, TypeError, http.client.HTTPException):
        return {"state": "invalid_response", "schema_version": None}
    except OSError:
        return {"state": "unreachable", "schema_version": None}
    finally:
        connection.close()


def notify_ready():
    """systemd Type=notify: only report readiness once Core can serve its API."""
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    if address.startswith("@"):
        address = "\0" + address[1:]
    elif not address.startswith("/"):
        raise ValueError("Invalid systemd notification socket")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.settimeout(1.0)
        sock.sendto(b"READY=1\nSTATUS=Database verified; local API listening", address)
