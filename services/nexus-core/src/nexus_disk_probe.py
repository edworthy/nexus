#!/usr/bin/env python3
"""B010 optional SMART sampler. Root-owned, oneshot, no network or write commands.

The sole device operation is smartctl -j -H -A -n standby,0 on an explicitly
verified block-device inode whose major:minor matches sysfs. Never executes
shell commands, self-tests, setters, or user-supplied device paths.
"""
from __future__ import annotations

from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import time

MODULE = Path(__file__).with_name('nexus_disks.py')
SPEC = spec_from_file_location('_nexus_disk_inventory', MODULE)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError('B010 disk inventory dependency is absent')
DISKS = module_from_spec(SPEC)
SPEC.loader.exec_module(DISKS)

SMARTCTL = '/usr/sbin/smartctl'
OUTPUT = Path('/run/nexus-disk-probe/inventory.json')
MAX_DEVICES = 32
PROBE_TIMEOUT = 8
TOTAL_BUDGET = 65
MAX_STDOUT = 65536


def _temperature(payload: dict) -> int | float | None:
    value = payload.get('temperature')
    temperature = value.get('current') if isinstance(value, dict) else None
    if temperature is None:
        nvme = payload.get('nvme_smart_health_information_log')
        if isinstance(nvme, dict):
            temperature = nvme.get('temperature')
    if type(temperature) not in (int, float) or not 0 <= temperature <= 125:
        return None
    return temperature


def decode_smart(payload: dict) -> dict:
    """SMART status is unknown unless smartctl *actually* supplies a verdict."""
    if not isinstance(payload, dict):
        return {'status': 'unavailable', 'health': 'unknown',
                'temperature_c': None, 'reason': 'invalid_json'}
    power = payload.get('power_mode')
    if isinstance(power, dict):
        power = power.get('mode')
    if isinstance(power, str) and re.search(r'standby|sleep', power, re.I):
        return {'status': 'standby', 'health': 'unknown',
                'temperature_c': None, 'reason': 'disk_asleep'}
    temp = _temperature(payload)
    smart = payload.get('smart_status')
    health = 'unknown'
    if isinstance(smart, dict) and type(smart.get('passed')) is bool:
        health = 'passed' if smart['passed'] else 'failed'
    if health == 'unknown' and temp is None:
        return {'status': 'unavailable', 'health': 'unknown',
                'temperature_c': None, 'reason': 'smart_not_supported'}
    return {'status': 'available', 'health': health,
            'temperature_c': temp, 'reason': 'smartctl_reported'}


def probe_one(name: str, sysfs_dev: str, *,
              dev_root: Path = Path('/dev'), run=subprocess.run,
              stat_fn=os.lstat) -> dict:
    if not DISKS.NAME.fullmatch(name) or not DISKS.MAJMIN.fullmatch(sysfs_dev):
        return {'status': 'unavailable', 'health': 'unknown',
                'temperature_c': None, 'reason': 'invalid_device'}
    path = Path(dev_root) / name
    try:
        entry = stat_fn(path)
        if not stat.S_ISBLK(entry.st_mode) or (
                '%d:%d' % (os.major(entry.st_rdev), os.minor(entry.st_rdev))) != sysfs_dev:
            raise ValueError('Device node does not match sysfs')
    except (OSError, ValueError):
        return {'status': 'unavailable', 'health': 'unknown',
                'temperature_c': None, 'reason': 'device_mismatch'}
    # -n standby,0 requests SMART without waking sleeping disks.
    # smartctl may still require root/driver-specific privileges; failures stay unknown.
    try:
        result = run([SMARTCTL, '-j', '-H', '-A', '-n', 'standby,0', str(path)],
                     capture_output=True, check=False, timeout=PROBE_TIMEOUT,
                     env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'})
        stdout = result.stdout
        if isinstance(stdout, bytes):
            if len(stdout) > MAX_STDOUT:
                raise ValueError('oversized SMART reply')
            stdout = stdout.decode('utf-8')
        if not isinstance(stdout, str) or len(stdout.encode('utf-8')) > MAX_STDOUT:
            raise ValueError('invalid SMART reply')
        report = json.loads(stdout)
        return decode_smart(report)
    except subprocess.TimeoutExpired:
        return {'status': 'unavailable', 'health': 'unknown',
                'temperature_c': None, 'reason': 'probe_timeout'}
    except (OSError, ValueError, UnicodeDecodeError, TypeError):
        return {'status': 'unavailable', 'health': 'unknown',
                'temperature_c': None, 'reason': 'probe_failed'}


def sample(sys_root: Path = Path('/sys'), dev_root: Path = Path('/dev'),
           *, probe=probe_one) -> dict:
    devices = []
    deadline = time.monotonic() + TOTAL_BUDGET
    # Use the same observed identifiers and collision check as Core, but never
    # load an older SMART snapshot while creating a new one.
    fresh = DISKS.inventory(Path(sys_root), smart_snapshot=Path('/run/nexus-disk-probe/.no-previous-snapshot'))
    for disk in fresh['disks']:
        if len(devices) >= MAX_DEVICES or time.monotonic() >= deadline:
            break
        name = disk['name']
        dev = disk['sysfs_dev']
        stable = disk['stable_id']
        if dev is None:
            continue
        if stable is None:
            reading = {'status': 'unavailable', 'health': 'unknown',
                       'temperature_c': None, 'reason': 'identity_not_validated'}
        else:
            reading = probe(name, dev, dev_root=dev_root)
        devices.append({'name': name, 'sysfs_dev': dev, 'stable_id': stable, **reading})
    return {'schema_version': 1, 'source': 'smartctl_read_only',
            'generated_at_epoch': int(time.time()),
            'generated_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'devices': devices}


def write_snapshot(payload: dict, output: Path = OUTPUT) -> None:
    """Write exactly one sanitised snapshot into systemd-owned RuntimeDirectory."""
    output = Path(output)
    directory = output.parent
    info = directory.stat()
    if directory.is_symlink() or not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError('Snapshot directory must be root owned and not group/world writable')
    data = json.dumps(payload, separators=(',', ':'), sort_keys=True).encode('utf-8')
    if len(data) > DISKS.MAX_SNAPSHOT:
        raise ValueError('Snapshot too large')
    tmp = directory / ('.snapshot-' + secrets.token_hex(12))
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o644)
    try:
        with os.fdopen(fd, 'wb') as handle:
            os.fchmod(handle.fileno(), 0o644)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, output)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def main() -> int:
    write_snapshot(sample())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
