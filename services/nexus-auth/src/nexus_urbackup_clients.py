#!/usr/bin/env python3
"""Opt-in UrBackup client status and explicit, owner-confirmed file start.

Credentials are accepted only in memory. No session tokens, client auth keys,
raw UrBackup responses or passwords are persisted/returned to Nexus. The
start-backup operation uses a distinct fixed localhost POST and never implies
the backup has finished or is restorable.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import http.client
import json
import re
import sys
import time
from urllib.parse import urlencode

HOST = "127.0.0.1"
PORT = 55414
MAX_REPLY = 131072
MAX_CLIENTS = 128
USERNAME = re.compile(r"[A-Za-z0-9_.@-]{1,64}\Z", re.ASCII)
SESSION = re.compile(r"[A-Za-z0-9_-]{1,128}\Z", re.ASCII)
ALLOWED_ACTIONS = {"salt", "login", "status", "progress", "lastacts", "logs", "settings", "backups"}


class ClientStatusError(ValueError):
    """Generic error; do not include upstream responses or secrets."""


class ClientAuthenticationError(ClientStatusError):
    pass


def _api(action: str, values: dict[str, str], *, method: str = "GET",
         connection_factory=http.client.HTTPConnection):
    """Fixed IPv4 loopback transport, bounded JSON, no redirects or proxy."""
    if action not in ALLOWED_ACTIONS or method not in ("GET", "POST"):
        raise ClientStatusError("Unsupported UrBackup API operation")
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in values.items()):
        raise ClientStatusError("Invalid request parameters")
    # UrBackup's "backups" action has archive, delete and nested file/download
    # sub-actions. Only GET a=backups&sa=backups for exactly one numeric client
    # is permitted; never accept arbitrary backup IDs, file paths or actions.
    if action == "backups":
        cid = values.get("clientid", "")
        if (method != "GET" or set(values) != {"ses", "sa", "clientid"} or
                values.get("sa") != "backups" or
                not 1 <= len(cid) <= 10 or not cid.isascii() or
                not cid.isdecimal() or not 0 < int(cid) <= 2147483647):
            raise ClientStatusError("Only one-client backup version reads are permitted")
    # The progress API also has an unsafe stop-action variant. Only a bare
    # session token is ever allowed for this read-only request.
    if action == "progress" and (method != "GET" or set(values) != {"ses"}):
        raise ClientStatusError("Only read-only progress queries are permitted")
    # A lastacts request with any extra parameters must be refused. In
    # particular, never allow browse/download/delete or arbitrary filters.
    if action == "lastacts" and (method != "GET" or set(values) != {"ses"}):
        raise ClientStatusError("Only read-only recent-activities queries are permitted")
    # Restrict UrBackup settings calls to per-client reads/saves of a
    # tiny set of non-sensitive schedule fields. Never allow general settings,
    # backup destination, user, group or auth-key changes via this transport.
    if action == "settings":
        read_keys = {"ses", "sa", "t_clientid"}
        save_file = read_keys | {"update_freq_incr", "update_freq_full"}
        save_image = read_keys | {"update_freq_image_incr", "update_freq_image_full", "image_letters"}
        save_both = save_file | save_image
        # Alpha3-53 exact file-management shapes: frequency intervals,
        # optional paired retention maxima, optional reviewed exclusions.
        # Never add default_dirs, min counts, client rights or global settings.
        manage_base = save_file
        manage_retention = {"max_file_incr", "max_file_full"}
        manage_exclusion = {"exclude_files"}
        manage_shapes = {
            frozenset(manage_base | extra_retention | extra_exclusion)
            for extra_retention in (frozenset(), frozenset(manage_retention))
            for extra_exclusion in (frozenset(), frozenset(manage_exclusion))
        }
        allowed_exclusions = {"", "*/Temp/*;*/tmp/*",
                              "*/.cache/*;*/node_modules/*"}
        valid_id = values.get("t_clientid", "")
        if (not 1 <= len(valid_id) <= 10 or not valid_id.isascii() or
                not valid_id.isdecimal() or
                not 0 < int(valid_id) <= 2147483647):
            raise ClientStatusError("Invalid per-client settings identity")
        if method == "GET":
            if set(values) != read_keys or values.get("sa") != "clientsettings":
                raise ClientStatusError("Only selected-client settings reads are allowed")
        elif (method != "POST" or values.get("sa") != "clientsettings_save" or
              set(values) not in (save_file, save_image, save_both) and
              frozenset(values) not in manage_shapes):
            raise ClientStatusError("Only bounded selected-client policy saves are allowed")
        if method == "POST":
            frequency_keys = {k for k in values if k.startswith("update_freq_")}
            if any(not 1 <= len(values[k]) <= 8 or
                   not values[k].isascii() or not values[k].isdecimal() or
                   not 3600 <= int(values[k]) <= 7776000
                   for k in frequency_keys):
                raise ClientStatusError("Invalid schedule interval")
            retention_keys = {"max_file_incr", "max_file_full"} & set(values)
            if any(not values[k].isascii() or not values[k].isdecimal()
                   or len(values[k]) > 3 or not 1 <= int(values[k]) <= 999
                   for k in retention_keys):
                raise ClientStatusError("Invalid retention count")
            if "max_file_incr" in values and values["max_file_incr"] not in {"12", "30", "90"}:
                raise ClientStatusError("Unreviewed incremental retention")
            if "max_file_full" in values and values["max_file_full"] not in {"3", "6", "18"}:
                raise ClientStatusError("Unreviewed full retention")
            if ("max_file_incr" in values and
                (values["max_file_incr"], values["max_file_full"]) not in
                    {("12", "3"), ("30", "6"), ("90", "18")}):
                raise ClientStatusError("Unreviewed retention combination")
            if "exclude_files" in values and values["exclude_files"] not in allowed_exclusions:
                raise ClientStatusError("Unreviewed exclusions")
            if "image_letters" in values and values["image_letters"] != "C":
                raise ClientStatusError("Only reviewed Windows C volume is allowed")
    # UrBackup /x?a=logs supports a logid mode that returns raw log lines.
    # NEVER request that mode. ll=1 selects warning-or-error summaries.
    if action == "logs" and (method != "GET" or
                             set(values) != {"ses", "ll"} or values.get("ll") != "1"):
        raise ClientStatusError("Only metadata-only log summaries are permitted")
    query = urlencode({"a": action, **(values if method == "GET" else
                                     {"ses": values["ses"]})})
    body = (urlencode({k: v for k, v in values.items() if k != "ses"}).encode("ascii")
            if method == "POST" else None)
    headers = {"Accept": "application/json", "Cache-Control": "no-store",
               "Connection": "close"}
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    connection = None
    try:
        connection = connection_factory(HOST, PORT, timeout=3)
        connection.request(method, "/x?" + query, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read(MAX_REPLY + 1)
        if response.status != 200 or len(raw) > MAX_REPLY:
            raise ClientStatusError("UrBackup API response unavailable")
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, (dict, list)):
            raise ClientStatusError("Unsupported UrBackup API response")
        return data
    except (OSError, TimeoutError, UnicodeError, json.JSONDecodeError,
            http.client.HTTPException) as exc:
        raise ClientStatusError("UrBackup API response unavailable") from None
    finally:
        if connection is not None:
            connection.close()


def _session(value: object) -> str:
    if not isinstance(value, str) or not SESSION.fullmatch(value):
        raise ClientStatusError("Invalid UrBackup session")
    return value


def _hash_password(password: str, salt: dict) -> str:
    text_salt, rnd = salt.get("salt"), salt.get("rnd")
    if not all(isinstance(v, str) and 1 <= len(v) <= 256 and
               v.isascii() and v.isprintable() for v in (text_salt, rnd)):
        raise ClientStatusError("Unsupported UrBackup authentication challenge")
    rounds = salt.get("pbkdf2_rounds", 0)
    if isinstance(rounds, str) and 1 <= len(rounds) <= 6 and rounds.isascii() and rounds.isdecimal():
        rounds = int(rounds)
    if type(rounds) is not int or not 0 <= rounds <= 500000:
        raise ClientStatusError("Unsupported UrBackup authentication rounds")
    first = hashlib.md5((text_salt + password).encode("utf-8")).digest()
    hashed = (hashlib.pbkdf2_hmac("sha256", first, text_salt.encode("utf-8"),
                                 rounds).hex() if rounds else first.hex())
    return hashlib.md5((rnd + hashed).encode("ascii")).hexdigest()


def _flag(value: object) -> bool | None:
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    if value is None:
        return None
    raise ClientStatusError("Invalid UrBackup client boolean")


def _timestamp(value: object, current_time: int) -> int | None:
    if value is None or value == 0 and type(value) is int:
        return None
    if type(value) is not int or not 946684800 <= value <= current_time + 86400:
        raise ClientStatusError("Invalid UrBackup backup timestamp")
    return value


def _report_status(flag: bool | None, timestamp: int | None) -> str:
    if flag is None or timestamp is None:
        return "unknown"
    return "reported_ok" if flag else "reported_not_ok"


def _clients(data: object, current_time: int) -> list[dict]:
    rows = data.get("status") if isinstance(data, dict) else data
    if not isinstance(rows, list) or len(rows) > MAX_CLIENTS:
        raise ClientStatusError("Invalid or oversized UrBackup client list")
    results = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ClientStatusError("Invalid UrBackup client entry")
        identifier, name = row.get("id"), row.get("name")
        if (type(identifier) is not int or identifier <= 0 or identifier in seen or
                not isinstance(name, str) or not 1 <= len(name) <= 100 or
                any(ord(c) < 32 or ord(c) == 127 for c in name)):
            raise ClientStatusError("Invalid UrBackup client identity")
        seen.add(identifier)
        file_at = _timestamp(row.get("lastbackup"), current_time)
        image_at = _timestamp(row.get("lastbackup_image"), current_time)
        file_flag, image_flag = _flag(row.get("file_ok")), _flag(row.get("image_ok"))
        issues = row.get("last_filebackup_issues", 0)
        if issues is None:
            # Some provider responses do not report an issue count. That
            # is unknown for the history display, not a parser failure.
            issues = 0
        if type(issues) is not int or not 0 <= issues <= 1000000:
            raise ClientStatusError("Invalid UrBackup file backup issues")
        if issues > 0 and file_flag is True:
            # Provider issue count takes precedence over a green file_ok flag.
            file_flag = False
        results.append({
            "id": identifier, "name": name,
            "online": _flag(row.get("online")),
            "last_file_backup_epoch": file_at,
            "last_image_backup_epoch": image_at,
            "file_status": _report_status(file_flag, file_at),
            "image_status": _report_status(image_flag, image_at),
        })
    return sorted(results, key=lambda row: (row["name"].casefold(), row["id"]))


def _login_session(username: str, password: str, api=_api) -> str:
    """Authenticate with one-time credentials; do not return them to Nexus."""
    if (not isinstance(username, str) or not USERNAME.fullmatch(username) or
            not isinstance(password, str) or not 1 <= len(password) <= 1024 or
            "\x00" in password):
        raise ClientStatusError("Invalid UrBackup account input")
    challenge = api("salt", {"username": username})
    if not isinstance(challenge, dict):
        raise ClientStatusError("Unsupported authentication challenge")
    ses = _session(challenge.get("ses"))
    hashed = _hash_password(password, challenge)
    authenticated = api("login", {"ses": ses, "username": username,
                                  "password": hashed}, method="POST")
    if not isinstance(authenticated, dict) or authenticated.get("success") not in (True, 1):
        raise ClientAuthenticationError("UrBackup login denied")
    if "ses" in authenticated:
        ses = _session(authenticated["ses"])
    return ses


def fetch_clients(username: str, password: str, *, api=_api, clock=time.time) -> dict:
    """One read-only status lookup with explicit UrBackup account credentials."""
    ses = _login_session(username, password, api)
    response = api("status", {"ses": ses})
    observed = int(clock())
    entries = _clients(response, observed)
    return {
        "api_version": "v1", "source": "urbackup_authenticated_status_api",
        "scope": "local_urbackup_status_only", "data_simulated": False,
        "observed_epoch": observed, "authenticated": True,
        "client_count": len(entries), "clients": entries,
        "credentials_stored": False, "client_ips_included": False,
        "restore_verified": False, "privileged_actions": False,
        "note": "UrBackup-reported backup state; no files or restores checked by Nexus.",
    }



MAX_BACKUP_RECORDS = 512
MAX_RETURNED_VERSIONS = 50


def _selected_file_versions(payload: object, client_id: int,
                            client_name: str, observed: int) -> tuple[list[dict], int]:
    """Return safe file-version metadata, never raw provider payloads or paths.

    The official web API returns image versions alongside file versions.
    Only the 'backups' file list is read and all other fields are discarded.
    """
    if (not isinstance(payload, dict) or type(payload.get("clientid")) is not int or
            payload["clientid"] != client_id or
            payload.get("clientname") != client_name or
            not isinstance(payload.get("backups"), list)):
        raise ClientStatusError("UrBackup version response does not match the selected client")
    entries = payload["backups"]
    if len(entries) > MAX_BACKUP_RECORDS:
        raise ClientStatusError("Too many UrBackup versions for one bounded read")
    result, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ClientStatusError("Invalid UrBackup backup-version entry")
        version_id = entry.get("id")
        source_id = entry.get("clientid")
        timestamp = entry.get("backuptime")
        incremental = entry.get("incremental")
        size = entry.get("size_bytes")
        archived = entry.get("archived", 0)
        pending = entry.get("delete_pending", False)
        if (type(version_id) is not int or version_id <= 0 or version_id in seen or
                type(source_id) is not int or source_id != client_id or
                type(timestamp) is not int or not 946684800 <= timestamp <= observed + 86400 or
                type(incremental) is not int or incremental not in (0, 1) or
                size is not None and (type(size) is not int or not 0 <= size <= 2**63 - 1) or
                type(archived) is not int or archived not in (0, 1) or
                type(pending) is not bool):
            raise ClientStatusError("Invalid or mismatched UrBackup file backup version")
        seen.add(version_id)
        result.append({
            "backup_id": version_id,
            "backuptime_epoch": timestamp,
            "kind": "incremental_file" if incremental else "full_file",
            "size_bytes": size,
            "archived": bool(archived),
            "delete_pending": pending,
        })
    result.sort(key=lambda x: (-x["backuptime_epoch"], -x["backup_id"]))
    return result[:MAX_RETURNED_VERSIONS], len(result)


def fetch_file_backup_versions(username: str, password: str, client_id: int,
                               client_name: str, *, api=_api, clock=time.time) -> dict:
    """Authenticate and list only existing file version metadata for one client.

    UrBackup's browse_backups permission controls access to version listings.
    A fresh visible status lookup binds the selected ID to the same credentials.
    """
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100 or
            any(ord(c) < 32 or ord(c) == 127 for c in client_name)):
        raise ClientStatusError("Explicit, safe selected-client identity required")
    ses = _login_session(username, password, api)
    observed = int(clock())
    clients = _clients(api("status", {"ses": ses}), observed)
    if sum(c["id"] == client_id and c["name"] == client_name for c in clients) != 1:
        raise ClientStatusError("Selected client not visible to this UrBackup account")
    versions, total = _selected_file_versions(
        api("backups", {"ses": ses, "sa": "backups", "clientid": str(client_id)}),
        client_id, client_name, observed)
    return {
        "api_version": "v1", "source": "urbackup_authenticated_backups_api",
        "scope": "one_selected_client_file_version_metadata",
        "data_simulated": False, "authenticated": True,
        "client_id": client_id, "client_name": client_name,
        "observed_epoch": observed, "file_versions": versions,
        "returned_count": len(versions), "provider_record_count": total,
        "limited_to_recent_50": total > MAX_RETURNED_VERSIONS,
        "file_contents_included": False, "credentials_stored": False,
        "backup_integrity_verified": False, "download_available_verified": False,
        "restore_verified": False, "privileged_actions": False,
        "note": "UrBackup-listed file versions only. No file contents, version integrity or restore independently verified.",
    }


def _file_actions(payload: object, selected_id: int) -> list[dict]:
    """Filter provider progress to the selected client's file-backup actions."""
    if not isinstance(payload, dict) or not isinstance(payload.get("progress"), list):
        raise ClientStatusError("UrBackup progress unavailable or permission denied")
    entries = payload["progress"]
    if len(entries) > 128:
        raise ClientStatusError("Oversized progress response")
    actions = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ClientStatusError("Invalid progress item")
        cid, aid, kind = entry.get("clientid"), entry.get("id"), entry.get("action")
        if type(cid) is not int or cid <= 0 or type(aid) is not int or aid < 0 or type(kind) is not int:
            raise ClientStatusError("Invalid progress identity")
        if cid != selected_id or kind not in (1, 2, 5, 6):
            continue
        if aid in seen:
            raise ClientStatusError("Duplicate action identifier")
        seen.add(aid)
        percent = entry.get("pcdone", entry.get("progress_percent", -1))
        if type(percent) not in (int, float) or percent != percent or percent < -1 or percent > 100:
            raise ClientStatusError("Invalid progress percentage")
        if percent < 0:
            percent = None
        actions.append({
            "action_id": aid,
            "kind": "full_file" if kind in (2, 6) else "incremental_file",
            "percent": float(percent) if percent is not None else None,
        })
    return sorted(actions, key=lambda item: item["action_id"])


def fetch_file_progress(username: str, password: str, client_id: int,
                        client_name: str, *, api=_api, clock=time.time) -> dict:
    """One-shot, read-only progress for a client visible to this account."""
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100):
        raise ClientStatusError("Invalid selected client")
    ses = _login_session(username, password, api)
    observed = int(clock())
    visible = _clients(api("status", {"ses": ses}), observed)
    if not any(row["id"] == client_id and row["name"] == client_name for row in visible):
        raise ClientStatusError("Selected client is not visible to account")
    actions = _file_actions(api("progress", {"ses": ses}), client_id)
    return {
        "api_version": "v1",
        "source": "urbackup_authenticated_progress_api",
        "scope": "selected_client_file_actions_only",
        "data_simulated": False,
        "client_id": client_id,
        "client_name": client_name,
        "observed_epoch": observed,
        "progress_state": "active_file_actions" if actions else "none_reported",
        "actions": actions,
        "backup_completed": False,
        "restore_verified": False,
        "credentials_stored": False,
        "note": "Instantaneous UrBackup progress; a missing action or 100% is not proof of completion.",
    }


def _recent_file_history(payload: object, client_id: int,
                         client_name: str) -> tuple[list[dict], int]:
    """Allowlist metadata from UrBackup's small, server-wide recent-actions view.

    The upstream response may contain other clients and file paths; neither
    gets returned. Its time field is not safely an epoch across provider
    configurations, so no activity timestamp is fabricated from it.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("lastacts"), list):
        raise ClientStatusError("UrBackup recent activities unavailable or permission denied")
    raw = payload["lastacts"]
    if len(raw) > 64:
        raise ClientStatusError("Oversized UrBackup activity response")
    records, seen = [], set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise ClientStatusError("Invalid UrBackup history entry")
        cid = entry.get("clientid")
        if type(cid) is not int or cid <= 0:
            raise ClientStatusError("Invalid UrBackup activity client identifier")
        if cid != client_id:
            continue
        record_id = entry.get("id")
        if type(record_id) is not int or record_id <= 0:
            raise ClientStatusError("Invalid UrBackup activity identifier")
        if entry.get("name") != client_name:
            raise ClientStatusError("Mismatched UrBackup history client identity")
        image = _flag(entry.get("image"))
        deleted = _flag(entry.get("del"))
        restore = _flag(entry.get("restore"))
        if image is None or deleted is None or restore is None:
            raise ClientStatusError("Invalid activity kind")
        if image or deleted or restore:
            continue
        # Different UrBackup record tables may reuse numeric IDs. Only
        # duplicate *file* activity IDs are rejected in this small view.
        if record_id in seen:
            raise ClientStatusError("Repeated file activity identifier")
        seen.add(record_id)
        incremental = entry.get("incremental")
        if type(incremental) is not int or incremental not in (0, 1):
            raise ClientStatusError("Invalid file-backup type")
        size = entry.get("size_bytes")
        duration = entry.get("duration")
        if type(size) is not int or not -1 <= size <= 9007199254740991:
            raise ClientStatusError("Invalid reported backup size")
        if type(duration) is not int or not -1 <= duration <= 31536000:
            raise ClientStatusError("Invalid reported backup duration")
        records.append({
            "record_id": record_id,
            "kind": "incremental_file" if incremental else "full_file",
            "size_bytes": size if size >= 0 else None,
            "duration_seconds": duration if duration >= 0 else None,
            "result": "provider_recorded",
            "restore_verified": False,
        })
    # UrBackup lastacts is a server-wide recent-activity window, not complete
    # historical pagination. These are only selected-client records within it.
    return records[:20], len(raw)


def fetch_file_history(username: str, password: str, client_id: int,
                       client_name: str, *, api=_api, clock=time.time) -> dict:
    """One-shot metadata-only history with current provider status warnings."""
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100):
        raise ClientStatusError("Invalid selected client")
    ses = _login_session(username, password, api)
    status_payload = api("status", {"ses": ses})
    observed = int(clock())
    clients = _clients(status_payload, observed)
    matching = [c for c in clients
                if c["id"] == client_id and c["name"] == client_name]
    if len(matching) != 1:
        raise ClientStatusError("Selected client is not visible to the account")
    selected = matching[0]
    raw_rows = status_payload.get("status") if isinstance(status_payload, dict) else status_payload
    raw_selected = [row for row in raw_rows
                    if row.get("id") == client_id and row.get("name") == client_name]
    if len(raw_selected) != 1:
        raise ClientStatusError("Selected client metadata unavailable")
    issue_count = raw_selected[0].get("last_filebackup_issues")
    if issue_count is not None and (type(issue_count) is not int or
                                    not 0 <= issue_count <= 1000000):
        raise ClientStatusError("Invalid file-backup issue count")
    history, _upstream_count = _recent_file_history(
        api("lastacts", {"ses": ses}), client_id, client_name)
    warning_codes = []
    file_at = selected["last_file_backup_epoch"]
    if selected["online"] is False:
        warning_codes.append("client_offline")
    if file_at is None:
        warning_codes.append("no_file_backup_reported")
    elif file_at < observed - 7 * 86400:
        warning_codes.append("last_file_backup_old")
    if selected["file_status"] == "reported_not_ok":
        warning_codes.append("provider_file_warning")
    elif selected["file_status"] == "unknown":
        warning_codes.append("file_result_unknown")
    if issue_count is not None and issue_count > 0:
        warning_codes.append("provider_issues_nonzero")
    if not history:
        warning_codes.append("no_recent_file_activity_in_window")
    return {
        "api_version": "v1",
        "source": "urbackup_status_and_lastacts",
        "scope": "selected_client_recent_file_activity_only",
        "data_simulated": False,
        "client_id": client_id,
        "client_name": client_name,
        "observed_epoch": observed,
        "client_online": selected["online"],
        "last_file_backup_epoch": file_at,
        "last_file_status": selected["file_status"],
        "last_file_issue_count": issue_count,
        "activity_window_limited": True,
        "recent_file_records": history,
        "warning_codes": warning_codes,
        "backup_integrity_verified": False,
        "restore_verified": False,
        "credentials_stored": False,
        "note": "UrBackup-reported metadata; recent activity is not a complete job log or independent recovery proof.",
    }


def _summarize_file_job_logs(payload: object, client_name: str) -> list[dict]:
    """Return only warning/error counts from provider jobs for one client.

    UrBackup's logs-list response contains client names but not client IDs.
    The caller must first establish that the selected name is unique within
    the account's visible status list. Never request logs?logid=..., because
    that returns raw messages which can contain sensitive file paths.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("logs"), list):
        raise ClientStatusError("UrBackup log summary unavailable or permission denied")
    source = payload["logs"]
    if len(source) > 50:
        raise ClientStatusError("Oversized UrBackup log summary")
    results, seen = [], set()
    for row in source:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise ClientStatusError("Invalid log summary row")
        if row["name"] != client_name:
            continue
        job_id = row.get("id")
        errors, warnings = row.get("errors"), row.get("warnings")
        flags = [row.get(key) for key in ("image", "incremental", "restore", "resumed")]
        if (type(job_id) is not int or not 0 < job_id <= 2147483647 or
                job_id in seen or
                any(type(n) is not int or not 0 <= n <= 1000000
                    for n in (errors, warnings)) or
                any(type(flag) is not int or flag not in (0, 1) for flag in flags)):
            raise ClientStatusError("Invalid or repeated client job log")
        # IDs across job categories can overlap, but only file backup logs
        # are ever exposed. Image, restore and other jobs are ignored.
        if flags[0] or flags[2]:
            continue
        seen.add(job_id)
        if errors == 0 and warnings == 0:
            # List mode asks for ll=1; success cannot be inferred from absence.
            continue
        results.append({
            "job_log_id": job_id,
            "kind": "incremental_file" if flags[1] else "full_file",
            "errors": errors,
            "warnings": warnings,
            "severity": "errors_reported" if errors > 0 else "warnings_reported",
            "raw_messages_read": False,
            "backup_completed": False,
            "restore_verified": False,
        })
    return results[:20]


def fetch_file_log_diagnostics(username: str, password: str,
                               client_id: int, client_name: str,
                               *, api=_api, clock=time.time) -> dict:
    """One-off, read-only job warning/error counts, with no raw log lines."""
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100):
        raise ClientStatusError("Invalid selected client")
    ses = _login_session(username, password, api)
    observed = int(clock())
    visible = _clients(api("status", {"ses": ses}), observed)
    # Logs endpoint returns client names, so refuse ambiguous names rather
    # than risk including a different client's diagnostics.
    matches = [entry for entry in visible if entry["name"] == client_name]
    if len(matches) != 1 or matches[0]["id"] != client_id:
        raise ClientStatusError("Log client identity unavailable or ambiguous")
    records = _summarize_file_job_logs(api("logs", {"ses": ses, "ll": "1"}), client_name)
    return {
        "api_version": "v1",
        "source": "urbackup_authenticated_logs_list",
        "scope": "selected_client_file_job_log_counts_only",
        "data_simulated": False,
        "client_id": client_id,
        "client_name": client_name,
        "observed_epoch": observed,
        "log_window_limited": True,
        "job_warnings": records,
        "diagnostic_state": "warnings_observed" if records else "no_matching_warnings_in_window",
        "raw_messages_read": False,
        "raw_paths_included": False,
        "credentials_stored": False,
        "backup_completed": False,
        "restore_verified": False,
        "note": "UrBackup reported warning/error counts in a limited job log list. No raw logs or completed backup verification.",
    }


def _post_full_file_start(ses: str, client_id: int, *,
                          connection_factory=http.client.HTTPConnection) -> str:
    """The only permitted state-changing UrBackup action; no other backup modes.

    Do not retry a failed TCP/HTTP request: the provider might have processed it.
    The response describes command acceptance only, not backup completion.
    """
    ses = _session(ses)
    if type(client_id) is not int or not 0 < client_id <= 2147483647:
        raise ClientStatusError("Invalid client identifier")
    body = urlencode({"ses": ses, "start_client": str(client_id),
                      "start_type": "full_file"}).encode("ascii")
    connection = None
    try:
        connection = connection_factory(HOST, PORT, timeout=5)
        connection.request("POST", "/x?a=start_backup", body=body, headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "Cache-Control": "no-store",
            "Connection": "close",
        })
        response = connection.getresponse()
        raw = response.read(4097)
        if response.status != 200 or len(raw) > 4096:
            return "outcome_unknown"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("result"), list):
            return "outcome_unknown"
        rows = data["result"]
        if len(rows) != 1 or not isinstance(rows[0], dict):
            return "outcome_unknown"
        accepted = rows[0].get("start_ok")
        if accepted is True or (type(accepted) is int and accepted == 1):
            return "accepted_unverified"
        if accepted is False or (type(accepted) is int and accepted == 0):
            return "rejected"
        return "outcome_unknown"
    except (OSError, TimeoutError, UnicodeError, json.JSONDecodeError,
            http.client.HTTPException):
        return "outcome_unknown"
    finally:
        if connection is not None:
            connection.close()


# The operating system is an explicit operator selection; UrBackup status
# does not attest it. Both choices invoke the same full-file-only provider API.
ALLOWED_START_CONFIRMATIONS = frozenset((
    "START WINDOWS FILE BACKUP",
    "START LINUX FILE BACKUP",
))


def request_full_file_backup(username: str, password: str, client_id: int,
                             client_name: str, confirmation: str, *,
                             api=_api, start=_post_full_file_start,
                             clock=time.time) -> dict:
    """One explicitly confirmed full-file start for one recently observed client.

    A fresh authenticated status response is required *for these credentials*,
    preventing a prior browser snapshot from authorising a different client.
    """
    if (type(client_id) is not int or not 0 < client_id <= 2147483647 or
            not isinstance(client_name, str) or not 1 <= len(client_name) <= 100 or
            type(confirmation) is not str or confirmation not in ALLOWED_START_CONFIRMATIONS):
        raise ClientStatusError("Explicit client identity and confirmation required")
    ses = _login_session(username, password, api)
    observed = int(clock())
    entries = _clients(api("status", {"ses": ses}), observed)
    matching = [client for client in entries
                if client["id"] == client_id and client["name"] == client_name]
    if len(matching) != 1 or matching[0]["online"] is not True:
        raise ClientStatusError("Selected client not visible or not online")
    result = start(ses, client_id)
    if result not in ("accepted_unverified", "rejected", "outcome_unknown"):
        raise ClientStatusError("Invalid provider start response")
    return {
        "api_version": "v1",
        "source": "urbackup_start_backup_api",
        "scope": "one_client_full_file_only",
        "data_simulated": False,
        "client_id": client_id,
        "client_name": client_name,
        "requested_type": "full_file",
        "request_state": result,
        "backup_completed": False,
        "restore_verified": False,
        "credentials_stored": False,
        "note": "UrBackup start request only; re-read status to check whether any backup completed.",
    }



def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="One-time local UrBackup client status")
    parser.add_argument("--username", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not sys.stdin.isatty():
        print("UrBackup password prompt requires an interactive terminal", file=sys.stderr)
        return 2
    password = getpass.getpass("UrBackup status-only account password: ")
    try:
        print(json.dumps(fetch_clients(args.username, password), sort_keys=True, indent=2))
    except ClientStatusError:
        print("UrBackup status unavailable or authentication denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
