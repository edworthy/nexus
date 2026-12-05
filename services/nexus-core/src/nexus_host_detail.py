"""Bounded read-only detailed CPU and AMDGPU telemetry."""
from pathlib import Path
import re
import threading
import time

MAX_THREADS = 128
MAX_STAT_BYTES = 262144
CPU_ID = re.compile(r"cpu([0-9]{1,7})\Z")
UINT = re.compile(r"[0-9]{1,20}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")


def read(path, limit=64):
    try:
        with path.open(encoding="ascii") as stream:
            text = stream.read(limit + 1)
        return text.strip() if len(text) <= limit else None
    except (OSError, UnicodeError):
        return None


def number(path, minimum, maximum):
    raw = read(path)
    if raw is None or not UINT.fullmatch(raw):
        return None
    value = int(raw)
    return value if minimum <= value <= maximum else None


def token(path):
    raw = read(path)
    return raw if raw and TOKEN.fullmatch(raw) else None


def thread_counters(proc):
    with (proc / "stat").open(encoding="ascii") as stream:
        raw = stream.read(MAX_STAT_BYTES + 1)
    if len(raw) > MAX_STAT_BYTES:
        raise ValueError("CPU counter inventory too large")
    result = {}
    invalid = set()
    truncated = False
    for line in raw.splitlines():
        fields = line.split()
        if not fields or not (match := CPU_ID.fullmatch(fields[0])):
            continue
        index = int(match[1])
        if index in result or index in invalid:
            result.pop(index, None)
            invalid.add(index)
            continue
        if len(result) >= MAX_THREADS:
            truncated = True
            continue
        if len(fields) < 9 or any(not UINT.fullmatch(x) for x in fields[1:9]):
            invalid.add(index)
            continue
        result[index] = tuple(int(x) for x in fields[1:9])
    return result, truncated


def utilization(before, current):
    if before is None:
        return None
    deltas = [new - old for old, new in zip(before, current)]
    total = sum(deltas)
    if min(deltas) < 0 or total <= 0:
        return None
    return round(100 * (total - deltas[3] - deltas[4]) / total, 1)


def frequency(sys, index):
    path = sys / "devices/system/cpu" / ("cpu" + str(index)) / "cpufreq"
    return {"scaling_khz": number(path / "scaling_cur_freq", 1, 20000000),
            "governor": token(path / "scaling_governor"),
            "driver": token(path / "scaling_driver")}


class ThreadSampler:
    """Independent deltas; cache short concurrent reads, never invent activity."""
    def __init__(self, proc, sys, clock=time.monotonic):
        self.proc = Path(proc)
        self.sys = Path(sys)
        self.clock = clock
        self.lock = threading.Lock()
        self.previous = {}
        self.last_at = None
        self.cached = None

    def sample(self):
        with self.lock:
            now = self.clock()
            if self.last_at is not None and 0 <= now - self.last_at < 1 and self.cached is not None:
                return self.cached
            try:
                counters, truncated = thread_counters(self.proc)
            except (OSError, ValueError, UnicodeError):
                counters, truncated = {}, False
            previous = self.previous if self.last_at is not None and 0 < now - self.last_at <= 30 else {}
            rows = []
            for index, current in sorted(counters.items()):
                usage = utilization(previous.get(index), current)
                rows.append({"cpu": index, "usage_percent": usage,
                             "status": "available" if usage is not None else "warming_up",
                             **frequency(self.sys, index)})
            self.previous, self.last_at = counters, now
            self.cached = {"status": "available" if rows else "unavailable",
                           "threads": rows, "truncated": truncated,
                           "frequency_source": "scaling_cur_freq"}
            return self.cached


def gpu_sensors(device, driver):
    result = {"gfx_clock_mhz": None, "memory_clock_mhz": None,
              "gpu_temperature_celsius": None, "reported_soc_power_w": None,
              "fan_rpm": None, "memory_busy_percent": None}
    if driver != "amdgpu":
        return result
    result["memory_busy_percent"] = number(device / "mem_busy_percent", 0, 100)
    # Only accept one hwmon device belonging to this DRM device.
    matches = [path for path in sorted((device / "hwmon").glob("hwmon*"))[:8]
               if read(path / "name") == "amdgpu"]
    if len(matches) != 1:
        return result
    hw = matches[0]
    for key, name, low, high, divisor in (
        ("gfx_clock_mhz", "freq1_input", 0, 10000000000, 1000000),
        ("memory_clock_mhz", "freq2_input", 0, 10000000000, 1000000),
        ("reported_soc_power_w", "power1_average", 0, 2000000000, 1000000),
    ):
        value = number(hw / name, low, high)
        if value is not None:
            result[key] = round(value / divisor, 2)
    raw = read(hw / "temp1_input")
    if raw is not None and re.fullmatch(r"-?[0-9]{1,7}", raw):
        value = int(raw)
        if -40000 <= value <= 180000:
            result["gpu_temperature_celsius"] = round(value / 1000, 1)
    result["fan_rpm"] = number(hw / "fan1_input", 0, 100000)
    return result
