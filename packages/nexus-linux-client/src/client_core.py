"""Small, local-only UrBackup client adapter for the Nexus Linux GUI.

There is no server API, arbitrary command runner, or automatic write path here.
Only the installed root-owned UrBackup CLI at known paths can be called.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import subprocess

CLI_PATHS = (
    "/usr/local/bin/urbackupclientctl", "/usr/bin/urbackupclientctl",
    "/usr/local/sbin/urbackupclientctl", "/usr/sbin/urbackupclientctl",
)
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
MAX_OUTPUT = 65536


class ClientError(ValueError):
    """User-displayable refusal without leaking command output."""


@dataclass(frozen=True)
class ClientSnapshot:
    installed: bool
    backend_readable: bool
    reported_servers: int | None
    connected_reported: bool
    folder_list_readable: bool
    folders: tuple[str, ...]
    internet_status: str | None = None
    server_names: tuple[str, ...] = ()


def cli_path() -> str | None:
    """Reject a substituted CLI from PATH or a group/user-writable binary."""
    for filename in CLI_PATHS:
        try:
            info = os.stat(filename)
        except OSError:
            continue
        if (stat.S_ISREG(info.st_mode) and info.st_uid == 0
                and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
                and os.access(filename, os.X_OK)):
            return filename
    return None


def command(cli: str, args: tuple[str, ...], timeout: int = 8) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run([cli, *args], env=ENV, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ClientError("UrBackup client did not respond in time or is not runnable.") from exc


def parse_folders(output: str) -> tuple[str, ...]:
    """Only parse the CLI's PATH / NAME / FLAGS table, never infer from prose."""
    if len(output) > MAX_OUTPUT:
        raise ClientError("Backup folder listing is too large to verify.")
    lines = output.splitlines()
    if not lines or not re.match(r"^\s*PATH\s+NAME\s+FLAGS(?:\s|$)", lines[0]):
        raise ClientError("Backup folder listing is not in the expected format.")
    # Column positions are defined by UrBackup's header, not by arbitrary
    # whitespace splitting. Paths can contain spaces and some CLI versions
    # separate NAME and FLAGS by only one space.
    header = lines[0].expandtabs(8)
    match = re.match(r"^\s*PATH\s+NAME\s+FLAGS\s*$", header)
    if match is None:
        raise ClientError("Unknown UrBackup backup-directory columns.")
    name_col = header.index("NAME")
    flags_col = header.index("FLAGS")
    seen: list[str] = []
    for raw in lines[1:]:
        line = raw.expandtabs(8)
        stripped = line.strip()
        if not stripped or re.fullmatch(r"[-\s]+", line):
            continue
        if name_col <= 6 or flags_col - name_col <= 6:
            # Compact/old headers do not describe actual column widths.
            # Accept only explicitly padded rows that can be split safely.
            fields = re.split(r"\s{2,}", stripped, maxsplit=2)
            if len(fields) != 3:
                raise ClientError("UrBackup directory columns are ambiguous.")
            path, name, flags = fields
        else:
            path = line[:name_col].strip()
            name = line[name_col:flags_col].strip()
            flags = line[flags_col:].strip()
        if (not path.startswith("/") or not name or not flags):
            # Some releases print a compact header but padded data rows.
            # Require TWO OR MORE spaces between all three columns in that
            # fallback; one-space rows are impossible to parse unambiguously.
            fields = re.split(r"\s{2,}", stripped, maxsplit=2)
            if len(fields) != 3:
                raise ClientError("UrBackup directory table could not be parsed reliably.")
            path, name, flags = fields
        if (not path.startswith("/") or not name or not flags
                or len(path) > 4096 or any(ord(char) < 32 for char in path)):
            raise ClientError("UrBackup directory table contains an unsafe row.")
        if path not in seen:
            seen.append(path)
    return tuple(seen)


def read_folders(cli: str) -> tuple[str, ...]:
    result = command(cli, ("list-backupdirs",))
    if result.returncode != 0:
        raise ClientError("UrBackup did not permit reading configured folders.")
    return parse_folders(result.stdout)


def probe() -> ClientSnapshot:
    cli = cli_path()
    if cli is None:
        return ClientSnapshot(False, False, None, False, False, ())
    readable, servers, connected = False, None, False
    internet_status, server_names = None, ()
    try:
        response = command(cli, ("status",))
        if response.returncode == 0 and len(response.stdout) <= MAX_OUTPUT:
            parsed = json.loads(response.stdout)
            if (isinstance(parsed, dict) and isinstance(parsed.get("servers"), list)
                    and type(parsed.get("internet_connected")) is bool
                    and (parsed.get("internet_status") is None
                         or isinstance(parsed.get("internet_status"), str))
                    and all(isinstance(item, dict) and isinstance(item.get("name"), str)
                            for item in parsed["servers"])):
                readable = True
                servers = len(parsed["servers"])
                connected = parsed["internet_connected"]
                internet_status = parsed.get("internet_status")
                server_names = tuple(item["name"] for item in parsed["servers"][:32])
    except (ClientError, json.JSONDecodeError):
        pass
    try:
        folders = read_folders(cli)
        folder_list_readable = True
    except ClientError:
        folders = ()
        folder_list_readable = False
    return ClientSnapshot(True, readable, servers, connected,
                          folder_list_readable, folders, internet_status,
                          server_names)


def validate_folder(selected: str, home: Path) -> Path:
    """Scope the privileged operation to a non-hidden real folder below caller HOME.

    Disallow system locations, parent traversal and symlinks. This alpha supports
    personal folders only, not removable media or root/system backup trees.
    """
    if (not isinstance(selected, str) or not selected.startswith("/")
            or len(selected) > 4096 or any(ord(c) < 32 for c in selected)):
        raise ClientError("Select an existing folder using the folder picker.")
    if ".." in Path(selected).parts or selected != os.path.normpath(selected):
        raise ClientError("Relative or non-normalised paths are not permitted.")
    try:
        base = home.resolve(strict=True)
        candidate = Path(selected)
        parts = candidate.relative_to(base).parts
    except (ValueError, OSError, RuntimeError) as exc:
        raise ClientError("Only folders inside your home directory are supported.") from exc
    if not parts:
        raise ClientError("Choose a folder inside your home, not your entire home directory.")
    current = base
    for part in parts:
        if part.startswith("."):
            raise ClientError("Hidden or sensitive folders cannot be selected in this build.")
        current = current / part
        try:
            info = os.lstat(current)
        except OSError as exc:
            raise ClientError("The selected folder no longer exists.") from exc
        if not stat.S_ISDIR(info.st_mode):
            raise ClientError("The selected path includes a file or symbolic link.")
    return candidate


def register_folder(selected: str, home: Path, cli: str | None = None) -> dict[str, object]:
    """Called exclusively after pkexec approval. No command is ever server-fed."""
    folder = validate_folder(selected, home)
    executable = cli or cli_path()
    if executable is None or executable not in CLI_PATHS:
        raise ClientError("Install the official UrBackup Linux client first.")
    try:
        if str(folder) in read_folders(executable):
            return {"status": "already_listed", "folder_listed": True,
                    "backup_completed": False, "server_verified": False}
    except ClientError:
        # The CLI might still permit adding a folder; never infer success.
        pass
    outcome = command(executable, ("add-backupdir", "--path", str(folder)), timeout=25)
    if outcome.returncode != 0:
        raise ClientError("UrBackup rejected the folder change. Check its local service.")
    try:
        recorded = str(folder) in read_folders(executable)
    except ClientError:
        recorded = False
    return {"status": "folder_listed" if recorded else "submitted_unverified",
            "folder_listed": recorded, "backup_completed": False,
            "server_verified": False}
