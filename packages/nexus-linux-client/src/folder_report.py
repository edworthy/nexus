"""Alpha3-53: read-only, operator-supplied UrBackup local folder report.

Reports are NOT cryptographically signed or authenticated to the Nexus
server. They are only a convenient way to review the local CLI's effective
configured folder list beside the server policy, never proof of a backup.
"""
from __future__ import annotations

import json
from pathlib import PurePosixPath
import re
import time
from client_core import ClientError, ClientSnapshot


def make_local_report(snapshot: ClientSnapshot, name: str,
                      sampled_at: float, now: float | None = None) -> str:
    now = time.time() if now is None else now
    if (not snapshot.installed or not snapshot.folder_list_readable or
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name or "") or
            not 0 <= now-sampled_at <= 300 or
            not 1 <= len(snapshot.folders) <= 32):
        raise ClientError("Refresh the local folder list and enter the exact server client name.")
    for folder in snapshot.folders:
        if (not isinstance(folder, str) or len(folder) > 4096 or
                not folder.startswith("/") or
                any(ord(ch) < 32 for ch in folder) or
                ".." in PurePosixPath(folder).parts):
            raise ClientError("One of the client-reported folders is unsafe to export.")
    return json.dumps({
        "schema": "nexus-local-folder-report-v1",
        "source": "urbackupclientctl_list-backupdirs",
        "client_name": name,
        "observed_epoch": int(sampled_at),
        "folders": list(snapshot.folders),
    }, separators=(",", ":"))
