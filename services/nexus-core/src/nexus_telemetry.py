"""B008 read-only Linux host telemetry for the local Nexus Core API.

Only fixed kernel endpoints, the root filesystem and fixed Nexus systemd unit
names are queried. No inventory identifiers, user files, journal contents or
network addresses are gathered. Missing sensors produce *unavailable* states,
not fabricated zero values. No third-party Python dependencies.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from importlib.util import module_from_spec, spec_from_file_location
import copy
import os
from pathlib import Path
import re
import subprocess
import threading

_service_spec = spec_from_file_location('_nexus_service_state', Path(__file__).with_name('nexus_service_state.py'))
_service_state = module_from_spec(_service_spec)
_service_spec.loader.exec_module(_service_state)
UNIT_NAMES = _service_state.UNITS
SAFE_SENSOR_LABEL = re.compile(r'[^A-Za-z0-9 _()./+:-]')
MAX_SENSORS = 16

_host_spec = spec_from_file_location('_nexus_host_hardware', Path(__file__).with_name('nexus_host_hardware.py'))
_host_hardware = module_from_spec(_host_spec)
_host_spec.loader.exec_module(_host_hardware)

_detail_spec = spec_from_file_location('_nexus_host_detail', Path(__file__).with_name('nexus_host_detail.py'))
_host_detail = module_from_spec(_detail_spec)
_detail_spec.loader.exec_module(_host_detail)


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def finite_nonnegative(value):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def safe_label(text: str) -> str:
    return SAFE_SENSOR_LABEL.sub('', text.replace('\n', ' ').replace('\r', ' '))[:64].strip() or 'Temperature sensor'


def probe_unit(unit: str) -> str:
    if unit not in UNIT_NAMES:
        raise ValueError('Service name is not allowlisted')
    return _service_state.observe()[unit.removesuffix('.service')]


class LinuxTelemetry:
    """Bounded sensor reader with thread-safe CPU deltas and no disk writes."""

    def __init__(self, *, proc: Path = Path('/proc'), sys: Path = Path('/sys'),
                 statvfs=os.statvfs, service_probe=probe_unit, os_release: Path = Path('/etc/os-release')):
        self.proc = Path(proc)
        self.sys = Path(sys)
        self.statvfs = statvfs
        self.service_probe = service_probe
        self.os_release = Path(os_release)
        self.lock = threading.Lock()
        self.previous_cpu = None
        self.thread_sampler = _host_detail.ThreadSampler(self.proc, self.sys)

    def cpu(self) -> dict:
        try:
            with (self.proc / 'stat').open(encoding='ascii') as handle:
                line = handle.readline().split()
            if len(line) < 9 or line[0] != 'cpu':
                raise ValueError('Malformed /proc/stat')
            counters = [int(v) for v in line[1:9]]
            if min(counters) < 0:
                raise ValueError('Negative CPU counter')
            total = sum(counters)
            idle = counters[3] + counters[4]
        except (OSError, ValueError):
            return {'status': 'unavailable', 'usage_percent': None, 'logical_cores': os.cpu_count()}
        with self.lock:
            before = self.previous_cpu
            self.previous_cpu = (total, idle)
        if before is None:
            return {'status': 'warming_up', 'usage_percent': None, 'logical_cores': os.cpu_count()}
        delta = total - before[0]
        idle_delta = idle - before[1]
        if delta <= 0 or idle_delta < 0 or idle_delta > delta:
            return {'status': 'warming_up', 'usage_percent': None, 'logical_cores': os.cpu_count()}
        value = round(100.0 * (delta - idle_delta) / delta, 1)
        return {'status': 'available', 'usage_percent': value, 'logical_cores': os.cpu_count()}

    def memory(self) -> dict:
        values = {}
        try:
            with (self.proc / 'meminfo').open(encoding='ascii') as handle:
                for line in handle:
                    name, _, rest = line.partition(':')
                    if name in ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'):
                        fields = rest.split()
                        if len(fields) != 2 or fields[1] != 'kB':
                            raise ValueError('Invalid meminfo unit')
                        v = int(fields[0])
                        if v < 0:
                            raise ValueError('Invalid negative memory')
                        values[name] = v * 1024
            total, available = values['MemTotal'], values['MemAvailable']
            if total <= 0 or available > total:
                raise ValueError('Invalid memory bounds')
        except (OSError, ValueError, KeyError):
            return {'status': 'unavailable', 'total_bytes': None, 'available_bytes': None,
                    'used_bytes': None, 'usage_percent': None, 'swap_total_bytes': None, 'swap_used_bytes': None}
        swap_total, swap_free = values.get('SwapTotal'), values.get('SwapFree')
        swap_used = swap_total - swap_free if swap_total is not None and swap_free is not None and 0 <= swap_free <= swap_total else None
        used = total - available
        return {'status': 'available', 'total_bytes': total, 'available_bytes': available,
                'used_bytes': used, 'usage_percent': round(used * 100 / total, 1),
                'swap_total_bytes': swap_total, 'swap_used_bytes': swap_used}

    def uptime(self) -> dict:
        try:
            seconds = finite_nonnegative((self.proc / 'uptime').read_text(encoding='ascii').split()[0])
            if seconds is None:
                raise ValueError('Invalid uptime')
        except (OSError, ValueError, IndexError):
            return {'status': 'unavailable', 'seconds': None}
        return {'status': 'available', 'seconds': round(seconds)}

    def filesystem(self) -> dict:
        # B010 will implement individual-drive inventory. This is ONLY the
        # filesystem containing '/'; it does not enumerate arbitrary mounts.
        try:
            fs = self.statvfs('/')
            unit = fs.f_frsize
            total = int(fs.f_blocks * unit)
            free = int(fs.f_bfree * unit)
            available = int(fs.f_bavail * unit)
            if not (unit > 0 and 0 <= available <= free <= total and total > 0):
                raise ValueError('Invalid statvfs')
        except (OSError, ValueError):
            return {'status': 'unavailable', 'path': '/', 'total_bytes': None,
                    'used_bytes': None, 'available_bytes': None, 'usage_percent': None}
        used = total - free
        return {'status': 'available', 'path': '/', 'total_bytes': total,
                'used_bytes': used, 'available_bytes': available,
                'usage_percent': round(used * 100 / total, 1)}

    def temperatures(self) -> dict:
        readings = []
        try:
            hwmon = sorted((self.sys / 'class' / 'hwmon').glob('hwmon*'))[:32]
        except OSError:
            hwmon = []
        for dev in hwmon:
            try:
                name = safe_label((dev / 'name').read_text(encoding='utf-8').strip())
                inputs = sorted(dev.glob('temp[0-9]*_input'))[:16]
            except OSError:
                continue
            for path in inputs:
                try:
                    millidegrees = float(path.read_text(encoding='ascii').strip())
                    celsius = millidegrees / 1000.0
                    if not math.isfinite(celsius) or not -40 <= celsius <= 180:
                        continue
                    label_file = path.with_name(path.name.replace('_input', '_label'))
                    try:
                        label = safe_label(label_file.read_text(encoding='utf-8').strip())
                    except OSError:
                        label = name
                    readings.append({'label': label, 'celsius': round(celsius, 1), 'source': 'hwmon'})
                except (OSError, ValueError):
                    continue
                if len(readings) >= MAX_SENSORS:
                    break
            if len(readings) >= MAX_SENSORS:
                break
        if not readings:
            try:
                zones = sorted((self.sys / 'class' / 'thermal').glob('thermal_zone*'))[:MAX_SENSORS]
            except OSError:
                zones = []
            for zone in zones:
                try:
                    celsius = float((zone / 'temp').read_text(encoding='ascii').strip()) / 1000
                    if not math.isfinite(celsius) or not -40 <= celsius <= 180:
                        continue
                    label = safe_label((zone / 'type').read_text(encoding='utf-8').strip())
                    readings.append({'label': label, 'celsius': round(celsius, 1), 'source': 'thermal'})
                except (OSError, ValueError):
                    continue
        return {'status': 'available' if readings else 'unavailable', 'readings': readings}

    def services(self) -> dict:
        if self.service_probe is probe_unit:
            return _service_state.observe()
        statuses = {}
        for unit in UNIT_NAMES:
            try:
                state = self.service_probe(unit)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                state = 'unknown'
            statuses[unit.removesuffix('.service')] = state if state in _service_state.STATES else 'unknown'
        return statuses

    def system(self) -> dict:
        # Never include os.uname().nodename (hostname), machine IDs or user data.
        info = os.uname()
        pretty = 'Unavailable'
        release = None
        try:
            fields = dict(line.split('=', 1) for line in self.os_release.read_text(encoding='utf-8').splitlines()
                          if '=' in line and not line.startswith('#'))
            pretty = safe_label(fields.get('PRETTY_NAME', pretty).strip().strip('"'))
            if fields.get('ID', '').strip('"') == 'debian':
                version = self.os_release.with_name('debian_version').read_text(encoding='ascii').strip()
                if re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,4}){1,2}', version):
                    release = version
        except (OSError, UnicodeError):
            pass
        return {'os': pretty, 'debian_version': release, 'kernel': safe_label(info.release), 'architecture': safe_label(info.machine)}


    def sample(self) -> dict:
        cpu = self.cpu()
        memory = self.memory()
        uptime = self.uptime()
        filesystem = self.filesystem()
        temperatures = self.temperatures()
        services = self.services()
        try:
            hardware = _host_hardware.identity(self.proc, self.sys)
        except (OSError, ValueError, RuntimeError):
            hardware = None
        try:
            graphics = _host_hardware.graphics(self.sys)
        except (OSError, ValueError, RuntimeError):
            graphics = None
        # Each optional observation fails independently. Never suppress the
        # existing host readings when per-thread or GPU details are missing.
        try:
            cpu_threads = self.thread_sampler.sample()
        except (OSError, ValueError, RuntimeError, UnicodeError):
            cpu_threads = {'status': 'unavailable', 'threads': [], 'truncated': False,
                           'frequency_source': 'scaling_cur_freq'}
        if graphics is not None:
            for gpu in graphics:
                card = gpu.get('device')
                if gpu.get('driver') != 'amdgpu' or not isinstance(card, str) or not re.fullmatch(r'card[0-9]+', card):
                    continue
                try:
                    gpu['sensors'] = _host_detail.gpu_sensors(self.sys / 'class/drm' / card / 'device', 'amdgpu')
                except (OSError, ValueError, RuntimeError, UnicodeError):
                    gpu['sensors'] = None
        missing = [name for name, data in [('cpu', cpu), ('memory', memory), ('uptime', uptime),
                                           ('root_filesystem', filesystem), ('temperatures', temperatures)]
                   if data['status'] == 'unavailable']
        if hardware is None:
            missing.append('hardware')
        if graphics is None:
            missing.append('graphics')
        return {'api_version': 'v1', 'source': 'linux_kernel_read_only', 'scope': 'nexus_host_only',
                'sampled_at': timestamp(), 'system': self.system(), 'cpu': cpu, 'memory': memory, 'uptime': uptime,
                'root_filesystem': filesystem, 'temperatures': temperatures, 'services': services,
                'hardware': hardware, 'graphics': graphics, 'cpu_threads': cpu_threads,
                'unavailable': missing, 'data_simulated': False, 'privileged_actions': False}


def support_bundle(sample: dict) -> dict:
    """Explicit allowlist: no log bodies, usernames, IPs, MACs, serials or config."""
    redacted = copy.deepcopy(sample)
    # Keep the pre-existing support bundle allowlist: inventory is live UI only.
    redacted.pop('hardware', None)
    redacted.pop('graphics', None)
    redacted.pop('cpu_threads', None)
    for i, sensor in enumerate(redacted.get('temperatures', {}).get('readings', []), 1):
        sensor['label'] = f'Sensor {i}'
    return {'format': 'nexus-redacted-support-bundle-v1', 'generated_at': timestamp(),
            'privacy': 'kernel counters, root filesystem and fixed Nexus service states; sensor identifiers removed',
            'contains_secrets': False, 'contains_network_identifiers': False,
            'telemetry': redacted, 'restore_tested': False, 'backup_verification': 'not_integrated'}
