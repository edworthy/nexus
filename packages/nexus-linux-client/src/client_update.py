"""Pinned HTTPS update checks for the standalone Nexus Linux Client."""
from __future__ import annotations

import hashlib
import hmac
import http.client
from io import BytesIO
import json
import os
from pathlib import Path
import re
import ssl
import stat
import subprocess
import tarfile
import tempfile
from urllib.parse import urlsplit

from tray_config import ConfigError, validate_console_url

SOURCE_FILE = Path("/etc/nexus-linux-client/update-source.json")
FINGERPRINT = re.compile(r"(?:[A-Fa-f0-9]{2}:){31}[A-Fa-f0-9]{2}\Z")
VERSION = re.compile(r"[0-9A-Za-z.+~:-]{1,64}\Z")
SHA256_LINE = re.compile(
    r"([0-9a-f]{64})  nexus-linux-client_([0-9A-Za-z.+~:-]{1,64})_all\.deb\n?\Z")
MAX_CHECKSUM = 256
MAX_PACKAGE = 50 * 1024 * 1024
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}


class ClientUpdateError(ValueError):
    """Safe, user-displayable update refusal."""


def validate_update_source(server_url: object, fingerprint: object) -> dict[str, str]:
    try:
        url = validate_console_url(server_url)
    except (ConfigError, TypeError) as exc:
        raise ClientUpdateError("Enter a Nexus HTTPS address without a path.") from exc
    if not isinstance(fingerprint, str) or not FINGERPRINT.fullmatch(fingerprint):
        raise ClientUpdateError("Enter the 64-character SHA-256 certificate fingerprint from Nexus.")
    return {"schema": 1, "server_url": url,
            "tls_fingerprint": fingerprint.upper()}


def read_update_source() -> dict[str, str] | None:
    """Read only the root-owned update trust anchor; never accept a user file."""
    parent = SOURCE_FILE.parent
    try:
        directory = os.stat(parent, follow_symlinks=False)
        info = os.stat(SOURCE_FILE, follow_symlinks=False)
        if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != 0 or
                directory.st_mode & 0o022 or stat.S_ISLNK(directory.st_mode) or
                not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_nlink != 1 or info.st_mode & 0o022 or info.st_size > 2048):
            raise ClientUpdateError("The saved Nexus update source is not trusted.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(SOURCE_FILE, flags)
        try:
            opened = os.fstat(fd)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_uid != 0 or
                    opened.st_nlink != 1 or opened.st_size != info.st_size):
                raise ClientUpdateError("The saved Nexus update source changed unexpectedly.")
            raw = os.read(fd, 2049)
        finally:
            os.close(fd)
        if len(raw) > 2048:
            raise ClientUpdateError("The saved Nexus update source is too large.")
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or set(data) != {"schema", "server_url", "tls_fingerprint"} or data.get("schema") != 1:
            raise ClientUpdateError("The saved Nexus update source has unexpected fields.")
        return validate_update_source(data["server_url"], data["tls_fingerprint"])
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, KeyError) as exc:
        raise ClientUpdateError("The saved Nexus update source could not be read safely.") from exc


def save_update_source(server_url: object, fingerprint: object) -> dict[str, str]:
    """Persist an admin-approved origin and pin under root ownership."""
    if os.geteuid() != 0:
        raise ClientUpdateError("Local administrator authorisation is required.")
    source = validate_update_source(server_url, fingerprint)
    parent = SOURCE_FILE.parent
    try:
        parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        directory = os.stat(parent, follow_symlinks=False)
        if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != 0 or
                directory.st_mode & 0o022):
            raise ClientUpdateError("The update-source directory is not trusted.")
        if SOURCE_FILE.is_symlink():
            raise ClientUpdateError("Refusing to replace a symbolic-link update source.")
        payload = json.dumps(source, separators=(",", ":"), sort_keys=True).encode("utf-8")
        fd, temporary = tempfile.mkstemp(prefix=".update-source-", dir=parent)
        try:
            os.fchmod(fd, 0o644)
            os.fchown(fd, 0, 0)
            with os.fdopen(fd, "wb", closefd=True) as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, SOURCE_FILE)
            os.chmod(SOURCE_FILE, 0o644, follow_symlinks=False)
            dirfd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
    except OSError as exc:
        raise ClientUpdateError("Could not save the trusted Nexus update source.") from exc
    return source


def _url_parts(source: dict[str, str]):
    parts = urlsplit(source["server_url"])
    if (parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or
            parts.query or parts.fragment or parts.username or parts.password):
        raise ClientUpdateError("The Nexus update address is invalid.")
    return parts


def _get(source: dict[str, str], path: str, limit: int) -> bytes:
    parts = _url_parts(source)
    connection = None
    try:
        # TLS is accepted only after comparing the exact leaf certificate pin.
        context = ssl._create_unverified_context()
        connection = http.client.HTTPSConnection(
            parts.hostname, parts.port or 443, timeout=20, context=context)
        connection.connect()
        if connection.sock is None:
            raise ClientUpdateError("Nexus HTTPS identity could not be checked.")
        certificate = connection.sock.getpeercert(binary_form=True)
        actual = hashlib.sha256(certificate).digest()
        expected = bytes.fromhex(source["tls_fingerprint"].replace(":", ""))
        if not hmac.compare_digest(actual, expected):
            raise ClientUpdateError("Nexus certificate fingerprint changed. Review it in the console before updating.")
        connection.request("GET", path, headers={
            "Accept": "application/octet-stream", "Cache-Control": "no-store",
            "Connection": "close"})
        response = connection.getresponse()
        if response.status != 200:
            raise ClientUpdateError("The Nexus server did not provide a client update.")
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ClientUpdateError("The Nexus update file is larger than allowed.")
        return data
    except ClientUpdateError:
        raise
    except (OSError, TimeoutError, ssl.SSLError, http.client.HTTPException,
            ValueError, TypeError) as exc:
        raise ClientUpdateError("Could not reach the trusted Nexus server. Check its address and VPN.") from exc
    finally:
        if connection is not None:
            connection.close()


def release_metadata(source: dict[str, str]) -> tuple[str, str]:
    raw = _get(source, "/downloads/nexus-linux-client.deb.sha256", MAX_CHECKSUM)
    try:
        text = raw.decode("ascii")
    except UnicodeError as exc:
        raise ClientUpdateError("Nexus returned an invalid update checksum.") from exc
    match = SHA256_LINE.fullmatch(text)
    if match is None:
        raise ClientUpdateError("Nexus returned an unrecognised update checksum.")
    return match.group(2), match.group(1)


def _is_newer(candidate: str, current: str) -> bool:
    if not VERSION.fullmatch(candidate) or not VERSION.fullmatch(current):
        raise ClientUpdateError("The client package version is invalid.")
    result = subprocess.run(["/usr/bin/dpkg", "--compare-versions", candidate, "gt", current],
                            env=ENV, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=5, check=False)
    if result.returncode not in (0, 1):
        raise ClientUpdateError("The installed package version could not be compared.")
    return result.returncode == 0


def check_for_update(source: dict[str, str], current_version: str) -> dict[str, object]:
    version, digest = release_metadata(source)
    available = _is_newer(version, current_version)
    return {"current_version": current_version, "latest_version": version,
            "sha256": digest, "update_available": available}


def _package_field(package: Path, field: str) -> str:
    result = subprocess.run(["/usr/bin/dpkg-deb", "-f", str(package), field],
                            env=ENV, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=10, check=False)
    if result.returncode != 0 or len(result.stdout) > 256:
        raise ClientUpdateError("The downloaded client package metadata is invalid.")
    try:
        return result.stdout.decode("ascii").strip()
    except UnicodeError as exc:
        raise ClientUpdateError("The downloaded client package metadata is invalid.") from exc


def install_latest_update() -> dict[str, object]:
    """Re-fetch from the root-pinned server, verify bytes and install one DEB."""
    if os.geteuid() != 0:
        raise ClientUpdateError("Local administrator authorisation is required.")
    source = read_update_source()
    if source is None:
        raise ClientUpdateError("Trust a Nexus server for updates in the client first.")
    version, digest = release_metadata(source)
    query = subprocess.run(["/usr/bin/dpkg-query", "--show", "--showformat=${Version}", "nexus-linux-client"],
                           env=ENV, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=10, check=False)
    if query.returncode != 0 or len(query.stdout) > 128:
        raise ClientUpdateError("The installed Nexus Linux Client package could not be identified.")
    try:
        installed = query.stdout.decode("ascii").strip()
    except UnicodeError as exc:
        raise ClientUpdateError("The installed client version is invalid.") from exc
    if not _is_newer(version, installed):
        return {"status": "up_to_date", "installed_version": installed,
                "latest_version": version}

    package_data = _get(source, "/downloads/nexus-linux-client.deb", MAX_PACKAGE)
    if not hmac.compare_digest(hashlib.sha256(package_data).hexdigest(), digest):
        raise ClientUpdateError("The downloaded package does not match the pinned server checksum.")
    with tempfile.TemporaryDirectory(prefix="nexus-client-update-", dir="/var/tmp") as temp:
        os.chmod(temp, 0o700)
        package = Path(temp) / "nexus-linux-client.deb"
        fd = os.open(package, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb", closefd=True) as handle:
                handle.write(package_data)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise ClientUpdateError("Could not stage the verified update package.") from exc
        if (_package_field(package, "Package") != "nexus-linux-client" or
                _package_field(package, "Version") != version or
                _package_field(package, "Architecture") != "all"):
            raise ClientUpdateError("The downloaded package identity does not match the update.")
        try:
            with tarfile.open(fileobj=BytesIO(
                    subprocess.check_output(["/usr/bin/dpkg-deb", "--ctrl-tarfile", str(package)],
                                            env=ENV, timeout=10)), mode="r:") as control:
                if any(item.name.removeprefix("./") in
                       ("preinst", "postinst", "prerm", "postrm") for item in control):
                    raise ClientUpdateError("The client update contains an unexpected package script.")
        except (OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
            raise ClientUpdateError("The downloaded client package could not be inspected.") from exc
        result = subprocess.run(["/usr/bin/dpkg", "--install", str(package)],
                                env=ENV, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=300, check=False)
        if result.returncode != 0:
            raise ClientUpdateError("Package installation failed. Check dpkg status, then retry.")
    return {"status": "updated", "previous_version": installed,
            "installed_version": version}
