"""Bounded read-only host identity and DRM GPU observations.

No device opens, privileged access, PCI addresses, serials or synthetic load.
"""
from functools import lru_cache
from pathlib import Path
import re

HEX_ID = re.compile(r"0x[0-9a-f]{4}\Z")
VENDORS = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}
GPU_DRIVERS = {"amdgpu", "radeon", "i915", "xe", "nouveau", "nvidia", "virtio_gpu"}
PCI_IDS = (Path("/usr/share/misc/pci.ids"), Path("/usr/share/hwdata/pci.ids"))
MAX_GPUS = 8


def read(path, limit=256):
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            return None
        return " ".join(raw.split())[:limit] or None
    except OSError:
        return None


def integer(path, maximum):
    raw = read(path, 32)
    if raw is None or not re.fullmatch(r"[0-9]+", raw):
        return None
    value = int(raw)
    return value if value <= maximum else None


def identity(proc, sys):
    model = None
    vendors = set()
    try:
        with (proc / "cpuinfo").open(encoding="utf-8", errors="replace") as stream:
            text = stream.read(32768)
        for line in text.splitlines():
            field, _, value = line.partition(":")
            if field.strip() == "model name" and value.strip() and model is None:
                model = " ".join(value.split())[:160]
            elif field.strip() == "vendor_id" and value.strip():
                vendors.add(value.strip())
        # Use the kernel's CPU vendor identifier, not the GPU, DMI maker
        # or model-name substring. Ambiguous/unrecognized values stay unknown.
    except OSError:
        pass
    dmi = sys / "class/dmi/id"
    cpu_vendor = {"AuthenticAMD": "AMD", "GenuineIntel": "Intel"}.get(next(iter(vendors))) if len(vendors) == 1 else None
    return {"cpu_model": model, "cpu_vendor": cpu_vendor, "manufacturer": read(dmi / "sys_vendor", 100),
            "product": read(dmi / "product_name", 100)}


@lru_cache(maxsize=2)
def pci_names(path, modified_ns, size):
    # Cache only a local, bounded PCI database. Never download names.
    if size > 6 * 1024 * 1024:
        return {}
    result = {}
    vendor = None
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                match = re.match(r"^([0-9a-f]{4})  (.+)", line)
                if match:
                    vendor = match[1]
                    continue
                if line and not line.startswith(("\t", "#", "\n")):
                    vendor = None
                match = re.match(r"^\t([0-9a-f]{4})  (.+)", line)
                if vendor and match:
                    result[("0x" + vendor, "0x" + match[1])] = " ".join(match[2].split())[:120]
    except OSError:
        return {}
    return result


def names():
    for path in PCI_IDS:
        try:
            info = path.stat()
            return pci_names(path, info.st_mtime_ns, info.st_size)
        except OSError:
            continue
    return {}


def graphics(sys):
    rows = []
    seen = set()
    database = None
    for card in sorted((sys / "class/drm").glob("card*")):
        if not re.fullmatch(r"card[0-9]+", card.name):
            continue
        device = card / "device"
        try:
            target = device.resolve(strict=True)
        except OSError:
            continue
        if target in seen:
            continue
        vendor = read(device / "vendor")
        dev_id = read(device / "device")
        vendor = vendor if vendor and HEX_ID.fullmatch(vendor) else None
        dev_id = dev_id if dev_id and HEX_ID.fullmatch(dev_id) else None
        try:
            driver = (device / "driver").resolve(strict=True).name
        except OSError:
            driver = None
        if not vendor and driver not in GPU_DRIVERS:
            continue
        seen.add(target)
        if database is None:
            database = names()
        label = database.get((vendor, dev_id))
        brand = VENDORS.get(vendor)
        if label:
            label = (brand + " " if brand else "") + label
        else:
            label = " ".join(part for part in (brand or vendor, "graphics", dev_id) if part)
        busy = integer(device / "gpu_busy_percent", 100)
        total = integer(device / "mem_info_vram_total", 2**53 - 1)
        used = integer(device / "mem_info_vram_used", 2**53 - 1)
        if total is None or total == 0 or used is None or used > total:
            used = None
        rows.append({"device": card.name, "name": label, "vendor_id": vendor,
                     "device_id": dev_id, "driver": driver,
                     "usage_percent": busy, "status": "available" if busy is not None else "unavailable",
                     "load_source": "drm_gpu_busy_percent" if busy is not None else None,
                     "reported_vram_total_bytes": total, "reported_vram_used_bytes": used})
        if len(rows) >= MAX_GPUS:
            break
    return rows
