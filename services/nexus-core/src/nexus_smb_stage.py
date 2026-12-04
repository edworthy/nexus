#!/usr/bin/env python3
"""B011 *inactive* Samba configuration staging. This never enables an SMB share.

Only a root-owned JSON preview can be staged under /var/lib/nexus-smb-stage.
No live smb.conf, Samba process, network port, user, ACL or backup data changes.
A separate future release must implement and acceptance-test live activation.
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

DEFAULT_STATE_DIR = Path("/var/lib/nexus-smb-stage")
MAX_PREVIEW_BYTES = 16384
# Strict printable ASCII only, avoiding Samba comments, config escapes, metacharacters
# and path traversal. Unusual mountpoints are refused rather than guessed safe.
SAFE_MOUNT = re.compile(
    r"/(?:mnt|media|srv)/(?:[A-Za-z0-9][A-Za-z0-9._ -]{0,62}/)*"
    r"[A-Za-z0-9][A-Za-z0-9._ -]{0,62}\Z", re.ASCII
)
SAFE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,31}\Z", re.ASCII)


class StageError(ValueError):
    """Fail closed before an inactive preview can be written or removed."""


def _share_module():
    spec = spec_from_file_location(
        "_nexus_smb_plan_for_staging", Path(__file__).with_name("nexus_smb_plan.py")
    )
    if spec is None or spec.loader is None:
        raise StageError("Nexus SMB planner unavailable")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _validated_plan(*, target: str, share: str, user: str, min_gib: int) -> dict:
    planner = _share_module()
    report = planner._mount_module().inventory()
    return planner.plan_share(report, target=target, share_name=share,
                              username=user, minimum_free_gib=min_gib)


def preview_config(plan: dict) -> str:
    """Only generate an inactive string. Never return a deployable approval."""
    if (not isinstance(plan, dict) or plan.get("kind") != "b011_smb_share_dry_run"
            or plan.get("status") != "manual_review_required"
            or plan.get("warnings") != []
            or plan.get("changes_performed") is not False
            or plan.get("automatic_configuration_approved") is not False
            or plan.get("independent_physical_disk_verified") is not False
            or plan.get("samba_config_modified") is not False
            or plan.get("samba_service_enabled") is not False
            or plan.get("user_created") is not False
            or plan.get("backup_repository_created") is not False):
        raise StageError("SMB plan is blocked, changed, or untrusted")
    policy = plan.get("preview_policy")
    if not isinstance(policy, dict) or (
            policy.get("guest_access") is not False or
            policy.get("read_only") is not True or
            policy.get("browseable") is not False or
            policy.get("follow_symlinks") is not False or
            policy.get("access") != "named_user_only" or
            policy.get("share_path") != plan.get("target_mountpoint")):
        raise StageError("SMB plan requests an unsafe access policy")
    share, user, mount = (plan.get("share_name"),
                          plan.get("username"), plan.get("target_mountpoint"))
    if (not isinstance(share, str) or not SAFE_NAME.fullmatch(share) or
            share.lower() in {"global", "homes", "printers", "print$", "ipc$", "admin$"} or
            not isinstance(user, str) or user.lower() in {
                "root", "nobody", "guest", "daemon", "bin", "sys", "lp", "www-data"
            } or not re.fullmatch(
                r"[a-z][a-z0-9_-]{2,31}", user, re.ASCII
            ) or not isinstance(mount, str) or len(mount) > 255 or
            not SAFE_MOUNT.fullmatch(mount) or any(
                component in (".", "..") or component.endswith((".", " "))
                for component in mount.split("/") if component
            )):
        raise StageError("SMB preview path, share, or account requires manual handling")
    # A reviewable Samba syntax proposal, stored as JSON data with .preview.json
    # extension, never included from /etc/samba/smb.conf by Nexus.
    return (f"[{share}]\n"
            "    comment = Nexus staged preview; NOT ACTIVE\n"
            f"    path = {mount}\n"
            "    read only = yes\n"
            "    guest ok = no\n"
            "    browseable = no\n"
            f"    valid users = {user}\n"
            "    follow symlinks = no\n"
            "    wide links = no\n")


def _open_private_state(directory: Path, *, owner_uid: int, create: bool) -> int:
    if not directory.is_absolute():
        raise StageError("State directory must be absolute")
    try:
        if create:
            os.mkdir(directory, 0o700)
    except FileExistsError:
        pass
    except OSError as exc:
        raise StageError("Unable to create private staging directory") from exc
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        info = os.fstat(fd)
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != owner_uid or
                info.st_mode & 0o077):
            raise StageError("Staging directory must be private and root-owned")
    except OSError as exc:
        raise StageError("Missing or symlinked SMB staging directory") from exc
    except BaseException:
        if "fd" in locals():
            os.close(fd)
        raise
    return fd


def stage_preview(plan: dict, *, directory: Path = DEFAULT_STATE_DIR,
                  owner_uid: int = 0) -> dict:
    """Create one inactive preview using exclusive, no-follow filesystem access."""
    content = preview_config(plan)  # no writes until *all* plan checks pass
    if os.geteuid() != owner_uid:
        raise StageError("Only the owner of the private staging directory may stage")
    share = plan["share_name"]
    filename = share + ".preview.json"
    record = {
        "kind": "nexus_b011_inactive_smb_preview",
        "active": False,
        "samba_service_enabled": False,
        "configuration_included": False,
        "changes_to_backup_target": False,
        "share_name": share,
        "target_mountpoint": plan["target_mountpoint"],
        "username": plan["username"],
        "minimum_free_gib": plan["minimum_free_gib"],
        "plan_status": plan["status"],
        "smb_conf_preview": content,
        "manual_review_required": True,
        "note": "INACTIVE file, not a Samba include or approved backup repository",
    }
    payload = (json.dumps(record, sort_keys=True, ensure_ascii=True, indent=2)
               + "\n").encode("ascii")
    if len(payload) > MAX_PREVIEW_BYTES:
        raise StageError("Staging preview is oversized")
    dfd = _open_private_state(Path(directory), owner_uid=owner_uid, create=True)
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        try:
            output_fd = os.open(filename, flags, 0o600, dir_fd=dfd)
        except FileExistsError as exc:
            raise StageError("Existing preview must be discarded before restaging") from exc
        try:
            os.fchmod(output_fd, 0o600)
            with os.fdopen(output_fd, "wb") as stream:
                output_fd = -1
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            if output_fd >= 0:
                os.close(output_fd)
            os.unlink(filename, dir_fd=dfd)
            raise
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return {
        "status": "staged_inactive",
        "path": str(Path(directory) / filename),
        "active": False,
        "samba_service_enabled": False,
        "configuration_included": False,
        "changes_to_backup_target": False,
        "content_sha256": hashlib.sha256(payload).hexdigest(),
    }


def discard_preview(share: str, *, directory: Path = DEFAULT_STATE_DIR,
                    owner_uid: int = 0) -> dict:
    """Undo offline staging only; refuses symlinks, hardlinks and weak permissions."""
    if not isinstance(share, str) or not SAFE_NAME.fullmatch(share):
        raise StageError("Invalid staged share name")
    if os.geteuid() != owner_uid:
        raise StageError("Only the owner of the private staging directory may discard")
    filename = share + ".preview.json"
    dfd = _open_private_state(Path(directory), owner_uid=owner_uid, create=False)
    try:
        try:
            info = os.stat(filename, dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError as exc:
            raise StageError("Staged preview does not exist") from exc
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != owner_uid or
                info.st_nlink != 1 or info.st_mode & 0o077):
            raise StageError("Staged preview has unsafe ownership or permissions")
        os.unlink(filename, dir_fd=dfd)
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return {"status": "discarded_inactive_preview",
            "active": False, "samba_service_enabled": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="B011 inactive SMB config preview - never enable or expose shares"
    )
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("preview", "stage"):
        cmd = sub.add_parser(action)
        cmd.add_argument("--target", required=True)
        cmd.add_argument("--share", required=True)
        cmd.add_argument("--user", required=True)
        cmd.add_argument("--minimum-free-gib", type=int, default=10)
        if action == "stage":
            cmd.add_argument("--confirm", required=True)
    discard = sub.add_parser("discard")
    discard.add_argument("--share", required=True)
    discard.add_argument("--confirm", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "discard":
            if args.confirm != f"DISCARD {args.share} PREVIEW":
                raise StageError("Explicit discard confirmation text did not match")
            if os.geteuid() != 0:
                raise StageError("Only root may discard staged previews")
            result = discard_preview(args.share)
        else:
            plan = _validated_plan(target=args.target, share=args.share,
                                   user=args.user, min_gib=args.minimum_free_gib)
            if plan["status"] != "manual_review_required":
                print(json.dumps({"status": "blocked", "warnings": plan["warnings"],
                                  "changes_performed": False}, sort_keys=True))
                return 2
            if args.action == "preview":
                result = {"status": "preview_only", "active": False,
                          "configuration_included": False,
                          "changes_to_backup_target": False,
                          "smb_conf_preview": preview_config(plan)}
            else:
                if args.confirm != f"STAGE {args.share} OFFLINE":
                    raise StageError("Explicit OFFLINE staging confirmation text did not match")
                if os.geteuid() != 0:
                    raise StageError("Only root may write an inactive preview")
                result = stage_preview(plan)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
