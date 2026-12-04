"""B011 read-only, conservative service state for the local Glass Console.

Never reads SMB passwords, local account DB, private share paths or credentials.
No web route can activate or modify Samba; only the root CLI can do that.
"""
from __future__ import annotations

import subprocess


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
        "note": "Service state is informational only; not proof of safe share access.",
    }
