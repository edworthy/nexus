#!/usr/bin/env python3
"""Nexus Guardian: deterministic, non-destructive folder replica placement planner.

The input lists *reported* existing copies. This module neither discovers, copies,
verifies, mounts, formats, nor deletes files. It MUST NOT be represented as an
active protection or filesystem-recovery implementation.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


class PlanError(ValueError):
    """Invalid policy, incompatible inventory, or unsafe preview request."""


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise PlanError(f"{name} must be a finite non-negative number")
    return float(value)


def validate(spec: dict[str, Any]) -> None:
    if not isinstance(spec, dict):
        raise PlanError("Inventory must be a JSON object")
    if not isinstance(spec.get("drives"), list) or not isinstance(spec.get("folders"), list):
        raise PlanError("Expected arrays named drives and folders")
    ids: set[str] = set()
    for disk in spec["drives"]:
        if not isinstance(disk, dict) or not isinstance(disk.get("id"), str) or not disk["id"] or not isinstance(disk.get("physical_id"), str) or not disk["physical_id"]:
            raise PlanError("Each drive needs id and physical_id")
        if disk["id"] in ids:
            raise PlanError("Duplicate drive id")
        ids.add(disk["id"])
        cap = _number(disk.get("capacity_gib"), "capacity_gib")
        used = _number(disk.get("used_gib"), "used_gib")
        reserve = _number(disk.get("reserve_gib", 0), "reserve_gib")
        if cap <= 0 or used > cap or reserve > cap:
            raise PlanError("Disk capacity, used or reserve is inconsistent")
        for flag in ("healthy", "mounted"):
            if flag in disk and not isinstance(disk[flag], bool):
                raise PlanError(f"{flag} must be a boolean")
    names: set[str] = set()
    for folder in spec["folders"]:
        if not isinstance(folder, dict) or not isinstance(folder.get("name"), str) or not folder["name"].strip():
            raise PlanError("Each folder needs a non-empty name")
        if folder["name"] in names:
            raise PlanError("Duplicate folder name")
        names.add(folder["name"])
        size = _number(folder.get("size_gib"), "size_gib")
        if size <= 0:
            raise PlanError("Folder size must be positive")
        if type(folder.get("copies")) is not int or not 1 <= folder["copies"] <= 3:
            raise PlanError("Folder copies must be 1, 2 or 3")
        if not isinstance(folder.get("observed_on", []), list):
            raise PlanError("observed_on must be an array")
        if any(not isinstance(x, str) for x in folder.get("observed_on", [])):
            raise PlanError("observed_on entries must be drive IDs")
        if len(folder.get("observed_on", [])) != len(set(folder.get("observed_on", []))):
            raise PlanError("A folder cannot appear twice on the same drive")
        if any(drive_id not in ids for drive_id in folder.get("observed_on", [])):
            raise PlanError("Folder references unknown drive")
        if folder.get("priority", "normal") not in ("critical", "normal", "archive"):
            raise PlanError("priority must be critical, normal or archive")


def plan(spec: dict[str, Any], *, lost_drive: str | None = None, add_gib: float = 0) -> dict[str, Any]:
    """Preview extra replica placements, never write to disk or edit the input."""
    validate(spec)
    add_gib = _number(add_gib, "add_gib")
    disk_map = {d["id"]: dict(d) for d in spec["drives"]}
    if lost_drive is not None and lost_drive not in disk_map:
        raise PlanError("Unknown failed drive")
    if add_gib:
        if "new-drive" in disk_map or any(d["physical_id"] == "new-physical-drive" for d in disk_map.values()):
            raise PlanError("Reserved new-drive id already exists")
        disk_map["new-drive"] = {"id": "new-drive", "physical_id": "new-physical-drive", "capacity_gib": add_gib, "used_gib": 0, "reserve_gib": 0, "healthy": True, "mounted": True}
    failed_physical = disk_map[lost_drive]["physical_id"] if lost_drive else None
    available: dict[str, float] = {}
    for disk_id, disk in disk_map.items():
        if (failed_physical is not None and disk["physical_id"] == failed_physical) or not disk.get("healthy", True) or not disk.get("mounted", True):
            continue
        available[disk_id] = max(0., float(disk["capacity_gib"]) - float(disk["used_gib"]) - float(disk.get("reserve_gib", 0)))
    plans: list[dict[str, Any]] = []
    folders = sorted(spec["folders"], key=lambda f: ({"critical": 0, "normal": 1, "archive": 2}[f.get("priority", "normal")], -float(f["size_gib"]), f["name"]))
    for folder in folders:
        size = float(folder["size_gib"])
        observed = [d for d in folder.get("observed_on", []) if d in available]
        physical_seen = {disk_map[d]["physical_id"] for d in observed}
        reported_distinct = len(physical_seen)
        placement = []
        while len(physical_seen) < folder["copies"]:
            eligible = [d for d in available if disk_map[d]["physical_id"] not in physical_seen and available[d] >= size]
            if not eligible:
                break
            selected = max(eligible, key=lambda d: (available[d] - size, d))
            physical_seen.add(disk_map[selected]["physical_id"])
            available[selected] -= size
            placement.append({"drive": selected, "physical_id": disk_map[selected]["physical_id"], "reserved_gib": size})
        final = len(physical_seen)
        plans.append({
            "folder": folder["name"], "priority": folder.get("priority", "normal"),
            "requested_copies": folder["copies"], "reported_independent_copies": reported_distinct,
            "proposed_new_copies": placement, "potential_independent_copies": final,
            "can_meet_policy_in_preview": final >= folder["copies"],
            "missing_after_preview": max(0, folder["copies"] - final),
            "one_drive_loss_survival_reported": reported_distinct >= 2,
            "integrity_verified": False,
        })
    warnings = ["Simulation only: reported copies are unverified; no data was moved or protected."]
    if lost_drive is not None:
        warnings.append(f"Simulated loss of {lost_drive}; all partitions on that physical disk are excluded.")
    if any(not p["can_meet_policy_in_preview"] for p in plans):
        warnings.append("Some desired copy policies cannot be placed on independent healthy disks with sufficient spare space.")
    if any(p["requested_copies"] > 1 and not p["one_drive_loss_survival_reported"] for p in plans):
        warnings.append("At least one important folder has fewer than two distinct reported existing copies.")
    return {
        "mode": "dry_run_only", "lost_drive": lost_drive, "added_drive_gib": add_gib,
        "available_after_reservations_gib": {k: round(v, 2) for k, v in sorted(available.items())},
        "folders": plans, "warnings": warnings,
        "total_proposed_gib": round(sum(x["reserved_gib"] for p in plans for x in p["proposed_new_copies"]), 2),
        "policy_feasible": all(p["can_meet_policy_in_preview"] for p in plans),
        "recovery_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Nexus Guardian: read-only Drive Extender replica planner")
    parser.add_argument("inventory", type=Path, help="Local sample JSON inventory")
    parser.add_argument("--fail-drive", help="Simulate one drive lost (no disk touched)")
    parser.add_argument("--add-gib", type=float, default=0, help="Simulate adding independent capacity (GiB)")
    args = parser.parse_args()
    try:
        result = plan(json.loads(args.inventory.read_text(encoding="utf-8")), lost_drive=args.fail_drive, add_gib=args.add_gib)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
