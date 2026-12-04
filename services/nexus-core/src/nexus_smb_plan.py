#!/usr/bin/env python3
"""B011 local SMB share *plan only*: never touch Samba, disks or accounts.

This command consumes the existing read-only mount inventory and returns a
conservative, human-reviewable *proposal*. It creates no smb.conf snippets on
disk, does not invoke system commands and never approves a backup destination.
"""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re

_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{2,31}$", re.ASCII)
_USER = re.compile(r"^[a-z][a-z0-9_-]{2,31}$", re.ASCII)
_RESERVED_SHARES = frozenset(("global", "homes", "printers", "print$", "ipc$", "admin$"))
_RESERVED_USERS = frozenset(("root", "nobody", "guest", "daemon", "bin", "sys", "lp", "www-data"))
_MODULE_PATH = Path(__file__).with_name("nexus_backup_targets.py")


def _mount_module():
    """Explicit neighbour import works under python3 -I in the real DEB."""
    spec = spec_from_file_location("_nexus_targets_for_smb_plan", _MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Nexus mount preflight module is missing")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def plan_share(inventory: dict, *, target: str, share_name: str,
               username: str, minimum_free_gib: int = 10) -> dict:
    """Preview strict read-only, named-user SMB policy; always need manual review."""
    if not isinstance(share_name, str) or not _NAME.fullmatch(share_name) or (
            share_name.lower() in _RESERVED_SHARES):
        raise ValueError("Share name must have 3-32 safe ASCII characters and not be reserved")
    if not isinstance(username, str) or not _USER.fullmatch(username) or (
            username.lower() in _RESERVED_USERS):
        raise ValueError("Dedicated Samba username must have 3-32 safe lowercase ASCII characters")
    if (not isinstance(inventory, dict) or inventory.get("api_version") != "v1" or
            inventory.get("source") != "linux_mountinfo_statvfs_read_only" or
            inventory.get("scope") != "nexus_host_local_mounts" or
            inventory.get("data_simulated") is not False or
            inventory.get("privileged_actions") is not False or
            inventory.get("repository_status") != "not_configured" or
            inventory.get("smb_status") != "not_configured"):
        raise ValueError("The host mount inventory is not a trusted read-only preflight")
    if not isinstance(inventory.get("mounts"), list) or len(inventory["mounts"]) > 128:
        raise ValueError("The host mount inventory is incomplete or oversized")
    if any(not isinstance(entry, dict) or
           not isinstance(entry.get("mountpoint"), str) or
           entry.get("eligible_for_automated_backup") is not False or
           entry.get("operator_must_verify_independent_disk") is not True
           for entry in inventory["mounts"]):
        raise ValueError("Malformed or auto-approved mount observation")

    review = _mount_module().review_target(
        inventory, target, minimum_free_gib=minimum_free_gib
    )
    warnings = list(review["warnings"])
    matching = [entry for entry in inventory["mounts"]
                if isinstance(entry, dict) and entry.get("mountpoint") == target]
    if len(matching) == 1 and (
            matching[0].get("eligible_for_automated_backup") is not False or
            matching[0].get("operator_must_verify_independent_disk") is not True):
        warnings.append("untrusted_automatic_backup_approval")
    warnings = list(dict.fromkeys(warnings))
    return {
        "api_version": "v1",
        "kind": "b011_smb_share_dry_run",
        "status": "blocked" if warnings else "manual_review_required",
        "share_name": share_name,
        "target_mountpoint": target,
        "username": username,
        "minimum_free_gib": minimum_free_gib,
        "observed_available_bytes": review["observed_available_bytes"],
        "warnings": warnings,
        "preview_policy": {
            "guest_access": False,
            "read_only": True,
            "browseable": False,
            "follow_symlinks": False,
            "access": "named_user_only",
            "share_path": target,
        },
        "manual_checks": [
            "verify_a_separate_physical_disk_and_stable_mount_identity",
            "verify_root_owned_samba_config_and_directory_ACLs",
            "provision_and_verify_dedicated_local_samba_user",
            "verify_LAN_only_firewall_rules_and_SMB3_configuration",
            "test_Windows_and_Linux_denied_guest_and_read_only_access",
            "test_after_reboot_and_restore_from_an_actual_backup",
        ],
        "automatic_configuration_approved": False,
        "independent_physical_disk_verified": False,
        "changes_performed": False,
        "samba_config_modified": False,
        "samba_service_enabled": False,
        "user_created": False,
        "backup_repository_created": False,
        "note": "This is a dry-run plan, not an active SMB share or an approved backup drive.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Preview a private, read-only SMB share; never write configuration or enable Samba"
    )
    parser.add_argument("--target", required=True, help="Exact existing /mnt, /media or /srv mountpoint")
    parser.add_argument("--share", required=True, help="Proposed private share name (ASCII)")
    parser.add_argument("--user", required=True, help="Proposed dedicated non-root Samba username")
    parser.add_argument("--minimum-free-gib", type=int, default=10,
                        help="Free-space requirement for this read-only review")
    parser.add_argument("--json", action="store_true", help="Print the safe preview as JSON")
    args = parser.parse_args(argv)
    try:
        report = _mount_module().inventory()
        plan = plan_share(report, target=args.target, share_name=args.share,
                          username=args.user, minimum_free_gib=args.minimum_free_gib)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(plan, sort_keys=True, indent=2))
    else:
        print("Nexus B011 SMB plan only - NO changes made")
        print(f"Share: {plan['share_name']}  Mount: {plan['target_mountpoint']}")
        print(f"Named account: {plan['username']}  Read-only: yes  Guest: disabled")
        print(f"Status: {plan['status']}")
        for warning in plan["warnings"]:
            print(f"  Warning: {warning.replace('_', ' ')}")
        print("Not created: Samba share, users, repository, ACLs or firewall changes")
        print("Before any deployment: physical disk, access rules and recovery must be tested")
    return 2 if plan["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
