"""Bounded systemd manager observations, with no mutation or arbitrary unit."""
import re
import subprocess

UNITS = ("nexus-core.service", "nexus-auth.service", "nexus-recovery.service", "nexus-helper.service")
STATES = {"active", "inactive", "failed", "activating", "deactivating", "reloading", "maintenance", "not_installed", "unknown"}
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "SYSTEMD_PAGER": "cat"}


def parse(raw):
    states = {unit.removesuffix(".service"): "unknown" for unit in UNITS}
    seen = set()
    for block in re.split(r"\n\s*\n", raw.strip()):
        entries = [line.split("=", 1) for line in block.splitlines() if "=" in line]
        row = dict(entries)
        unit = row.get("Id")
        if unit not in UNITS:
            continue
        key = unit.removesuffix(".service")
        if unit in seen or len(entries) != len(row):
            states[key] = "unknown"
        elif row.get("LoadState") == "not-found":
            states[key] = "not_installed"
        elif row.get("LoadState") in ("loaded", "masked") and row.get("ActiveState") in STATES - {"not_installed", "unknown"}:
            states[key] = row["ActiveState"]
        seen.add(unit)
    return states


def observe(timeout=0.8, run=subprocess.run):
    """One bounded systemctl call, including explicit identity per unit.

    A missing unit can yield a nonzero overall exit; only parsed unit records
    are accepted. A command/transport failure leaves unobserved states unknown.
    """
    try:
        result = run(["/usr/bin/systemctl", "--system", "--no-pager", "--no-ask-password",
                      "show", "--property=Id,LoadState,ActiveState", *UNITS],
                     env=ENV, capture_output=True, text=True, check=False, timeout=timeout)
        if len(result.stdout) > 16384:
            return parse("")
        return parse(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return parse("")
