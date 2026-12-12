#!/usr/bin/env python3
"""Read-only forensic audit of one all-in-one Nexus Debian package."""
from __future__ import annotations
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

EXPECTED_MODULES = {
    "nexus-recovery", "nexus-core", "nexus-helper", "nexus-auth",
    "nexus-web", "nexus-welcome",
}
EXPECTED_CONF = {
    "etc/nexus-recovery/config.json", "etc/nexus-recovery/images.json",
    "etc/nexus-core/config.json", "etc/nexus-helper/config.json",
    "etc/nexus-auth/config.json", "etc/xdg/autostart/nexus-welcome.desktop",
    "etc/firefox/policies/policies.json",
}
REQUIRED_FILES = {
    "usr/lib/nexus-recovery/nexus_recovery.py",
    "usr/lib/nexus-core/nexus_core.py",
    "usr/lib/nexus-core/nexus_runtime.py",
    "usr/lib/nexus-core/nexus_service_state.py",
    "usr/lib/nexus-core/nexus_network.py",
    "usr/lib/nexus-core/nexus_telemetry.py",
    "usr/lib/nexus-core/nexus_host_hardware.py",
    "usr/lib/nexus-core/nexus_host_detail.py",
    "usr/lib/nexus-core/nexus_disks.py",
    "usr/lib/nexus-core/nexus_backup_targets.py",
    "usr/lib/nexus-core/nexus_smb_plan.py",
    "usr/lib/nexus-core/nexus_smb_stage.py",
    "usr/lib/nexus-core/nexus_smb_runtime.py",
    "usr/lib/nexus-core/nexus_smb_identity.py",
    "usr/lib/nexus-core/nexus_smb_access.py",
    "usr/lib/nexus-core/nexus_smb_repository.py",
    "usr/lib/nexus-core/nexus_smb_status.py",
    "usr/lib/nexus-core/nexus_urbackup.py",
    "usr/bin/nexus-urbackup-status",
    "lib/systemd/system/nexus-smb.service",
    "lib/systemd/system/nexus-smb-guard.service",
    "lib/systemd/system/nexus-smb-guard.timer",
    "usr/lib/nexus-core/nexus_disk_probe.py",
    "usr/lib/nexus-auth/nexus_auth.py",
    "usr/lib/nexus-auth/nexus_lan.py",
    "usr/lib/nexus-auth/nexus_build_info.py",
    "usr/lib/nexus-auth/nexus_urbackup_clients.py",
    "usr/lib/nexus-auth/nexus_backup_policy.py",
    "usr/lib/nexus-auth/nexus_backup_management.py",
    "usr/bin/nexus-urbackup-clients",
    "usr/lib/nexus-suite/nexus_setup_broker.py",
    "usr/lib/nexus-suite/nexus_http_redirect.py",
    "lib/systemd/system/nexus-http-redirect.service",
    "usr/lib/nexus-suite/nexus_rdp_lan.py",
    "lib/systemd/system/nexus-rdp-lan.service",
    "lib/systemd/system/nexus-setup.socket",
    "lib/systemd/system/nexus-setup.service",
    "lib/systemd/system/nexus-auth.service.d/90-nexus-setup-client.conf",
    "usr/lib/nexus-helper/nexus_helper.py",
    "usr/bin/nexus-backup-targets",
    "usr/bin/nexus-smb-plan",
    "usr/bin/nexus-smb-stage",
    "usr/bin/nexus-smbctl",
    "usr/bin/nexus-smbaccess",
    "usr/bin/nexus-smbrepo",
    "usr/bin/nexus-suite-setup",
    "usr/bin/nexus-first-run",
    "usr/bin/nexus-rdp",
    "usr/bin/nexus-doctor",
    "usr/bin/nexus-power",
    "usr/bin/nexus-hardware",
    "usr/lib/systemd/sleep.conf.d/40-nexus-server.conf",
    "lib/systemd/system/nexus-lan-recovery.service",
    "lib/systemd/system/nexus-lan-recovery.timer",
    "usr/bin/nexus-gnome-rdp",
    "lib/systemd/system/nexus-gnome-rdp-guard.service",
    "lib/systemd/system/nexus-gnome-rdp-guard.timer",
    "usr/lib/nexus-suite/nexus-rdp-session",
    "usr/share/applications/nexus-first-run.desktop",
    "usr/bin/nexus-console",
    "usr/bin/nexus-storage-format",
    "usr/bin/nexus-storage-pool",
    "usr/bin/nexus-containers",
    "usr/bin/nexus-music",
    "usr/bin/nexus-maintenance",
    "usr/bin/nexus-urbackup-install",
    "usr/share/nexus-web/components-setup.html",
    "usr/share/nexus-web/assets/nexus-components-setup.js",
    "usr/share/nexus-web/assets/nexus-components-setup.css",
    "usr/share/nexus-web/assets/nexus-components-launcher.js",
    "usr/share/nexus-web/assets/nexus-components-launcher.css",
    "usr/bin/nexus-auth-setup",
    "usr/share/nexus-web/index.html",
    "usr/share/applications/nexus-console.desktop",
    "usr/share/nexus/welcome/index.html",
    "usr/share/doc/nexus-suite/component-versions.json",
    "usr/share/nexus-auth/downloads/nexus-linux-client.deb",
    "usr/share/nexus-auth/downloads/nexus-linux-client.deb.sha256",
    "usr/share/nexus-auth/downloads/nexus-linux-client.version",
    "lib/systemd/system/nexus-recovery.service",
    "lib/systemd/system/nexus-core.service",
    "lib/systemd/system/nexus-auth.service",
    "lib/systemd/system/nexus-helper.service",
    "lib/systemd/system/nexus-disk-probe.service",
    "lib/systemd/system/nexus-disk-probe.timer",
}
NEXUS_SERVICES = ("nexus-recovery.service", "nexus-core.service",
                  "nexus-auth.service", "nexus-helper.service",
                  "nexus-disk-probe.service")


def output(*command: str) -> bytes:
    return subprocess.check_output(command)


def tar_members(raw: bytes) -> dict[str, tuple[tarfile.TarInfo, bytes | None]]:
    result = {}
    with tarfile.open(fileobj=BytesIO(raw), mode="r:") as archive:
        for item in archive.getmembers():
            name = item.name.removeprefix("./").rstrip("/")
            if name in result and item.isfile():
                raise ValueError("Duplicate archive file " + name)
            stream = archive.extractfile(item) if item.isfile() else None
            result[name] = (item, stream.read() if stream else None)
    return result


def verify_embedded_client(data: dict[str, tuple[tarfile.TarInfo, bytes | None]]) -> dict:
    """Verify the one nested DEB is a passive, checksum-matched client download."""
    package_path = "usr/share/nexus-auth/downloads/nexus-linux-client.deb"
    package = data[package_path][1]
    version_raw = data["usr/share/nexus-auth/downloads/nexus-linux-client.version"][1]
    checksum_raw = data["usr/share/nexus-auth/downloads/nexus-linux-client.deb.sha256"][1]
    if not isinstance(package, bytes) or len(package) > 50 * 1024 * 1024:
        raise ValueError("Invalid embedded Linux Client package size")
    try:
        version = version_raw.decode("ascii").strip()
        checksum = checksum_raw.decode("ascii")
    except (AttributeError, UnicodeError) as exc:
        raise ValueError("Invalid embedded Linux Client metadata") from exc
    if not re.fullmatch(r"[0-9A-Za-z.+~:-]{1,64}", version):
        raise ValueError("Invalid embedded Linux Client version")
    digest = hashlib.sha256(package).hexdigest()
    expected = f"{digest}  nexus-linux-client_{version}_all.deb\n"
    if checksum != expected:
        raise ValueError("Embedded Linux Client checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="nexus-client-audit-") as temp:
        embedded = Path(temp) / "nexus-linux-client.deb"
        embedded.write_bytes(package)
        if (output("dpkg-deb", "-f", str(embedded), "Package").decode().strip() != "nexus-linux-client" or
                output("dpkg-deb", "-f", str(embedded), "Version").decode().strip() != version or
                output("dpkg-deb", "-f", str(embedded), "Architecture").decode().strip() != "all"):
            raise ValueError("Embedded Linux Client package identity mismatch")
        client_control = tar_members(output("dpkg-deb", "--ctrl-tarfile", str(embedded)))
        if any(name in client_control for name in ("preinst", "postinst", "prerm", "postrm")):
            raise ValueError("Downloadable Linux Client must have no maintainer scripts")
    return {"version": version, "sha256": digest}


def inspect(package: Path, component_audit: dict | None = None) -> dict:
    package = Path(package)
    if output("dpkg-deb", "-f", str(package), "Package").decode().strip() != "nexus-suite":
        raise ValueError("Incorrect Debian package")
    version = output("dpkg-deb", "-f", str(package), "Version").decode().strip()
    if output("dpkg-deb", "-f", str(package), "Architecture").decode().strip() != "all":
        raise ValueError("Expected architecture-independent package")
    deps = output("dpkg-deb", "-f", str(package), "Depends").decode()
    if not all(dep in deps for dep in ("python3", "openssl", "systemd-timesyncd | time-daemon", "util-linux-extra", "ca-certificates")):
        raise ValueError("Missing required runtime dependencies")
    # Browser is a recommendation, not a hard runtime dependency: Firefox
    # ESR is in Debian 13 and Ubuntu's supported Firefox uses the snap package.
    if "firefox-esr" in deps or "firefox" in deps:
        raise ValueError("Firefox must not block headless or Ubuntu installation")
    recommends = output("dpkg-deb", "-f", str(package), "Recommends").decode()
    if not all(name in recommends and name not in deps for name in ("avahi-daemon", "libnss-mdns", "ethtool", "pci.ids")):
        raise ValueError("LAN name discovery must remain a recommendation")
    if any(name in deps or name in recommends for name in ("docker.io", "docker-compose", "docker-ce", "docker-ce-cli")):
        raise ValueError("Docker Engine and Compose must remain optional")
    if "firefox-esr | firefox" not in recommends:
        raise ValueError("Expected Debian ESR or Ubuntu Firefox recommendation")
    suggests = output("dpkg-deb", "-f", str(package), "Suggests").decode()
    if "power-profiles-daemon" not in suggests or "power-profiles-daemon" in deps or "power-profiles-daemon" in recommends:
        raise ValueError("Native power daemon must remain optional")
    for pkg in ("xrdp", "xorgxrdp", "xfce4", "dbus-x11", "xfonts-base", "smartmontools", "gnome-remote-desktop", "nftables", "mergerfs", "fuse3"):
        if pkg not in suggests or pkg in deps or pkg in recommends:
            raise ValueError("Storage/RDP extras must remain explicitly opt-in: " + pkg)
    provides = output("dpkg-deb", "-f", str(package), "Provides").decode()
    if not all(name + " (= " in provides for name in EXPECTED_MODULES):
        raise ValueError("Missing versioned providers for modular Nexus upgrades")
    for forbidden in ("libreoffice", "gnome-core", "task-gnome-desktop"):
        if forbidden in deps:
            raise ValueError("Unwanted heavy desktop dependency " + forbidden)
    conflict = output("dpkg-deb", "-f", str(package), "Conflicts").decode()
    if not all(pkg in conflict for pkg in EXPECTED_MODULES):
        raise ValueError("Consolidated package must not overlap modular packages")

    data = tar_members(output("dpkg-deb", "--fsys-tarfile", str(package)))
    control = tar_members(output("dpkg-deb", "--ctrl-tarfile", str(package)))
    missing = REQUIRED_FILES - set(data)
    if missing:
        raise ValueError("Missing component payload: " + repr(sorted(missing)))
    directory = data.get("etc/nexus-auth")
    if directory is None or not directory[0].isdir() or directory[0].uid != 0 or directory[0].gid != 0 or directory[0].mode & 0o777 != 0o755:
        raise ValueError("Unsafe Auth directory metadata")
    nested_packages = {name for name in data if name.endswith(".deb")}
    if nested_packages != {"usr/share/nexus-auth/downloads/nexus-linux-client.deb"}:
        raise ValueError("Only the audited Linux Client download may be nested")
    embedded_client = verify_embedded_client(data)
    for name, (member, _) in data.items():
        if member.issym() or member.islnk() or member.isdev() or member.mode & 0o6000:
            raise ValueError("Unsafe member in suite: " + name)
        if name.endswith(("https.key", "bootstrap.token", "auth.sqlite3", "state.sqlite3")):
            raise ValueError("No per-install secret/state may be packaged: " + name)
    conf = set(control["conffiles"][1].decode().splitlines())
    if conf != {"/" + name for name in EXPECTED_CONF}:
        raise ValueError("Suite /etc conffiles mismatch: " + repr(sorted(conf)))
    observed_etc = {n for n, (m, _) in data.items() if n.startswith("etc/") and m.isfile()}
    if observed_etc != EXPECTED_CONF:
        raise ValueError("Unexpected /etc package payload")

    policy = json.loads(data["etc/firefox/policies/policies.json"][1])
    hp = policy.get("policies", {}).get("Homepage", {})
    if (hp.get("URL") != "https://127.0.0.1:8768/console/" or
            hp.get("StartPage") != "homepage" or hp.get("Locked") is not False):
        raise ValueError("Wrong Firefox local Console homepage")
    setup = data["usr/bin/nexus-suite-setup"][1].decode()
    if "systemctl enable --now nexus-auth.service" not in setup or "nexus-auth-setup" not in setup:
        raise ValueError("Missing local owner setup path")
    if ("systemctl unmask nexus-core.service nexus-recovery.service" not in setup or
            "systemctl enable --now nexus-core.service nexus-recovery.service" not in setup):
        raise ValueError("First-run setup must recover local read-only services after modular replacement")
    if data["usr/bin/nexus-suite-setup"][0].mode & 0o111 == 0:
        raise ValueError("Setup helper not executable")
    for name in ("usr/bin/nexus-first-run", "usr/bin/nexus-doctor", "usr/bin/nexus-power", "usr/bin/nexus-hardware", "usr/bin/nexus-gnome-rdp", "usr/bin/nexus-rdp", "usr/lib/nexus-suite/nexus-rdp-session", "usr/bin/nexus-storage-format", "usr/bin/nexus-storage-pool", "usr/bin/nexus-containers", "usr/bin/nexus-music", "usr/bin/nexus-maintenance", "usr/bin/nexus-urbackup-install"):
        if not data[name][0].mode & 0o111:
            raise ValueError("Missing executable setup/RDP asset: " + name)
    containers = data["usr/bin/nexus-containers"][1].decode()
    if ("docker.sock:/var/run/docker.sock" in containers or
            "127.0.0.1:8180:8080" not in containers or
            "read_only: true" not in containers or "cap_drop:" not in containers or
            "no-new-privileges:true" not in containers or "mem_limit: 128m" not in containers or
            "cpus: 0.50" not in containers or "pids_limit: 64" not in containers or
            'run_compose(["rm", "--stop", "--force", "web"]' not in containers or
            "--remove-orphans" in containers or "--volumes" in containers or
            "REMOVE NEXUS SAMPLE CONTAINER" not in containers or
            "sample-remove" not in containers):
        raise ValueError("Unsafe Docker sample binding or removal policy")
    music = data["usr/bin/nexus-music"][1].decode()
    if (not music.startswith("#!/usr/bin/python3 -I\n") or
            '"29.4.143.gite2a3915-1+trixie"' not in music or
            '"f0893138b48288a95d3ff98182c503abccec109415678ae2640236cb48f51acf"' not in music or
            '"ced19b117ddf85755afd2bec068e05088db88f47eec23f616df6fce87cdfb410"' not in music or
            'bind_address = "127.0.0.1"' not in music or
            "ConditionPathExists=/etc/nexus-music/enabled" not in music or
            "User=owntone" not in music or
            "ProtectSystem=strict" not in music or
            "ReadOnlyPaths=/var/lib/nexus-music/library" not in music or
            "BindReadOnlyPaths=" not in music or "RequiresMountsFor=" not in music or
            "--mdns-no-daap --mdns-no-web --mdns-no-rsp --mdns-no-cname" not in music or
            '"--no-upgrade", "--no-remove", "--no-install-recommends"' not in music or
            '"scope": "optional_owntone_loopback_or_private_lan_daap"' not in music or
            '"library_configured": isinstance(directory, str)' not in music or
            '"/api/library/count"' not in music or '"PUT", "/api/update"' not in music or
            '"USE THIS FOLDER AS OWNTONE MUSIC LIBRARY"' not in music or
            '"RESCAN OWNTONE MUSIC LIBRARY"' not in music or
            '"nexus-storage-pool.service"' not in music or
            '"ENABLE DAAP AND BONJOUR SHARING"' not in music or
            '"DISABLE DAAP AND BONJOUR SHARING"' not in music or
            "PRIVATE_IPV4" not in music or "secrets.token_urlsafe(32)" not in music or
            "websocket_port = 0" not in music or
            'trusted_networks = { "localhost" }' not in music or
            'admin_password = "{sharing["admin_password"]}"' not in music or
            'password = "{sharing["daap_password"]}"' not in music or
            'ExecStart=/usr/sbin/owntone -f --mdns-no-daap --mdns-no-web --mdns-no-rsp --mdns-no-cname' not in music or
            'ExecStart=/usr/sbin/owntone -f --mdns-no-web --mdns-no-rsp --mdns-no-cname' not in music or
            'system_state("avahi-daemon.service")' not in music):
        raise ValueError("OwnTone package pin, loopback default, authenticated private LAN sharing, read-only library, lifecycle or APT safeguards missing")
    broker = data["usr/lib/nexus-suite/nexus_setup_broker.py"][1].decode()
    auth = data["usr/lib/nexus-auth/nexus_auth.py"][1].decode()
    urbackup_clients = data["usr/lib/nexus-auth/nexus_urbackup_clients.py"][1].decode()
    if ("enroll-linux-client" not in auth or "/api/v1/client-setup/redeem" not in auth or
            "CREATE ONE-TIME LINUX SETUP" not in auth or
            "URBACKUP_ENROLLMENT_TTL = 10 * 60" not in auth or
            "'nexus_url': update_identity['nexus_url'] if update_identity else None" not in auth or
            "'tls_fingerprint': ticket['tls_fingerprint']" not in auth or
            "prepare_client_enrollment" not in urbackup_clients or
            "create_enrolled_client" not in urbackup_clients):
        raise ValueError("Linux setup-code enrollment is missing its bounded owner and one-use server paths")
    if ("music-sharing-enable" not in broker or "music-sharing-disable" not in broker or
            "optional_owntone_loopback_or_private_lan_daap" not in broker or
            "music-sharing-enable" not in auth or "music-sharing-disable" not in auth):
        raise ValueError("OwnTone sharing actions must pass the bounded owner-authenticated broker path")
    if ("smb-enable" not in broker or "smb-disable" not in broker or
            '"/usr/bin/nexus-smbctl", "activate"' not in broker or
            '"/usr/bin/nexus-smbctl", "disable"' not in broker or
            "smb-enable" not in auth or "smb-disable" not in auth or
            "def observe_smb()" not in broker or "filesystem_access_verified\": False" not in broker):
        raise ValueError("SMB activation must use the bounded owner-authenticated controller and preserve unverified access claims")
    if ("def observe_virtualisation()" not in broker or
            '"qemu-system-x86"' not in broker or '"libvirt-daemon-system"' not in broker or
            '"/dev/kvm"' not in broker or '"guest_lifecycle_verified": False' not in broker):
        raise ValueError("QEMU/libvirt status must be observed read-only and must not claim guest lifecycle verification")
    if ("vm-host-install" not in broker or "vm-host-enable" not in broker or
            'virsh("list", "--all", "--uuid"' not in broker or
            'virsh("shutdown", args["uuid"]' not in broker or
            '"--no-remove", "--no-upgrade"' not in broker or
            "'vm-start'" not in auth or "'vm-shutdown'" not in auth or
            'virsh("destroy"' in broker):
        raise ValueError("VM host setup and guest lifecycle must use fixed owner-authenticated actions without forced power off")
    web_assets = "\n".join(item.decode("utf-8", "replace") for name, (kind, item) in data.items()
                            if name.startswith("usr/share/nexus-web/assets/") and name.endswith(".js"))
    if ("Installed component summary" not in web_assets or "Refresh all status" not in web_assets or
            "QEMU" not in web_assets or "UrBackup" not in web_assets or
            "use Components for system package updates" not in web_assets):
        raise ValueError("Unified component status page is missing its live component summary or update boundary")
    if ("Virtual machines" not in web_assets or "Existing virtual machines" not in web_assets or
            "Shut down gracefully" not in web_assets or "Install QEMU and libvirt" not in web_assets or
            "Guest creation, browser consoles" not in web_assets or
            "Authorised by your current owner session" not in web_assets):
        raise ValueError("Virtual Machines page is missing observed guests, owner-confirmed controls or scope boundaries")
    if ("Enable SMB sharing" not in web_assets or "Disable SMB sharing" not in web_assets or
            "Authorised by your current owner session" not in web_assets or "smb-enable" not in web_assets):
        raise ValueError("SMB owner controls are missing from the compiled Glass console")
    if ("Set up a Linux computer over VPN or another subnet" not in web_assets or
            "Create one-time setup code" not in web_assets or
            "NEXUS-SETUP-1:" not in web_assets or
            "Set up trusted updates in Nexus Linux Client" not in web_assets or
            "tls_fingerprint" not in web_assets or
            "Cloudflare Access is not supported" not in web_assets):
        raise ValueError("Guided Linux enrollment form is missing from the compiled Glass console")
    if ("/usr/bin/nexus-music disable 'STOP AND DISABLE OWNTONE'" not in control["prerm"][1].decode() or
            "owntone" in deps.lower()):
        raise ValueError("Suite removal must disable its separately managed OwnTone service")
    if "--browser" not in setup or "exec /usr/bin/nexus-auth-setup" not in setup:
        raise ValueError("Missing browser enrollment path")
    redirect_unit = data["lib/systemd/system/nexus-http-redirect.service"][1].decode()
    if not all(setting in redirect_unit for setting in ("DynamicUser=yes", "ProtectSystem=strict", "NoNewPrivileges=yes", "CapabilityBoundingSet=CAP_NET_BIND_SERVICE", "BindsTo=nexus-auth.service")):
        raise ValueError("HTTP redirect must be isolated and tied to Auth")
    socket_unit = data["lib/systemd/system/nexus-setup.socket"][1].decode()
    broker_unit = data["lib/systemd/system/nexus-setup.service"][1].decode()
    dropin = data["lib/systemd/system/nexus-auth.service.d/90-nexus-setup-client.conf"][1].decode()
    if ("ListenStream=/run/nexus-setup.sock" not in socket_unit or "SocketMode=0660" not in socket_unit
            or "SocketGroup=nexus-setup-client" not in socket_unit or "Accept=no" not in socket_unit
            or "SupplementaryGroups=nexus-setup-client" not in dropin
            or "StateDirectoryMode=0700" not in broker_unit or "User=root" not in broker_unit
            or "systemctl enable --now nexus-setup.socket" not in setup):
        raise ValueError("Missing opt-in setup controller isolation")
    if any(p in data for p in ("etc/nexus-auth/lan.json", "etc/nexus-auth/rdp-lan.json", "var/lib/nexus-setup/progress.json")):
        raise ValueError("No pre-approved LAN or setup state may ship")
    first_run = data["usr/bin/nexus-first-run"][1].decode()
    if "sudo /usr/bin/nexus-suite-setup" not in first_run or "sudo /usr/bin/nexus-console" in first_run:
        raise ValueError("First run must elevate only the setup command")
    launcher = data["usr/bin/nexus-console"][1].decode()
    if "https://127.0.0.1:8768/console/" not in launcher or "firefox-esr" not in launcher or "firefox" not in launcher:
        raise ValueError("Console launcher must choose Firefox ESR or Firefox")
    if not data["usr/bin/nexus-console"][0].mode & 0o111:
        raise ValueError("Console launcher must be executable")
    formatter = data["usr/bin/nexus-storage-format"][1].decode()
    if (not formatter.startswith("#!/usr/bin/python3 -I\n") or
            "os.geteuid() != 0" not in formatter or "sys.stdin.isatty()" not in formatter or
            'expected = ("ERASE " + stable_ids[0])' not in formatter or
            'def storage_format_plan(' not in formatter or 'def apply_format(' not in formatter or
            '--expected-plan-sha256' not in formatter or
            'choices=("ext4", "xfs")' not in formatter or "shell=True" in formatter):
        raise ValueError("Storage formatter is missing its root, local TTY, preflight, plan-bound commit, filesystem or no-shell guard")
    broker = data["usr/lib/nexus-suite/nexus_setup_broker.py"][1].decode()
    auth_source = data["usr/lib/nexus-auth/nexus_auth.py"][1].decode()
    if ("storage-format-arm" not in broker or "storage-format-commit" not in broker or
            "STORAGE_AUTHORIZATION" not in broker or "os.O_NOFOLLOW" not in broker or
            "expires_epoch" not in broker or
            "storage-format-arm" not in auth_source or "storage-format-commit" not in auth_source):
        raise ValueError("Double-authorised storage format path is missing its expiring one-use broker plan or owner actions")
    pooler = data["usr/bin/nexus-storage-pool"][1].decode()
    if (not pooler.startswith("#!/usr/bin/python3 -I\n") or
            "os.geteuid() != 0" not in pooler or "sys.stdin.isatty()" not in pooler or
            "CONFIGURE NEXUS MERGERFS POOL" not in pooler or
            "SET INDEPENDENT VOLUMES" not in pooler or
            "REMOVE NEXUS STORAGE LAYOUT" not in pooler or
            "filesystem_uuid" not in pooler or "branches-mount-timeout-fail=true" not in pooler or
            "BindsTo={systemd_units}" not in pooler or "shell=True" in pooler or
            "os.system(" in pooler):
        raise ValueError("Storage layout CLI is missing its local-consent, identity, mount-dependency or no-shell guards")
    shortcut = data["usr/share/applications/nexus-console.desktop"][1].decode()
    if "Exec=/usr/bin/nexus-console" not in shortcut:
        raise ValueError("Console desktop shortcut must use portable launcher")

    for unit in NEXUS_SERVICES:
        raw = data["lib/systemd/system/" + unit][1].decode()
        if "127.0.0.1" in raw:
            continue
        if unit in ("nexus-core.service", "nexus-auth.service", "nexus-recovery.service"):
            # Loopback binding is defined in their config JSON, not unit text.
            if unit == "nexus-core.service":
                config = json.loads(data["etc/nexus-core/config.json"][1])
                if config["bind_host"] != "127.0.0.1":
                    raise ValueError("Core not bound to localhost")
            if unit == "nexus-auth.service":
                config = json.loads(data["etc/nexus-auth/config.json"][1])
                if config["bind_host"] != "127.0.0.1":
                    raise ValueError("Auth not bound to localhost")
            if unit == "nexus-recovery.service":
                config = json.loads(data["etc/nexus-recovery/config.json"][1])
                if config["admin_host"] != "127.0.0.1":
                    raise ValueError("Recovery not bound to localhost")
    sleep_policy = data["usr/lib/systemd/sleep.conf.d/40-nexus-server.conf"][1].decode()
    if sleep_policy != "[Sleep]\nAllowSuspend=no\nAllowHibernation=no\nAllowHybridSleep=no\nAllowSuspendThenHibernate=no\n":
        raise ValueError("Missing exact always-on vendor policy")
    post = control["postinst"][1].decode()
    if any(token in post for token in ("systemctl mask sleep.target", "nmcli ", "ethtool -s", "nexus-power wol-", "nexus-hardware profile", "nexus-hardware governor")):
        raise ValueError("Unexpected automatic power or network mutation")
    if "deb-systemd-invoke start nexus-core.service nexus-recovery.service" not in post:
        raise ValueError("Core/Recovery first-install startup missing")
    core_unit = data["lib/systemd/system/nexus-core.service"][1].decode()
    if not all(token in core_unit for token in ("Type=notify", "NotifyAccess=main", "RestartPreventExitStatus=78", "StartLimitBurst=3", "DynamicUser=yes", "StateDirectoryMode=0700", "PrivateDevices=yes")):
        raise ValueError("Core readiness or private-state protection missing")
    # Both Debian's passwd/groupadd and adduser/addgroup create system groups.
    # The consolidated Suite Depends on passwd and uses groupadd; component
    # Core uses addgroup. Require either explicit allowlisted form.
    group_creation = ("/usr/sbin/groupadd --system nexus-smb-status" in post or
                      "addgroup --system --quiet nexus-smb-status" in post)
    setup = "/usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_stage.py status-access"
    core_start = "deb-systemd-invoke start nexus-core.service nexus-recovery.service"
    if ("SupplementaryGroups=nexus-smb-status" not in core_unit or
            "ReadOnlyPaths=/etc/nexus-core /var/lib/nexus-smb-stage" not in core_unit or
            not group_creation or setup not in post or
            post.index(setup) >= post.index(core_start)):
        raise ValueError("Core staged-preview filename access is not read-only and isolated")
    if "/usr/bin/nexus-doctor core-check" not in post or 'deb-systemd-invoke restart "$unit"' not in post:
        raise ValueError("Core readiness check or enabled service restoration missing")
    if "try-restart nexus-auth.service" not in post:
        raise ValueError("Active Auth upgrade restart missing")
    if "deb-systemd-invoke start nexus-setup.socket" in post and "if systemctl is-enabled --quiet nexus-setup.socket; then" not in post:
        raise ValueError("Setup socket cannot auto-start without previous explicit enablement")
    if "--auto-default" not in post or "if systemctl is-enabled --quiet nexus-auth.service; then" not in post:
        raise ValueError("Missing safe first-install LAN startup and enabled service restoration")
    if "deb-systemd-invoke start nexus-lan-recovery.timer" not in post:
        raise ValueError("Missing enabled service recovery timer startup")
    recovery = data["lib/systemd/system/nexus-lan-recovery.service"][1].decode()
    if "ExecStart=/usr/bin/nexus-doctor recover --quiet" not in recovery:
        raise ValueError("Recovery timer must use fixed allowlisted doctor command")
    for bad in ("systemctl enable --now",
                "start nexus-helper", "start nexus-disk-probe", "nexus-rdp", "nexus-gnome-rdp", "gnome-remote-desktop.service", "xrdp.service", "rm -rf",
                "mkfs.", "wipefs", "parted "):
        if bad in post:
            raise ValueError("Unsafe automatic postinstall action: " + bad)
    for part in ("postinst", "prerm", "postrm"):
        if any(bad in control[part][1].decode() for bad in ("rm -rf", "wipefs", "mkfs.", "parted ")):
            raise ValueError("Destructive maintainer script " + part)
    versions = json.loads(data["usr/share/doc/nexus-suite/component-versions.json"][1])
    if set(versions) != EXPECTED_MODULES:
        raise ValueError("Incorrect packaged module set")
    if component_audit:
        if component_audit.get("status") != "pass":
            raise ValueError("Component audit did not pass")
        source = {x["package"]: x["version"] for x in component_audit.get("packages", [])}
        if source != versions:
            raise ValueError("Component provenance mismatch")
    return {
        "result": "nexus_suite_archive_integrity_and_policy_verified",
        "validation_level": "archive_only_requires_apt_and_real_system_testing",
        "version": version,
        "package": package.name,
        "bytes": package.stat().st_size,
        "sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
        "modules": versions,
        "linux_client_download": embedded_client,
        "firefox_homepage": hp["URL"],
        "auto_services": ["nexus-core.service", "nexus-recovery.service", "nexus-auth.service", "nexus-setup.socket", "nexus-lan-recovery.timer"],
        "opt_in_services": ["nexus-helper.service", "nexus-disk-probe.timer", "nexus-rdp-lan.service", "gnome-remote-desktop.service"],
        "ready_for_production": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("deb", type=Path)
    parser.add_argument("--components", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = inspect(args.deb,
                         json.loads(args.components.read_text()) if args.components else None)
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print("SUITE AUDIT FAILED: " + str(exc), file=sys.stderr)
        return 1
    report = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(report)
    print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
