#!/usr/bin/env python3
"""B012 first slice: inspect a local UrBackup package and unit without modifying it.

This deliberately does not connect to the UrBackup web UI, enumerate clients,
read private configuration or grant backup/recovery capability.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
from typing import Callable

UNITS = ("urbackupsrv.service", "urbackup-server.service")
PACKAGE = "urbackup-server"


def _run(argv: list[str]) -> tuple[int, str] | None:
    """Only fixed commands passed by this module. Bounded, no shell/network."""
    try:
        result = subprocess.run(argv, capture_output=True, text=True,
                                timeout=2, check=False,
                                env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    if len(result.stdout) > 4096:
        return None
    return result.returncode, result.stdout


def _package_status(run: Callable = _run) -> str:
    result = run(["/usr/bin/dpkg-query", "-W",
                  "-f=${db:Status-Status}", PACKAGE])
    if result is None:
        return "unavailable"
    code, output = result
    if code == 0 and output.strip() == "installed":
        return "installed"
    if code == 1 and not output.strip():
        return "not_installed"
    return "unavailable"


def _unit_status(unit: str, run: Callable = _run) -> dict | None:
    result = run(["/usr/bin/systemctl", "show", "--no-pager",
                  "--property=LoadState,ActiveState,UnitFileState", unit])
    if result is None or result[0] != 0:
        return None
    properties: dict[str, str] = {}
    for line in result[1].splitlines():
        name, separator, value = line.partition("=")
        if not separator or name not in ("LoadState", "ActiveState", "UnitFileState"):
            continue
        properties[name] = value
    if properties.get("LoadState") == "not-found":
        return {"unit": unit, "status": "not_found", "enabled": None}
    if (properties.get("LoadState") != "loaded" or
            properties.get("ActiveState") not in ("active", "inactive", "failed", "activating", "deactivating")):
        return None
    state = properties["ActiveState"]
    enabled_state = properties.get("UnitFileState")
    return {"unit": unit, "status": state,
            "enabled": True if enabled_state == "enabled" else
                       False if enabled_state == "disabled" else None}


def probe_local_web_port(connect: Callable = socket.create_connection) -> str:
    """Probe only UrBackup's default localhost HTTP port, not the HTTP content.

    A TCP listener might belong to another process. Reachability is never
    proof of service identity, authentication, client or backup success.
    """
    try:
        connection = connect(("127.0.0.1", 55414), timeout=0.4)
    except (OSError, TimeoutError):
        return "not_reachable"
    try:
        return "reachable_unverified"
    finally:
        connection.close()


def sample(run: Callable = _run, probe: Callable = probe_local_web_port) -> dict:
    """Observe service prerequisites; never imply a configured backup repository."""
    installed = _package_status(run)
    observed = [_unit_status(unit, run) for unit in UNITS]
    present = [item for item in observed if item is not None and item["status"] != "not_found"]
    selected = present[0] if len(present) == 1 else None
    if len(present) > 1:
        service_status = "ambiguous"
    elif selected is not None and any(item is None for item in observed):
        # A failed probe might conceal a second instance; never assert one
        # authoritative service when any candidate unit cannot be checked.
        service_status = "unavailable"
        selected = None
    elif selected is not None:
        service_status = selected["status"]
    elif any(item is None for item in observed):
        service_status = "unavailable"
    else:
        service_status = "not_found"
    web = (probe() if service_status == "active" and installed == "installed"
           else "not_checked")
    active = (True if service_status == "active" else
              False if service_status in ("inactive", "failed", "activating", "deactivating") else None)
    return {
        "api_version": "v1",
        "source": "local_dpkg_systemd_read_only",
        "scope": "nexus_host_only",
        "data_simulated": False,
        "package": PACKAGE,
        "package_status": installed,
        "service_unit": selected["unit"] if selected else None,
        "service_status": service_status,
        "service_active": active,
        "service_enabled": selected["enabled"] if selected else None,
        "local_web_port": {
            "host": "127.0.0.1", "port": 55414,
            "status": web, "transport": "tcp_connect_only",
            "service_identity_verified": False,
            "client_status_read": False,
        },
        "backup_engine_integrated": False,
        "backup_repository_verified": False,
        "client_backups_verified": False,
        "restore_verified": False,
        "privileged_actions": False,
        "note": "Local package and unit observations only; no client, repository or restore verified.",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Inspect UrBackup prerequisites (no changes)")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.parse_args(argv)
    print(json.dumps(sample(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
