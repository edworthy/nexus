#!/usr/bin/env python3
"""Collect a BIOS/UEFI boot-screen sample using only a disposable VM.

A nonblank graphics framebuffer is preliminary smoke evidence only. It does
not prove the live environment, Calamares, or an installed OS works.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time


class SmokeError(RuntimeError):
    pass


def firmware_args(mode: str, work: Path) -> list[str]:
    if mode == "bios":
        return []
    if mode != "uefi":
        raise SmokeError("Unknown firmware: " + mode)
    code = next((p for p in ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd") if Path(p).is_file()), None)
    var = next((p for p in ("/usr/share/OVMF/OVMF_VARS_4M.fd", "/usr/share/OVMF/OVMF_VARS.fd") if Path(p).is_file()), None)
    if not code or not var:
        raise SmokeError("UEFI smoke requires ovmf firmware files")
    vars_out = work / "uefi-vars.fd"
    shutil.copy2(var, vars_out)
    return ["-drive", f"if=pflash,format=raw,readonly=on,file={code}", "-drive", f"if=pflash,format=raw,file={vars_out}"]


def capture(socket_path: Path, screen: Path) -> str:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(10)
        sock.connect(str(socket_path))
        sock.recv(4096)
        sock.sendall(("screendump " + str(screen) + "\n").encode("utf-8"))
        data = sock.recv(4096)
    return data.decode("utf-8", errors="replace")


def image_sample(ppm: Path) -> dict[str, int]:
    if not ppm.exists() or ppm.stat().st_size < 1000:
        raise SmokeError("QEMU did not produce a framebuffer screenshot")
    # A rendered boot screen contains color changes and more than one solid color.
    # This does NOT determine whether Debian successfully booted.
    with ppm.open("rb") as f:
        magic = f.readline().strip()
        if magic != b"P6":
            raise SmokeError("QEMU screenshot was not a P6 PPM")
        ln = f.readline()
        while ln.startswith(b"#"):
            ln = f.readline()
        wh = ln.split()
        if len(wh) != 2:
            raise SmokeError("Invalid PPM dimensions")
        w, h = map(int, wh)
        maxval = int(f.readline())
        if maxval != 255 or w < 160 or h < 100:
            raise SmokeError("Unexpected framebuffer dimensions")
        rgb = f.read()
    if len(rgb) != w * h * 3:
        raise SmokeError("Incomplete QEMU screenshot")
    step = max(1, (w * h) // 24000)
    sample = {rgb[i:i+3] for i in range(0, len(rgb) - 2, step * 3)}
    return {"width": w, "height": h, "distinct_sample_colors": len(sample)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Nexus ISO non-destructive boot screen smoke test")
    ap.add_argument("iso", type=Path)
    ap.add_argument("--firmware", choices=["bios", "uefi"], required=True)
    ap.add_argument("--wait", type=int, default=60, help="seconds before framebuffer capture")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not shutil.which("qemu-system-x86_64") or not shutil.which("qemu-img"):
        print("QEMU and qemu-img are required", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nexus-boot-test-") as temp:
        work = Path(temp)
        monitor = work / "hmp.sock"
        disk = work / "empty-40g.qcow2"
        subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disk), "40G"], check=True, stdout=subprocess.PIPE)
        log = args.out / f"{args.firmware}-serial.log"
        cmd = ["qemu-system-x86_64", "-accel", "tcg", "-m", "3072", "-smp", "2", "-boot", "order=d", "-cdrom", str(args.iso.resolve()),
               "-drive", f"if=virtio,format=qcow2,file={disk}", "-display", "none", "-vga", "std",
               "-serial", f"file:{log}", "-monitor", f"unix:{monitor},server=on,wait=off", "-no-reboot", *firmware_args(args.firmware, work)]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            start = time.monotonic()
            while time.monotonic() - start < args.wait:
                if proc.poll() is not None:
                    raise SmokeError(f"QEMU exited unexpectedly: {proc.returncode}")
                time.sleep(1)
            if not monitor.exists():
                raise SmokeError("QEMU HMP monitor not created")
            screen = args.out / f"{args.firmware}-boot.ppm"
            capture(monitor, screen)
            sample = image_sample(screen)
            outcome = "graphics_framebuffer_observed" if sample["distinct_sample_colors"] > 4 else "screen_ambiguous"
            result = {"firmware": args.firmware, "status": outcome, "vm_has_disposable_disk": True,
                      "screenshot": screen.name, "booted_os_verified": False,
                      "calamares_installed_verified": False, **sample}
            (args.out / f"{args.firmware}-smoke.json").write_text(json.dumps(result, indent=2) + "\n")
            print(json.dumps(result, indent=2))
            # A black screenshot is not enough to call even the menu visually tested.
            return 0 if outcome == "graphics_framebuffer_observed" else 1
        except (OSError, SmokeError) as exc:
            print("Boot smoke failed: " + str(exc), file=sys.stderr)
            return 1
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
