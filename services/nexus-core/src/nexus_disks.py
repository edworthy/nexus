"""B010: unprivileged read-only block inventory from Linux sysfs.

This stage intentionally performs no disk commands, device opens, mounts or
SMART self-tests. It never classifies a disk as healthy without SMART evidence.
Identifiers from sysfs are untrusted strings and never used as write targets.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import re

NAME = re.compile(r'^(?:sd[a-z]{1,3}|vd[a-z]{1,3}|xvd[a-z]{1,3}|nvme\d+n\d+|mmcblk\d+)$')
SAFE_ID = re.compile(r'^[A-Za-z0-9_.:+-]{1,128}$')
MAX_DISKS = 128
MAX_PARTITIONS = 128

def _read(path: Path, *, limit: int = 256) -> str | None:
    try:
        with path.open('r', encoding='utf-8', errors='replace') as handle:
            value = handle.read(limit + 1).strip()
        return value if len(value) <= limit else None
    except (OSError, ValueError):
        return None

def _number(path: Path) -> int | None:
    value = _read(path, limit=24)
    if value is None or not value.isdecimal():
        return None
    number = int(value)
    return number if 0 <= number < 2**63 else None

def _identity(value: str | None) -> str | None:
    return value if value and SAFE_ID.fullmatch(value) else None

def _partitions(device: Path, prefix: str) -> list[dict]:
    partitions = []
    try:
        entries = sorted(device.iterdir(), key=lambda p: p.name)
    except OSError:
        return partitions
    for entry in entries:
        if len(partitions) >= MAX_PARTITIONS:
            break
        name = entry.name
        if not name.startswith(prefix) or not re.fullmatch(r'[A-Za-z0-9_]{1,32}', name):
            continue
        if not (entry / 'partition').is_file():
            continue
        size = _number(entry / 'size')
        index = _number(entry / 'partition')
        partitions.append({'name': name, 'number': index,
                           'size_bytes': size * 512 if size is not None else None,
                           'filesystem': 'not_probed', 'mount_status': 'not_probed'})
    return partitions

def inventory(sys_root: Path = Path('/sys')) -> dict:
    """Inventory physical-looking disks; report missing SMART/UUID explicitly.

    Linux /sys/class/block identifies kernel device names, not a safe durable
    disk operation target. The stable_id is informational only and may be None.
    No partition is ever considered unassigned until a mount/FS scan exists.
    """
    root = Path(sys_root) / 'class/block'
    disks = []
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        entries = []
    for entry in entries:
        if len(disks) >= MAX_DISKS:
            break
        name = entry.name
        if not NAME.fullmatch(name) or (entry / 'partition').exists():
            continue
        sectors = _number(entry / 'size')
        removable = _number(entry / 'removable')
        ro = _number(entry / 'ro')
        # Serial/WWID are obtained without executing lsblk or smartctl.
        wwid = _identity(_read(entry / 'device/wwid'))
        serial = _identity(_read(entry / 'device/serial'))
        model = _read(entry / 'device/model', limit=128)
        vendor = _read(entry / 'device/vendor', limit=64)
        rotational = _number(entry / 'queue/rotational')
        stable_id = ('wwid:' + wwid) if wwid else ('serial:' + serial if serial else None)
        disks.append({
            'name': name, 'stable_id': stable_id,
            'identity_status': 'stable_id_reported' if stable_id else 'unavailable',
            'wwid': wwid, 'serial': serial,
            'model': model, 'vendor': vendor,
            'capacity_bytes': sectors * 512 if sectors is not None else None,
            'removable': bool(removable) if removable is not None else None,
            'read_only': bool(ro) if ro is not None else None,
            'media': 'ssd' if rotational == 0 else 'hdd' if rotational == 1 else 'unknown',
            'partitions': _partitions(entry, name),
            'smart': {'status': 'unavailable', 'health': 'unknown', 'temperature_c': None,
                      'reason': 'read_only_sysfs_stage_no_smart_probe'},
            'assignment': 'unknown', 'eligible_for_pool': False,
        })
    return {
        'api_version': 'v1', 'source': 'linux_sysfs_read_only',
        'scope': 'nexus_host_block_devices_only', 'data_simulated': False,
        'sampled_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'status': 'available' if root.is_dir() else 'unavailable',
        'disks': disks, 'device_count': len(disks), 'smart_monitoring': 'not_integrated',
        'filesystem_detection': 'not_integrated', 'unassigned_detection': 'not_integrated',
        'privileged_operations': False,
    }
