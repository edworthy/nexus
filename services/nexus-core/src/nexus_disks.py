"""B010 read-only Linux disk inventory.

Core reads sysfs, udev's metadata cache, mountinfo and an optional *root-owned*
JSON snapshot emitted by the separate, opt-in SMART probe. Core never opens
block devices or runs external commands. Everything is informational:
reported IDs are not authorisation tokens for destructive storage operations.
"""
from __future__ import annotations

from datetime import datetime, timezone
from collections import Counter
import json
import os
from pathlib import Path
import re
import stat
import threading
import time

NAME = re.compile(r'^(?:sd[a-z]{1,3}|vd[a-z]{1,3}|xvd[a-z]{1,3}|nvme\d+n\d+|mmcblk\d+)$')
PART_NAME = re.compile(r'^[A-Za-z0-9_]{1,32}$')
SAFE_ID = re.compile(r'^[A-Za-z0-9_.:+-]{1,128}$')
MAJMIN = re.compile(r'^\d{1,5}:\d{1,8}$')
MAX_DISKS = 128
MAX_PARTITIONS = 128
MAX_UDEV = 32768
MAX_SNAPSHOT = 131072
SMART_MAX_AGE = 600
SMART_PATH = Path('/run/nexus-disk-probe/inventory.json')
DISK_STAT_UINT = re.compile(r'^[0-9]{1,20}$')
MAX_IO_GAP_SECONDS = 120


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


def _hardware_id(value: str | None) -> str | None:
    """Reject common placeholder hardware IDs; keep the original spelling."""
    value = _identity(value)
    if value is None:
        return None
    lowered = value.lower()
    if lowered in {'unknown', 'none', 'null', 'na', 'not_available', 'not-available', 'not_specified', 'default'}:
        return None
    # All-zero/all-F values are common firmware placeholders, including when
    # they carry a WWID prefix. Never treat these as device identities.
    bare = re.sub(r'^(?:wwn-(?:0x)?|0x|eui\.|naa\.|uuid\.)', '', lowered)
    if bare and set(bare) <= set('0f-_.'):
        return None
    return value


def _wwid_key(value: str) -> str:
    """Compare equivalent common WWN spellings without changing snapshot IDs."""
    lowered = value.lower()
    match = re.fullmatch(r'(?:0x|eui\.|naa\.|wwn-(?:0x)?)?([0-9a-f]{16}|[0-9a-f]{32})', lowered)
    return match.group(1) if match else lowered


def _reported_hardware_ids(entry: Path, props: dict[str, str]) -> tuple[str | None, str | None]:
    wwid = (_hardware_id(_read(entry / 'wwid')) or
            _hardware_id(_read(entry / 'device/wwid')) or
            _hardware_id(props.get('ID_WWN_WITH_EXTENSION')) or
            _hardware_id(props.get('ID_WWN')))
    serial = (_hardware_id(_read(entry / 'device/serial')) or
              _hardware_id(props.get('ID_SERIAL_SHORT')))
    return wwid, serial


def _dev_number(path: Path) -> str | None:
    value = _read(path / 'dev', limit=24)
    return value if value and MAJMIN.fullmatch(value) else None


def _udev_metadata(udev_root: Path, majmin: str | None) -> dict[str, str]:
    """Read only bounded, allowlisted keys from /run/udev/data/bMAJ:MIN."""
    if not majmin:
        return {}
    target = udev_root / ('b' + majmin)
    try:
        if target.is_symlink() or target.stat().st_size > MAX_UDEV:
            return {}
        raw = _read(target, limit=MAX_UDEV)
        if raw is None:
            return {}
    except OSError:
        return {}
    allowed = {'ID_FS_TYPE', 'ID_FS_UUID', 'ID_FS_USAGE',
               'ID_PART_ENTRY_UUID', 'ID_WWN', 'ID_WWN_WITH_EXTENSION',
               'ID_SERIAL_SHORT', 'ID_MODEL', 'ID_VENDOR'}
    result = {}
    for line in raw.splitlines():
        if not line.startswith('E:') or '=' not in line:
            continue
        key, value = line[2:].split('=', 1)
        if key in allowed and 0 < len(value) <= 128 and all(32 <= ord(ch) < 127 for ch in value):
            result[key] = value
    return result


def _mountinfo(proc_root: Path) -> tuple[dict[str, list[str]], bool]:
    """Read only the current process's mount namespace, not host-wide state."""
    path = proc_root / 'self/mountinfo'
    raw = _read(path, limit=512 * 1024)
    if raw is None:
        return {}, False
    result: dict[str, list[str]] = {}
    for line in raw.splitlines():
        left, separator, _right = line.partition(' - ')
        if not separator:
            continue
        fields = left.split()
        if len(fields) < 5 or not MAJMIN.fullmatch(fields[2]):
            continue
        # Kernel mountinfo escapes spaces, tabs, newlines and literal backslash.
        mount = fields[4]
        for encoded, decoded in (('\\040', ' '), ('\\011', '\t'), ('\\012', '\n'), ('\\134', '\\')):
            mount = mount.replace(encoded, decoded)
        if not mount.startswith('/') or len(mount) > 512:
            continue
        values = result.setdefault(fields[2], [])
        if mount not in values and len(values) < 8:
            values.append(mount)
    return result, True


def _filesystem(meta: dict[str, str]) -> tuple[str, str | None]:
    filesystem = _identity(meta.get('ID_FS_TYPE'))
    uuid = _identity(meta.get('ID_FS_UUID'))
    return filesystem or 'unknown', uuid


def _partitions(device: Path, prefix: str, udev_root: Path,
                mounts: dict[str, list[str]], mounts_ready: bool) -> list[dict]:
    partitions: list[dict] = []
    try:
        entries = sorted(device.iterdir(), key=lambda p: p.name)
    except OSError:
        return partitions
    for entry in entries:
        if len(partitions) >= MAX_PARTITIONS:
            break
        name = entry.name
        if not name.startswith(prefix) or not PART_NAME.fullmatch(name):
            continue
        if not (entry / 'partition').is_file():
            continue
        size = _number(entry / 'size')
        majmin = _dev_number(entry)
        props = _udev_metadata(udev_root, majmin)
        filesystem, uuid = _filesystem(props)
        locations = mounts.get(majmin, []) if majmin else []
        partitions.append({
            'name': name, 'number': _number(entry / 'partition'),
            'size_bytes': size * 512 if size is not None else None,
            'filesystem': filesystem, 'filesystem_uuid': uuid,
            'partition_uuid': _identity(props.get('ID_PART_ENTRY_UUID')),
            'mount_status': ('mounted' if locations else
                             'unmounted_in_service_namespace' if mounts_ready else 'unknown'),
            'mountpoints': locations,
            'filesystem_source': 'udev_reported' if filesystem != 'unknown' or uuid else 'unknown',
        })
    return partitions


def _no_smart(reason: str = 'probe_not_enabled') -> dict:
    return {'status': 'unavailable', 'health': 'unknown',
            'temperature_c': None, 'reason': reason}


def _smart_snapshot(path: Path, now: float, *, require_root: bool = True) -> tuple[dict, str]:
    """Load only recent regular, non-symlink, root-owned, non-writable snapshots."""
    try:
        if path.is_symlink():
            return {}, 'unavailable'
        st = path.stat()
        if (not stat.S_ISREG(st.st_mode) or st.st_size > MAX_SNAPSHOT or
                st.st_mode & 0o022 or (require_root and st.st_uid != 0)):
            return {}, 'unavailable'
        raw = _read(path, limit=MAX_SNAPSHOT)
        data = json.loads(raw) if raw is not None else None
        if (not isinstance(data, dict) or data.get('schema_version') != 1 or
                data.get('source') != 'smartctl_read_only' or
                not isinstance(data.get('devices'), list) or len(data['devices']) > MAX_DISKS):
            return {}, 'unavailable'
        ts = data.get('generated_at_epoch')
        # JSON may contain NaN or infinities; neither is a valid timestamp.
        if type(ts) not in (int, float) or not 0 <= ts <= 253402300799:
            return {}, 'unavailable'
        if ts > now + 60 or now - ts > SMART_MAX_AGE:
            return {}, 'stale'
        records = {}
        for item in data['devices']:
            if not isinstance(item, dict):
                continue
            name = item.get('name')
            dev = item.get('sysfs_dev')
            if not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(dev, str) or not MAJMIN.fullmatch(dev):
                continue
            stable = item.get('stable_id')
            if not isinstance(stable, str) or len(stable) > 144 or not re.fullmatch(r'(?:wwid|serial):[A-Za-z0-9_.:+-]{1,128}', stable):
                continue
            key = (name, dev, stable)
            if key in records:  # Duplicate records are untrustworthy.
                records[key] = _no_smart('duplicate_snapshot_record')
                continue
            health = item.get('health')
            status = item.get('status')
            temp = item.get('temperature_c')
            if status not in ('available', 'standby', 'unavailable') or health not in ('passed', 'failed', 'unknown'):
                continue
            if type(temp) not in (int, float) or not 0 <= temp <= 125:
                temp = None
            if status != 'available':
                health = 'unknown'
                temp = None
            reason = item.get('reason')
            records[key] = {
                'status': status, 'health': health, 'temperature_c': temp,
                'reason': reason if isinstance(reason, str) and re.fullmatch(r'[a-z0-9_]{1,48}', reason)
                else 'smartctl_reported' if status == 'available' else 'probe_unavailable',
            }
        return records, 'enabled'
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {}, 'unavailable'


def inventory(sys_root: Path = Path('/sys'), *,
              udev_root: Path = Path('/run/udev/data'),
              proc_root: Path = Path('/proc'),
              smart_snapshot: Path = SMART_PATH,
              require_root_snapshot: bool = True) -> dict:
    """Return current host device observations, with no device access/writes."""
    root = Path(sys_root) / 'class/block'
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
        inventory_ready = True
    except OSError:
        entries = []
        inventory_ready = False
    mounts, mounts_ready = _mountinfo(Path(proc_root))
    now = time.time()
    probes, probe_state = _smart_snapshot(Path(smart_snapshot), now,
                                          require_root=require_root_snapshot)
    disks = []
    inventory_truncated = False
    for entry in entries:
        name = entry.name
        if not NAME.fullmatch(name) or (entry / 'partition').exists():
            continue
        if len(disks) >= MAX_DISKS:
            inventory_truncated = True
            break
        sectors = _number(entry / 'size')
        removable = _number(entry / 'removable')
        ro = _number(entry / 'ro')
        rotational = _number(entry / 'queue/rotational')
        majmin = _dev_number(entry)
        props = _udev_metadata(Path(udev_root), majmin)
        wwid, serial = _reported_hardware_ids(entry, props)
        model = _read(entry / 'device/model', limit=128) or props.get('ID_MODEL')
        vendor = _read(entry / 'device/vendor', limit=64) or props.get('ID_VENDOR')
        filesystem, disk_uuid = _filesystem(props)
        parts = _partitions(entry, name, Path(udev_root), mounts, mounts_ready)
        locations = mounts.get(majmin, []) if majmin else []
        holders = entry / 'holders'
        try:
            has_holders = next(holders.iterdir(), None) is not None
        except OSError:
            has_holders = None
        assignment = ('mounted' if locations or any(p['mount_status'] == 'mounted' for p in parts)
                      else 'partitioned_or_formatted' if parts or filesystem != 'unknown'
                      else 'candidate_unassigned_unverified' if
                      removable == 0 and ro == 0 and mounts_ready and has_holders is False
                      else 'unknown')
        disks.append({
            'name': name, 'sysfs_dev': majmin, 'stable_id': None,
            'identity_status': 'unavailable', 'wwid': wwid, 'serial': serial,
            'model': model, 'vendor': vendor,
            'capacity_bytes': sectors * 512 if sectors is not None else None,
            'removable': bool(removable) if removable is not None else None,
            'read_only': bool(ro) if ro is not None else None,
            'media': 'ssd' if rotational == 0 else 'hdd' if rotational == 1 else 'unknown',
            'filesystem': filesystem, 'filesystem_uuid': disk_uuid,
            'mount_status': ('mounted' if locations else
                             'unmounted_in_service_namespace' if mounts_ready else 'unknown'),
            'mountpoints': locations, 'partitions': parts,
            'smart': _no_smart('identity_not_validated'),
            'assignment': assignment, 'eligible_for_pool': False,
        })
    # Check every reported identifier, not just whichever one is preferred.
    # A conflicting secondary serial is significant even if WWIDs differ.
    wwids = Counter(_wwid_key(d['wwid']) for d in disks if d['wwid'])
    serials = Counter(d['serial'].lower() for d in disks if d['serial'])
    for disk in disks:
        candidate = ('wwid:' + disk['wwid'] if disk['wwid'] else
                     'serial:' + disk['serial'] if disk['serial'] else None)
        conflicts = []
        if disk['wwid'] and wwids[_wwid_key(disk['wwid'])] > 1:
            conflicts.append('wwid')
        if disk['serial'] and serials[disk['serial'].lower()] > 1:
            conflicts.append('serial')
        disk['identity_conflicts'] = conflicts
        if conflicts:
            disk['identity_status'] = 'duplicate_reported_id'
        elif candidate and inventory_truncated:
            disk['identity_status'] = 'inventory_incomplete'
        elif candidate:
            disk['stable_id'] = candidate
            disk['identity_status'] = 'unique_reported'
        if disk['stable_id'] is not None:
            disk['smart'] = probes.get((disk['name'], disk['sysfs_dev'], disk['stable_id']),
                                       _no_smart('snapshot_stale' if probe_state == 'stale'
                                                 else 'probe_not_available'))
    return {
        'api_version': 'v1', 'source': 'linux_sysfs_read_only',
        'scope': 'nexus_host_block_devices_only', 'data_simulated': False,
        'sampled_at': datetime.fromtimestamp(now, tz=timezone.utc).isoformat(timespec='seconds'),
        'status': 'available' if inventory_ready else 'unavailable',
        'disks': disks, 'device_count': len(disks), 'inventory_truncated': inventory_truncated,
        'smart_monitoring': probe_state,
        'filesystem_detection': 'udev_metadata_read_only',
        'mount_scope': 'nexus_core_service_namespace',
        'unassigned_detection': 'candidates_only_never_authorized',
        'privileged_operations': False,
    }


def _io_state(status: str, reason: str, *, read: float | None = None,
              write: float | None = None, interval: float | None = None) -> dict:
    return {'status': status, 'reason': reason, 'read_bytes_per_second': read,
            'write_bytes_per_second': write, 'interval_seconds': interval}


def _io_counters(path: Path, expected_dev: str, expected_ids: tuple, udev_root: Path) -> tuple[tuple[int, int], str] | tuple[None, str]:
    """Read a bounded block-stat snapshot without opening the block device."""
    try:
        before = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None, 'device_unavailable'
    if _dev_number(path) != expected_dev:
        return None, 'device_changed'
    if _reported_hardware_ids(path, _udev_metadata(udev_root, expected_dev)) != expected_ids:
        return None, 'device_changed'
    accounting = _read(path / 'queue/iostats', limit=4)
    if accounting != '1':
        return None, 'accounting_disabled' if accounting == '0' else 'accounting_unavailable'
    text = _read(path / 'stat', limit=1024)
    fields = text.split() if text is not None else []
    if len(fields) < 11 or any(not DISK_STAT_UINT.fullmatch(x) for x in fields[:11]):
        return None, 'counter_unavailable'
    sectors = (int(fields[2]), int(fields[6]))
    if any(value > 2**64 - 1 for value in sectors):
        return None, 'counter_unavailable'
    try:
        after = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None, 'device_changed'
    if (before != after or _dev_number(path) != expected_dev or _read(path / 'queue/iostats', limit=4) != '1' or
            _reported_hardware_ids(path, _udev_metadata(udev_root, expected_dev)) != expected_ids):
        return None, 'device_changed'
    return sectors, str(before)


class DiskActivitySampler:
    """Per-server, in-memory block-counter deltas; no devices or files are written."""
    def __init__(self, sys_root: Path = Path('/sys'), clock=time.monotonic, *, udev_root: Path = Path('/run/udev/data')):
        self.root = Path(sys_root) / 'class/block'
        self.udev_root = Path(udev_root)
        self.clock = clock
        self.lock = threading.Lock()
        self.previous = {}

    def reset(self) -> None:
        with self.lock:
            self.previous = {}

    def attach(self, report: dict) -> dict:
        with self.lock:
            disks = report.get('disks')
            if not isinstance(disks, list) or report.get('status') != 'available':
                self.previous = {}
                return report
            next_samples = {}
            for disk in disks:
                name, dev, stable = disk.get('name'), disk.get('sysfs_dev'), disk.get('stable_id')
                wwid, serial = disk.get('wwid'), disk.get('serial')
                valid_ids = ((wwid is None or isinstance(wwid, str) and _hardware_id(wwid) == wwid) and
                             (serial is None or isinstance(serial, str) and _hardware_id(serial) == serial))
                candidate = ('wwid:' + wwid if isinstance(wwid, str) else
                             'serial:' + serial if isinstance(serial, str) else None)
                if (not isinstance(name, str) or not NAME.fullmatch(name) or
                        not isinstance(dev, str) or not MAJMIN.fullmatch(dev) or
                        not isinstance(stable, str) or not valid_ids or stable != candidate or
                        disk.get('identity_status') != 'unique_reported' or
                        report.get('inventory_truncated') is True):
                    disk['io_activity'] = _io_state('unavailable', 'identity_unavailable')
                    continue
                ids = (wwid, serial)
                counters, location_or_reason = _io_counters(self.root / name, dev, ids, self.udev_root)
                if counters is None:
                    disk['io_activity'] = _io_state('unavailable', location_or_reason)
                    continue
                now = self.clock()
                identity = (stable, dev, location_or_reason, disk.get('capacity_bytes'))
                prior = self.previous.get(name)
                current = (identity, counters, now)
                state = _io_state('warming_up', 'first_sample')
                if prior and prior[0] == identity:
                    elapsed = now - prior[2]
                    if elapsed <= 0 or elapsed > MAX_IO_GAP_SECONDS:
                        state = _io_state('warming_up', 'sample_gap')
                    elif counters[0] < prior[1][0] or counters[1] < prior[1][1]:
                        state = _io_state('warming_up', 'counter_reset')
                    elif elapsed < 1:
                        # Keep the earlier baseline until a meaningful interval.
                        current = prior
                        state = _io_state('warming_up', 'short_interval')
                    else:
                        # Linux block-stat sectors are always 512 bytes.
                        state = _io_state('available', 'measured',
                            read=round((counters[0] - prior[1][0]) * 512 / elapsed, 1),
                            write=round((counters[1] - prior[1][1]) * 512 / elapsed, 1),
                            interval=round(elapsed, 2))
                disk['io_activity'] = state
                next_samples[name] = current
            # Missing, inaccessible or ambiguous disks lose their baseline.
            self.previous = next_samples
            return report
