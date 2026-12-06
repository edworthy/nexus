"""Alpha3-53: bounded client file scheduling, exclusions and retention.

Only UrBackup's *server-side per-client settings* are read/written. Neither
default_dirs nor any client-side folder list is treated as effective scope.
Every write uses a fresh authenticated client identity, a reviewed settings
snapshot revision, an owner-confirmed request and a post-write readback.
"""
from __future__ import annotations

import hashlib
import json
import re
import time

# File-only schedule. Windows image policy remains unchanged.
FILE_SCHEDULES = {
    "standard": ("18000", "2592000"),
    "daily": ("86400", "1209600"),
    "frequent": ("3600", "604800"),
}
# Incremental, full maximum counts, never a backup age guarantee.
RETENTION = {
    "keep": None,
    "compact": ("12", "3"),
    "balanced": ("30", "6"),
    "extended": ("90", "18"),
}
# Explicit replacement patterns; no arbitrary user- or server-supplied glob.
EXCLUSIONS = {
    "keep": None,
    "none": "",
    "temporary": "*/Temp/*;*/tmp/*",
    "developer": "*/.cache/*;*/node_modules/*",
}
FIELDS = ("update_freq_incr", "update_freq_full", "max_file_incr",
          "max_file_full", "min_file_incr", "min_file_full", "exclude_files")
CONFIRM = {
    "linux": "MANAGE LINUX FILE BACKUPS",
    "windows": "MANAGE WINDOWS FILE BACKUPS",
}


def _identity(payload: object, client_id: int, client_name: str) -> dict:
    if not isinstance(payload, dict) or payload.get("sa") != "clientsettings":
        raise ValueError("Per-client settings response unavailable")
    settings = payload.get("settings")
    if (not isinstance(settings, dict) or
            type(settings.get("clientid")) is not int or
            settings["clientid"] != client_id or
            settings.get("clientname") != client_name):
        raise ValueError("Selected-client settings identity mismatch")
    return settings


def _value(settings: dict, key: str) -> str:
    item = settings.get(key)
    if not isinstance(item, dict) or type(item.get("value")) not in (str, int):
        raise ValueError("One or more client settings values are unavailable")
    value = str(item["value"])
    if len(value) > 1024 or any(ord(ch) < 32 for ch in value):
        raise ValueError("Unsafe client setting readback")
    if key != "exclude_files" and (not value.isascii() or not value.isdecimal()
                                   or not 0 <= int(value) <= 7776000):
        raise ValueError("Invalid numeric client setting readback")
    return value


def _snapshot(payload: object, client_id: int, client_name: str) -> dict[str, str]:
    settings = _identity(payload, client_id, client_name)
    return {key: _value(settings, key) for key in FIELDS}


def _revision(client_id: int, client_name: str, values: dict[str, str]) -> str:
    encoded = json.dumps([client_id, client_name, values],
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _login_and_read(username: str, password: str, client_id: int,
                    client_name: str, *, provider, api, clock):
    error = provider.ClientStatusError
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100):
        raise error("Selected client identity required")
    ses = provider._login_session(username, password, api)
    observed = int(clock())
    clients = provider._clients(api("status", {"ses": ses}), observed)
    matches = [row for row in clients if row["id"] == client_id
               and row["name"] == client_name and row["online"] is True]
    if len(matches) != 1:
        raise error("Selected client is not freshly observed online")
    query = {"ses": ses, "sa": "clientsettings", "t_clientid": str(client_id)}
    try:
        values = _snapshot(api("settings", query), client_id, client_name)
    except (ValueError, TypeError) as exc:
        raise error("Per-client settings cannot be verified") from exc
    return ses, query, values


def inspect_client_management(username: str, password: str, client_id: int,
                              client_name: str, client_os: str, *,
                              provider, api=None, clock=time.time) -> dict:
    if client_os not in CONFIRM:
        raise provider.ClientStatusError("Explicit client platform required")
    api = provider._api if api is None else api
    _, _, values = _login_and_read(username, password, client_id, client_name,
                                   provider=provider, api=api, clock=clock)
    # Do not expose source directories or raw/unknown UrBackup settings.
    return {
        "api_version": "v1", "source": "urbackup_selected_client_settings",
        "scope": "one_selected_client_file_policy", "data_simulated": False,
        "client_id": client_id, "client_name": client_name, "client_os": client_os,
        "observed_epoch": int(clock()), "revision": _revision(client_id, client_name, values),
        "schedule_seconds": {"incremental": int(values["update_freq_incr"]),
                             "full": int(values["update_freq_full"])},
        "retention_max_counts": {"incremental": int(values["max_file_incr"]),
                                 "full": int(values["max_file_full"])},
        "retention_min_counts": {"incremental": int(values["min_file_incr"]),
                                 "full": int(values["min_file_full"])},
        "excluded_patterns": values["exclude_files"],
        "client_os_verified": False,
        "effective_client_folders_verified": False,
        "backup_repository_verified": False, "automatic_backups_active": False,
        "backup_completed": False, "restore_verified": False,
        "credentials_stored": False,
        "note": "Provider-reported client settings only; the actual client folder list cannot be attested by this API.",
    }


def save_client_management(username: str, password: str, client_id: int,
                           client_name: str, client_os: str, schedule: str,
                           retention: str, exclusions: str, expected_revision: str,
                           confirmation: str, *, provider, api=None,
                           clock=time.time) -> dict:
    error = provider.ClientStatusError
    if (client_os not in CONFIRM or confirmation != CONFIRM[client_os] or
            schedule not in FILE_SCHEDULES or retention not in RETENTION or
            exclusions not in EXCLUSIONS or
            not isinstance(expected_revision, str) or
            re.fullmatch(r"[0-9a-f]{64}", expected_revision) is None):
        raise error("Review a current client policy and explicitly approve the change")
    api = provider._api if api is None else api
    ses, query, before = _login_and_read(username, password, client_id,
                                         client_name, provider=provider,
                                         api=api, clock=clock)
    if _revision(client_id, client_name, before) != expected_revision:
        raise error("Client policy changed since review; no change submitted")
    values = {"update_freq_incr": FILE_SCHEDULES[schedule][0],
              "update_freq_full": FILE_SCHEDULES[schedule][1]}
    if retention != "keep":
        maximum = RETENTION[retention]
        if (max(int(before["min_file_incr"]), 0) > int(maximum[0]) or
                max(int(before["min_file_full"]), 0) > int(maximum[1])):
            raise error("Existing minimum retained backups exceed the selected limits")
        values.update(max_file_incr=maximum[0], max_file_full=maximum[1])
    if exclusions != "keep":
        values["exclude_files"] = EXCLUSIONS[exclusions]
    # An unsuccessful acknowledgement is an unknown outcome. Never retry.
    response = api("settings", {**query, "sa": "clientsettings_save", **values},
                   method="POST")
    if not isinstance(response, dict) or response.get("saved_ok") is not True:
        raise error("UrBackup management save acknowledgement unavailable")
    try:
        after = _snapshot(api("settings", query), client_id, client_name)
    except (ValueError, TypeError) as exc:
        raise error("UrBackup management readback unavailable") from exc
    if any(after[key] != value for key, value in values.items()):
        raise error("UrBackup management settings readback mismatch")
    # Fields that were not meant to change must remain unchanged.
    if any(after[k] != before[k] for k in FIELDS if k not in values):
        raise error("Unexpected concurrent change to client policy")
    return {
        "api_version": "v1", "source": "urbackup_selected_client_settings_readback",
        "scope": "one_selected_client_file_policy", "data_simulated": False,
        "client_id": client_id, "client_name": client_name, "client_os": client_os,
        "schedule": schedule, "retention": retention, "exclusions": exclusions,
        "policy_saved": True, "policy_readback_verified": True,
        "retention_changed": retention != "keep",
        "exclusions_changed": exclusions != "keep",
        "client_os_verified": False, "effective_client_folders_verified": False,
        "backup_repository_verified": False, "automatic_backups_active": False,
        "backup_completed": False, "restore_verified": False,
        "credentials_stored": False,
        "note": "UrBackup file-policy fields saved/read back; no effective folder, job or restore proof.",
    }
