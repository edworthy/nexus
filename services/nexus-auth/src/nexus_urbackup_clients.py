#!/usr/bin/env python3
"""Opt-in, one-shot UrBackup client status from its authenticated local API.

Credentials are accepted only in-memory for this single request. No session
tokens, IP addresses, client auth keys, raw UrBackup replies or passwords are
persisted or returned to Nexus. Only salt, login and status API actions exist.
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
ALLOWED_ACTIONS = {"salt", "login", "status"}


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


def fetch_clients(username: str, password: str, *, api=_api, clock=time.time) -> dict:
    """One read-only status lookup with explicit UrBackup account credentials."""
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
        raise ClientAuthenticationError("UrBackup status login denied")
    if "ses" in authenticated:
        ses = _session(authenticated["ses"])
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
