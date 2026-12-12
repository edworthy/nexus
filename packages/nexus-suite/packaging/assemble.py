#!/usr/bin/env python3
"""Create one real Debian package from audited Nexus component payloads.

Only the separately audited Linux Client DEB is nested as a download asset.
No nested package is installed by maintainer scripts; no credentials.
Only read/write files under the temporary build staging directory.
"""
from __future__ import annotations
import argparse
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile

PACKAGES = ("nexus-recovery", "nexus-core", "nexus-helper", "nexus-auth",
            "nexus-web", "nexus-welcome")
VERSION_KEYS = {
    "nexus-recovery": "NEXUS_RECOVERY_VERSION",
    "nexus-core": "NEXUS_CORE_VERSION",
    "nexus-helper": "NEXUS_HELPER_VERSION",
    "nexus-auth": "NEXUS_AUTH_VERSION",
    "nexus-web": "NEXUS_WEB_VERSION",
    "nexus-welcome": "NEXUS_WELCOME_DEV_VERSION",
}


def command(*args: str) -> bytes:
    return subprocess.check_output(args)


def field(deb: Path, key: str) -> str:
    return command("dpkg-deb", "-f", str(deb), key).decode().strip()


def control_conffiles(deb: Path) -> set[str]:
    with tarfile.open(fileobj=BytesIO(command("dpkg-deb", "--ctrl-tarfile",
                                              str(deb))), mode="r:") as tar:
        for item in tar:
            if item.name.removeprefix("./") == "conffiles":
                stream = tar.extractfile(item)
                if stream is None:
                    raise ValueError("Invalid conffile record in " + deb.name)
                return set(stream.read().decode().splitlines())
    return set()


def unpack_safe(deb: Path, dest: Path, used: set[str]) -> None:
    with tarfile.open(fileobj=BytesIO(command("dpkg-deb", "--fsys-tarfile",
                                              str(deb))), mode="r:") as tar:
        for item in tar:
            name = item.name.removeprefix("./").rstrip("/")
            if name in ("", "."):
                continue
            posix = PurePosixPath(name)
            if posix.is_absolute() or ".." in posix.parts:
                raise ValueError("Unsafe archive path: " + name)
            if not (item.isdir() or item.isfile()):
                raise ValueError("Link/special file forbidden: " + name)
            target = dest.joinpath(*posix.parts)
            if item.isdir():
                if target.exists() and not target.is_dir():
                    raise ValueError("File/directory collision: " + name)
                target.mkdir(parents=True, exist_ok=True)
                continue
            if name in used or target.exists():
                raise ValueError("Duplicate component member: " + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            stream = tar.extractfile(item)
            if stream is None:
                raise ValueError("Archive member not readable: " + name)
            with target.open("xb") as outfile:
                shutil.copyfileobj(stream, outfile)
            target.chmod(item.mode & 0o777)
            used.add(name)


def put(root: Path, name: str, data: bytes, mode: int = 0o644) -> None:
    output = root / name
    if output.exists():
        raise ValueError("Extra file conflicts with component: " + name)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    output.chmod(mode)


def scripts(root: Path) -> None:
    postinst = """#!/bin/sh
set -e
warn() { echo "Nexus: $*" >&2; }
if [ "$1" = configure ]; then
  getent group nexus-setup-client >/dev/null || /usr/sbin/groupadd --system nexus-setup-client
  # The consolidated Suite replaces component maintainer scripts. Core's
  # SupplementaryGroups requires this group before any service start/restart.
  if ! getent group nexus-smb-status >/dev/null 2>&1; then
    /usr/sbin/groupadd --system nexus-smb-status
  fi
  # The Suite replaces Core's component postinst. Safely initialise the
  # read-only *filename-only* staged preview metadata access before Core starts.
  # status-access refuses unsafe/symlinked directories or preview files and
  # leaves them untouched on failure; Core then reports status unavailable.
  if ! /usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_stage.py status-access >/dev/null 2>&1; then
    warn 'SMB staged-preview status unavailable; inspect /var/lib/nexus-smb-stage permissions'
  fi
  if command -v deb-systemd-helper >/dev/null 2>&1; then
    for unit in nexus-core.service nexus-recovery.service; do
      if [ -z "${2:-}" ]; then
        deb-systemd-helper unmask "$unit" >/dev/null || warn "could not unmask $unit"
      fi
      if [ -z "${2:-}" ] || systemctl is-enabled --quiet "$unit"; then
        deb-systemd-helper enable "$unit" >/dev/null || warn "could not enable $unit"
      else
        deb-systemd-helper update-state "$unit" >/dev/null || warn "could not update $unit"
      fi
    done
    # Fresh Suite installation defaults to LAN web access (or loopback if
    # ambiguous). On upgrades preserve disabled/masked services and policy.
    if [ -z "${2:-}" ]; then
      for unit in nexus-auth.service nexus-setup.socket; do
        deb-systemd-helper enable "$unit" >/dev/null || warn "could not enable $unit"
      done
    fi
    if deb-systemd-helper --quiet was-enabled nexus-lan-recovery.timer; then
      deb-systemd-helper enable nexus-lan-recovery.timer >/dev/null || warn "could not enable recovery timer"
    fi
  fi
  if [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
    systemctl --system daemon-reload || warn 'daemon-reload failed'
    # Do not replace another NTP provider or turn on a previously disabled
    # time service. Debian package installation handles new provider startup.
    if systemctl is-enabled --quiet systemd-timesyncd.service; then
      deb-systemd-invoke start systemd-timesyncd.service || warn 'time synchronization service startup failed'
      deb-systemd-invoke try-restart systemd-timedated.service || warn 'time service detection refresh failed'
    fi
    if [ -z "${2:-}" ]; then
      if [ ! -d /etc/nexus-auth ] || [ -L /etc/nexus-auth ]; then
        warn 'unsafe Auth configuration directory; no automatic LAN policy'
      else
        /usr/bin/python3 -I /usr/lib/nexus-auth/nexus_lan.py --auto-default || warn 'LAN selection refused; inspect with sudo nexus-doctor'
      fi
      deb-systemd-invoke start nexus-core.service nexus-recovery.service || warn 'Core/Recovery startup failed'
      if systemctl is-enabled --quiet nexus-setup.socket; then
        deb-systemd-invoke start nexus-setup.socket || warn 'setup socket startup failed'
      fi
      if systemctl is-enabled --quiet nexus-auth.service; then
        deb-systemd-invoke start nexus-auth.service || warn 'Auth startup failed'
      fi
    else
      for unit in nexus-core.service nexus-recovery.service; do
        if systemctl is-enabled --quiet "$unit"; then
          if systemctl is-failed --quiet "$unit"; then
            systemctl reset-failed "$unit" || warn "could not clear $unit failure state"
          fi
          deb-systemd-invoke restart "$unit" || warn "$unit restoration failed"
        else
          deb-systemd-invoke try-restart "$unit" || warn "$unit active restart failed"
        fi
      done
      if systemctl is-enabled --quiet nexus-setup.socket; then
        deb-systemd-invoke start nexus-setup.socket || warn 'setup socket restoration failed'
      fi
      if systemctl is-enabled --quiet nexus-auth.service; then
        deb-systemd-invoke restart nexus-auth.service || warn 'Auth restoration failed'
      else
        deb-systemd-invoke try-restart nexus-auth.service || warn 'active Auth restart failed'
      fi
      # Previously enabled RDP is recovered by the timer, never enable
      # or restart a working RDP session in a package transaction.
    fi
    if systemctl is-enabled --quiet nexus-core.service; then
      /usr/bin/nexus-doctor core-check || warn "Core API not ready; inspect sudo nexus-doctor core-check and journalctl -u nexus-core"
    fi
    if systemctl is-enabled --quiet nexus-lan-recovery.timer; then
      deb-systemd-invoke start nexus-lan-recovery.timer || warn 'recovery timer startup failed'
    fi
    if [ "$(timeout 5s timedatectl show -p NTPSynchronized --value 2>/dev/null || true)" != yes ]; then
      warn 'clock synchronization not verified; inspect sudo nexus-doctor'
    fi
  fi
  echo 'Nexus installed. Run sudo nexus-doctor to inspect actual access and clock health.'
  echo 'Owner enrolment: sudo nexus-suite-setup (one-time local code).'
  echo 'Default server power policy blocks systemd sleep; inspect with sudo nexus-power status.'
fi
exit 0
"""
    prerm = """#!/bin/sh
set -e
# On removal, stop/mask only the Nexus-managed optional RDP profile.
# Do not disconnect RDP on a routine Suite upgrade.
if [ "$1" = remove ] && [ -d /run/systemd/system ] && [ -f /var/lib/nexus-gnome-rdp/policy.json ]; then
  /usr/bin/nexus-gnome-rdp disable --confirm 'DISABLE GNOME RDP'
  systemctl disable --now nexus-gnome-rdp-guard.timer
  echo 'Native RDP LAN guard retained; review its policy before changing provider.'
fi
if [ "$1" = remove ] && [ -f /etc/nexus-music/enabled ] && [ -x /usr/bin/nexus-music ]; then
  /usr/bin/nexus-music disable 'STOP AND DISABLE OWNTONE' || echo 'Nexus: OwnTone could not be stopped; review its service and Nexus integration.' >&2
fi
if [ "$1" = remove ] && [ -d /run/systemd/system ] && [ -f /var/lib/nexus-rdp/managed.json ]; then
  /usr/bin/nexus-rdp disable --confirm 'DISABLE NEXUS RDP'
fi
if { [ "$1" = remove ] || [ "$1" = upgrade ]; } && [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
  systemctl stop nexus-lan-recovery.timer nexus-lan-recovery.service nexus-setup.socket nexus-setup.service
  deb-systemd-invoke stop nexus-smb-guard.timer nexus-smb-guard.service \
    nexus-smb.service \
    nexus-disk-probe.timer nexus-disk-probe.service \
    nexus-helper.service >/dev/null || true
  if [ "$1" = remove ]; then
    systemctl disable nexus-setup.socket nexus-lan-recovery.timer
    deb-systemd-invoke stop nexus-auth.service nexus-core.service nexus-recovery.service >/dev/null || true
  fi
fi
exit 0
"""
    postrm = """#!/bin/sh
set -e
if command -v deb-systemd-helper >/dev/null 2>&1; then
  if [ "$1" = remove ]; then
    deb-systemd-helper mask nexus-core.service nexus-recovery.service >/dev/null || true
  fi
  if [ "$1" = purge ]; then
    for unit in nexus-lan-recovery.timer nexus-lan-recovery.service nexus-gnome-rdp-guard.timer nexus-gnome-rdp-guard.service nexus-http-redirect.service nexus-rdp-lan.service nexus-setup.socket nexus-setup.service nexus-smb-guard.timer nexus-smb-guard.service \
      nexus-smb.service \
      nexus-disk-probe.timer nexus-disk-probe.service \
      nexus-helper.service nexus-auth.service nexus-core.service \
      nexus-recovery.service; do
      deb-systemd-helper purge "$unit" >/dev/null || true
    done
  fi
fi
# Do not erase operator state, TLS keys, backups, databases or audit logs.
exit 0
"""
    for name, body in {"postinst": postinst, "prerm": prerm,
                       "postrm": postrm}.items():
        put(root, "DEBIAN/" + name, body.encode(), 0o755)


def read_versions(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            if key.startswith("NEXUS_"):
                out[key] = value
    return out


def assemble(components: Path, staging: Path, repo: Path, versions: dict[str, str],
             epoch: int, linux_client: Path | None = None) -> None:
    version = versions["NEXUS_SUITE_VERSION"]
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+~:-]+", version):
        raise ValueError("Bad Debian suite version")
    if staging.exists() and any(staging.iterdir()):
        raise ValueError("Staging directory is not empty")
    staging.mkdir(parents=True, exist_ok=True)
    (staging / "DEBIAN").mkdir()
    used = set()
    conffiles = set()
    component_versions = {}
    for name in PACKAGES:
        value = versions[VERSION_KEYS[name]]
        deb = components / (name + "_" + value + "_all.deb")
        if not deb.is_file() or deb.is_symlink():
            raise ValueError("Missing component: " + str(deb))
        if (field(deb, "Package") != name or field(deb, "Version") != value or
                field(deb, "Architecture") != "all"):
            raise ValueError("Unexpected component identity: " + deb.name)
        unpack_safe(deb, staging, used)
        new_conffiles = control_conffiles(deb)
        if new_conffiles & conffiles:
            raise ValueError("Duplicate conffile ownership")
        conffiles |= new_conffiles
        component_versions[name] = value

    if linux_client is None or not linux_client.is_file() or linux_client.is_symlink():
        raise ValueError("Missing standalone Nexus Linux Client DEB")
    client_version = versions.get("NEXUS_LINUX_CLIENT_VERSION", "")
    if (field(linux_client, "Package") != "nexus-linux-client" or
            field(linux_client, "Version") != client_version or
            field(linux_client, "Architecture") != "all"):
        raise ValueError("Unexpected Nexus Linux Client package identity")
    client_bytes = linux_client.read_bytes()
    if len(client_bytes) > 50 * 1024 * 1024:
        raise ValueError("Nexus Linux Client download exceeds the package limit")
    checksum_path = linux_client.with_name(linux_client.name + ".sha256")
    if not checksum_path.is_file() or checksum_path.is_symlink():
        raise ValueError("Missing standalone Nexus Linux Client checksum")
    checksum = checksum_path.read_text(encoding="ascii")
    digest = hashlib.sha256(client_bytes).hexdigest()
    expected_checksum = f"{digest}  {linux_client.name}\n"
    if checksum != expected_checksum:
        raise ValueError("Nexus Linux Client checksum does not match its DEB")
    download_dir = "usr/share/nexus-auth/downloads"
    put(staging, f"{download_dir}/nexus-linux-client.deb", client_bytes)
    put(staging, f"{download_dir}/nexus-linux-client.deb.sha256", checksum.encode("ascii"))
    put(staging, f"{download_dir}/nexus-linux-client.version", (client_version + "\n").encode("ascii"))

    assets = repo / "packages/nexus-suite"
    policy = json.loads((assets / "assets/firefox-policies.json").read_text())
    homepage = policy.get("policies", {}).get("Homepage", {})
    if (homepage.get("URL") != "https://127.0.0.1:8768/console/" or
            homepage.get("StartPage") != "homepage" or
            homepage.get("Locked") is not False):
        raise ValueError("Invalid Firefox Console policy")
    # Welcome 0.1.0-3 already ships a Firefox policy and console shortcut.
    # Preserve its conffile rather than duplicate dpkg ownership; reject a
    # mismatched URL or first-run settings before building the Suite.
    installed_policy = staging / "etc/firefox/policies/policies.json"
    if installed_policy.exists():
        from_welcome = json.loads(installed_policy.read_text())
        if from_welcome != policy:
            raise ValueError("Welcome Firefox policy differs from the Suite's approved local policy")
    else:
        put(staging, "etc/firefox/policies/policies.json",
            (json.dumps(policy, sort_keys=True, indent=2) + "\n").encode())
    conffiles.add("/etc/firefox/policies/policies.json")
    # The Suite owns the final executable launcher, independent of the
    # distribution-specific Firefox package, even if Welcome had a shortcut.
    shortcut = staging / "usr/share/applications/nexus-console.desktop"
    if shortcut.exists():
        if "Exec=firefox-esr https://127.0.0.1:8768/console/" not in shortcut.read_text():
            raise ValueError("Unexpected pre-existing Console shortcut")
        shortcut.write_bytes((assets / "assets/nexus-console.desktop").read_bytes())
        shortcut.chmod(0o644)
    else:
        put(staging, "usr/share/applications/nexus-console.desktop",
            (assets / "assets/nexus-console.desktop").read_bytes())
    for source, target in (
        ("nexus_setup_broker.py", "usr/lib/nexus-suite/nexus_setup_broker.py"),
        ("40-nexus-server.conf", "usr/lib/systemd/sleep.conf.d/40-nexus-server.conf"),
        ("nexus-lan-recovery.service", "lib/systemd/system/nexus-lan-recovery.service"),
        ("nexus-lan-recovery.timer", "lib/systemd/system/nexus-lan-recovery.timer"),
        ("nexus_http_redirect.py", "usr/lib/nexus-suite/nexus_http_redirect.py"),
        ("nexus-http-redirect.service", "lib/systemd/system/nexus-http-redirect.service"),
        ("nexus_rdp_lan.py", "usr/lib/nexus-suite/nexus_rdp_lan.py"),
        ("nexus-rdp-lan.service", "lib/systemd/system/nexus-rdp-lan.service"),
        ("nexus-gnome-rdp-guard.service", "lib/systemd/system/nexus-gnome-rdp-guard.service"),
        ("nexus-gnome-rdp-guard.timer", "lib/systemd/system/nexus-gnome-rdp-guard.timer"),
        ("nexus-setup.socket", "lib/systemd/system/nexus-setup.socket"),
        ("nexus-setup.service", "lib/systemd/system/nexus-setup.service"),
        ("nexus-auth-setup-client.conf", "lib/systemd/system/nexus-auth.service.d/90-nexus-setup-client.conf"),
    ):
        put(staging, target, (assets / "assets" / source).read_bytes())
    put(staging, "usr/bin/nexus-first-run",
        (assets / "assets/nexus-first-run").read_bytes(), 0o755)
    put(staging, "usr/share/applications/nexus-first-run.desktop",
        (assets / "assets/nexus-first-run.desktop").read_bytes())
    put(staging, "usr/bin/nexus-gnome-rdp",
        (assets / "assets/nexus-gnome-rdp").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-hardware",
        (assets / "assets/nexus-hardware").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-power",
        (assets / "assets/nexus-power").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-doctor",
        (assets / "assets/nexus-doctor").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-rdp",
        (assets / "assets/nexus-rdp").read_bytes(), 0o755)
    put(staging, "usr/lib/nexus-suite/nexus-rdp-session",
        (assets / "assets/nexus-rdp-session").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-suite-setup",
        (assets / "assets/nexus-suite-setup").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-console",
        (assets / "assets/nexus-console").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-storage-format",
        (assets / "assets/nexus-storage-format").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-storage-pool",
        (assets / "assets/nexus-storage-pool").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-drive-extender",
        (repo / "services/nexus-storage/drive_extender.py").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-containers",
        (assets / "assets/nexus-containers").read_bytes(), 0o755)
    put(staging, "usr/bin/nexus-music",
        (assets / "assets/nexus-music").read_bytes(), 0o755)
    for name in ("nexus-maintenance", "nexus-urbackup-install"):
        put(staging, "usr/bin/" + name, (assets / "assets" / name).read_bytes(), 0o755)
    put(staging, "usr/share/doc/nexus-suite/README.Debian",
        (assets / "README.Debian").read_bytes())
    put(staging, "usr/share/doc/nexus-suite/component-versions.json",
        (json.dumps(component_versions, sort_keys=True, indent=2) + "\n").encode())

    conflicts = ", ".join(PACKAGES)
    # Versioned Provides allows consumers of the old split packages to accept
    # the consolidated implementation. Conflicts/Replaces remain mandatory:
    # two different packages must never own the same service paths together.
    provides = ", ".join(
        f"{name} (= {versions[VERSION_KEYS[name]]})" for name in PACKAGES
    )
    control = f"""Package: nexus-suite
Version: {version}
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), openssl, systemd, init-system-helpers, xdg-utils, bash, iproute2, passwd, systemd-timesyncd | time-daemon, util-linux-extra, ca-certificates
Recommends: firefox-esr | firefox, avahi-daemon, libnss-mdns, ethtool, pci.ids, fdisk, e2fsprogs
Suggests: samba, samba-common-bin, acl, util-linux, xrdp, xorgxrdp, xfce4, dbus-x11, xfonts-base, smartmontools, gnome-remote-desktop, nftables, power-profiles-daemon, xfsprogs, mergerfs, fuse3
Provides: {provides}
Conflicts: {conflicts}
Replaces: {conflicts}
Description: Nexus all-in-one local server console (pre-alpha)
 Integrates Core, Recovery, HTTPS owner Auth, compiled Classic Glass,
 diagnostics, network metrics and read-only disk monitoring. Owner-reviewed
 package transactions and a separate reboot action are development features.
 Core/Recovery run locally; private LAN HTTPS defaults on for fresh installs; owner enrolment requires a local one-time code. Disk formatting remains a separate destructive owner-reviewed action.
 The Storage page can import unmounted ext4/XFS data filesystems without formatting, create UUID-based persistent mounts, build a mergerfs pool and allocate dedicated application directories. Every storage change requires two owner password checks and typed review; no existing file data is moved.
 This is not a finished backup, verified pool recovery or verified recovery server.
"""
    put(staging, "DEBIAN/control", control.encode())
    put(staging, "DEBIAN/conffiles",
        "".join(path + "\n" for path in sorted(conffiles)).encode())
    scripts(staging)

    # Archive directory modes must be deterministic and safe, independent of
    # the caller's umask. These are package payload paths, not runtime state.
    for directory, dirs, files in os.walk(staging):
        Path(directory).chmod(0o755)
        for name in dirs + files:
            os.utime(Path(directory) / name, (epoch, epoch))
    os.utime(staging, (epoch, epoch))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--components", type=Path, required=True)
    ap.add_argument("--staging", type=Path, required=True)
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--linux-client", type=Path, required=True)
    args = ap.parse_args()
    values = read_versions(args.repo / "installer/packaging/versions.env")
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", values["NEXUS_BUILD_EPOCH"]))
    assemble(args.components, args.staging, args.repo, values, epoch, args.linux_client)


if __name__ == "__main__":
    main()
