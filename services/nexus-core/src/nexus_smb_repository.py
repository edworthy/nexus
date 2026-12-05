#!/usr/bin/env python3
"""B011 minimal independent backup repository bootstrap; root-only and no format.

Creates an empty root-owned directory plus one identity marker. It does not
configure a backup engine, recurse, change owner/ACLs or write backup data.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import stat
import sys

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,31}\Z", re.ASCII)
MARKER = ".nexus-empty-repository.json"


class RepositoryError(ValueError):
    pass


def runtime():
    spec = spec_from_file_location("_nexus_smb_runtime_repo",
                                   Path(__file__).with_name("nexus_smb_runtime.py"))
    if spec is None or spec.loader is None:
        raise RepositoryError("Missing Nexus storage identity validator")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _check(target: str, minimum_gib: int, *, identifier: str) -> dict:
    if not isinstance(identifier, str) or not NAME.fullmatch(identifier):
        raise RepositoryError("Repository name must be a safe 3-32 character identifier")
    if type(minimum_gib) is not int or not 10 <= minimum_gib <= 100000:
        raise RepositoryError("Repository requires an explicit minimum of 10-100000 GiB")
    module = runtime()
    observed = module.check_disk_independence(target)
    planner = module._load_neighbor("nexus_backup_targets.py", "_nexus_repo_targets")
    report = planner.inventory()
    review = planner.review_target(report, target, minimum_free_gib=minimum_gib)
    if review["status"] != "review_required" or review["warnings"]:
        raise RepositoryError("Mounted target capacity or filesystem safety check failed")
    return observed


def prepare(target: str, name: str, minimum_gib: int, confirmation: str) -> dict:
    if os.geteuid() != 0:
        raise RepositoryError("Only local root may prepare backup storage")
    if confirmation != f"CREATE EMPTY REPOSITORY {name}":
        raise RepositoryError("Exact explicit confirmation is required")
    identity = _check(target, minimum_gib, identifier=name)
    base_fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    directory_fd = -1
    created = False
    try:
        base_info = os.fstat(base_fd)
        if not stat.S_ISDIR(base_info.st_mode) or base_info.st_dev != os.stat(target).st_dev:
            raise RepositoryError("Mount root changed while opening it")
        os.mkdir(name, mode=0o700, dir_fd=base_fd)
        created = True
        directory_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                               dir_fd=base_fd)
        info = os.fstat(directory_fd)
        if (info.st_dev != base_info.st_dev or info.st_uid != 0 or
                info.st_mode & 0o077 or not stat.S_ISDIR(info.st_mode)):
            raise RepositoryError("New backup directory ownership/mount changed")
        record = {
            "kind": "nexus_b011_empty_repository",
            "mounted_target": target,
            "repository_name": name,
            "storage_identity": identity["storage_identity"],
            "backup_engine_configured": False,
            "smb_share_created": False,
            "changes_to_existing_files": False,
            "status": "empty_not_protected",
            "note": "Not a backup until a future engine verifies real restores",
        }
        payload = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
        fd = os.open(MARKER, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                     0o600, dir_fd=directory_fd)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(directory_fd)
        os.fsync(base_fd)
    except BaseException:
        if created:
            try:
                if directory_fd >= 0:
                    os.unlink(MARKER, dir_fd=directory_fd)
                os.rmdir(name, dir_fd=base_fd)
            except OSError:
                pass
        raise
    finally:
        if directory_fd >= 0:
            os.close(directory_fd)
        os.close(base_fd)
    return {"status": "prepared_empty_unverified", "target": target, "name": name,
            "backup_engine_configured": False, "backup_or_restore_tested": False,
            "filesystem_formatted": False, "existing_data_modified": False}


def inspect(target: str, name: str) -> dict:
    observed = _check(target, 10, identifier=name)
    base_fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        target_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=base_fd)
        try:
            info = os.fstat(target_fd)
            if info.st_dev != os.fstat(base_fd).st_dev or not stat.S_ISDIR(info.st_mode):
                raise RepositoryError("Directory is a different mount or unsafe")
            fd = os.open(MARKER, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=target_fd)
            try:
                marker_info = os.fstat(fd)
                if not stat.S_ISREG(marker_info.st_mode) or marker_info.st_nlink != 1:
                    raise RepositoryError("Unsafe repository identity marker")
                data = json.loads(os.read(fd, 4097))
            finally:
                os.close(fd)
        finally:
            os.close(target_fd)
    finally:
        os.close(base_fd)
    if (data.get("kind") != "nexus_b011_empty_repository" or
            data.get("mounted_target") != target or
            data.get("repository_name") != name or
            data.get("backup_engine_configured") is not False or
            not isinstance(data.get("storage_identity"), dict) or
            data["storage_identity"] != observed["storage_identity"]):
        raise RepositoryError("Repository identity changed or legacy marker requires offline review")
    return {"status": "observed_not_protected",
            "repository": name, "target": target,
            "backup_or_restore_tested": False, "ready_for_urbackup": False}


def discard_empty(target: str, name: str, confirmation: str) -> dict:
    if os.geteuid() != 0:
        raise RepositoryError("Only root may remove a staged empty repository")
    if confirmation != f"DISCARD EMPTY REPOSITORY {name}":
        raise RepositoryError("Exact empty-repository discard confirmation required")
    inspect(target, name)
    root_fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
        try:
            entries = os.listdir(fd)
            if entries != [MARKER]:
                raise RepositoryError("Repository contains data or unexpected files; refusing deletion")
            os.unlink(MARKER, dir_fd=fd)
            os.rmdir(name, dir_fd=root_fd)
            os.fsync(root_fd)
        finally:
            os.close(fd)
    finally:
        os.close(root_fd)
    return {"status": "empty_repository_discarded", "existing_backups_deleted": False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Root-only empty Nexus backup destination preparation")
    sub = parser.add_subparsers(dest="action", required=True)
    for key in ("prepare", "inspect", "discard-empty"):
        command = sub.add_parser(key)
        command.add_argument("--target", required=True)
        command.add_argument("--name", required=True)
        if key == "prepare":
            command.add_argument("--minimum-free-gib", type=int, default=100)
        if key != "inspect":
            command.add_argument("--confirm", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "prepare":
            result = prepare(args.target, args.name, args.minimum_free_gib, args.confirm)
        elif args.action == "inspect":
            result = inspect(args.target, args.name)
        else:
            result = discard_empty(args.target, args.name, args.confirm)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (RepositoryError, OSError, ValueError, TypeError) as exc:
        print("Nexus repository refused: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
