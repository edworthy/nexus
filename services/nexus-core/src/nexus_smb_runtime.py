#!/usr/bin/env python3
"""Experimental B011 SMB controller: standalone, opt-in, fail-closed Samba.

Never edits /etc/samba/smb.conf. No service starts at package installation.
All changes need a local root CLI, explicit confirmation and an existing
root-owned inactive preview from nexus-smb-stage. No shell commands are used.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

CONFIG_DIR = Path("/etc/nexus-smb")
CONFIG = CONFIG_DIR / "smb.conf"
MANIFEST = CONFIG_DIR / "managed.json"
PREVIOUS = CONFIG_DIR / "previous.json"
STAGE_DIR = Path("/var/lib/nexus-smb-stage")
LOCK = Path("/run/lock/nexus-smb.lock")
SERVICE = "nexus-smb.service"
SAFE_INTERFACE = re.compile(r"[A-Za-z0-9_.-]{1,15}\Z", re.ASCII)
SAFE_SHARE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,31}\Z", re.ASCII)
RFC1918 = tuple(ipaddress.ip_network(x) for x in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


class SmbError(ValueError):
    pass


def run(argv: list[str], *, input_text: str | None = None, timeout: int = 20) -> str:
    """Fixed argv only; do not log stdin, stdout, credentials or environment."""
    try:
        result = subprocess.run(argv, input=input_text, text=True, timeout=timeout,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                check=False, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                                                  "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SmbError("Required Samba/system service command unavailable") from exc
    if result.returncode:
        raise SmbError("SMB prerequisite or service command failed: " + argv[0].split("/")[-1])
    return result.stdout


def require_root():
    if os.geteuid() != 0:
        raise SmbError("This operation requires local root and explicit confirmation")


def validate_lan(interface: str, bind: str, *, addresses: dict | None = None) -> str:
    if not isinstance(interface, str) or not SAFE_INTERFACE.fullmatch(interface):
        raise SmbError("Unsafe or unspecified LAN interface")
    try:
        address = ipaddress.ip_address(bind)
    except ValueError as exc:
        raise SmbError("Invalid LAN bind address") from exc
    if address.version != 4 or not any(address in net for net in RFC1918):
        raise SmbError("Only an explicit RFC1918 LAN IPv4 address is supported")
    if addresses is None:
        try:
            addresses = json.loads(run(["/usr/sbin/ip", "-j", "-4", "address",
                                        "show", "dev", interface]))
        except (json.JSONDecodeError, SmbError) as exc:
            raise SmbError("Unable to verify a real, assigned LAN interface") from exc
    if (not isinstance(addresses, list) or len(addresses) != 1 or
            addresses[0].get("ifname") != interface or
            not any(item.get("family") == "inet" and item.get("local") == bind
                    for item in addresses[0].get("addr_info", []))):
        raise SmbError("LAN address is not assigned to that interface")
    return str(address)


def disk_parent(device_id: str, *, sysfs: Path = Path("/sys/dev/block")) -> str:
    """Resolve a real physical block ancestor. Reject virtual/DM/loop devices."""
    if not re.fullmatch(r"\d{1,5}:\d{1,8}", device_id):
        raise SmbError("Invalid mount major/minor identity")
    link = sysfs / device_id
    if not link.is_symlink():
        raise SmbError("Unknown physical block device")
    resolved = link.resolve(strict=True)
    parts = resolved.parts
    if "virtual" in parts or "block" not in parts:
        raise SmbError("Virtual, layered or unknown disk requires manual review")
    idx = parts.index("block")
    if len(parts) <= idx + 1:
        raise SmbError("Physical parent not found")
    disk = parts[idx + 1]
    if not re.fullmatch(r"(?:sd[a-z]+|nvme\d+n\d+|mmcblk\d+|vd[a-z]+)", disk):
        raise SmbError("Only unambiguous local physical block devices supported")
    return disk


def check_disk_independence(target: str) -> dict:
    """Require one root and target mount, separate sysfs physical disk parents."""
    module = _load_neighbor("nexus_backup_targets.py", "_nexus_mount_for_smb_live")
    report = module.inventory()
    review = module.review_target(report, target, minimum_free_gib=10)
    if review["status"] != "review_required" or review["warnings"]:
        raise SmbError("Mounted target is unavailable, unsafe or below capacity")
    mounts = module.read_mounts()
    roots = [r for r in mounts if r["mountpoint"] == "/"]
    selected = [r for r in mounts if r["mountpoint"] == target]
    if len(roots) != 1 or len(selected) != 1:
        raise SmbError("Root or target mount is ambiguous")
    root_disk = disk_parent(roots[0]["dev"])
    target_disk = disk_parent(selected[0]["dev"])
    if root_disk == target_disk:
        raise SmbError("Target belongs to the operating system's physical disk")
    if not os.path.ismount(target):
        raise SmbError("Selected location is no longer a mounted filesystem")
    # Device names and major/minor numbers locate a live observation only.
    # Never persist them as the authority for a prepared share.
    mount = selected[0]
    if mount.get("mount_root") != "/":
        raise SmbError("Only whole filesystem mounts are supported")
    dev = mount["dev"]
    device = "/dev/block/" + dev
    identity = _load_neighbor("nexus_smb_identity.py", "_nexus_storage_identity")

    def check_live_binding():
        info = os.stat(device)
        mounted = os.stat(target)
        if (not stat.S_ISBLK(info.st_mode) or
                f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}" != dev or
                f"{os.major(mounted.st_dev)}:{os.minor(mounted.st_dev)}" != dev or
                not os.path.ismount(target) or disk_parent(dev) != target_disk):
            raise SmbError("Mounted filesystem device changed during verification")
        current = module.read_mounts()
        if ([r for r in current if r["mountpoint"] == target] != selected or
                [r for r in current if r["mountpoint"] == "/"] != roots or
                disk_parent(roots[0]["dev"]) != root_disk):
            raise SmbError("Mount or physical parent changed during verification")

    try:
        check_live_binding()
        rows = identity.read_inventory(run)
        observed = identity.identify(rows, target_disk, dev, mount["fs_type"],
                                     identity.probe_filesystem(run, device))
        check_live_binding()
    except (identity.IdentityError, OSError) as exc:
        raise SmbError(str(exc)) from exc
    return {"target": target, "root_disk": root_disk, "target_disk": target_disk,
            "storage_identity": observed, "checked": True,
            "independent_at_observation": True}


def verify_prepared_storage(entry: dict) -> dict:
    identity = _load_neighbor("nexus_smb_identity.py", "_nexus_storage_verify")
    try:
        expected = identity.validate_record(entry.get("storage_identity"))
        observed = check_disk_independence(entry["path"])
        identity.verify(expected, observed["storage_identity"])
    except identity.IdentityError as exc:
        raise SmbError(str(exc)) from exc
    return observed


def _load_neighbor(filename: str, name: str):
    spec = spec_from_file_location(name, Path(__file__).with_name(filename))
    if spec is None or spec.loader is None:
        raise SmbError("Required Nexus component is missing")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_private(path: Path, *, max_bytes: int = 65536) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077 or info.st_nlink != 1:
            raise SmbError("Unsafe root-owned SMB file")
        data = os.read(fd, max_bytes + 1)
        if len(data) > max_bytes:
            raise SmbError("Oversized SMB file")
        return data
    finally:
        os.close(fd)


def _private_dir(path: Path, create: bool = False) -> None:
    if create and not path.exists():
        path.mkdir(mode=0o700)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise SmbError("SMB private directory ownership or permissions are unsafe")


def _atomic_file(path: Path, data: bytes) -> None:
    _private_dir(path.parent)
    tmp = path.with_name(path.name + ".new")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(tmp, flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def _staged(share: str) -> dict:
    if not SAFE_SHARE.fullmatch(share):
        raise SmbError("Invalid staged share name")
    _private_dir(STAGE_DIR)
    record = json.loads(_read_private(STAGE_DIR / (share + ".preview.json"), max_bytes=16384))
    if (record.get("kind") != "nexus_b011_inactive_smb_preview" or
            record.get("active") is not False or
            record.get("configuration_included") is not False or
            record.get("changes_to_backup_target") is not False or
            record.get("share_name") != share or
            record.get("manual_review_required") is not True or
            record.get("plan_status") != "manual_review_required"):
        raise SmbError("Inactive preview is malformed or already applied")
    stage = _load_neighbor("nexus_smb_stage.py", "_nexus_stage_for_live")
    current = stage._validated_plan(target=record["target_mountpoint"],
                                    share=share, user=record["username"],
                                    min_gib=record["minimum_free_gib"])
    if current["status"] != "manual_review_required":
        raise SmbError("Live mount preflight no longer passes")
    if record["smb_conf_preview"] != stage.preview_config(current):
        raise SmbError("Staged preview differs from live approved-for-review policy")
    return record


def render_config(entries: list[dict], *, interface: str, address: str) -> str:
    if not entries or len(entries) > 16:
        raise SmbError("One to sixteen private shares required")
    if not SAFE_INTERFACE.fullmatch(interface):
        raise SmbError("Invalid network interface")
    ip = ipaddress.ip_address(address)
    if ip.version != 4 or not any(ip in n for n in RFC1918):
        raise SmbError("Non-private LAN binding rejected")
    lines = [
        "[global]", "   server role = standalone server", "   security = user",
        "   map to guest = Never", "   restrict anonymous = 2",
        "   smb ports = 445", f"   interfaces = {address}/32 127.0.0.1/8",
        "   bind interfaces only = yes", "   server min protocol = SMB3_00",
        "   server signing = mandatory", "   server smb encrypt = required",
        "   usershare allow guests = no", "   load printers = no",
        "   printing = bsd", "   printcap name = /dev/null",
        "   disable spoolss = yes",
        "   private dir = /var/lib/nexus-smb/private",
        "   pid directory = /run/nexus-smb",
        "   passdb backend = tdbsam:/var/lib/nexus-smb/private/passdb.tdb",
        "   lock directory = /run/nexus-smb", "   state directory = /var/lib/nexus-smb",
        "   cache directory = /var/cache/nexus-smb", "   log file = /var/log/nexus-smb/smbd.log",
        "   max log size = 1000",
    ]
    seen = set()
    stage = _load_neighbor("nexus_smb_stage.py", "_nexus_stage_for_render")
    for entry in sorted(entries, key=lambda e: e["name"].lower()):
        name, path, user = entry["name"], entry["path"], entry["user"]
        if name.lower() in seen:
            raise SmbError("Duplicate share name")
        seen.add(name.lower())
        original = {
            "kind": "b011_smb_share_dry_run", "status": "manual_review_required",
            "warnings": [], "share_name": name, "target_mountpoint": path,
            "username": user, "preview_policy": {
                "guest_access": False, "read_only": True, "browseable": False,
                "follow_symlinks": False, "access": "named_user_only", "share_path": path},
            "changes_performed": False, "automatic_configuration_approved": False,
            "independent_physical_disk_verified": False, "samba_config_modified": False,
            "samba_service_enabled": False, "user_created": False,
            "backup_repository_created": False,
        }
        snippet = stage.preview_config(original)
        if entry.get("access") == "read-write":
            snippet = snippet.replace("    read only = yes\n", "    read only = no\n")
        elif entry.get("access") != "read-only":
            raise SmbError("Unknown SMB access mode")
        lines.append(snippet.rstrip())
    return "\n".join(lines) + "\n"


def _validate_manifest_storage(data: dict, *, allow_legacy: bool = False) -> None:
    version = data.get("version")
    if type(version) is not int or version not in (1, 2):
        raise SmbError("Invalid managed Samba manifest")
    if not isinstance(data.get("shares"), list):
        raise SmbError("Invalid share manifest entries")
    if version == 1:
        if allow_legacy:
            return
        raise SmbError("Legacy device-name manifest: offline removal and re-preparation required")
    identity = _load_neighbor("nexus_smb_identity.py", "_nexus_manifest_identity")
    for entry in data["shares"]:
        try:
            if not isinstance(entry, dict):
                raise SmbError("Invalid share manifest entry")
            identity.validate_record(entry.get("storage_identity"))
        except identity.IdentityError as exc:
            raise SmbError(str(exc)) from exc


def _load_manifest(*, allow_legacy: bool = False) -> dict | None:
    if not MANIFEST.exists():
        return None
    _private_dir(CONFIG_DIR)
    data = json.loads(_read_private(MANIFEST))
    if not isinstance(data, dict):
        raise SmbError("Invalid managed Samba manifest")
    _validate_manifest_storage(data, allow_legacy=allow_legacy)
    config = render_config(data["shares"], interface=data["interface"],
                           address=data["bind_address"])
    if hashlib.sha256(config.encode()).hexdigest() != data.get("sha256"):
        raise SmbError("Manifest/config digest disagreement")
    if _read_private(CONFIG) != config.encode():
        raise SmbError("Samba configuration modified outside Nexus")
    return data


def _write_manifest(data: dict):
    config = render_config(data["shares"], interface=data["interface"],
                           address=data["bind_address"]).encode()
    data = {**data, "sha256": hashlib.sha256(config).hexdigest()}
    raw = (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
    if MANIFEST.exists():
        _atomic_file(PREVIOUS, _read_private(MANIFEST))
    _atomic_file(CONFIG, config)
    _atomic_file(MANIFEST, raw)


def _ensure_inactive():
    if subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", SERVICE],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        raise SmbError("Disable the Nexus SMB service before modifying shares")


def prepare(share: str, interface: str, bind: str, *,
            access: str = "read-only", expected: str = "") -> dict:
    require_root()
    if access not in ("read-only", "read-write"):
        raise SmbError("Unknown access mode")
    confirmation = f"PREPARE {share} {'RW' if access == 'read-write' else 'RO'}"
    if expected != confirmation:
        raise SmbError("Explicit share and access mode confirmation required")
    _ensure_inactive()
    record = _staged(share)
    validate_lan(interface, bind)
    observed = check_disk_independence(record["target_mountpoint"])
    _private_dir(CONFIG_DIR, create=True)
    existing = _load_manifest()
    if existing is not None and (existing["interface"], existing["bind_address"]) != (interface, bind):
        raise SmbError("All Nexus shares must use one configured LAN interface and address")
    shares = list(existing["shares"]) if existing else []
    for entry in shares:
        verify_prepared_storage(entry)
    if any(e["name"].lower() == share.lower() for e in shares):
        raise SmbError("Existing share requires explicit removal before replacement")
    shares.append({"name": share, "path": record["target_mountpoint"],
                   "user": record["username"], "access": access,
                   "minimum_free_gib": record["minimum_free_gib"],
                   "storage_identity": observed["storage_identity"]})
    data = {"version": 2, "interface": interface, "bind_address": bind,
            "shares": shares, "automatic_activation": False}
    prospective = render_config(shares, interface=interface, address=bind)
    # testparm runs on a PRIVATE temporary config, never changing live Samba.
    temp = CONFIG_DIR / "validate-only.conf"
    fd = os.open(temp, os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, prospective.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        run(["/usr/bin/testparm", "-s", str(temp)])
    finally:
        temp.unlink()
    # Recheck the selected identity immediately before persisting it.
    verify_prepared_storage(shares[-1])
    _write_manifest(data)
    return {"state": "prepared_inactive", "share": share, "read_only": access == "read-only",
            "network_exposed": False, "service_started": False,
            "independent_disk_checked_at_preparation": True}


def remove_share(share: str, confirmation: str) -> dict:
    """Offline only: remove share definition, never any user files or accounts."""
    require_root()
    if not SAFE_SHARE.fullmatch(share) or confirmation != f"REMOVE OFFLINE SHARE {share}":
        raise SmbError("Exact offline share removal confirmation required")
    _ensure_inactive()
    # Legacy definitions may only be removed offline, never silently blessed.
    manifest = _load_manifest(allow_legacy=True)
    if not manifest or not any(row["name"] == share for row in manifest["shares"]):
        raise SmbError("Named Nexus share is not configured")
    remaining = [row for row in manifest["shares"] if row["name"] != share]
    if remaining:
        candidate = render_config(remaining, interface=manifest["interface"],
                                  address=manifest["bind_address"])
        temp = CONFIG_DIR / "validate-only.conf"
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, candidate.encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            run(["/usr/bin/testparm", "-s", str(temp)])
        finally:
            temp.unlink()
        _write_manifest({**manifest, "shares": remaining})
    else:
        _atomic_file(PREVIOUS, _read_private(MANIFEST))
        # No service can be active; retain prior snapshot for explicit rollback.
        CONFIG.unlink()
        MANIFEST.unlink()
    return {"status": "share_definition_removed_offline", "share": share,
            "service_started": False, "user_account_removed": False,
            "share_data_deleted": False, "repository_deleted": False}


def verify_access(data: dict) -> None:
    """Check dedicated account flags and effective ACLs before startup and while active."""
    access = _load_neighbor("nexus_smb_access.py", "_nexus_access_for_verify")
    for entry in data["shares"]:
        name = access.user_name(entry["user"])
        try:
            identity = pwd.getpwnam(name)
        except KeyError as exc:
            raise SmbError("Dedicated local Samba account is not provisioned") from exc
        if identity.pw_uid == 0 or identity.pw_shell not in (
                "/usr/sbin/nologin", "/sbin/nologin", "/bin/false"):
            raise SmbError("SMB login account is not isolated from interactive system access")
        account = run(["/usr/bin/pdbedit", "--configfile=" + str(CONFIG),
                       "-L", "-v", "-u", name])
        names = re.findall(r"^Unix username:[ \t]*([^\r\n]+)$", account, re.MULTILINE)
        flags = re.findall(r"^Account Flags:[ \t]*\[([A-Z ]+)\][ \t]*$", account, re.MULTILINE)
        if len(names) != 1 or names[0].strip() != name or len(flags) != 1:
            raise SmbError("Dedicated Samba account state could not be verified")
        bits = set(flags[0].replace(" ", ""))
        if "U" not in bits or bits - {"U", "X", "H"}:
            raise SmbError("Dedicated Samba account disabled, locked, passwordless or unsupported")
        acl = access.check_acl(entry["name"])
        if acl.get("mounted_root_has_entry") is not True:
            raise SmbError("Required mounted-root ACL was not verified")


def shutdown_smb() -> None:
    """Attempt all shutdown operations even when one fails."""
    failures = []
    for action, unit in (("stop", SERVICE), ("stop", "nexus-smb-guard.timer"),
                         ("disable", SERVICE), ("disable", "nexus-smb-guard.timer")):
        try:
            run(["/usr/bin/systemctl", action, unit], timeout=40)
        except SmbError:
            failures.append((action, unit))
    if failures:
        raise SmbError("SMB shutdown/disable could not be fully confirmed; check systemctl immediately")


def verify_installed() -> dict:
    data = _load_manifest()
    if not data:
        raise SmbError("No Nexus Samba configuration prepared")
    validate_lan(data["interface"], data["bind_address"])
    planner = _load_neighbor("nexus_smb_plan.py", "_nexus_plan_for_verify")
    inventory = planner._mount_module().inventory()
    for entry in data["shares"]:
        verify_prepared_storage(entry)
        current = planner.plan_share(inventory, target=entry["path"],
                                     share_name=entry["name"], username=entry["user"],
                                     minimum_free_gib=entry["minimum_free_gib"])
        if current["status"] != "manual_review_required":
            raise SmbError("Mounted share no longer meets free-space or safety policy")
    run(["/usr/bin/testparm", "-s", str(CONFIG)])
    verify_access(data)
    return {"verified": True, "active": False, "shares": len(data["shares"]),
            "bind_address": data["bind_address"]}


def verify_listeners(expected_bind: str) -> dict:
    """Require all TCP/445 listeners to be the intended LAN IP or loopback."""
    output = run(["/usr/bin/ss", "-H", "-lnt"])
    listeners = []
    for line in output.splitlines():
        columns = line.split()
        if len(columns) < 5:
            continue
        local = columns[3]
        if local.endswith(":445"):
            listeners.append(local.rsplit(":", 1)[0].strip("[]"))
    if not listeners or expected_bind not in listeners:
        raise SmbError("Nexus SMB listener missing on intended private address")
    if any(value not in (expected_bind, "127.0.0.1", "::1") for value in listeners):
        raise SmbError("SMB unexpectedly bound to an unapproved address")
    return {"listener_checked": True, "private_address": expected_bind,
            "wildcard_listener_detected": False}


def guard() -> dict:
    """Run only from the opt-in five-second systemd guard timer.

    Fail closed: stop both the service and timer after lost mount/device/config.
    Mount disappearance before the next poll remains an acceptance-test risk.
    """
    require_root()
    try:
        report = verify_installed()
        verify_listeners(report["bind_address"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError,
            subprocess.SubprocessError) as exc:
        try:
            shutdown_smb()
        except SmbError as shutdown_error:
            raise SmbError("SMB guard failed and shutdown is not confirmed; check systemctl immediately") from shutdown_error
        raise SmbError("Guard stopped and disabled SMB due to failed safety checks") from exc
    return {"status": "observed_safe_to_continue", "shares": report["shares"],
            "monitoring_realtime": False, "poll_interval_seconds": 5}


def activate(confirmation: str) -> dict:
    require_root()
    if confirmation != "ENABLE NEXUS SMB ON PRIVATE LAN":
        raise SmbError("Explicit network exposure confirmation required")
    data = _load_manifest()
    if data is None:
        raise SmbError("No prepared configuration")
    verify_installed()
    # Fail closed if another smbd instance may be listening on port 445.
    if subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", "smbd.service"],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        raise SmbError("Existing Samba service is active; refusing port conflicts")
    try:
        run(["/usr/bin/systemctl", "enable", "--now", SERVICE], timeout=40)
        run(["/usr/bin/systemctl", "is-active", SERVICE])
        verify_listeners(data["bind_address"])
        run(["/usr/bin/systemctl", "enable", "--now", "nexus-smb-guard.timer"])
    except SmbError:
        shutdown_smb()
        raise
    return {"status": "active_on_private_lan", "shares": len(data["shares"]),
            "interface": data["interface"], "bind_address": data["bind_address"],
            "firewall_rules_changed": False}


def disable(confirmation: str) -> dict:
    require_root()
    if confirmation != "DISABLE NEXUS SMB":
        raise SmbError("Explicit network service shutdown confirmation required")
    shutdown_smb()
    return {"status": "disabled", "data_deleted": False, "accounts_deleted": False}


def rollback(confirmation: str) -> dict:
    require_root()
    if confirmation != "ROLL BACK NEXUS SMB CONFIG":
        raise SmbError("Explicit rollback confirmation required")
    _ensure_inactive()
    _private_dir(CONFIG_DIR)
    if not PREVIOUS.exists():
        raise SmbError("No previous approved configuration snapshot")
    restored = json.loads(_read_private(PREVIOUS))
    if not isinstance(restored, dict):
        raise SmbError("Previous configuration is invalid")
    _validate_manifest_storage(restored)
    for entry in restored["shares"]:
        verify_prepared_storage(entry)
    prospective = render_config(restored["shares"], interface=restored["interface"],
                                address=restored["bind_address"])
    if hashlib.sha256(prospective.encode()).hexdigest() != restored.get("sha256"):
        raise SmbError("Previous snapshot checksum mismatch")
    _atomic_file(CONFIG, prospective.encode())
    _atomic_file(MANIFEST, (json.dumps(restored, sort_keys=True, indent=2) + "\n").encode())
    return {"status": "rolled_back_inactive", "service_started": False}


def status() -> dict:
    try:
        data = _load_manifest()
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "unverified", "active": None, "configured": None}
    state = subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", SERVICE],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    return {"status": "active" if state else "inactive",
            "active": state, "configured": data is not None,
            "shares": [e["name"] for e in data["shares"]] if data else [],
            "network_exposure": "configured_private_bind" if state else "none",
            "filesystem_access_verified": False, "backup_restore_verified": False}


def readiness() -> dict:
    """Read-only local SMB prerequisite report, never a share approval.

    A healthy-looking prerequisite report does NOT verify file access or make
    a service safe to activate. Only verify-installed and real client QA can.
    """
    tools = {
        "smbd": "/usr/sbin/smbd",
        "testparm": "/usr/bin/testparm",
        "pdbedit": "/usr/bin/pdbedit",
        "ip": "/usr/sbin/ip",
        "ss": "/usr/bin/ss",
        "systemctl": "/usr/bin/systemctl",
    }
    found = {name: os.path.isfile(path) and os.access(path, os.X_OK)
             for name, path in tools.items()}
    checks = []
    for name, present in found.items():
        checks.append({"id": "binary_" + name,
                       "state": "available" if present else "missing"})
    report = status()
    if report["configured"] is True:
        checks.append({"id": "configuration", "state": "observed"})
    elif report["configured"] is False:
        checks.append({"id": "configuration", "state": "not_configured"})
    else:
        checks.append({"id": "configuration", "state": "unverified"})
    checks.append({"id": "service", "state": report["status"]})
    return {
        "status": "prerequisites_observed" if all(found.values()) else "missing_dependencies",
        "checks": checks, "share_names": report.get("shares", []),
        "active": report["active"],
        "ready_to_activate": False,
        "filesystem_access_verified": False,
        "client_read_write_verified": False,
        "requires": "Local root verify-installed and separate Windows/Linux client tests",
        "changes_performed": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="EXPERIMENTAL opt-in Nexus SMB management")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    sub.add_parser("readiness")
    sub.add_parser("verify-installed")
    sub.add_parser("guard")
    pre = sub.add_parser("prepare")
    pre.add_argument("--share", required=True)
    pre.add_argument("--interface", required=True)
    pre.add_argument("--bind", required=True)
    pre.add_argument("--access", choices=("read-only", "read-write"), default="read-only")
    pre.add_argument("--confirm", required=True)
    remove = sub.add_parser("remove-share")
    remove.add_argument("--share", required=True)
    remove.add_argument("--confirm", required=True)
    for name in ("activate", "disable", "rollback"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--confirm", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "status":
            result = status()
        elif args.action == "readiness":
            result = readiness()
        elif args.action == "verify-installed":
            result = verify_installed()
        elif args.action == "guard":
            result = guard()
        elif args.action in ("prepare", "remove-share", "activate", "disable", "rollback"):
            require_root()
            lock_fd = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                lock_info = os.fstat(lock_fd)
                if lock_info.st_uid != 0 or lock_info.st_mode & 0o077:
                    raise SmbError("Unsafe Nexus SMB management lock permissions")
                fcntl.flock(lock_fd, fcntl.LOCK_EX)
                if args.action == "prepare":
                    result = prepare(args.share, args.interface, args.bind,
                                     access=args.access, expected=args.confirm)
                elif args.action == "remove-share":
                    result = remove_share(args.share, args.confirm)
                elif args.action == "activate":
                    result = activate(args.confirm)
                elif args.action == "disable":
                    result = disable(args.confirm)
                else:
                    result = rollback(args.confirm)
            finally:
                os.close(lock_fd)
        else:
            result = verify_installed()
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (SmbError, OSError, ValueError, TypeError, KeyError) as exc:
        print("Nexus SMB refused: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
