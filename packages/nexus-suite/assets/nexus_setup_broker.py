#!/usr/bin/python3 -I
"""Nexus setup controller: fixed Unix socket, fixed actions, durable job journal.

Only the running Auth service process may connect. Auth enforces the owner,
same-origin, CSRF and password checks. No arbitrary commands or storage writes.
"""
import ipaddress
import hashlib
import hmac
from importlib.util import module_from_spec, spec_from_file_location
from importlib.machinery import SourceFileLoader
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import subprocess
import tempfile
import threading
import time

STATE = Path("/var/lib/nexus-setup")
JOURNAL = STATE / "progress.json"
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
USER = re.compile(r"[a-z_][a-z0-9_-]{0,31}\Z")
IFACE = re.compile(r"[A-Za-z0-9_.:-]{1,15}\Z")
CF_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
VM_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
VM_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+ -]{0,63}\Z")
CF_CONFIG = Path("/etc/nexus-auth/cloudflare.json")
STORAGE_AUTHORIZATION = STATE / "storage-format-authorization.json"
DRIVE_EXTENDER_AUTHORIZATION = STATE / "drive-extender-authorization.json"
# Installed helper is also a TLS-pinned interactive CLI and the fixed APT hook.
_maintenance_path = Path(__file__).with_name("nexus-maintenance")
if not _maintenance_path.is_file():
    _maintenance_path = Path("/usr/bin/nexus-maintenance")
_maintenance_loader = SourceFileLoader("nexus_maintenance", str(_maintenance_path))
_maintenance_spec = spec_from_file_location("nexus_maintenance", _maintenance_path, loader=_maintenance_loader)
maintenance = module_from_spec(_maintenance_spec)
_maintenance_loader.exec_module(maintenance)
STORAGE_ID = re.compile(r"(?:wwid|serial):[A-Za-z0-9_.:+-]{1,128}\Z")
ACTIONS = {"hostname": {"name"}, "network-review": {"interface", "mode"},
           "backup-review": {"mount", "minimum_gib"}, "rdp-install": set(),
           "rdp-enable": {"user"}, "rdp-disable": set(),
           "gnome-rdp-install": set(), "gnome-rdp-prepare": set(), "gnome-rdp-enable": set(),
           "gnome-rdp-disable": set(), "power-always-on": set(), "power-allow-os-sleep": set(),
           "wol-enable": {"interface"}, "wol-disable": {"interface"},
           "hardware-profile": {"value"}, "hardware-governor": {"value"}, "smart-install": set(),
           "smart-enable": set(), "smart-disable": set(), "cloudflare-hostname": {"hostname", "access_confirmed"},
           "docker-install": set(), "docker-engine-start": set(), "docker-sample-up": set(),
           "docker-sample-update": set(), "docker-sample-restart": set(), "docker-sample-stop": set(),
           "docker-sample-remove": set(),
           "music-install": set(), "music-enable": set(), "music-disable": set(),
           "music-restart": set(), "music-library-set": {"path"}, "music-rescan": set(),
           "music-sharing-enable": {"address", "name"}, "music-sharing-disable": set(),
           "urbackup-install": {"backup_path", "secure_admin_ack"},
           "mergerfs-install": set(),
           "vm-host-install": set(), "vm-host-enable": set(),
           "vm-start": {"uuid"}, "vm-shutdown": {"uuid"},
           "smb-enable": set(), "smb-disable": set(),
           "storage-format-arm": {"stable_ids_json", "filesystem", "layout", "backup_confirmed"},
           "storage-format-commit": {"plan_sha256", "typed_confirmation"},
           "storage-drive-arm": {"operation", "request_json"},
           "storage-drive-commit": {"plan_sha256", "typed_confirmation"},
           "cloudflare-disable": set(), "finish": set()}
ACTION_CONFIRMATIONS = {
    "docker-install": "INSTALL AND ENABLE DOCKER ENGINE",
    "docker-engine-start": "START DOCKER ENGINE",
    "docker-sample-up": "CREATE OR START NEXUS SAMPLE",
    "docker-sample-update": "UPDATE NEXUS SAMPLE IMAGE",
    "docker-sample-restart": "RESTART NEXUS SAMPLE",
    "docker-sample-stop": "STOP NEXUS SAMPLE",
    "docker-sample-remove": "REMOVE NEXUS SAMPLE CONTAINER",
    "music-install": "INSTALL OWNTONE MUSIC SERVER",
    "music-enable": "ENABLE OWNTONE MUSIC SERVER",
    "music-disable": "STOP AND DISABLE OWNTONE",
    "music-restart": "RESTART OWNTONE MUSIC SERVER",
    "music-library-set": "USE THIS FOLDER AS OWNTONE MUSIC LIBRARY",
    "music-rescan": "RESCAN OWNTONE MUSIC LIBRARY",
    "music-sharing-enable": "ENABLE DAAP AND BONJOUR SHARING",
    "music-sharing-disable": "DISABLE DAAP AND BONJOUR SHARING",
    "urbackup-install": "INSTALL URBACKUP SERVER",
    "mergerfs-install": "INSTALL MERGERFS FOR OPTIONAL POOLING",
    "vm-host-install": "INSTALL QEMU AND LIBVIRT",
    "vm-host-enable": "ENABLE LIBVIRT HOST",
    "vm-start": "START VIRTUAL MACHINE",
    "vm-shutdown": "SHUT DOWN VIRTUAL MACHINE GRACEFULLY",
    "smb-enable": "ENABLE NEXUS SMB ON PRIVATE LAN",
    "smb-disable": "DISABLE NEXUS SMB",
    "storage-format-arm": "PREPARE STORAGE FORMAT",
    "storage-format-commit": "FORMAT SELECTED DISKS",
    "storage-drive-arm": "REVIEW DRIVE EXTENDER CHANGE",
    "storage-drive-commit": "APPLY DRIVE EXTENDER CHANGE",
}
ACTIONS.update(maintenance.ACTIONS)
ACTION_CONFIRMATIONS.update(maintenance.PHRASES)
SMART = "nexus-disk-probe.timer"
VM_HOST_PACKAGES = ("qemu-system-x86", "qemu-utils", "libvirt-daemon-system",
                    "libvirt-clients", "virt-install")
VM_SOCKET_UNITS = ("virtqemud.socket", "libvirtd.socket")


class Refused(ValueError):
    pass


def command(*argv, timeout=5):
    return subprocess.run(argv, env=ENV, text=True, capture_output=True,
                          check=True, timeout=timeout).stdout


def mutate(*argv, timeout=60, env=None):
    # No shell or user-selected executable. Output goes to the root service journal.
    subprocess.run(argv, env=env or ENV, stdin=subprocess.DEVNULL,
                   check=True, timeout=timeout)


def system_state(unit):
    try:
        raw = command("/usr/bin/systemctl", "show", "-p", "LoadState", "-p",
                      "ActiveState", "-p", "UnitFileState", unit, timeout=2)
        data = dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)
        return {"load": data.get("LoadState", "unknown"), "active": data.get("ActiveState", "unknown"),
                "enabled": data.get("UnitFileState", "unknown")}
    except (OSError, subprocess.SubprocessError):
        return {"load": "unknown", "active": "unknown", "enabled": "unknown"}


def observe_network():
    try:
        rows = json.loads(command("/usr/bin/ip", "-j", "-4", "addr", "show", timeout=3))
        routes = json.loads(command("/usr/bin/ip", "-j", "-4", "route", "show", "default", timeout=3))
        interfaces = []
        for row in rows:
            name = row["ifname"]
            if name == "lo" or not IFACE.fullmatch(name):
                continue
            addresses = [str(ipaddress.IPv4Interface(f"{a['local']}/{a['prefixlen']}"))
                         for a in row.get("addr_info", []) if a.get("family") == "inet"]
            interfaces.append({"name": name, "state": row.get("operstate", "UNKNOWN"),
                               "addresses": addresses,
                               "default_gateway": next((r.get("gateway") for r in routes if r.get("dev") == name), None)})
        return {"available": True, "interfaces": interfaces[:64]}
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        return {"available": False, "interfaces": []}


def observe_rdp(busy=False):
    unit = system_state("xrdp.service")
    partial = Path("/var/lib/nexus-rdp").exists()
    managed = Path("/var/lib/nexus-rdp/managed.json").is_file()
    status = "busy" if busy else "unmanaged" if not managed and (partial or unit["load"] != "not-found") else "not_installed"
    detail = {"state": status, "unit": unit, "managed": managed, "listeners": [],
              "client_login_verified": False}
    if managed and not busy:
        try:
            raw = json.loads(command("/usr/bin/nexus-rdp", "status", timeout=8))
            detail["listeners"] = raw["listeners"]
            if raw["loopback_listener_observed"] is True and unit["active"] == "active":
                detail["state"] = "active_lan" if raw.get("lan_listener_observed") is True else "active_loopback"
                detail["lan_address"] = raw.get("lan_address")
                detail["lan_subnet"] = raw.get("lan_subnet")
            elif not raw["listeners"] and unit["active"] == "inactive":
                detail["state"] = "disabled"
            else:
                detail["state"] = "review_required"
            cert = command("/usr/bin/openssl", "x509", "-in", "/etc/xrdp/nexus-rdp.crt",
                           "-noout", "-fingerprint", "-sha256", timeout=2)
            detail["certificate_fingerprint"] = cert.strip()
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            detail["state"] = "review_required"
    return detail


def observe_gnome_rdp(busy=False):
    detected = Path("/usr/bin/gnome-shell").is_file() and Path("/usr/sbin/gdm3").is_file()
    if busy:
        return {"gnome": detected, "state": "busy", "client_login_verified": False}
    try:
        result = json.loads(command("/usr/bin/nexus-gnome-rdp", "status", timeout=8))
        if not isinstance(result, dict) or result.get("client_login_verified") is not False:
            raise Refused("Invalid native RDP status")
        return result
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {"gnome": detected, "state": "review_required", "client_login_verified": False}


def observe_health():
    # Fixed read-only diagnostics; never return raw journal or secret material.
    try:
        result = json.loads(command("/usr/bin/nexus-doctor", "status", "--json", timeout=12))
        if not isinstance(result, dict) or result.get("client_login_verified") is not False:
            raise Refused("Invalid health report")
        return result
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None


def observe_power():
    try:
        result = json.loads(command("/usr/bin/nexus-power", "status", timeout=18))
        if (not isinstance(result, dict) or result.get("sleep", {}).get("actual_suspend_tested") is not False or
                result.get("wol", {}).get("wake_verified") is not False):
            raise Refused("Invalid power report")
        return result
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None


def observe_hardware():
    try:
        raw = command("/usr/bin/nexus-hardware", "status", timeout=12)
        if len(raw.encode()) > 60000:
            raise Refused("Hardware observation too large")
        result = json.loads(raw)
        if not isinstance(result, dict) or result.get("actual_benchmark_tested") is not False:
            raise Refused("Invalid hardware observation")
        return {"ok": True, "hardware": result}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {"ok": False, "error": "hardware_observation_unavailable"}


def observe_service_status():
    # Fixed read-only fallback for Core's restricted D-Bus environment.
    # The caller cannot choose units, paths or systemctl operations.
    try:
        spec = spec_from_file_location("_nexus_service_state", "/usr/lib/nexus-core/nexus_service_state.py")
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return {"ok": True, "services": module.observe(timeout=1.0)}
    except (OSError, ValueError, ImportError):
        return {"ok": False, "error": "service_observation_unavailable"}


def valid_cloudflare_hostname(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 253 or value != value.lower():
        return False
    labels = value.split(".")
    return len(labels) >= 2 and all(CF_LABEL.fullmatch(label) for label in labels)


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Refused("duplicate_cloudflare_config_key")
        result[key] = value
    return result


def read_cloudflare_config():
    try:
        parent = CF_CONFIG.parent.lstat()
        if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022):
            raise Refused("unsafe_cloudflare_config_directory")
        fd = os.open(CF_CONFIG, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "r", encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or
                info.st_nlink != 1 or info.st_size > 1024):
            raise Refused("unsafe_cloudflare_config")
        data = json.load(file, object_pairs_hook=unique_json_object)
    if (not isinstance(data, dict) or set(data) != {"hostname", "access_required"} or
            not valid_cloudflare_hostname(data["hostname"]) or data["access_required"] is not True):
        raise Refused("invalid_cloudflare_config")
    return {"hostname": data["hostname"], "access_required": True}


def observe_cloudflare():
    try:
        config = read_cloudflare_config()
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        config = False
    if config is False:
        return {"state": "review_required", "hostname": None, "access_required": False,
                "access_operator_confirmed": False, "access_verified": False,
                "connector": system_state("cloudflared.service")}
    return {"state": "hostname_enabled" if config else "not_configured",
            "hostname": config["hostname"] if config else None,
            "access_required": bool(config), "access_operator_confirmed": bool(config),
            "access_verified": False, "connector": system_state("cloudflared.service")}


def observe_containers():
    try:
        result = json.loads(command("/usr/bin/nexus-containers", "status", "--json", timeout=25))
        if (not isinstance(result, dict) or result.get("available") is not True or
                result.get("docker_socket_accessible_to_web_process") is not False or
                result.get("docker_group_membership_added") is not False):
            raise Refused("invalid_container_status")
        return result
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {"available": False, "supported_for_install": False, "install_available": False,
                "distribution": None, "engine": {"installed": False, "cli_version": None,
                "server_version": None, "service": {"load": "unknown", "active": "unknown", "enabled": "unknown"}},
                "compose": {"available": False, "version": None},
                "sample": {"configured": False, "state": "unknown", "health": None,
                "cpu_percent": None, "memory_used_bytes": None, "memory_limit_bytes": None,
                "persistent_data_bytes": None},
                "published_address": None, "persistent_data_path": None,
                "data_simulated": False, "docker_socket_accessible_to_web_process": False,
                "docker_group_membership_added": False,
                "note": "Docker status adapter is unavailable; no container state is inferred."}


def observe_music():
    try:
        result = json.loads(command("/usr/bin/nexus-music", "status", "--json", timeout=10))
        library = result.get("library") if isinstance(result, dict) else None
        if (not isinstance(result, dict) or result.get("available") is not True or
                result.get("source") != "nexus_owntone_adapter" or
                result.get("data_simulated") is not False or
                result.get("scope") != "optional_owntone_loopback_or_private_lan_daap" or
                not isinstance(result.get("library_configured"), bool) or
                not isinstance(library, dict) or
                library.get("state") not in {"not_configured", "source_unavailable", "service_stopped",
                                               "review_required", "unavailable", "indexed", "scanning"} or
                (library.get("path") is not None and
                 (not isinstance(library.get("path"), str) or len(library["path"]) > 512))):
            raise Refused("invalid_music_status")
        sharing = result.get("sharing")
        addresses = result.get("lan_addresses")
        if (not isinstance(sharing, dict) or type(sharing.get("enabled")) is not bool or
                sharing.get("state") not in {"disabled", "configured", "address_unavailable", "review_required", "not_installed"} or
                sharing.get("discovery") not in {"not_configured", "configured_unverified", "unavailable"} or
                not isinstance(addresses, list) or len(addresses) > 64):
            raise Refused("invalid_music_sharing_status")
        private_networks = tuple(ipaddress.ip_network(net) for net in
                                 ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
        for item in addresses:
            if (not isinstance(item, dict) or set(item) != {"address", "interface", "prefix_length"} or
                    not isinstance(item["interface"], str) or len(item["interface"]) > 15 or
                    type(item["prefix_length"]) is not int or not 1 <= item["prefix_length"] <= 32):
                raise Refused("invalid_music_network_address")
            try:
                address = ipaddress.ip_address(item["address"])
            except (ValueError, TypeError):
                raise Refused("invalid_music_network_address") from None
            if address.version != 4 or not any(address in network for network in private_networks):
                raise Refused("invalid_music_network_address")
        daap_password = sharing.get("daap_password")
        if (sharing["enabled"] and (not isinstance(daap_password, str) or
                                     not re.fullmatch(r"[A-Za-z0-9_-]{32,64}", daap_password)) or
                not sharing["enabled"] and daap_password is not None):
            raise Refused("invalid_music_sharing_credential")
        if sharing["enabled"]:
            try:
                share_address = ipaddress.ip_address(sharing.get("address", ""))
            except (ValueError, TypeError):
                raise Refused("invalid_music_sharing_address") from None
            if (share_address.version != 4 or not any(share_address in network for network in private_networks) or
                    not isinstance(sharing.get("name"), str) or len(sharing["name"]) > 48):
                raise Refused("invalid_music_sharing_address")
        return result
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {"available": False, "source": "nexus_owntone_adapter", "data_simulated": False,
                "scope": "optional_owntone_loopback_or_private_lan_daap", "supported_for_install": False,
                "install_available": False, "managed": False, "installed": False,
                "enabled": False, "state": "unknown", "distribution": None,
                "architecture": None, "package_version": None,
                "service": {"load": "unknown", "active": "unknown", "enabled": "unknown"},
                "api": {"state": "not_checked", "version": None},
                "configured_listener": None, "service_announcements": None,
                "lan_addresses": [], "sharing": {"enabled": False, "state": "review_required",
                "address": None, "interface": None, "name": None, "daap_password": None,
                "avahi": "unknown", "discovery": "unavailable"},
                "library_configured": False,
                "library": {"state": "unavailable", "path": None, "filesystem": None,
                            "tracks": None, "artists": None, "albums": None,
                            "updating": None, "updated_at": None},
                "package_source": None,
                "download_name": None,
                "note": "OwnTone status adapter is unavailable; no music-server state is inferred."}


def observe_smb():
    """Return root-validated SMB state without paths, usernames or credentials."""
    fallback = {"available": False, "source": "nexus_smb_runtime",
                "data_simulated": False, "status": "unavailable", "active": None,
                "configured": None, "shares": [], "network_exposure": "unverified",
                "filesystem_access_verified": False, "backup_restore_verified": False,
                "note": "SMB management status is unavailable; no access is inferred."}
    try:
        report = json.loads(command("/usr/bin/nexus-smbctl", "status", timeout=8))
        if (not isinstance(report, dict) or report.get("status") not in
                {"active", "inactive", "unverified"}):
            raise Refused("invalid_smb_status")
        if report["status"] == "unverified":
            if report.get("active") is not None or report.get("configured") is not None:
                raise Refused("invalid_smb_status")
            active = configured = None
            shares = []
            exposure = "unverified"
        else:
            active, configured = report.get("active"), report.get("configured")
            shares = report.get("shares")
            exposure = report.get("network_exposure")
            if (type(active) is not bool or type(configured) is not bool or
                    active != (report["status"] == "active") or
                    not isinstance(shares, list) or len(shares) > 16 or
                    any(not isinstance(name, str) or
                        not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{2,31}", name)
                        for name in shares) or
                    exposure != ("configured_private_bind" if active else "none")):
                raise Refused("invalid_smb_status")
        return {"available": True, "source": "nexus_smb_runtime", "data_simulated": False,
                "status": report["status"], "active": active, "configured": configured,
                "shares": shares, "network_exposure": exposure,
                "filesystem_access_verified": False, "backup_restore_verified": False,
                "note": "Share configuration is locally managed. Client access and backup restore are not verified."}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return fallback


def observe_urbackup_server():
    """Report only package and systemd state for the optional server package."""
    try:
        values = {}
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value.strip().strip('"').strip("'")
        architecture = command("/usr/bin/dpkg", "--print-architecture", timeout=3).strip()
        result = subprocess.run(
            ["/usr/bin/dpkg-query", "-W",
             "-f=${db:Status-Status}\t${Version}\t${Architecture}\n", "urbackup-server"],
            env=ENV, text=True, capture_output=True, timeout=5, check=False)
        package_status, package_version = "not_installed", None
        if result.returncode == 0:
            fields = result.stdout.strip().split("\t")
            if len(fields) != 3:
                raise Refused("invalid_urbackup_package_status")
            package_status = "installed" if fields[0] == "installed" else "partial"
            package_version = fields[1] if package_status == "installed" else None
        units = [system_state(unit) for unit in ("urbackupsrv.service", "urbackup-server.service")]
        unit_names = ("urbackupsrv.service", "urbackup-server.service")
        selected = next((i for i, state in enumerate(units) if state["load"] != "not-found"), None)
        unit = units[selected] if selected is not None else {
            "load": "not-found", "active": "inactive", "enabled": "disabled"}
        service_status = ("active" if unit["active"] == "active" else
                          "failed" if unit["active"] == "failed" else
                          "inactive" if unit["load"] == "loaded" else
                          "not_installed" if unit["load"] == "not-found" else "unavailable")
        supported = (values.get("ID") == "debian" and values.get("VERSION_ID") == "13" and
                     values.get("VERSION_CODENAME") == "trixie" and architecture == "amd64" and
                     Path("/usr/bin/apt-get").is_file())
        clean = (package_status == "not_installed" and
                 all(state["load"] == "not-found" for state in units) and
                 not Path("/usr/bin/urbackupsrv").exists() and
                 not Path("/usr/sbin/urbackupsrv").exists())
        return {"available": True, "source": "local_dpkg_systemd_read_only",
                "package": "urbackup-server", "version": package_version,
                "package_status": package_status,
                "service_unit": unit_names[selected] if selected is not None else None,
                "service_status": service_status, "service_active": service_status == "active",
                "install_supported": supported, "install_available": supported and clean,
                "version_for_install": "2.5.38" if supported else None,
                "admin_account_verified": False, "backup_restore_verified": False}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {"available": False, "source": "local_dpkg_systemd_read_only",
                "package": "urbackup-server", "version": None,
                "package_status": "unavailable", "service_unit": None,
                "service_status": "unavailable", "service_active": None,
                "install_supported": False, "install_available": False,
                "version_for_install": None, "admin_account_verified": False,
                "backup_restore_verified": False}


def observe_mergerfs():
    """Report the optional mergerfs package without inferring pool health."""
    try:
        result = subprocess.run(
            ["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}\t${Version}\n", "mergerfs"],
            env=ENV, text=True, capture_output=True, timeout=5, check=False)
        status, version = "not_installed", None
        if result.returncode == 0:
            fields = result.stdout.strip().split("\t")
            if len(fields) != 2:
                raise Refused("invalid_mergerfs_package_status")
            status = "installed" if fields[0] == "installed" else "partial"
            version = fields[1] if status == "installed" else None
        values = {}
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value.strip().strip('"').strip("'")
        architecture = command("/usr/bin/dpkg", "--print-architecture", timeout=3).strip()
        supported = (values.get("ID") == "debian" and values.get("VERSION_ID") == "13" and
                     values.get("VERSION_CODENAME") == "trixie" and architecture == "amd64" and
                     Path("/usr/bin/apt-get").is_file())
        return {"available": True, "source": "local_dpkg_read_only", "package_status": status,
                "version": version, "install_supported": supported,
                "install_available": supported and status == "not_installed",
                "pool_configured": False, "pool_health_verified": False}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return {"available": False, "source": "local_dpkg_read_only",
                "package_status": "unavailable", "version": None,
                "install_supported": False, "install_available": False,
                "pool_configured": False, "pool_health_verified": False}


def virsh(*arguments, timeout=5):
    if not Path("/usr/bin/virsh").is_file() or len(arguments) > 4:
        raise Refused("libvirt_client_unavailable")
    result = subprocess.run(["/usr/bin/virsh", "-c", "qemu:///system", *arguments],
                            env=ENV, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, check=False, timeout=timeout)
    if (result.returncode != 0 or len(result.stdout.encode()) > 8192 or
            len(result.stderr.encode()) > 2048):
        raise Refused("libvirt_observation_failed")
    return result.stdout.strip()


def observe_virtual_machine_guests(ready):
    unavailable = {"status": "not_ready" if not ready else "unavailable",
                   "count": None, "truncated": False, "items": []}
    if not ready:
        return unavailable
    try:
        raw = virsh("list", "--all", "--uuid", timeout=10)
        rows = [line.strip().lower() for line in raw.splitlines() if line.strip()]
        if len(rows) > 256 or any(not VM_UUID.fullmatch(item) for item in rows):
            raise Refused("libvirt_inventory_invalid")
        unique = list(dict.fromkeys(rows))
        guests = []
        partial = False
        for identity in unique[:64]:
            try:
                name = virsh("domname", identity, timeout=3)
                state_text = virsh("domstate", identity, timeout=3).lower()
                if not VM_NAME.fullmatch(name):
                    partial = True
                    continue
                states = {"running": "running", "blocked": "blocked", "paused": "paused",
                          "shutdown": "shutdown", "shut off": "shut_off", "crashed": "crashed",
                          "pmsuspended": "suspended", "in shutdown": "shutting_down"}
                if state_text not in states:
                    partial = True
                    continue
                details = virsh("dominfo", identity, timeout=3)
                cpu_match = re.search(r"^CPU\(s\):\s+(\d{1,3})$", details, re.M)
                memory_match = re.search(r"^Max memory:\s+(\d{1,10}) KiB$", details, re.M)
                vcpus = int(cpu_match.group(1)) if cpu_match else None
                memory_mib = int(memory_match.group(1)) // 1024 if memory_match else None
                if vcpus is not None and not 1 <= vcpus <= 256:
                    vcpus = None
                    partial = True
                if memory_mib is not None and not 1 <= memory_mib <= 1_048_576:
                    memory_mib = None
                    partial = True
                guests.append({"uuid": identity, "name": name, "state": states[state_text],
                               "vcpus": vcpus, "memory_mib": memory_mib})
            except (OSError, ValueError, TypeError, subprocess.SubprocessError, Refused):
                partial = True
        return {"status": "partial" if partial else "available", "count": len(guests),
                "truncated": len(unique) > len(guests) and len(unique) > 64,
                "items": guests}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError, Refused):
        return unavailable


def observe_virtualisation():
    """Read-only QEMU/libvirt prerequisite and system guest inventory."""
    package_names = VM_HOST_PACKAGES
    version_pattern = re.compile(r"[0-9A-Za-z.+:~_-]{1,96}\Z")

    def package(name):
        if name not in package_names:
            return {"status": "unavailable", "version": None}
        try:
            result = subprocess.run(
                ["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status}\t${Version}\n", name],
                env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                check=False, timeout=2)
            if len(result.stdout) > 256 or len(result.stderr) > 256:
                return {"status": "unavailable", "version": None}
            if result.returncode == 1 and not result.stdout.strip():
                return {"status": "not_installed", "version": None}
            fields = result.stdout.strip().split("\t")
            if (result.returncode != 0 or len(fields) != 2 or fields[0] != "installed" or
                    not version_pattern.fullmatch(fields[1])):
                return {"status": "unavailable", "version": None}
            return {"status": "installed", "version": fields[1]}
        except (OSError, subprocess.SubprocessError):
            return {"status": "unavailable", "version": None}

    def group_status(items, required):
        states = [items[name]["status"] for name in required]
        if all(state == "installed" for state in states):
            return "installed"
        if any(state == "installed" for state in states):
            return "partial"
        if all(state == "not_installed" for state in states):
            return "not_installed"
        return "unavailable"

    packages = {name: package(name) for name in package_names}
    qemu_version = packages["qemu-system-x86"]["version"] or packages["qemu-utils"]["version"]
    libvirt_version = packages["libvirt-daemon-system"]["version"] or packages["libvirt-clients"]["version"]
    units = ("virtqemud.service", "virtqemud.socket", "libvirtd.service", "libvirtd.socket")
    observed_units = {unit: system_state(unit) for unit in units}
    loaded_units = [(unit, state) for unit, state in observed_units.items()
                    if state["load"] not in ("not-found", "unknown")]
    active_unit = next((unit for unit, state in loaded_units if state["active"] == "active"), None)
    failed_unit = next((unit for unit, state in loaded_units if state["active"] == "failed"), None)
    service_state = ("active" if active_unit else "failed" if failed_unit else
                     "inactive" if loaded_units else
                     "not_installed" if all(state["load"] == "not-found"
                                             for state in observed_units.values()) else "unavailable")
    try:
        kvm_info = Path("/dev/kvm").stat()
        kvm_device = "present" if stat.S_ISCHR(kvm_info.st_mode) else "unavailable"
    except FileNotFoundError:
        kvm_device = "not_present"
    except OSError:
        kvm_device = "unavailable"
    try:
        architecture = command("/usr/bin/dpkg", "--print-architecture", timeout=2).strip()
        if not re.fullmatch(r"[a-z0-9-]{1,32}", architecture):
            architecture = None
    except (OSError, subprocess.SubprocessError):
        architecture = None
    try:
        debian_release = Path("/etc/debian_version").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        debian_release = ""
    install_supported = bool(re.match(r"13(?:\.|$)", debian_release) and architecture == "amd64" and
                             Path("/usr/bin/apt-get").is_file())
    guests_ready = (packages["qemu-system-x86"]["status"] == "installed" and
                    packages["qemu-utils"]["status"] == "installed" and
                    packages["libvirt-daemon-system"]["status"] == "installed" and
                    packages["libvirt-clients"]["status"] == "installed" and
                    Path("/usr/bin/virsh").is_file() and service_state == "active")
    guest_inventory = observe_virtual_machine_guests(guests_ready)
    return {
        "available": True,
        "source": "local_dpkg_systemd_read_only",
        "scope": "qemu_libvirt_host_only",
        "data_simulated": False,
        "packages": packages,
        "qemu": {"status": group_status(packages, ("qemu-system-x86", "qemu-utils")),
                 "version": qemu_version,
                 "binary_present": Path("/usr/bin/qemu-system-x86_64").is_file()},
        "libvirt": {"status": group_status(packages, ("libvirt-daemon-system", "libvirt-clients")),
                    "version": libvirt_version,
                    "virsh_present": Path("/usr/bin/virsh").is_file(),
                    "service_state": service_state,
                    "service_unit": active_unit or failed_unit or (loaded_units[0][0] if loaded_units else None)},
        "kvm_device": kvm_device,
        "architecture": architecture,
        "install_supported": install_supported,
        "guest_management_available": guests_ready and guest_inventory["status"] in ("available", "partial"),
        "guests": guest_inventory,
        "guest_lifecycle_verified": False,
    }


def validate_request(raw):
    if not isinstance(raw, dict) or set(raw) != {"action", "arguments", "confirm"}:
        raise Refused("invalid_request")
    action, args, confirm = raw["action"], raw["arguments"], raw["confirm"]
    if not isinstance(action, str) or not isinstance(args, dict) or not isinstance(confirm, str):
        raise Refused("invalid_request")
    if action in ("status", "hardware-status", "service-status", "maintenance-status") and args == {} and confirm == "":
        return action, args
    expected_confirmation = ACTION_CONFIRMATIONS.get(action, action.upper())
    if action not in ACTIONS or set(args) != ACTIONS[action] or confirm != expected_confirmation:
        raise Refused("invalid_action_or_confirmation")
    if action == "hostname" and (not isinstance(args["name"], str) or not HOST.fullmatch(args["name"])):
        raise Refused("invalid_hostname")
    if action in ("vm-start", "vm-shutdown") and (
            not isinstance(args["uuid"], str) or not VM_UUID.fullmatch(args["uuid"])):
        raise Refused("invalid_virtual_machine_identity")
    if action == "cloudflare-hostname" and (
            not valid_cloudflare_hostname(args["hostname"]) or args["access_confirmed"] != "true"):
        raise Refused("cloudflare_access_confirmation_required")
    if action == "music-library-set":
        path = args["path"]
        if (not isinstance(path, str) or len(path) > 512 or
                not path.startswith(("/srv/", "/mnt/", "/media/")) or
                os.path.normpath(path) != path or "\\" in path or
                any(ord(char) < 32 or ord(char) == 127 for char in path)):
            raise Refused("invalid_music_library_path")
    if action == "music-sharing-enable":
        private_networks = (ipaddress.ip_network("10.0.0.0/8"),
                            ipaddress.ip_network("172.16.0.0/12"),
                            ipaddress.ip_network("192.168.0.0/16"))
        try:
            address = ipaddress.ip_address(args["address"])
        except (ValueError, TypeError):
            raise Refused("invalid_music_sharing_address") from None
        if (address.version != 4 or not any(address in network for network in private_networks) or
                not isinstance(args["name"], str) or
                args["name"] != args["name"].strip() or
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,47}", args["name"])):
            raise Refused("invalid_music_sharing_configuration")
    if action == "urbackup-install":
        path = args["backup_path"]
        if (not isinstance(path, str) or
                not re.fullmatch(r"/(?:mnt|media|srv)/[A-Za-z0-9._/-]{1,480}", path) or
                os.path.normpath(path) != path or path.endswith("/") or
                any(part in ("", ".", "..") for part in Path(path).parts[1:]) or
                args["secure_admin_ack"] != "true"):
            raise Refused("invalid_urbackup_install_request")
    if action in maintenance.ACTIONS:
        try:
            maintenance.validate(action, args)
        except maintenance.Refused as exc:
            raise Refused(str(exc)) from None
    if action == "rdp-enable" and (not isinstance(args["user"], str) or not USER.fullmatch(args["user"])):
        raise Refused("invalid_debian_username")
    if action in ("wol-enable", "wol-disable") and (not isinstance(args["interface"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,14}", args["interface"])):
        raise Refused("invalid_wol_interface")
    if action in ("hardware-profile", "hardware-governor"):
        choices = ("power-saver", "balanced", "performance") if action == "hardware-profile" else ("performance", "schedutil", "ondemand", "conservative", "powersave")
        if not isinstance(args["value"], str) or args["value"] not in choices:
            raise Refused("invalid_performance_setting")
    if action == "network-review":
        if (not isinstance(args["mode"], str) or not isinstance(args["interface"], str) or not IFACE.fullmatch(args["interface"]) or
                args["mode"] not in ("keep_current", "dhcp_reservation", "static_review")):
            raise Refused("invalid_network_review")
    if action == "backup-review":
        mount = args["mount"]
        if (not isinstance(mount, str) or len(mount) > 512 or
                not mount.startswith(("/mnt/", "/media/", "/srv/")) or
                os.path.normpath(mount) != mount or "\\" in mount or
                any(ord(c) < 32 or ord(c) == 127 for c in mount) or
                type(args["minimum_gib"]) is not int or not 1 <= args["minimum_gib"] <= 100000):
            raise Refused("invalid_backup_review")
    if action == "storage-format-arm":
        if (args["filesystem"] not in ("ext4", "xfs") or
                args["layout"] not in ("independent", "mergerfs") or
                args["backup_confirmed"] != "true" or
                not isinstance(args["stable_ids_json"], str) or len(args["stable_ids_json"]) > 4096):
            raise Refused("invalid_storage_format_review")
        try:
            stable_ids = json.loads(args["stable_ids_json"])
        except (ValueError, TypeError):
            raise Refused("invalid_storage_format_identities") from None
        if (not isinstance(stable_ids, list) or not 1 <= len(stable_ids) <= 8 or
                any(not isinstance(identity, str) or not STORAGE_ID.fullmatch(identity) for identity in stable_ids) or
                len(set(stable_ids)) != len(stable_ids)):
            raise Refused("invalid_storage_format_identities")
    if action == "storage-format-commit":
        if (not isinstance(args["plan_sha256"], str) or
                not re.fullmatch(r"[0-9a-f]{64}", args["plan_sha256"]) or
                not isinstance(args["typed_confirmation"], str) or
                len(args["typed_confirmation"]) > 1200):
            raise Refused("invalid_storage_format_confirmation")
    if action == "storage-drive-arm":
        if (args["operation"] not in ("import", "pool", "allocation", "recover") or
                not isinstance(args["request_json"], str) or len(args["request_json"].encode("utf-8")) > 8192):
            raise Refused("invalid_drive_extender_review")
        try:
            parsed = json.loads(args["request_json"], object_pairs_hook=unique_json_object)
        except (ValueError, TypeError):
            raise Refused("invalid_drive_extender_request") from None
        if not isinstance(parsed, dict):
            raise Refused("invalid_drive_extender_request")
    if action == "storage-drive-commit":
        if (not isinstance(args["plan_sha256"], str) or
                not re.fullmatch(r"[0-9a-f]{64}", args["plan_sha256"]) or
                not isinstance(args["typed_confirmation"], str) or
                len(args["typed_confirmation"]) > 256):
            raise Refused("invalid_drive_extender_confirmation")
    return action, args


def verify_peer(conn):
    pid, uid, _gid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if pid <= 1 or uid == 0:
        return False
    try:
        active = command("/usr/bin/systemctl", "show", "-p", "MainPID", "--value",
                         "nexus-auth.service", timeout=2).strip()
        return active == str(pid) and Path(f"/proc/{pid}").stat().st_uid == uid
    except (OSError, subprocess.SubprocessError):
        return False


def atomic_write(path, data, mode=0o600):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".setup-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            os.fchmod(file.fileno(), mode)
            json.dump(data, file, separators=(",", ":"))
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def default_progress():
    return {"version": 1, "finished": False, "network_review": None,
            "backup_review": None, "job": None, "update_plan": None,
            "updates_applied": False, "autoremove_completed": False,
            "autoremove_pending_review": False, "reboot_requested": False}


def load_progress(path=JOURNAL):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return default_progress()
    with os.fdopen(fd, "r", encoding="utf-8") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077 or info.st_nlink != 1:
            raise Refused("unsafe_setup_state")
        data = json.loads(f.read(65537))
    if not isinstance(data, dict):
        raise Refused("invalid_setup_state")
    defaults = default_progress()
    legacy_fields = {"version", "finished", "network_review", "backup_review", "job"}
    if set(data) == legacy_fields:
        data.update({key: value for key, value in defaults.items() if key not in legacy_fields})
        atomic_write(path, data)
    if (set(data) != set(defaults) or data["version"] != 1 or
            type(data["finished"]) is not bool or (data["job"] is not None and
            (not isinstance(data["job"], dict) or data["job"].get("state") not in {"running", "completed", "failed", "interrupted"}))):
        raise Refused("invalid_setup_state")
    if data["job"] and data["job"]["state"] == "running":
        data["job"]["state"] = "interrupted"
        data["job"]["message"] = "Controller stopped before completion. Inspect actual status before retrying."
        atomic_write(path, data)
    return data


def clear_storage_authorization():
    try:
        info = STORAGE_AUTHORIZATION.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
            info.st_mode & 0o077 or info.st_nlink != 1):
        raise Refused("unsafe_storage_authorization")
    STORAGE_AUTHORIZATION.unlink()


def read_storage_authorization():
    try:
        fd = os.open(STORAGE_AUTHORIZATION, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 65536):
            raise Refused("unsafe_storage_authorization")
        value = json.loads(stream.read(65537))
    if (not isinstance(value, dict) or
            set(value) != {"version", "created_epoch", "expires_epoch", "layout", "plan"} or
            value["version"] != 1 or type(value["created_epoch"]) is not int or
            type(value["expires_epoch"]) is not int or
            value["layout"] not in ("independent", "mergerfs") or
            not isinstance(value["plan"], dict)):
        raise Refused("invalid_storage_authorization")
    now = int(time.time())
    if (value["expires_epoch"] - value["created_epoch"] != 300 or
            value["created_epoch"] > now + 5):
        raise Refused("invalid_storage_authorization_expiry")
    plan = value["plan"]
    required = {"source", "data_simulated", "filesystem", "stable_ids",
                "confirmation_phrase", "targets", "plan_sha256"}
    ids = plan.get("stable_ids") if isinstance(plan, dict) else None
    if (not isinstance(plan, dict) or set(plan) != required or plan["source"] != "nexus_storage_format_preflight" or
            plan["data_simulated"] is not False or plan["filesystem"] not in ("ext4", "xfs") or
            not isinstance(ids, list) or not 1 <= len(ids) <= 8 or
            any(not isinstance(identity, str) or not STORAGE_ID.fullmatch(identity) for identity in ids) or
            len(set(ids)) != len(ids) or
            plan["confirmation_phrase"] != "FORMAT " + " ".join(ids) or
            not isinstance(plan["targets"], list) or len(plan["targets"]) != len(ids) or
            not isinstance(plan["plan_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", plan["plan_sha256"])):
        raise Refused("invalid_storage_authorization")
    for identity, target in zip(ids, plan["targets"]):
        if (not isinstance(target, dict) or target.get("stable_id") != identity or
                not isinstance(target.get("model"), str) or not isinstance(target.get("path"), str) or
                type(target.get("size_bytes")) is not int or target["size_bytes"] <= 0 or
                not isinstance(target.get("old_layout"), str) or
                not isinstance(target.get("major_minor"), list) or len(target["major_minor"]) != 2 or
                any(type(value) is not int or value < 0 for value in target["major_minor"])):
            raise Refused("invalid_storage_authorization")
    digest_input = {key: value for key, value in plan.items() if key != "plan_sha256"}
    digest = hashlib.sha256(json.dumps(digest_input, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    if digest != plan["plan_sha256"]:
        raise Refused("invalid_storage_authorization_digest")
    if value["expires_epoch"] <= now:
        return None
    return value


def clear_drive_extender_authorization():
    try:
        info = DRIVE_EXTENDER_AUTHORIZATION.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
            info.st_mode & 0o077 or info.st_nlink != 1):
        raise Refused("unsafe_drive_extender_authorization")
    DRIVE_EXTENDER_AUTHORIZATION.unlink()


def checked_drive_extender_plan(plan, operation):
    required = {"source", "schema_version", "operation", "request", "nonce",
                "created_epoch", "observations", "plan_sha256", "confirmation_phrase"}
    if (not isinstance(plan, dict) or set(plan) != required or
            plan.get("source") != "nexus_drive_extender_plan" or
            plan.get("schema_version") != 1 or plan.get("operation") != operation or
            not isinstance(plan.get("request"), dict) or
            not isinstance(plan.get("observations"), dict) or
            type(plan.get("created_epoch")) is not int or
            not isinstance(plan.get("nonce"), str) or
            not re.fullmatch(r"[0-9a-f]{16}", plan["nonce"]) or
            not isinstance(plan.get("plan_sha256"), str) or
            not re.fullmatch(r"[0-9a-f]{64}", plan["plan_sha256"]) or
            not isinstance(plan.get("confirmation_phrase"), str) or
            len(plan["confirmation_phrase"]) > 256):
        raise Refused("invalid_drive_extender_plan")
    digest_input = {key: value for key, value in plan.items()
                    if key not in {"created_epoch", "plan_sha256", "confirmation_phrase"}}
    digest = hashlib.sha256(json.dumps(digest_input, sort_keys=True,
                                      separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()
    if not hmac.compare_digest(digest, plan["plan_sha256"]):
        raise Refused("invalid_drive_extender_plan_digest")
    request = plan["request"]
    if operation == "import" and set(request) == {"stable_id", "filesystem_uuid"}:
        prefix = f"IMPORT EXISTING DISK {request['stable_id']}"
    elif operation == "pool" and set(request) == {"stable_ids"}:
        prefix = "CREATE MERGERFS POOL"
    elif operation == "allocation" and set(request) == {"allocations"}:
        prefix = "ALLOCATE APPLICATION STORAGE"
    elif operation == "recover" and set(request) == {"snapshot_id"}:
        prefix = "RESTORE STORAGE CONFIGURATION"
    else:
        raise Refused("invalid_drive_extender_plan_request")
    expected_phrase = f"{prefix} {digest[:8].upper()}"
    if not hmac.compare_digest(plan["confirmation_phrase"], expected_phrase):
        raise Refused("invalid_drive_extender_confirmation_phrase")
    return plan


def read_drive_extender_authorization():
    try:
        fd = os.open(DRIVE_EXTENDER_AUTHORIZATION, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 65536):
            raise Refused("unsafe_drive_extender_authorization")
        value = json.loads(stream.read(65537))
    if (not isinstance(value, dict) or
            set(value) != {"version", "created_epoch", "expires_epoch", "operation", "plan"} or
            value.get("version") != 1 or type(value.get("created_epoch")) is not int or
            type(value.get("expires_epoch")) is not int or
            value.get("expires_epoch") - value.get("created_epoch") != 300 or
            value.get("operation") not in ("import", "pool", "allocation", "recover")):
        raise Refused("invalid_drive_extender_authorization")
    plan = checked_drive_extender_plan(value.get("plan"), value["operation"])
    now = int(time.time())
    if value["created_epoch"] > now + 5:
        raise Refused("invalid_drive_extender_authorization_expiry")
    if value["expires_epoch"] <= now:
        return None
    return {**value, "plan": plan}


def observe_drive_extender():
    try:
        raw = command("/usr/bin/nexus-drive-extender", "status", timeout=20)
        if len(raw.encode("utf-8")) > 65536:
            raise Refused("drive_extender_status_too_large")
        value = json.loads(raw)
        if (not isinstance(value, dict) or value.get("source") != "nexus_drive_extender_status" or
                value.get("data_simulated") is not False or
                value.get("state") not in ("not_configured", "ready", "degraded", "invalid") or
                type(value.get("valid")) is not bool or not isinstance(value.get("errors"), list) or
                not isinstance(value.get("drives"), list) or not isinstance(value.get("allocations"), dict) or
                not isinstance(value.get("recovery"), dict)):
            raise Refused("invalid_drive_extender_status")
        return value
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return {"source": "nexus_drive_extender_status", "data_simulated": False,
                "state": "invalid", "valid": False,
                "errors": ["Drive Extender status could not be validated."],
                "drives": [], "pool": None, "allocations": {},
                "recovery": {"snapshots": []}}


def run_drive_extender_preflight(operation, request):
    request_json = json.dumps(request, sort_keys=True, separators=(",", ":"))
    if len(request_json.encode("utf-8")) > 8192:
        raise Refused("drive_extender_request_too_large")
    raw = command("/usr/bin/nexus-drive-extender", "preflight", operation,
                  request_json, timeout=120)
    if len(raw.encode("utf-8")) > 65536:
        raise Refused("drive_extender_plan_too_large")
    value = json.loads(raw)
    return checked_drive_extender_plan(value, operation)


def apply_drive_extender(plan):
    plan = checked_drive_extender_plan(plan, plan.get("operation") if isinstance(plan, dict) else None)
    raw = command("/usr/bin/nexus-drive-extender", "apply",
                  json.dumps(plan, sort_keys=True, separators=(",", ":")), timeout=3600)
    if len(raw.encode("utf-8")) > 131072:
        raise Refused("drive_extender_result_too_large")
    value = json.loads(raw)
    if (not isinstance(value, dict) or value.get("source") != "nexus_drive_extender_result" or
            value.get("data_simulated") is not False or not isinstance(value.get("result"), dict) or
            not isinstance(value.get("status"), dict) or
            value["status"].get("source") != "nexus_drive_extender_status"):
        raise Refused("drive_extender_result_unverified")
    return value


def run_storage_preflight(stable_ids, filesystem):
    argv = ["/usr/bin/nexus-storage-format"]
    for identity in stable_ids:
        argv.extend(("--stable-id", identity))
    argv.extend(("--filesystem", filesystem, "--preflight"))
    raw = command(*argv, timeout=120)
    if len(raw.encode("utf-8")) > 65536:
        raise Refused("storage_preflight_too_large")
    plan = json.loads(raw)
    if (not isinstance(plan, dict) or plan.get("source") != "nexus_storage_format_preflight" or
            plan.get("data_simulated") is not False or plan.get("stable_ids") != stable_ids or
            plan.get("filesystem") != filesystem):
        raise Refused("invalid_storage_preflight")
    return plan


def smart_install():
    if Path("/usr/sbin/smartctl").is_file():
        return
    # Never take over a pre-existing distribution daemon or existing masks.
    units = ("smartmontools.service", "smartd.service")
    if any(system_state(unit)["load"] != "not-found" for unit in units):
        raise Refused("existing_smart_service_review_required")
    mutate("/usr/bin/systemctl", "mask", *units)
    env = {**ENV, "DEBIAN_FRONTEND": "noninteractive"}
    mutate("/usr/bin/apt-get", "update", timeout=300, env=env)
    mutate("/usr/bin/apt-get", "-s", "--no-remove", "--no-install-recommends", "install", "smartmontools",
           timeout=60, env=env)
    mutate("/usr/bin/apt-get", "-y", "--no-remove", "--no-install-recommends", "install", "smartmontools",
           timeout=1800, env=env)
    if not Path("/usr/sbin/smartctl").is_file() or any(system_state(unit)["active"] == "active" for unit in units):
        raise Refused("smart_install_not_verified")


def enable_virtualisation_host():
    for unit in VM_SOCKET_UNITS:
        if system_state(unit)["load"] != "loaded":
            continue
        mutate("/usr/bin/systemctl", "enable", "--now", unit, timeout=45)
        if system_state(unit)["active"] != "active":
            raise Refused("libvirt_socket_not_verified")
        return unit
    raise Refused("libvirt_socket_unavailable")


def virtual_machine_state(identity):
    if not isinstance(identity, str) or not VM_UUID.fullmatch(identity):
        raise Refused("invalid_virtual_machine_identity")
    state_text = virsh("domstate", identity, timeout=3).lower()
    states = {"running": "running", "blocked": "blocked", "paused": "paused",
              "shutdown": "shutdown", "shut off": "shut_off", "crashed": "crashed",
              "pmsuspended": "suspended", "in shutdown": "shutting_down"}
    if state_text not in states:
        raise Refused("virtual_machine_state_unavailable")
    return states[state_text]


def wait_for_virtual_machine_state(identity, expected, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if virtual_machine_state(identity) == expected:
                return
        except (OSError, ValueError, subprocess.SubprocessError, Refused):
            pass
        time.sleep(1)
    raise Refused("virtual_machine_state_not_verified")


def install_virtualisation_host():
    observed = observe_virtualisation()
    if observed["install_supported"] is not True:
        raise Refused("virtualisation_install_requires_debian_13_amd64")
    if (any(item["status"] != "not_installed" for item in observed["packages"].values()) or
            observed["libvirt"]["service_state"] != "not_installed" or
            observed["qemu"]["binary_present"] or observed["libvirt"]["virsh_present"]):
        raise Refused("existing_virtualisation_install_requires_review")
    env = {**ENV, "DEBIAN_FRONTEND": "noninteractive"}
    mutate("/usr/bin/apt-get", "update", timeout=300, env=env)
    apt_flags = ("--no-remove", "--no-upgrade", "--no-install-recommends")
    mutate("/usr/bin/apt-get", "-s", *apt_flags, "install", *VM_HOST_PACKAGES,
           timeout=120, env=env)
    mutate("/usr/bin/apt-get", "-y", *apt_flags, "install", *VM_HOST_PACKAGES,
           timeout=2400, env=env)
    observed = observe_virtualisation()
    if (any(item["status"] != "installed" for item in observed["packages"].values()) or
            not observed["libvirt"]["virsh_present"]):
        raise Refused("virtualisation_packages_not_verified")
    enable_virtualisation_host()
    return {}


def perform(action, args):
    """Return only advisory progress fields. Host-changing commands are fixed."""
    if action == "hostname":
        mutate("/usr/bin/hostnamectl", "set-hostname", args["name"])
        if socket.gethostname() != args["name"]:
            raise Refused("hostname_not_verified")
        # Rebuild the exact Host/SNI allowlist. IP recovery stays unchanged.
        mutate("/usr/bin/systemctl", "restart", "nexus-auth.service")
    elif action == "network-review":
        observed = observe_network()
        if not observed["available"] or args["interface"] not in {r["name"] for r in observed["interfaces"]}:
            raise Refused("network_interface_unavailable")
        return {"network_review": {**args, "applied": False,
                                   "note": "Preference saved; host IP, DNS and routes unchanged."}}
    elif action == "backup-review":
        result = json.loads(command("/usr/bin/nexus-backup-targets", "--json", "--target",
                                    args["mount"], "--minimum-free-gib", str(args["minimum_gib"]), timeout=12))
        if (result.get("changes_performed") is not False or
                result.get("eligible_for_automated_backup") is not False or
                result.get("independent_physical_disk_verified") is not False or
                result.get("selected_mountpoint") != args["mount"]):
            raise Refused("invalid_backup_observation")
        return {"backup_review": result}
    elif action == "rdp-install":
        mutate("/usr/bin/nexus-rdp", "install", "--noninteractive", "--confirm", "INSTALL NEXUS RDP", timeout=2400)
    elif action == "rdp-enable":
        mutate("/usr/bin/nexus-rdp", "enable", "--user", args["user"], "--confirm", "ENABLE NEXUS RDP")
    elif action == "rdp-disable":
        mutate("/usr/bin/nexus-rdp", "disable", "--confirm", "DISABLE NEXUS RDP")
    elif action in ("gnome-rdp-install", "gnome-rdp-prepare", "gnome-rdp-enable", "gnome-rdp-disable"):
        operation = action.removeprefix("gnome-rdp-")
        mutate("/usr/bin/nexus-gnome-rdp", operation, "--confirm", operation.upper() + " GNOME RDP", timeout=2400 if operation == "install" else 90)
    elif action in ("power-always-on", "power-allow-os-sleep", "wol-enable", "wol-disable"):
        operation = action.removeprefix("power-")
        arguments = ("--interface", args["interface"]) if action.startswith("wol-") else ()
        mutate("/usr/bin/nexus-power", operation, *arguments, "--confirm", operation.upper() + " NEXUS POWER", timeout=45)
    elif action in ("hardware-profile", "hardware-governor"):
        operation = action.removeprefix("hardware-")
        mutate("/usr/bin/nexus-hardware", operation, "--value", args["value"], "--confirm", operation.upper() + " NEXUS HARDWARE", timeout=30)
    elif action == "smart-install":
        smart_install()
    elif action == "smart-enable":
        if not Path("/usr/sbin/smartctl").is_file():
            raise Refused("smart_tools_not_installed")
        mutate("/usr/bin/systemctl", "enable", "--now", SMART)
        if system_state(SMART)["active"] != "active":
            raise Refused("smart_timer_not_verified")
    elif action == "smart-disable":
        mutate("/usr/bin/systemctl", "disable", "--now", SMART)
        mutate("/usr/bin/systemctl", "stop", "nexus-disk-probe.service")
        if system_state(SMART)["active"] != "inactive":
            raise Refused("smart_timer_not_verified")
    elif action in {"docker-install", "docker-engine-start", "docker-sample-up",
                    "docker-sample-update", "docker-sample-restart", "docker-sample-stop",
                    "docker-sample-remove"}:
        operation = {
            "docker-install": "install",
            "docker-engine-start": "engine-start",
            "docker-sample-up": "sample-up",
            "docker-sample-update": "sample-update",
            "docker-sample-restart": "sample-restart",
            "docker-sample-stop": "sample-stop",
            "docker-sample-remove": "sample-remove",
        }[action]
        timeout = (3000 if action == "docker-install" else
                   2700 if action == "docker-sample-update" else
                   720 if action == "docker-sample-up" else 240)
        mutate("/usr/bin/nexus-containers", operation, ACTION_CONFIRMATIONS[action], timeout=timeout)
    elif action in ("music-install", "music-enable", "music-disable", "music-restart"):
        operation = action.removeprefix("music-")
        timeout = 3600 if action == "music-install" else 240
        mutate("/usr/bin/nexus-music", operation, ACTION_CONFIRMATIONS[action], timeout=timeout)
    elif action == "music-library-set":
        mutate("/usr/bin/nexus-music", "set-library", args["path"],
               ACTION_CONFIRMATIONS[action], timeout=240)
    elif action == "music-rescan":
        mutate("/usr/bin/nexus-music", "rescan", ACTION_CONFIRMATIONS[action], timeout=60)
    elif action == "music-sharing-enable":
        mutate("/usr/bin/nexus-music", "sharing-enable", args["address"], args["name"],
               ACTION_CONFIRMATIONS[action], timeout=240)
    elif action == "music-sharing-disable":
        mutate("/usr/bin/nexus-music", "sharing-disable", ACTION_CONFIRMATIONS[action], timeout=240)
    elif action == "urbackup-install":
        mutate("/usr/bin/nexus-urbackup-install", "install",
               "--backup-path", args["backup_path"],
               "--admin-warning-accepted", args["secure_admin_ack"],
               "--confirm", ACTION_CONFIRMATIONS["urbackup-install"],
               timeout=3600)
    elif action == "mergerfs-install":
        observed = observe_mergerfs()
        if not observed["install_supported"] or observed["package_status"] != "not_installed":
            raise Refused("mergerfs_install_requires_supported_clean_state")
        env = {**ENV, "DEBIAN_FRONTEND": "noninteractive"}
        apt_flags = ("--no-remove", "--no-upgrade", "--no-install-recommends")
        mutate("/usr/bin/apt-get", "update", timeout=900, env=env)
        mutate("/usr/bin/apt-get", "-s", *apt_flags, "install", "mergerfs", "fuse3",
               timeout=300, env=env)
        mutate("/usr/bin/apt-get", "-y", *apt_flags, "install", "mergerfs", "fuse3",
               timeout=1800, env=env)
        if observe_mergerfs()["package_status"] != "installed":
            raise Refused("mergerfs_package_install_not_verified")
    elif action in maintenance.ACTIONS:
        maintenance.perform(action, args)
    elif action == "smb-enable":
        mutate("/usr/bin/nexus-smbctl", "activate", "--confirm",
               ACTION_CONFIRMATIONS[action], timeout=180)
        status = observe_smb()
        if status["available"] is not True or status["active"] is not True:
            raise Refused("smb_activation_not_verified")
    elif action == "smb-disable":
        mutate("/usr/bin/nexus-smbctl", "disable", "--confirm",
               ACTION_CONFIRMATIONS[action], timeout=90)
        unit = system_state("nexus-smb.service")
        if unit["active"] != "inactive" or unit["enabled"] not in ("disabled", "masked"):
            raise Refused("smb_shutdown_not_verified")
    elif action == "storage-format-arm":
        clear_storage_authorization()
        stable_ids = json.loads(args["stable_ids_json"])
        plan = run_storage_preflight(stable_ids, args["filesystem"])
        now = int(time.time())
        authorization = {"version": 1, "created_epoch": now,
                         "expires_epoch": now + 300, "layout": args["layout"], "plan": plan}
        atomic_write(STORAGE_AUTHORIZATION, authorization)
    elif action == "storage-drive-arm":
        clear_drive_extender_authorization()
        request = json.loads(args["request_json"], object_pairs_hook=unique_json_object)
        plan = run_drive_extender_preflight(args["operation"], request)
        now = int(time.time())
        authorization = {"version": 1, "created_epoch": now,
                         "expires_epoch": now + 300,
                         "operation": args["operation"], "plan": plan}
        atomic_write(DRIVE_EXTENDER_AUTHORIZATION, authorization)
    elif action == "storage-drive-commit":
        authorization = read_drive_extender_authorization()
        if (authorization is None or
                authorization["plan"].get("plan_sha256") != args["plan_sha256"] or
                authorization["plan"].get("confirmation_phrase") != args["typed_confirmation"]):
            raise Refused("drive_extender_authorization_expired_or_changed")
        # Consume the plan before the helper rechecks disks and mount state.
        # A partial change always requires a fresh owner review.
        clear_drive_extender_authorization()
        result = apply_drive_extender(authorization["plan"])
        if result.get("result", {}).get("operation") != authorization["operation"]:
            raise Refused("drive_extender_operation_mismatch")
    elif action == "storage-format-commit":
        authorization = read_storage_authorization()
        if (authorization is None or
                authorization["plan"].get("plan_sha256") != args["plan_sha256"] or
                authorization["plan"].get("confirmation_phrase") != args["typed_confirmation"]):
            raise Refused("storage_format_authorization_expired_or_changed")
        # This plan is one-use. Consume it before launching the formatter so a
        # timeout, restart or partial format cannot replay the same approval.
        clear_storage_authorization()
        plan = authorization["plan"]
        argv = ["/usr/bin/nexus-storage-format"]
        for identity in plan["stable_ids"]:
            argv.extend(("--stable-id", identity))
        argv.extend(("--filesystem", plan["filesystem"], "--confirm",
                     plan["confirmation_phrase"], "--expected-plan-sha256", plan["plan_sha256"]))
        raw = command(*argv, timeout=8 * 60 * 60)
        if len(raw.encode("utf-8")) > 65536:
            raise Refused("storage_format_result_too_large")
        result = json.loads(raw)
        if (not isinstance(result, dict) or result.get("source") != "nexus_storage_format_result" or
                result.get("data_simulated") is not False or
                result.get("filesystem") != plan["filesystem"] or
                not isinstance(result.get("completed"), list) or
                len(result["completed"]) != len(plan["stable_ids"])):
            raise Refused("storage_format_result_unverified")
    elif action == "vm-host-install":
        return install_virtualisation_host()
    elif action == "vm-host-enable":
        observed = observe_virtualisation()
        if (observed["qemu"]["status"] != "installed" or
                observed["libvirt"]["status"] != "installed" or
                not observed["libvirt"]["virsh_present"]):
            raise Refused("virtualisation_packages_not_ready")
        enable_virtualisation_host()
    elif action in ("vm-start", "vm-shutdown"):
        observed = observe_virtualisation()
        guests = observed["guests"]
        guest = next((item for item in guests["items"] if item["uuid"] == args["uuid"]), None)
        if guest is None or guests["status"] not in ("available", "partial"):
            raise Refused("virtual_machine_not_in_current_inventory")
        current = guest["state"]
        if action == "vm-start":
            if current not in ("shut_off", "crashed"):
                raise Refused("virtual_machine_must_be_stopped_to_start")
            virsh("start", args["uuid"], timeout=30)
            wait_for_virtual_machine_state(args["uuid"], "running")
        else:
            if current != "running":
                raise Refused("virtual_machine_must_be_running_to_shutdown")
            virsh("shutdown", args["uuid"], timeout=30)
            wait_for_virtual_machine_state(args["uuid"], "shut_off", seconds=45)
    elif action == "cloudflare-hostname":
        previous = read_cloudflare_config()
        data = {"hostname": args["hostname"], "access_required": True}
        atomic_write(CF_CONFIG, data, mode=0o644)
        try:
            mutate("/usr/bin/systemctl", "restart", "nexus-auth.service")
            if system_state("nexus-auth.service")["active"] != "active":
                raise Refused("nexus_auth_restart_not_verified")
        except (OSError, subprocess.SubprocessError, Refused):
            if previous:
                atomic_write(CF_CONFIG, previous, mode=0o644)
            else:
                try:
                    CF_CONFIG.unlink()
                except FileNotFoundError:
                    pass
            try:
                mutate("/usr/bin/systemctl", "restart", "nexus-auth.service")
            except (OSError, subprocess.SubprocessError):
                pass
            raise
    elif action == "cloudflare-disable":
        previous = read_cloudflare_config()
        if previous is None:
            return {}
        CF_CONFIG.unlink()
        try:
            mutate("/usr/bin/systemctl", "restart", "nexus-auth.service")
            if system_state("nexus-auth.service")["active"] != "active":
                raise Refused("nexus_auth_restart_not_verified")
        except (OSError, subprocess.SubprocessError, Refused):
            atomic_write(CF_CONFIG, previous, mode=0o644)
            try:
                mutate("/usr/bin/systemctl", "restart", "nexus-auth.service")
            except (OSError, subprocess.SubprocessError):
                pass
            raise
    elif action == "finish":
        return {"finished": True}
    else:
        raise Refused("invalid_action")
    return {}


class Controller:
    def __init__(self, path=JOURNAL):
        self.path = path
        self.lock = threading.Lock()
        self.progress = load_progress(path)
        # Invalidate the old combined transaction and never claim an old broker
        # restart proves a machine reboot. Preserve the legacy journal schema.
        legacy = ("update_plan", "updates_applied", "autoremove_completed",
                  "autoremove_pending_review", "reboot_requested")
        if any(self.progress[key] for key in legacy):
            if self.progress["reboot_requested"] and self.progress["job"]:
                self.progress["job"]["message"] = "Legacy reboot request is unverified; inspect actual host state."
            self.progress.update({key: default_progress()[key] for key in legacy})
            atomic_write(self.path, self.progress)

    def status(self):
        with self.lock:
            progress = json.loads(json.dumps(self.progress))
        busy = progress["job"] is not None and progress["job"]["state"] == "running"
        return {"ok": True, "progress": progress, "hostname": socket.gethostname(),
                "network": observe_network(), "rdp": observe_rdp(busy),
                "gnome_rdp": observe_gnome_rdp(busy),
                "urbackup": observe_urbackup_server(),
                "mergerfs": observe_mergerfs(),
                "health": observe_health(),
                "power": observe_power(),
                "smart": {"tools_installed": Path("/usr/sbin/smartctl").is_file(),
                          "timer": system_state(SMART)},
                "cloudflare": observe_cloudflare(),
                "applications": {**observe_containers(), "music": observe_music(),
                                 "smb": observe_smb()},
                "virtualisation": observe_virtualisation(),
                "storage_format_authorization": read_storage_authorization(),
                "drive_extender": observe_drive_extender(),
                "drive_extender_authorization": read_drive_extender_authorization(),
                "storage_approved": False, "client_login_verified": False}

    def submit(self, action, args):
        if action == "status":
            return self.status()
        if action == "hardware-status":
            return observe_hardware()
        if action == "service-status":
            return observe_service_status()
        with self.lock:
            busy = bool(self.progress["job"] and self.progress["job"]["state"] == "running")
            if action == "maintenance-status":
                return {"ok": True, "maintenance": maintenance.status(busy),
                        "job": self.progress["job"], "hostname": socket.gethostname()}
            if busy:
                return {"ok": False, "error": "another_job_running"}
            if ((action in maintenance.ACTIONS or maintenance.JOURNAL.exists() or maintenance.JOURNAL.is_symlink()) and
                    maintenance.reconcile(False)["state"] == "reboot_pending"):
                return {"ok": False, "error": "maintenance_reboot_pending"}
            job = {"action": action, "state": "running", "started": int(time.time()),
                   "message": "Action accepted; completion not yet verified."}
            next_state = {**self.progress, "job": job}
            atomic_write(self.path, next_state)
            self.progress = next_state
            threading.Thread(target=self.work, args=(action, args), daemon=True).start()
            return {"ok": True, "job": dict(job)}

    def work(self, action, args):
        try:
            updates = perform(action, args)
            state, message = "completed", "Action completed; review observed status."
            if action in maintenance.ACTIONS:
                message = "Review the independent maintenance journal for the result."
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            updates = {}
            state, message = "failed", "Action refused or failed. Inspect actual status; see local service journal."
        with self.lock:
            next_state = {**self.progress, **updates,
                          "job": {**self.progress["job"], "state": state, "message": message}}
            atomic_write(self.path, next_state)
            self.progress = next_state


def main():
    if os.geteuid() != 0 or os.environ.get("LISTEN_PID") != str(os.getpid()) or os.environ.get("LISTEN_FDS") != "1":
        raise Refused("root systemd socket activation required")
    info = STATE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise Refused("unsafe_setup_directory")
    controller = Controller()
    server = socket.socket(fileno=3)
    if server.family != socket.AF_UNIX or server.getsockname() != "/run/nexus-setup.sock":
        raise Refused("unexpected_setup_socket")
    while True:
        conn, _ = server.accept()
        with conn:
            conn.settimeout(3)
            try:
                if not verify_peer(conn):
                    continue
                with conn.makefile("rb") as stream:
                    raw = stream.readline(8193)
                if len(raw) > 8192 or not raw.endswith(b"\n"):
                    continue
                action, args = validate_request(json.loads(raw, object_pairs_hook=unique_json_object))
                result = controller.submit(action, args)
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
                result = {"ok": False, "error": "request_refused"}
            try:
                conn.sendall(json.dumps(result, separators=(",", ":")).encode() + b"\n")
            except OSError:
                pass


if __name__ == "__main__":
    main()

