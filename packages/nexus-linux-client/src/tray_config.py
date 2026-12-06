"""Per-user, non-secret console shortcuts for the optional tray companion.

No credentials or UrBackup pairing keys are stored here. Explicit HTTPS URLs
only; server identity is chosen by the user, never silently inferred from
discovery. Use the authenticated browser for backup/restore operations.
"""
from __future__ import annotations
import ipaddress
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


class ConfigError(ValueError):
    pass


def validate_console_url(value: str) -> str:
    if (not isinstance(value, str) or len(value) > 512 or
            value.strip() != value or any(ord(c) < 33 for c in value)):
        raise ConfigError("Enter a complete HTTPS console URL.")
    try:
        url = urlsplit(value)
        hostname = url.hostname
        port = url.port
    except ValueError as exc:
        raise ConfigError("Invalid console address or port.") from exc
    if (url.scheme != "https" or not hostname or
            url.username is not None or url.password is not None or
            url.path not in ("", "/") or url.query or url.fragment):
        raise ConfigError("Use an HTTPS server origin without passwords, paths or query.")
    if not hostname.isascii() or len(hostname) > 253:
        raise ConfigError("Invalid console hostname.")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        if hostname.lower() == "localhost":
            raise ConfigError("Enter your Nexus server, not localhost.")
        if not all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?", part)
                   for part in hostname.split(".")):
            raise ConfigError("Invalid console hostname.")
    if port is not None and not 1 <= port <= 65535:
        raise ConfigError("Invalid HTTPS port.")
    # Browser controls certificate trust. Never set an insecure TLS override.
    host = f"[{hostname}]" if ":" in hostname else hostname.lower()
    return f"https://{host}" + (f":{port}" if port is not None else "")


def settings_path(home: Path | None = None) -> Path:
    base = (home or Path.home()) / ".config" / "nexus-linux-client"
    return base / "console.json"


def read_console_url(home: Path | None = None) -> str | None:
    filename = settings_path(home)
    try:
        if filename.is_symlink() or filename.stat().st_size > 2048:
            return None
        data = json.loads(filename.read_text(encoding="utf-8"))
        return validate_console_url(data["console_url"])
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def save_console_url(value: str, home: Path | None = None) -> str:
    verified = validate_console_url(value)
    filename = settings_path(home)
    parent = filename.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if parent.is_symlink() or (filename.exists() and filename.is_symlink()):
        raise ConfigError("Refusing to write through a symbolic link.")
    tmp = parent / f".console-{os.getpid()}.tmp"
    content = json.dumps({"schema": 1, "console_url": verified},
                         separators=(",", ":"))
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, filename)
        os.chmod(filename, 0o600)
    except OSError as exc:
        raise ConfigError("Could not save the local console shortcut.") from exc
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return verified


AUTOSTART_NAME = "org.nexus.LinuxClient.tray.desktop"
AUTOSTART_DESKTOP = """[Desktop Entry]
Type=Application
Name=Nexus Backup Indicator
Comment=Read-only UrBackup status and access to backup controls
Exec=/usr/bin/nexus-client-tray
TryExec=/usr/bin/nexus-client-tray
Terminal=false
X-GNOME-Autostart-enabled=true
"""


def autostart_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "autostart" / AUTOSTART_NAME


def autostart_enabled(home: Path | None = None) -> bool:
    filename = autostart_path(home)
    return filename.is_file() and not filename.is_symlink()


def set_autostart(enabled: bool, home: Path | None = None) -> None:
    """Only toggled by the local user's explicit GTK checkbox."""
    filename = autostart_path(home)
    if filename.is_symlink() or filename.parent.is_symlink():
        raise ConfigError("Refusing to change a symbolic-link startup entry.")
    if not enabled:
        filename.unlink(missing_ok=True)
        return
    filename.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = filename.parent / f".nexus-tray-{os.getpid()}.tmp"
    try:
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(AUTOSTART_DESKTOP)
        os.replace(tmp, filename)
    except OSError as exc:
        raise ConfigError("Could not set optional tray startup.") from exc
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
