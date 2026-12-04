#!/usr/bin/env python3
"""Explicit local Samba user/ACL operations for the opt-in Nexus SMB service.

No guest accounts. No password appears in argv, logs, manifest or output.
No recursive ACL modifications, and no root/OS disk changes.
"""
from __future__ import annotations

import argparse
import getpass
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

RESERVED = {"root", "nobody", "guest", "daemon", "bin", "sys", "lp", "www-data"}
USERNAME = re.compile(r"[a-z][a-z0-9_-]{2,31}\Z", re.ASCII)
STATE = Path("/var/lib/nexus-smb")
BACKUPS = STATE / "acl-backups"


class AccessError(ValueError):
    pass


def runtime():
    spec = spec_from_file_location("_nexus_smb_runtime_access",
                                   Path(__file__).with_name("nexus_smb_runtime.py"))
    if spec is None or spec.loader is None:
        raise AccessError("Nexus private SMB runtime unavailable")
    item = module_from_spec(spec)
    spec.loader.exec_module(item)
    return item


def user_name(value: str) -> str:
    if not isinstance(value, str) or not USERNAME.fullmatch(value) or value in RESERVED:
        raise AccessError("Dedicated user must have 3-32 lowercase ASCII characters")
    return value


def _run(argv: list[str], *, secret: str | None = None) -> None:
    try:
        result = subprocess.run(argv, input=secret, capture_output=True, text=True,
                                timeout=30, check=False,
                                env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AccessError("Required local account or ACL utility unavailable") from exc
    if result.returncode:
        raise AccessError("Local SMB account or ACL operation failed: " + argv[0].split("/")[-1])


def _manifest_share(share: str, name: str | None = None):
    module = runtime()
    manifest = module._load_manifest()
    if not manifest:
        raise AccessError("Nexus SMB has no prepared configuration")
    result = next((x for x in manifest["shares"] if x["name"] == share), None)
    if result is None or (name is not None and result["user"] != name):
        raise AccessError("User and share do not match the prepared configuration")
    return result


def ensure_private_passdb():
    """Only create local root-owned state for the *unstarted* Nexus Samba DB."""
    for folder in (STATE, STATE / "private"):
        try:
            os.mkdir(folder, 0o700)
        except FileExistsError:
            pass
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise AccessError("Samba private account database path is not root-private")


def account_add(share: str, *, create_unix: bool, confirmation: str,
                password: str | None = None) -> dict:
    runtime().require_root()
    entry = _manifest_share(share)
    name = user_name(entry["user"])
    if confirmation != f"CREATE PRIVATE SMB USER {name}":
        raise AccessError("Explicit account confirmation required")
    if password is None:
        if not sys.stdin.isatty():
            raise AccessError("An interactive terminal is required to enter the SMB password")
        first = getpass.getpass("SMB password (min 12 characters): ")
        second = getpass.getpass("Confirm SMB password: ")
        if first != second:
            raise AccessError("Password confirmation did not match")
        password = first
    if not 12 <= len(password) <= 128 or "\n" in password or "\x00" in password:
        raise AccessError("SMB password length/characters rejected")
    created_unix = False
    try:
        try:
            existing = pwd.getpwnam(name)
        except KeyError:
            existing = None
        if existing is None:
            if not create_unix:
                raise AccessError("Use --create-unix-user to opt in to a disabled-login local account")
            _run(["/usr/sbin/useradd", "--system", "--no-create-home", "--user-group",
                  "--shell", "/usr/sbin/nologin", name])
            created_unix = True
        else:
            if existing.pw_uid == 0 or existing.pw_shell not in (
                    "/usr/sbin/nologin", "/sbin/nologin", "/bin/false"):
                raise AccessError("Existing account must be non-root and login-disabled")
        # The dedicated backend is deliberately not shared with system Samba.
        ensure_private_passdb()
        # Samba's -s reads passwords from stdin; never present password as argv.
        _run(["/usr/bin/smbpasswd", "-c", str(runtime().CONFIG), "-a", "-s", name],
             secret=password + "\n" + password + "\n")
    except BaseException:
        if created_unix:
            subprocess.run(["/usr/sbin/userdel", name], capture_output=True, timeout=20)
        raise
    finally:
        # Best-effort deletion of Python string references; never log.
        password = None
    return {"status": "account_created", "username": name, "guest": False,
            "unix_login_allowed": False, "password_returned": False}


def account_disable(share: str, confirmation: str) -> dict:
    runtime().require_root()
    name = user_name(_manifest_share(share)["user"])
    if confirmation != f"DISABLE SMB USER {name}":
        raise AccessError("Explicit account-disable confirmation required")
    _run(["/usr/bin/smbpasswd", "-c", str(runtime().CONFIG), "-d", name])
    return {"status": "samba_login_disabled", "username": name,
            "unix_account_removed": False, "shares_deleted": False}


def account_remove(share: str, confirmation: str) -> dict:
    runtime().require_root()
    name = user_name(_manifest_share(share)["user"])
    if confirmation != f"REMOVE SMB USER {name}":
        raise AccessError("Explicit account-removal confirmation required")
    _run(["/usr/bin/pdbedit", "--configfile=" + str(runtime().CONFIG), "-x", "-u", name])
    # Never delete an existing Unix account automatically.
    return {"status": "samba_login_removed", "username": name,
            "unix_account_removed": False, "shares_deleted": False}


def _acl_target(share: str):
    entry = _manifest_share(share)
    runtime().check_disk_independence(entry["path"])
    info = os.lstat(entry["path"])
    if not stat.S_ISDIR(info.st_mode) or not os.path.ismount(entry["path"]):
        raise AccessError("Share target is not the expected mounted directory")
    return entry


def acl_grant(share: str, confirmation: str) -> dict:
    runtime().require_root()
    entry = _acl_target(share)
    name = user_name(entry["user"])
    access = entry["access"]
    mode = "rwx" if access == "read-write" else "r-x"
    if confirmation != f"GRANT {name} {access.upper()} ON {share}":
        raise AccessError("Explicit ACL rights confirmation required")
    _run(["/usr/bin/setfacl", "-m", f"u:{name}:{mode}", "--", entry["path"]])
    return {"status": "mounted_root_acl_applied", "username": name, "mode": mode,
            "recursive": False, "other_files_modified": False,
            "note": "Existing nested files and parent traversals require manual ACL checks"}


def acl_revoke(share: str, confirmation: str) -> dict:
    runtime().require_root()
    entry = _acl_target(share)
    name = user_name(entry["user"])
    if confirmation != f"REVOKE {name} FROM {share}":
        raise AccessError("Explicit ACL-revoke confirmation required")
    _run(["/usr/bin/setfacl", "-x", f"u:{name}", "--", entry["path"]])
    return {"status": "mounted_root_acl_removed", "username": name, "recursive": False}


def check_acl(share: str) -> dict:
    entry = _acl_target(share)
    name = user_name(entry["user"])
    try:
        out = subprocess.run(["/usr/bin/getfacl", "-cp", "--", entry["path"]],
                             capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise AccessError("Mounted root ACL is unavailable") from exc
    expected = "rwx" if entry["access"] == "read-write" else "r-x"
    line = next((x for x in out.splitlines() if x.startswith(f"user:{name}:")), "")
    declared = line.split(":", 2)[2].strip().split()[0] if line else ""
    # getfacl can show a restrictive '#effective:' mask even when the nominal
    # entry looks rwx; never approve on the nominal bits alone.
    effective = line.split("#effective:", 1)[1].strip().split()[0] if "#effective:" in line else declared
    has_bits = (len(effective) == 3 and
                all(effective[index] == flag for index, flag in enumerate(expected)
                    if flag != "-"))
    return {"status": "acl_seen_unverified" if line else "acl_missing",
            "username": name, "configured_access": entry["access"],
            "mounted_root_has_entry": has_bits,
            "recursive_permissions_verified": False,
            "windows_permissions_verified": False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Opt-in Nexus SMB account and mount-root ACL tool")
    sub = parser.add_subparsers(dest="command", required=True)
    for key in ("account-add", "account-disable", "account-remove",
                "acl-grant", "acl-revoke", "acl-check"):
        cmd = sub.add_parser(key)
        cmd.add_argument("--share", required=True)
        if key != "acl-check":
            cmd.add_argument("--confirm", required=True)
        if key == "account-add":
            cmd.add_argument("--create-unix-user", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "account-add":
            result = account_add(args.share, create_unix=args.create_unix_user,
                                 confirmation=args.confirm)
        elif args.command == "account-disable":
            result = account_disable(args.share, args.confirm)
        elif args.command == "account-remove":
            result = account_remove(args.share, args.confirm)
        elif args.command == "acl-grant":
            result = acl_grant(args.share, args.confirm)
        elif args.command == "acl-revoke":
            result = acl_revoke(args.share, args.confirm)
        else:
            result = check_acl(args.share)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (AccessError, ValueError, OSError) as exc:
        print("Nexus SMB account/ACL refused: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
