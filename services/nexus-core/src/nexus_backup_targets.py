"""B011 read-only mounted backup destination discovery.

All paths are observations from the process's own mount namespace. We never
claim a mount is independent of OS storage, unassigned, safe to format, shared,
writable by a future backup daemon or a working UrBackup destination.
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat

MAX_MOUNTS = 128
MAX_PARSED_MOUNTS = 512
MAX_MOUNTINFO_BYTES = 524288
LOCAL_FS = frozenset(("ext4", "xfs", "btrfs", "zfs"))
BLOCKED_PREFIXES = ("/proc", "/sys", "/dev", "/run", "/boot", "/usr",
                    "/var", "/etc", "/home", "/tmp", "/snap")
ALLOW_PREFIXES = ("/mnt/", "/media/", "/srv/")
MOUNT_DEV = re.compile(r"^[0-9]{1,5}:[0-9]{1,8}$")


def unescape(value: str) -> str:
    """Linux mountinfo octal escapes, not shell or URL decoding."""
    for src, dest in (("\\040", " "), ("\\011", "\t"),
                      ("\\012", "\n"), ("\\134", "\\")):
        value = value.replace(src, dest)
    return value


def read_mounts(path: Path = Path("/proc/self/mountinfo")) -> list[dict]:
    try:
        with Path(path).open("r", encoding="utf-8", errors="replace") as handle:
            raw = handle.read(MAX_MOUNTINFO_BYTES + 1)
    except OSError:
        return []
    if len(raw) > MAX_MOUNTINFO_BYTES:
        return []
    mounts = []
    if not raw.endswith("\n"):
        return []
    for line in raw.splitlines():
        front, sep, back = line.partition(" - ")
        if not sep:
            continue
        cols, tail = front.split(), back.split()
        if len(cols) < 6 or len(tail) < 3 or not MOUNT_DEV.fullmatch(cols[2]):
            continue
        mount = unescape(cols[4])
        fs = tail[0]
        source = unescape(tail[1])
        if not mount.startswith("/") or "\x00" in mount or len(mount) > 512:
            continue
        mounts.append({"mountpoint": mount, "dev": cols[2],
                       "fs_type": fs, "source": source,
                       "options": tuple(cols[5].split(","))})
        if len(mounts) >= MAX_PARSED_MOUNTS:
            break
    return mounts


def no_symlink_components(path: Path) -> bool:
    """Do not traverse symlinked mount roots (including intermediate dirs)."""
    value = Path(path)
    if not value.is_absolute():
        return False
    while str(value) != "/":
        try:
            mode = value.lstat().st_mode
        except OSError:
            return False
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            return False
        value = value.parent
    return True


def assess_mount(row: dict, root_devices: set[str], *,
                 statvfs=os.statvfs, test_path: bool = True) -> dict:
    mount = row["mountpoint"]
    fs = row["fs_type"]
    reasons = []
    if fs not in LOCAL_FS:
        reasons.append("unsupported_or_nonlocal_filesystem")
    if "rw" not in row["options"]:
        reasons.append("read_only_mount")
    if not mount.startswith(ALLOW_PREFIXES) or not os.path.normpath(mount) == mount:
        reasons.append("outside_data_mount_locations")
    if any(mount == p or mount.startswith(p + "/") for p in BLOCKED_PREFIXES):
        reasons.append("os_path_excluded")
    if row["dev"] in root_devices:
        reasons.append("same_device_as_os_root")
    if test_path and not no_symlink_components(Path(mount)):
        reasons.append("path_or_parent_untrusted")
    available = total = None
    if not reasons:
        try:
            usage = statvfs(mount)
            total = int(usage.f_frsize * usage.f_blocks)
            available = int(usage.f_frsize * usage.f_bavail)
        except (OSError, ValueError, OverflowError):
            reasons.append("capacity_unavailable")
    if available is not None and available < 10 * (1024 ** 3):
        reasons.append("less_than_10_gib_available")
    status = "candidate_unverified" if not reasons else "not_recommended"
    return {
        "mountpoint": mount, "filesystem": fs,
        "device": row["dev"], "capacity_bytes": total,
        "available_bytes": available, "status": status,
        "reasons": reasons, "mount_scope": "nexus_core_process_namespace",
        "eligible_for_automated_backup": False,
        "operator_must_verify_independent_disk": True,
    }


def inventory(mountinfo: Path = Path("/proc/self/mountinfo"), *,
              statvfs=os.statvfs, test_path: bool = True) -> dict:
    mounts = read_mounts(mountinfo)
    counts = {}
    for item in mounts:
        counts[item["mountpoint"]] = counts.get(item["mountpoint"], 0) + 1
    os_mounts = [m for m in mounts if m["mountpoint"] == "/"]
    os_devices = {m["dev"] for m in os_mounts}
    candidates = []
    for item in mounts:
        if not item["mountpoint"].startswith(ALLOW_PREFIXES):
            continue
        if item["mountpoint"] in ("/mnt/", "/media/", "/srv/"):
            continue
        result = assess_mount(item, os_devices, statvfs=statvfs, test_path=test_path)
        if counts[item["mountpoint"]] != 1:
            result["reasons"].append("ambiguous_duplicate_mountpoint")
            result["status"] = "not_recommended"
            result["available_bytes"] = None
            result["capacity_bytes"] = None
        candidates.append(result)
    return {
        "api_version": "v1",
        "source": "linux_mountinfo_statvfs_read_only",
        "scope": "nexus_host_local_mounts",
        "sampled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_simulated": False,
        "status": "available" if os_mounts else "incomplete",
        "mounts": candidates[:MAX_MOUNTS],
        "candidate_count": sum(x["status"] == "candidate_unverified" for x in candidates[:MAX_MOUNTS]),
        "repository_status": "not_configured",
        "note": "Candidates are unverified observations, not safe-to-format or approved backup targets",
        "smb_status": "not_configured",
        "privileged_actions": False,
    }
