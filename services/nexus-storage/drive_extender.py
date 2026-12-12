#!/usr/bin/python3 -I
"""Guarded import, persistent mount, mergerfs and allocation manager.

All changing operations are preflighted by nexus-setup-broker, bound to a
short-lived owner approval, rechecked here, and recorded before systemd is
asked to change the live mount state. This helper never formats or moves user
files.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import Any

ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "LANG": "C"}
INVENTORY = Path("/usr/lib/nexus-core/nexus_disks.py")
CONFIG = Path("/etc/nexus-storage/drive-extender.json")
CONFIG_DIR = CONFIG.parent
STATE_DIR = Path("/var/lib/nexus-storage")
SNAPSHOT_DIR = STATE_DIR / "snapshots"
MOUNT_ROOT = Path("/srv/nexus/disks")
POOL_PATH = Path("/srv/nexus-pool")
POOL_UNIT_NAME = "nexus-drive-pool.service"
POOL_UNIT = Path("/etc/systemd/system") / POOL_UNIT_NAME
BRANCH_DIR = ".nexus-pool"
SAFE_ID = re.compile(r"(?:wwid|serial):[A-Za-z0-9_.:+-]{1,128}\Z")
SAFE_UUID = re.compile(r"[A-Za-z0-9-]{1,128}\Z")
SAFE_SNAPSHOT = re.compile(r"[0-9]{10,20}-[0-9a-f]{12}\Z")
SERVICES = {"backups", "docker", "virtual-machines", "media"}
SERVICE_DIRS = {"backups": "backups", "docker": "docker",
                "virtual-machines": "virtual-machines", "media": "media"}
SERVICE_USERS = {"backups": "urbackup", "docker": "root",
                 "virtual-machines": "libvirt-qemu", "media": "owntone"}
MAX_CONFIG = 65536
MAX_PLAN = 65536


class Refused(ValueError):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode("utf-8")


def run(argv: list[str], *, timeout: int = 20, check: bool = True) -> subprocess.CompletedProcess[str]:
    if not argv or any(not isinstance(item, str) or "\x00" in item for item in argv):
        raise Refused("A fixed system command could not be constructed.")
    try:
        result = subprocess.run(argv, env=ENV, stdin=subprocess.DEVNULL,
                                text=True, capture_output=True, timeout=timeout,
                                check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused("A required storage utility could not be started.") from exc
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip().splitlines()
        raise Refused("A required storage operation failed: " +
                      (detail[-1][:240] if detail else "command failed"))
    return result


def inventory() -> dict[str, Any]:
    if INVENTORY.is_symlink() or not INVENTORY.is_file():
        raise Refused("The read-only disk identity inventory is unavailable.")
    info = INVENTORY.stat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
            info.st_mode & 0o022 or info.st_size > 2 * 1024 * 1024):
        raise Refused("The read-only disk identity inventory is not trusted.")
    spec = importlib.util.spec_from_file_location("_nexus_drive_inventory", INVENTORY)
    if spec is None or spec.loader is None:
        raise Refused("The read-only disk identity inventory could not be loaded.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.inventory(require_root_snapshot=False)
    if (not isinstance(report, dict) or report.get("status") != "available" or
            report.get("inventory_truncated") or not isinstance(report.get("disks"), list)):
        raise Refused("Disk inventory is unavailable or incomplete; storage changes are disabled.")
    return report


def root_disk_ids(report: dict[str, Any]) -> set[str]:
    source = run(["findmnt", "--evaluate", "--noheadings", "--raw", "--target", "/",
                  "--output", "SOURCE"], check=False).stdout.strip()
    source = source.splitlines()[0].split("[", 1)[0] if source else ""
    if not source.startswith("/dev/"):
        raise Refused("The operating-system disk could not be identified; storage changes are disabled.")
    rows = json.loads(run(["lsblk", "--json", "--inverse", "--tree", "--paths",
                           "--output", "NAME,TYPE", source]).stdout).get("blockdevices")
    physical: set[str] = set()

    def walk(items: Any) -> None:
        if not isinstance(items, list):
            raise Refused("The operating-system disk chain is incomplete.")
        for row in items:
            if not isinstance(row, dict):
                raise Refused("The operating-system disk chain is incomplete.")
            if row.get("type") == "disk" and isinstance(row.get("name"), str):
                physical.add(Path(row["name"]).name)
            children = row.get("children") or []
            if children:
                walk(children)

    walk(rows)
    identities = {disk.get("stable_id") for disk in report["disks"]
                  if disk.get("name") in physical and
                  disk.get("identity_status") == "unique_reported" and
                  isinstance(disk.get("stable_id"), str)}
    if not physical or len(identities) != len(physical):
        raise Refused("The operating-system disk chain lacks complete unique identities.")
    return identities


def selected_disk(report: dict[str, Any], stable_id: str) -> dict[str, Any]:
    if not isinstance(stable_id, str) or not SAFE_ID.fullmatch(stable_id):
        raise Refused("A valid stable physical disk identity is required.")
    matches = [disk for disk in report["disks"] if disk.get("stable_id") == stable_id]
    if len(matches) != 1 or matches[0].get("identity_status") != "unique_reported":
        raise Refused("The selected physical disk identity is missing, duplicated or ambiguous.")
    disk = matches[0]
    if disk.get("read_only") is not False or disk.get("removable") is not False:
        raise Refused("Only writable, non-removable data disks can be imported.")
    if disk.get("smart", {}).get("status") == "available" and disk.get("smart", {}).get("health") == "failed":
        raise Refused("The selected disk reports failed SMART health.")
    if stable_id in root_disk_ids(report):
        raise Refused("The operating-system disk cannot be imported into Drive Extender.")
    return disk


def drive_mountpoint(stable_id: str) -> Path:
    token = hashlib.sha256(stable_id.encode("ascii")).hexdigest()[:20]
    return MOUNT_ROOT / ("drive-" + token)


def service_principal(service: str) -> dict[str, Any] | None:
    name = SERVICE_USERS[service]
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        return None
    return {"name": name, "uid": account.pw_uid, "gid": account.pw_gid}


def mount_unit_name(path: Path) -> str:
    return run(["systemd-escape", "--path", "--suffix=mount", str(path)]).stdout.strip()


def block_uuid(device: str) -> tuple[str, str]:
    path = Path("/dev") / device
    try:
        info = path.stat()
    except OSError as exc:
        raise Refused("The selected filesystem device is no longer available.") from exc
    if not stat.S_ISBLK(info.st_mode):
        raise Refused("The selected filesystem device is not a block device.")
    props = run(["blkid", "--probe", "--output", "export", str(path)], check=False)
    if props.returncode != 0:
        raise Refused("The selected existing filesystem could not be read safely.")
    values = dict(line.split("=", 1) for line in props.stdout.splitlines() if "=" in line)
    uuid, filesystem = values.get("UUID", ""), values.get("TYPE", "")
    if not SAFE_UUID.fullmatch(uuid) or filesystem not in {"ext4", "xfs"}:
        raise Refused("Only existing ext4 and XFS filesystems with a readable UUID are supported.")
    return uuid, filesystem


def imported_drive(report: dict[str, Any], stable_id: str, filesystem_uuid: str) -> dict[str, Any]:
    disk = selected_disk(report, stable_id)
    if not SAFE_UUID.fullmatch(filesystem_uuid):
        raise Refused("A valid filesystem UUID is required.")
    matches = [part for part in disk.get("partitions", [])
               if part.get("filesystem_uuid") == filesystem_uuid]
    if len(matches) != 1:
        raise Refused("The selected UUID is not uniquely associated with the selected physical disk.")
    partition = matches[0]
    filesystem = partition.get("filesystem")
    if filesystem not in {"ext4", "xfs"}:
        raise Refused("Only existing ext4 and XFS filesystems can be imported in this build.")
    if (partition.get("mount_status") != "unmounted_in_service_namespace" or
            partition.get("mountpoints")):
        raise Refused("The selected filesystem is mounted or its mount state is unknown.")
    observed_uuid, observed_fs = block_uuid(partition.get("name", ""))
    if observed_uuid != filesystem_uuid or observed_fs != filesystem:
        raise Refused("The live filesystem UUID or type changed; refresh the disk inventory.")
    path = drive_mountpoint(stable_id)
    return {"stable_id": stable_id, "model": str(disk.get("model") or disk.get("name") or "Unknown")[:128],
            "device": partition["name"], "filesystem_uuid": filesystem_uuid,
            "filesystem": filesystem, "size_bytes": partition.get("size_bytes"),
            "mountpoint": str(path), "unit_name": mount_unit_name(path)}


def load_config(*, missing_ok: bool = False) -> dict[str, Any] | None:
    try:
        info = CONFIG.lstat()
    except FileNotFoundError:
        if missing_ok:
            return None
        raise Refused("No managed Drive Extender configuration exists.")
    except OSError as exc:
        raise Refused("The Drive Extender configuration is unavailable.") from exc
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or
            info.st_size > MAX_CONFIG):
        raise Refused("The Drive Extender configuration has unsafe ownership, permissions or size.")
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise Refused("The Drive Extender configuration is unreadable or invalid.") from exc
    if (not isinstance(data, dict) or data.get("schema_version") != 1 or
            not isinstance(data.get("drives"), list) or
            not isinstance(data.get("allocations"), dict)):
        raise Refused("The Drive Extender configuration uses an unsupported schema.")
    digest = data.get("config_sha256")
    expected = hashlib.sha256(canonical({key: value for key, value in data.items()
                                         if key != "config_sha256"})).hexdigest()
    if not isinstance(digest, str) or not hmac.compare_digest(digest, expected):
        raise Refused("The Drive Extender configuration checksum is invalid.")
    return data


def ensure_root_dir(path: Path, mode: int = 0o755) -> None:
    if path.is_symlink():
        raise Refused(f"{path} may not be a symlink.")
    if path.exists():
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise Refused(f"{path} must be a real, root-owned directory with safe permissions.")
        return
    parent = path.parent
    if parent != path:
        ensure_root_dir(parent)
    path.mkdir(mode=mode)
    os.chown(path, 0, 0)
    os.chmod(path, mode)


def validate_config_snapshot(data: Any) -> dict[str, Any]:
    if (not isinstance(data, dict) or data.get("schema_version") != 1 or
            not isinstance(data.get("drives"), list) or
            not isinstance(data.get("allocations"), dict)):
        raise Refused("The saved Drive Extender configuration uses an unsupported schema.")
    digest = data.get("config_sha256")
    expected = hashlib.sha256(canonical({key: value for key, value in data.items()
                                         if key != "config_sha256"})).hexdigest()
    if not isinstance(digest, str) or not hmac.compare_digest(digest, expected):
        raise Refused("The saved Drive Extender configuration checksum is invalid.")
    return data


def atomic_write(path: Path, raw: bytes, mode: int = 0o644) -> None:
    if path.is_symlink():
        raise Refused(f"Refusing to replace symlinked file {path}.")
    if path.exists():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise Refused(f"Refusing to replace untrusted file {path}.")
    ensure_root_dir(path.parent, 0o755)
    fd, temp = tempfile.mkstemp(prefix=".nexus-drive-", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        os.fchown(fd, 0, 0)
        with os.fdopen(fd, "wb", closefd=True) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        dfd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def read_unit(path: Path) -> str | None:
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink():
        raise Refused(f"Refusing symlinked systemd unit {path}.")
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > 32768:
        raise Refused(f"Systemd unit {path.name} is not a trusted regular file.")
    return path.read_text(encoding="utf-8")


def save_snapshot(operation: str) -> str | None:
    try:
        current = load_config(missing_ok=True)
    except Refused:
        if operation != "recovery":
            raise
        current = None
    if current is None:
        return None
    units: dict[str, str] = {}
    for drive in current.get("drives", []):
        name = drive.get("unit_name")
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.@:-]{1,255}\.mount", name):
            raw = read_unit(Path("/etc/systemd/system") / name)
            if raw is not None:
                units[name] = raw
    if current.get("pool"):
        raw = read_unit(POOL_UNIT)
        if raw is not None:
            units[POOL_UNIT_NAME] = raw
    body = {"source": "nexus_drive_extender_snapshot", "schema_version": 1,
            "created_epoch": int(time.time()), "operation": operation,
            "config": current, "units": units}
    digest = hashlib.sha256(canonical(body)).hexdigest()
    snapshot_id = f"{int(time.time()):010d}-{digest[:12]}"
    body["snapshot_id"] = snapshot_id
    body["snapshot_sha256"] = digest
    ensure_root_dir(STATE_DIR, 0o700)
    ensure_root_dir(SNAPSHOT_DIR, 0o700)
    path = SNAPSHOT_DIR / (snapshot_id + ".json")
    if path.exists() or path.is_symlink():
        raise Refused("A storage recovery snapshot already uses this identifier.")
    atomic_write(path, json.dumps(body, sort_keys=True, indent=2).encode() + b"\n", 0o600)
    return snapshot_id


def snapshots() -> list[dict[str, Any]]:
    if SNAPSHOT_DIR.is_symlink() or not SNAPSHOT_DIR.is_dir():
        return []
    result = []
    for path in sorted(SNAPSHOT_DIR.glob("*.json"), reverse=True)[:20]:
        try:
            if path.is_symlink() or not SAFE_SNAPSHOT.fullmatch(path.stem):
                continue
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_size > MAX_CONFIG * 2:
                continue
            value = json.loads(path.read_text(encoding="utf-8"))
            if (value.get("source") != "nexus_drive_extender_snapshot" or
                    value.get("snapshot_id") != path.stem or not isinstance(value.get("config"), dict)):
                continue
            digest = value.get("snapshot_sha256")
            body = {key: item for key, item in value.items()
                    if key not in {"snapshot_id", "snapshot_sha256"}}
            if hashlib.sha256(canonical(body)).hexdigest() != digest:
                continue
            result.append({"snapshot_id": path.stem, "created_epoch": value.get("created_epoch"),
                           "operation": value.get("operation", "unknown")})
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
    return result


def mount_observation(path: str) -> dict[str, str] | None:
    result = run(["findmnt", "--json", "--noheadings", "--mountpoint", path,
                  "--output", "TARGET,SOURCE,FSTYPE,UUID"], check=False)
    if result.returncode != 0:
        return None
    try:
        rows = json.loads(result.stdout).get("filesystems", [])
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    if len(rows) != 1 or rows[0].get("target") != path:
        return None
    return {key: str(rows[0].get(key) or "") for key in ("target", "source", "fstype", "uuid")}


def verify_drive(drive: dict[str, Any], report: dict[str, Any]) -> tuple[bool, str]:
    try:
        observed = imported_drive(report, drive.get("stable_id", ""), drive.get("filesystem_uuid", ""))
    except Refused as exc:
        # Imported filesystems are expected to be mounted after setup, so verify
        # their identity through inventory and blkid without requiring unmounted state.
        disk = selected_disk(report, drive.get("stable_id", ""))
        parts = [part for part in disk.get("partitions", [])
                 if part.get("filesystem_uuid") == drive.get("filesystem_uuid")]
        if len(parts) != 1 or parts[0].get("filesystem") != drive.get("filesystem"):
            return False, str(exc)
        part = parts[0]
        try:
            uuid, filesystem = block_uuid(part.get("name", ""))
        except Refused as inner:
            return False, str(inner)
        if uuid != drive.get("filesystem_uuid") or filesystem != drive.get("filesystem"):
            return False, "The live filesystem UUID or type no longer matches the saved configuration."
        observed = {"mountpoint": drive.get("mountpoint"), "unit_name": drive.get("unit_name"),
                    "stable_id": drive.get("stable_id"), "filesystem_uuid": uuid,
                    "filesystem": filesystem}
    live = mount_observation(str(drive.get("mountpoint", "")))
    if (live is None or live["fstype"] != observed["filesystem"] or
            live["uuid"] != observed["filesystem_uuid"]):
        return False, "The saved data volume is not mounted from its expected filesystem UUID."
    unit_path = Path("/etc/systemd/system") / str(drive.get("unit_name", ""))
    raw = read_unit(unit_path)
    if raw is None or hashlib.sha256(raw.encode()).hexdigest() != drive.get("unit_sha256"):
        return False, "The persistent mount unit is missing or differs from the saved checksum."
    return True, "validated"


def orphaned_units(expected: set[str]) -> list[str]:
    directory = Path("/etc/systemd/system")
    found = [path.name for path in directory.glob("srv-nexus-disks-drive-*.mount")
             if path.name not in expected]
    if POOL_UNIT.exists() and POOL_UNIT_NAME not in expected:
        found.append(POOL_UNIT_NAME)
    return sorted(found)


def status_report() -> dict[str, Any]:
    try:
        config = load_config(missing_ok=True)
    except Refused as exc:
        return {"source": "nexus_drive_extender_status", "data_simulated": False,
                "state": "invalid", "valid": False, "errors": [str(exc)],
                "drives": [], "pool": None, "allocations": {},
                "recovery": {"snapshots": snapshots()}}
    if config is None:
        orphaned = orphaned_units(set())
        if orphaned:
            return {"source": "nexus_drive_extender_status", "data_simulated": False,
                    "state": "degraded", "valid": False,
                    "errors": ["Unmanaged Nexus storage units need manual review: " + ", ".join(orphaned)],
                    "drives": [], "pool": None, "allocations": {},
                    "recovery": {"snapshots": snapshots()}}
        return {"source": "nexus_drive_extender_status", "data_simulated": False,
                "state": "not_configured", "valid": True, "errors": [], "drives": [],
                "pool": None, "allocations": {}, "recovery": {"snapshots": snapshots()}}
    errors: list[str] = []
    expected_units = {drive.get("unit_name") for drive in config.get("drives", [])
                      if isinstance(drive, dict) and isinstance(drive.get("unit_name"), str)}
    if config.get("pool"):
        expected_units.add(POOL_UNIT_NAME)
    orphaned = orphaned_units(expected_units)
    if orphaned:
        errors.append("Unmanaged Nexus storage units need manual review: " + ", ".join(orphaned))
    drives_out = []
    try:
        report = inventory()
        for drive in config.get("drives", []):
            if not isinstance(drive, dict):
                errors.append("A saved drive record is invalid.")
                continue
            ok, reason = verify_drive(drive, report)
            free_bytes = None
            if ok:
                try:
                    stats = os.statvfs(drive["mountpoint"])
                    free_bytes = int(stats.f_bavail * stats.f_frsize)
                except OSError:
                    ok, reason = False, "Free capacity could not be observed."
            drives_out.append({"stable_id": drive.get("stable_id"), "model": drive.get("model"),
                               "filesystem": drive.get("filesystem"), "filesystem_uuid": drive.get("filesystem_uuid"),
                               "mountpoint": drive.get("mountpoint"), "size_bytes": drive.get("size_bytes"),
                               "available_bytes": free_bytes, "valid": ok, "status": reason})
            if not ok:
                errors.append(f"{drive.get('mountpoint', 'A managed drive')} needs review: {reason}")
    except Refused as exc:
        errors.append(str(exc))
    pool_out = None
    pool = config.get("pool")
    if pool:
        try:
            raw = read_unit(POOL_UNIT)
            active = run(["systemctl", "is-active", POOL_UNIT_NAME], check=False).stdout.strip() == "active"
            mounted = run(["findmnt", "--noheadings", "--raw", "--mountpoint", str(POOL_PATH),
                           "--output", "FSTYPE"], check=False).stdout.strip() == "fuse.mergerfs"
            valid_unit = raw is not None and hashlib.sha256(raw.encode()).hexdigest() == pool.get("unit_sha256")
        except (Refused, OSError, subprocess.SubprocessError):
            active = mounted = valid_unit = False
        pool_valid = active and mounted and valid_unit and not errors
        pool_out = {"mountpoint": str(POOL_PATH), "active": active, "mounted": mounted,
                    "unit_valid": valid_unit, "members": pool.get("stable_ids", []),
                    "valid": pool_valid, "status": "ready" if pool_valid else "degraded"}
        if not pool_valid:
            errors.append("The mergerfs service, mountpoint or saved unit needs review.")
    allocations_out = {}
    for service, entry in config.get("allocations", {}).items():
        if service not in SERVICES or not isinstance(entry, dict):
            errors.append("A saved application allocation is invalid.")
            continue
        path = entry.get("path")
        exists = isinstance(path, str) and not Path(path).is_symlink() and Path(path).is_dir()
        principal = None
        try:
            principal = pwd.getpwnam(SERVICE_USERS[service])
        except KeyError:
            pass
        actual_uid = None
        if exists:
            try:
                actual_uid = Path(path).stat().st_uid
            except OSError:
                exists = False
        owner = None
        if actual_uid is not None:
            try:
                owner = pwd.getpwuid(actual_uid).pw_name
            except KeyError:
                owner = str(actual_uid)
        valid = exists and (principal is None or actual_uid == principal.pw_uid)
        state = ("directory_missing" if not exists else
                 "service_account_not_installed" if principal is None else
                 "owner_mismatch" if not valid else "ready")
        allocations_out[service] = {"path": path, "target": entry.get("target"),
                                    "service_user": SERVICE_USERS[service], "owner": owner,
                                    "valid": valid, "status": state}
        if not valid:
            errors.append(f"The {service} storage allocation directory needs review ({state}).")
    return {"source": "nexus_drive_extender_status", "data_simulated": False,
            "state": "ready" if not errors else "degraded", "valid": not errors,
            "errors": errors, "drives": drives_out, "pool": pool_out,
            "allocations": allocations_out,
            "recovery": {"snapshots": snapshots()}}


def make_plan(operation: str, request: dict[str, Any], nonce: str | None = None) -> dict[str, Any]:
    if operation not in {"import", "pool", "allocation", "recover"} or not isinstance(request, dict):
        raise Refused("Unsupported Drive Extender operation.")
    nonce = nonce or os.urandom(8).hex()
    if not re.fullmatch(r"[0-9a-f]{16}", nonce):
        raise Refused("The storage plan nonce is invalid.")
    report = inventory()
    observations: dict[str, Any]
    if operation == "import":
        if set(request) != {"stable_id", "filesystem_uuid"}:
            raise Refused("The import request has unexpected fields.")
        disk = imported_drive(report, request["stable_id"], request["filesystem_uuid"])
        config = load_config(missing_ok=True)
        if config and any(d.get("stable_id") == disk["stable_id"]
                          for d in config["drives"] if isinstance(d, dict)):
            raise Refused("This physical disk is already managed by Drive Extender.")
        target = Path(disk["mountpoint"])
        if target.exists() or target.is_symlink():
            if target.is_symlink() or not target.is_dir() or any(target.iterdir()):
                raise Refused("The generated mountpoint already exists and is not an empty directory.")
        observations = {"drive": disk, "effect": "mount existing filesystem; no format, copy or move"}
        phrase = f"IMPORT EXISTING DISK {disk['stable_id']}"
    elif operation == "pool":
        if set(request) != {"stable_ids"}:
            raise Refused("The pool request has unexpected fields.")
        stable_ids = request["stable_ids"]
        config = load_config()
        if not isinstance(stable_ids, list) or not 2 <= len(stable_ids) <= 16 or len(set(stable_ids)) != len(stable_ids):
            raise Refused("Choose at least two distinct imported physical disks for a mergerfs pool.")
        if config.get("pool"):
            raise Refused("A Drive Extender pool is already configured; validate or recover it first.")
        if shutil.which("mergerfs", path=ENV["PATH"]) is None or shutil.which("fusermount3", path=ENV["PATH"]) is None:
            raise Refused("mergerfs and fuse3 must be installed before creating the pool.")
        members = []
        for stable_id in stable_ids:
            drive = next((item for item in config["drives"] if item.get("stable_id") == stable_id), None)
            if drive is None:
                raise Refused("Every selected pool member must first be imported and persistently mounted.")
            try:
                ok, reason = verify_drive(drive, report)
            except Refused as exc:
                ok, reason = False, str(exc)
            if not ok:
                raise Refused("A selected pool member is not ready: " + reason)
            members.append(drive)
        if len({m["stable_id"] for m in members}) != len(members):
            raise Refused("Partitions on one physical drive cannot count as separate pool members.")
        if POOL_UNIT.exists() or POOL_UNIT.is_symlink():
            raise Refused("A different pool service already exists; Nexus will not replace it.")
        if POOL_PATH.is_symlink() or (POOL_PATH.exists() and (not POOL_PATH.is_dir() or any(POOL_PATH.iterdir()))):
            raise Refused("The pool mountpoint is already in use and will not be replaced.")
        observations = {"members": members, "pool_mountpoint": str(POOL_PATH),
                        "effect": "create mergerfs view; existing files remain in place"}
        phrase = "CREATE MERGERFS POOL"
    elif operation == "allocation":
        if set(request) != {"allocations"} or not isinstance(request["allocations"], dict):
            raise Refused("The allocation request is invalid.")
        config = load_config()
        allocations = request["allocations"]
        if not allocations or set(allocations) - SERVICES:
            raise Refused("Choose one or more supported storage destinations.")
        planned = {}
        for service, target in allocations.items():
            if not isinstance(target, str):
                raise Refused("Every application target must be a managed disk or the mergerfs pool.")
            if target == "pool":
                if not config.get("pool"):
                    raise Refused("The mergerfs pool must be created and validated before assigning it.")
                target_path = str(POOL_PATH)
            else:
                drive = next((item for item in config["drives"] if item.get("stable_id") == target), None)
                if drive is None:
                    raise Refused("An application target is not an imported Drive Extender disk.")
                ok, reason = verify_drive(drive, report)
                if not ok:
                    raise Refused("An application target is not ready: " + reason)
                target_path = drive["mountpoint"]
            path = str(Path(target_path) / SERVICE_DIRS[service])
            folder = Path(path)
            if folder.is_symlink():
                raise Refused(f"The {service} destination is a symlink.")
            if folder.exists() and not folder.is_dir():
                raise Refused(f"The {service} destination exists but is not a directory.")
            old = config.get("allocations", {}).get(service)
            if folder.exists() and any(folder.iterdir()) and (not isinstance(old, dict) or old.get("path") != path):
                raise Refused(f"The {service} destination contains files; Nexus will not adopt or move them automatically.")
            principal = service_principal(service)
            planned[service] = {"target": target, "path": path,
                                "service_user": SERVICE_USERS[service],
                                "service_account_available": principal is not None,
                                "service_uid": principal["uid"] if principal else None,
                                "service_gid": principal["gid"] if principal else None}
        observations = {"allocations": planned,
                        "effect": "create dedicated application directories; existing data is not moved"}
        phrase = "ALLOCATE APPLICATION STORAGE"
    else:
        if set(request) != {"snapshot_id"} or not isinstance(request["snapshot_id"], str) or not SAFE_SNAPSHOT.fullmatch(request["snapshot_id"]):
            raise Refused("Choose a valid saved storage recovery snapshot.")
        path = SNAPSHOT_DIR / (request["snapshot_id"] + ".json")
        if path.is_symlink() or not path.is_file():
            raise Refused("The selected recovery snapshot is unavailable.")
        value = read_snapshot(request["snapshot_id"])
        validate_config_snapshot(value.get("config"))
        observations = {"snapshot_id": request["snapshot_id"],
                        "snapshot_sha256": value["snapshot_sha256"],
                        "effect": "restore saved Nexus configuration and managed systemd units; no file data is moved"}
        phrase = "RESTORE STORAGE CONFIGURATION"
    body = {"source": "nexus_drive_extender_plan", "schema_version": 1,
            "operation": operation, "request": request, "nonce": nonce,
            "observations": observations}
    digest = hashlib.sha256(canonical(body)).hexdigest()
    body["created_epoch"] = int(time.time())
    body["plan_sha256"] = digest
    body["confirmation_phrase"] = f"{phrase} {digest[:8].upper()}"
    return body


def checked_plan(plan: dict[str, Any]) -> dict[str, Any]:
    if (not isinstance(plan, dict) or plan.get("source") != "nexus_drive_extender_plan" or
            plan.get("schema_version") != 1 or not isinstance(plan.get("operation"), str) or
            not isinstance(plan.get("request"), dict) or not re.fullmatch(r"[0-9a-f]{16}", str(plan.get("nonce", "")))):
        raise Refused("The saved Drive Extender plan is invalid.")
    fresh = make_plan(plan["operation"], plan["request"], nonce=plan["nonce"])
    if (fresh.get("plan_sha256") != plan.get("plan_sha256") or
            fresh.get("confirmation_phrase") != plan.get("confirmation_phrase")):
        raise Refused("Storage inventory or configuration changed after review; prepare a new plan.")
    return fresh


def mount_unit(drive: dict[str, Any]) -> str:
    return (f"[Unit]\nDescription=Nexus imported data volume {drive['stable_id']}\n"
            "Before=local-fs.target\n\n[Mount]\n"
            f"What=/dev/disk/by-uuid/{drive['filesystem_uuid']}\n"
            f"Where={drive['mountpoint']}\nType={drive['filesystem']}\n"
            "Options=defaults,nofail,nodev,nosuid,x-systemd.device-timeout=30s\n\n"
            "[Install]\nWantedBy=local-fs.target\n")


def write_config(config: dict[str, Any]) -> None:
    config["updated_epoch"] = int(time.time())
    config["config_sha256"] = hashlib.sha256(canonical({k: v for k, v in config.items()
                                                       if k != "config_sha256"})).hexdigest()
    atomic_write(CONFIG, json.dumps(config, sort_keys=True, indent=2).encode() + b"\n", 0o640)


def base_config() -> dict[str, Any]:
    return load_config(missing_ok=True) or {"schema_version": 1, "drives": [],
                                           "pool": None, "allocations": {}}


def apply_import(plan: dict[str, Any]) -> dict[str, Any]:
    drive = plan["observations"]["drive"]
    report = inventory()
    fresh = imported_drive(report, drive["stable_id"], drive["filesystem_uuid"])
    if fresh != drive:
        raise Refused("The selected disk changed after approval; no mount configuration was written.")
    config = base_config()
    if any(item.get("stable_id") == drive["stable_id"] for item in config["drives"]):
        raise Refused("The selected disk was imported by another operation.")
    ensure_root_dir(MOUNT_ROOT)
    mountpoint = Path(drive["mountpoint"])
    created_mountpoint = False
    if not mountpoint.exists():
        mountpoint.mkdir(mode=0o755)
        os.chown(mountpoint, 0, 0)
        created_mountpoint = True
    elif mountpoint.is_symlink() or not mountpoint.is_dir() or any(mountpoint.iterdir()):
        raise Refused("The generated mountpoint is no longer empty; no files were changed.")
    unit_path = Path("/etc/systemd/system") / drive["unit_name"]
    if unit_path.exists() or unit_path.is_symlink():
        if created_mountpoint:
            mountpoint.rmdir()
        raise Refused("A systemd mount unit already exists; Nexus will not replace it.")
    snapshot_id = save_snapshot("import")
    raw = mount_unit(drive)
    drive["unit_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
    config["drives"].append(drive)
    try:
        atomic_write(unit_path, raw.encode(), 0o644)
        write_config(config)
        run(["systemctl", "daemon-reload"], timeout=60)
        run(["systemctl", "enable", drive["unit_name"]], timeout=60)
        run(["systemctl", "start", drive["unit_name"]], timeout=120)
        live = mount_observation(drive["mountpoint"])
        if live is None or live["uuid"] != drive["filesystem_uuid"] or live["fstype"] != drive["filesystem"]:
            raise Refused("The filesystem was not mounted from the reviewed UUID; inspect the disk state.")
    except (OSError, subprocess.SubprocessError, Refused):
        # Keep the record and unit if systemd may have mounted the volume. This
        # lets status and the recovery screen explain a partial operation safely.
        raise
    return {"operation": "import", "mountpoint": drive["mountpoint"],
            "snapshot_id": snapshot_id, "formatted": False, "data_moved": False}


def pool_unit(members: list[dict[str, Any]]) -> str:
    mount_units = sorted({member["unit_name"] for member in members})
    branches = [str(Path(member["mountpoint"]) / BRANCH_DIR) for member in members]
    return ("[Unit]\nDescription=Nexus Drive Extender mergerfs pool\n"
            f"BindsTo={' '.join(mount_units)}\nAfter=local-fs.target {' '.join(mount_units)}\n"
            f"RequiresMountsFor={' '.join(branches)}\n\n[Service]\nType=simple\nUser=root\nGroup=root\n"
            "UMask=0022\nExecStartPre=/usr/bin/nexus-drive-extender verify-pool\n"
            f"ExecStart=/usr/bin/mergerfs -f -o allow_other,default_permissions,use_ino,cache.files=off,category.create=pfrd,func.getattr=newest,dropcacheonclose=false {':'.join(branches)} {POOL_PATH}\n"
            f"ExecStop=/usr/bin/fusermount3 -u {POOL_PATH}\nRestart=no\n\n"
            "[Install]\nWantedBy=multi-user.target\n")


def apply_pool(plan: dict[str, Any]) -> dict[str, Any]:
    config = base_config()
    members = plan["observations"]["members"]
    report = inventory()
    for member in members:
        saved = next((item for item in config["drives"] if item.get("stable_id") == member["stable_id"]), None)
        if saved is None or saved != member:
            raise Refused("A selected member changed after approval; the pool was not created.")
        ok, reason = verify_drive(saved, report)
        if not ok:
            raise Refused("A selected member is no longer ready: " + reason)
    ensure_root_dir(Path("/srv"))
    created_branches: list[Path] = []
    for member in members:
        branch = Path(member["mountpoint"]) / BRANCH_DIR
        if branch.is_symlink():
            raise Refused("A mergerfs branch directory is symlinked.")
        if branch.exists():
            if not branch.is_dir() or any(branch.iterdir()):
                raise Refused("A mergerfs branch directory already contains data; Nexus will not expose it automatically.")
        else:
            branch.mkdir(mode=0o755)
            os.chown(branch, 0, 0)
            created_branches.append(branch)
    if POOL_PATH.exists():
        if POOL_PATH.is_symlink() or not POOL_PATH.is_dir() or any(POOL_PATH.iterdir()):
            raise Refused("The pool mountpoint is no longer a new empty directory.")
    else:
        POOL_PATH.mkdir(mode=0o755)
        os.chown(POOL_PATH, 0, 0)
    snapshot_id = save_snapshot("pool")
    raw = pool_unit(members)
    pool_info = {"stable_ids": [member["stable_id"] for member in members],
                 "mountpoint": str(POOL_PATH),
                 "unit_sha256": hashlib.sha256(raw.encode()).hexdigest()}
    config["pool"] = pool_info
    try:
        atomic_write(POOL_UNIT, raw.encode(), 0o644)
        write_config(config)
        run(["systemctl", "daemon-reload"], timeout=60)
        run(["systemctl", "enable", "--now", POOL_UNIT_NAME], timeout=120)
        active = run(["systemctl", "is-active", POOL_UNIT_NAME], check=False).stdout.strip()
        fstype = run(["findmnt", "--noheadings", "--raw", "--mountpoint", str(POOL_PATH),
                      "--output", "FSTYPE"], check=False).stdout.strip()
        if active != "active" or fstype != "fuse.mergerfs":
            raise Refused("The mergerfs service did not become active; configuration is retained for review.")
    except (OSError, subprocess.SubprocessError, Refused):
        raise
    return {"operation": "pool", "mountpoint": str(POOL_PATH),
            "snapshot_id": snapshot_id, "members": pool_info["stable_ids"],
            "files_moved": False, "redundancy": False}


def target_root(target: str, config: dict[str, Any]) -> Path:
    if target == "pool":
        if not config.get("pool"):
            raise Refused("The mergerfs pool is not configured.")
        verify_pool()
        fstype = run(["findmnt", "--noheadings", "--raw", "--mountpoint", str(POOL_PATH),
                      "--output", "FSTYPE"], check=False).stdout.strip()
        if fstype != "fuse.mergerfs":
            raise Refused("The mergerfs pool is not mounted and validated.")
        return POOL_PATH
    drive = next((item for item in config["drives"] if item.get("stable_id") == target), None)
    if drive is None:
        raise Refused("The allocation target is not an imported physical disk.")
    ok, reason = verify_drive(drive, inventory())
    if not ok:
        raise Refused("The allocation target needs review: " + reason)
    return Path(drive["mountpoint"])


def apply_allocations(plan: dict[str, Any]) -> dict[str, Any]:
    config = base_config()
    planned = plan["observations"]["allocations"]
    results = {}
    snapshot_id = save_snapshot("allocation")
    for service, allocation in planned.items():
        target = allocation["target"]
        root = target_root(target, config)
        path = root / SERVICE_DIRS[service]
        if str(path) != allocation["path"]:
            raise Refused("An application storage path changed after review.")
        principal = service_principal(service)
        if (allocation.get("service_user") != SERVICE_USERS[service] or
                allocation.get("service_account_available") is not (principal is not None) or
                allocation.get("service_uid") != (principal["uid"] if principal else None) or
                allocation.get("service_gid") != (principal["gid"] if principal else None)):
            raise Refused("The application service account changed after review.")
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise Refused(f"The {service} destination is not a safe directory.")
        empty_or_new = not path.exists() or not any(path.iterdir())
        if not path.exists():
            path.mkdir(mode=0o750)
        if empty_or_new:
            os.chown(path, principal["uid"] if principal else 0,
                     principal["gid"] if principal else 0)
            os.chmod(path, 0o750)
        config.setdefault("allocations", {})[service] = {
            "target": target, "path": str(path),
            "service_user": principal["name"] if principal else None}
        results[service] = str(path)
    write_config(config)
    return {"operation": "allocation", "allocations": results,
            "snapshot_id": snapshot_id, "existing_files_moved": False,
            "application_data_root_changed": False}


def read_snapshot(snapshot_id: str) -> dict[str, Any]:
    if not SAFE_SNAPSHOT.fullmatch(snapshot_id):
        raise Refused("The recovery snapshot identifier is invalid.")
    path = SNAPSHOT_DIR / (snapshot_id + ".json")
    if path.is_symlink() or not path.is_file():
        raise Refused("The recovery snapshot is unavailable.")
    info = path.stat()
    if info.st_uid != 0 or info.st_mode & 0o077 or info.st_size > MAX_CONFIG * 2:
        raise Refused("The recovery snapshot has unsafe permissions or size.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("snapshot_id") != snapshot_id:
        raise Refused("The recovery snapshot identifier does not match the file.")
    body = {key: item for key, item in value.items()
            if key not in {"snapshot_id", "snapshot_sha256"}}
    if hashlib.sha256(canonical(body)).hexdigest() != value.get("snapshot_sha256"):
        raise Refused("The recovery snapshot checksum is invalid.")
    return value


def apply_recovery(plan: dict[str, Any]) -> dict[str, Any]:
    snapshot = read_snapshot(plan["request"]["snapshot_id"])
    if snapshot.get("snapshot_sha256") != plan["observations"]["snapshot_sha256"]:
        raise Refused("The selected recovery snapshot changed after approval.")
    try:
        current = load_config(missing_ok=True)
    except Refused:
        current = None
    snapshot_config = validate_config_snapshot(snapshot.get("config"))
    units = snapshot.get("units")
    if not isinstance(units, dict):
        raise Refused("The recovery snapshot unit manifest is invalid.")
    allowed = {drive.get("unit_name") for drive in snapshot_config.get("drives", [])}
    allowed.add(POOL_UNIT_NAME)
    for name, text in units.items():
        if (name not in allowed or not isinstance(text, str) or len(text) > 32768 or
                "\x00" in text or ".." in name or "/" in name):
            raise Refused("A recovery snapshot contains an unapproved systemd unit.")
        path = Path("/etc/systemd/system") / name
        existing = read_unit(path)
        if existing is not None and existing != text:
            allowed_hashes = {drive.get("unit_sha256") for drive in (current or {}).get("drives", [])}
            pool_info = (current or {}).get("pool") or {}
            allowed_hashes.add(pool_info.get("unit_sha256"))
            if hashlib.sha256(existing.encode()).hexdigest() not in allowed_hashes:
                raise Refused(f"The current unit {name} has unrelated changes; recovery will not overwrite it.")
    snapshot_names = set(units)
    current_units: list[tuple[str, str]] = []
    if current:
        if isinstance(current.get("pool"), dict):
            current_units.append((POOL_UNIT_NAME, current["pool"].get("unit_sha256", "")))
        for drive in current.get("drives", []):
            if isinstance(drive, dict):
                current_units.append((drive.get("unit_name", ""), drive.get("unit_sha256", "")))
    save_snapshot("recovery")
    for name, expected_hash in current_units:
        if name in snapshot_names:
            continue
        if (not isinstance(name, str) or
                (name != POOL_UNIT_NAME and not re.fullmatch(r"[A-Za-z0-9_.@:-]{1,255}\.mount", name))):
            raise Refused("The current configuration contains an unsafe managed unit name.")
        path = Path("/etc/systemd/system") / name
        existing = read_unit(path)
        if existing is None:
            continue
        if hashlib.sha256(existing.encode()).hexdigest() != expected_hash:
            raise Refused(f"The current managed unit {name} has changed; recovery will not remove it.")
        run(["systemctl", "disable", "--now", name], timeout=120)
        path.unlink()
    for name, text in units.items():
        atomic_write(Path("/etc/systemd/system") / name, text.encode(), 0o644)
    write_config(snapshot_config)
    run(["systemctl", "daemon-reload"], timeout=60)
    for drive in snapshot_config.get("drives", []):
        run(["systemctl", "enable", drive["unit_name"]], timeout=60)
        run(["systemctl", "start", drive["unit_name"]], timeout=120)
    if snapshot_config.get("pool"):
        run(["systemctl", "enable", "--now", POOL_UNIT_NAME], timeout=120)
    return {"operation": "recover", "snapshot_id": snapshot["snapshot_id"],
            "data_moved": False, "formatted": False}


def apply(plan: dict[str, Any]) -> dict[str, Any]:
    plan = checked_plan(plan)
    if plan["operation"] == "import":
        return apply_import(plan)
    if plan["operation"] == "pool":
        return apply_pool(plan)
    if plan["operation"] == "allocation":
        return apply_allocations(plan)
    return apply_recovery(plan)


def verify_pool() -> None:
    config = load_config()
    pool = config.get("pool")
    if not isinstance(pool, dict):
        raise Refused("No mergerfs pool configuration exists.")
    report = inventory()
    for stable_id in pool.get("stable_ids", []):
        drive = next((item for item in config["drives"] if item.get("stable_id") == stable_id), None)
        if drive is None:
            raise Refused("A configured mergerfs pool member is missing.")
        ok, reason = verify_drive(drive, report)
        if not ok:
            raise Refused("A mergerfs member failed validation: " + reason)
        branch = Path(drive["mountpoint"]) / BRANCH_DIR
        if branch.is_symlink() or not branch.is_dir():
            raise Refused("A mergerfs branch directory is missing or unsafe.")
    unit = read_unit(POOL_UNIT)
    if unit is None or hashlib.sha256(unit.encode()).hexdigest() != pool.get("unit_sha256"):
        raise Refused("The mergerfs service unit checksum is invalid.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage Nexus Drive Extender storage")
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("status", help="Validate the saved storage configuration")
    pre = subs.add_parser("preflight", help="Create a read-only approval plan")
    pre.add_argument("operation", choices=("import", "pool", "allocation", "recover"))
    pre.add_argument("request_json")
    commit = subs.add_parser("apply", help="Revalidate and apply a broker-approved plan")
    commit.add_argument("plan_json")
    subs.add_parser("verify-pool", help="Validate mergerfs members before service start")
    args = parser.parse_args(argv)
    try:
        if args.action == "status":
            print(json.dumps(status_report(), sort_keys=True, separators=(",", ":")))
        elif args.action == "preflight":
            if len(args.request_json.encode("utf-8")) > 8192:
                raise Refused("The storage review request is too large.")
            request = json.loads(args.request_json)
            print(json.dumps(make_plan(args.operation, request), sort_keys=True, separators=(",", ":")))
        elif args.action == "apply":
            if len(args.plan_json.encode("utf-8")) > MAX_PLAN:
                raise Refused("The approved storage plan is too large.")
            result = apply(json.loads(args.plan_json))
            print(json.dumps({"source": "nexus_drive_extender_result", "data_simulated": False,
                              "result": result, "status": status_report()},
                             sort_keys=True, separators=(",", ":")))
        else:
            verify_pool()
            print("Drive Extender pool members and configuration verified.")
    except (Refused, OSError, ValueError, TypeError, KeyError,
            subprocess.SubprocessError, json.JSONDecodeError) as exc:
        if args.action in {"status", "preflight", "apply"}:
            print(json.dumps({"source": "nexus_drive_extender_error", "data_simulated": False,
                              "error": str(exc)[:500]}, separators=(",", ":")))
            return 2
        print(f"Refused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
