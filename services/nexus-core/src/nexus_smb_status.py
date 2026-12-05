"""B011 read-only, conservative SMB state for the local Glass Console.

Never reads preview contents, local account DB, private share paths or credentials.
The console can see safe staged-preview filenames only. No web route can
activate or modify Samba; only the root CLI can do that.
"""
from __future__ import annotations

import grp
import os
from pathlib import Path
import re
import stat
import subprocess

STAGE_DIR = Path("/var/lib/nexus-smb-stage")
STATUS_GROUP = "nexus-smb-status"
MAX_PREVIEWS = 16
MAX_PREVIEW_BYTES = 16384
PREVIEW_SUFFIX = ".preview.json"
SAFE_SHARE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,31}\Z", re.ASCII)
RESERVED_SHARES = {"global", "homes", "printers", "print$", "ipc$", "admin$"}


def staged_previews() -> dict:
    """List preview names only; never open or read staged file contents."""
    unavailable = {
        "status": "unavailable", "count": None, "shares": [],
        "preview_contents_read": False, "active": False,
        "privileged_actions": False,
        "note": "Staged preview names could not be verified.",
    }
    try:
        reader_gid = grp.getgrnam(STATUS_GROUP).gr_gid
        if reader_gid not in set(os.getgroups()) | {os.getegid()}:
            return unavailable
        fd = os.open(STAGE_DIR, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |
                     getattr(os, "O_CLOEXEC", 0))
    except (KeyError, OSError):
        return unavailable
    try:
        directory = os.fstat(fd)
        if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != 0 or
                directory.st_gid != reader_gid or
                stat.S_IMODE(directory.st_mode) != 0o750):
            return {**unavailable, "status": "unsafe",
                    "note": "Staging directory permissions are unsafe; names were withheld."}
        names = os.listdir(fd)
        if len(names) > MAX_PREVIEWS:
            return {**unavailable, "status": "unsafe",
                    "note": "Staging directory has too many entries; names were withheld."}
        shares = []
        folded_shares = set()
        for name in names:
            if not isinstance(name, str) or not name.endswith(PREVIEW_SUFFIX):
                return {**unavailable, "status": "unsafe",
                        "note": "Unexpected staging entry; names were withheld."}
            share = name[:-len(PREVIEW_SUFFIX)]
            if (not SAFE_SHARE.fullmatch(share) or
                    share.lower() in RESERVED_SHARES or
                    share.casefold() in folded_shares):
                return {**unavailable, "status": "unsafe",
                        "note": "Unexpected staging entry; names were withheld."}
            folded_shares.add(share.casefold())
            try:
                entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError:
                return unavailable
            if (not stat.S_ISREG(entry.st_mode) or entry.st_uid != 0 or
                    entry.st_nlink != 1 or stat.S_IMODE(entry.st_mode) != 0o600 or
                    not 0 < entry.st_size <= MAX_PREVIEW_BYTES):
                return {**unavailable, "status": "unsafe",
                        "note": "Staged entry permissions are unsafe; names were withheld."}
            shares.append(share)
        shares.sort(key=str.casefold)
        present = bool(shares)
        return {
            "status": "present" if present else "empty",
            "count": len(shares), "shares": shares,
            "preview_contents_read": False, "active": False,
            "privileged_actions": False,
            "note": ("Names only; preview contents remain root-only and are not validated "
                     "or activated." if present else
                     "No inactive preview files are present."),
        }
    except OSError:
        return unavailable
    finally:
        os.close(fd)


def sample() -> dict:
    state = "unavailable"
    enabled = None
    try:
        result = subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet",
                                 "nexus-smb.service"], capture_output=True,
                                timeout=2, check=False)
        if result.returncode in (0, 3):
            state = "active" if result.returncode == 0 else "inactive"
        result = subprocess.run(["/usr/bin/systemctl", "is-enabled", "--quiet",
                                 "nexus-smb.service"], capture_output=True,
                                timeout=2, check=False)
        if result.returncode in (0, 1):
            enabled = result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        pass
    return {
        "api_version": "v1", "source": "systemd_read_only",
        "status": state, "enabled": enabled,
        "privileged_actions": False, "configured_shares": "unverified",
        "firewall_verified": False, "windows_linux_access_verified": False,
        "backup_restore_verified": False,
        "staged_previews": staged_previews(),
        "note": "Service state is informational only; not proof of safe share access.",
    }
