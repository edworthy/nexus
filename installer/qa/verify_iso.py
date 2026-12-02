#!/usr/bin/env python3
"""Verify bootable Nexus ISO structure without modifying any disk.

Passing this check establishes structure and checksums, not a successful
Calamares installation or a bootable/recoverable operating system.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

MIN_BYTES = 200 * 1024 * 1024


class VerifyError(RuntimeError):
    pass


def check_boot_catalog(catalog: str) -> dict[str, bool]:
    lines = [line for line in catalog.splitlines() if "El Torito boot img" in line]
    # xorriso emits BIOS and UEFI El Torito platform entries separately.
    bios = any(re.search(r"\bBIOS\b", line, re.I) for line in lines)
    uefi = any(re.search(r"\b(UEFI|EFI)\b", line, re.I) for line in lines)
    return {"bios_boot_entry": bios, "uefi_boot_entry": uefi}


def check_live_files(listing: str) -> dict[str, bool]:
    return {
        "live_rootfs": "filesystem.squashfs" in listing,
        "live_kernel": re.search(r"\bvmlinuz(?:[-._\w]*)?\b", listing) is not None,
        "live_initrd": re.search(r"\binitrd(?:[-._\w]*)?\b", listing) is not None,
    }


def xorriso(iso: Path, *args: str) -> str:
    if not shutil.which("xorriso"):
        raise VerifyError("xorriso is required to inspect ISO boot records")
    cmd = ["xorriso", "-indev", str(iso), *args]
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    if p.returncode:
        raise VerifyError("xorriso failed: " + p.stdout[-1400:])
    return p.stdout


def verify(iso: Path) -> dict:
    iso = iso.resolve(strict=True)
    if not iso.is_file() or iso.stat().st_size < MIN_BYTES:
        raise VerifyError("ISO missing or implausibly small: " + str(iso))
    boot = check_boot_catalog(xorriso(iso, "-report_el_torito", "plain"))
    if not all(boot.values()):
        raise VerifyError("ISO must contain BIOS and UEFI El Torito boot records: " + repr(boot))
    live = check_live_files(xorriso(iso, "-ls", "/live"))
    if not all(live.values()):
        raise VerifyError("Missing Debian live root filesystem or kernel/initrd: " + repr(live))
    h = hashlib.sha256()
    with iso.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    result = {
        "result": "iso_structure_and_hash_verified",
        "validation_level": "structural_only_no_install_or_boot_guarantee",
        "iso_name": iso.name,
        "bytes": iso.stat().st_size,
        "sha256": h.hexdigest(),
        **boot,
        **live,
        "calamares_install_test_passed": False,
    }
    return result


def main() -> int:
    p = argparse.ArgumentParser(description="Read-only Nexus ISO structural check")
    p.add_argument("iso", type=Path)
    p.add_argument("--output", type=Path, help="write JSON evidence report")
    args = p.parse_args()
    try:
        report = verify(args.iso)
    except (OSError, subprocess.TimeoutExpired, VerifyError) as exc:
        print("Nexus ISO verification failed: " + str(exc), file=sys.stderr)
        return 1
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
