"""Read-only persistent identity checks for a directly mounted ext4/XFS disk.

Names and major/minor numbers locate the current device only. WWN (when
available) and/or a unique model/serial pair identify its physical parent.
A direct, cache-bypassing blkid probe identifies the mounted filesystem.
Neither identifiers nor polling can prove authenticity or eliminate races.
"""
import json
import re
import uuid


class IdentityError(ValueError):
    pass


FIELDS = {"wwn", "serial", "model", "filesystem_uuid", "filesystem_type"}
FILESYSTEMS = {"ext4", "xfs"}


def _text(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if (not value or len(value) > 256 or not value.isascii() or
            not value.isprintable() or value.lower() in {
                "unknown", "none", "null", "n/a", "na", "not specified",
                "not available", "default string", "to be filled by o.e.m."} or
            set(value.lower()) <= {"0", "f", "-", " "}):
        return None
    return value


def _wwn(value):
    value = _text(value)
    if not value:
        return None
    value = value.lower()
    match = re.fullmatch(r"(?:0x|eui\.|naa\.)?([0-9a-f]{16}|[0-9a-f]{32})", value)
    if match and len(set(match[1])) > 1:
        return match[1]
    if value.startswith("uuid."):
        parsed = _uuid(value[5:])
        if parsed:
            return "uuid." + parsed
    return None


def _uuid(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value):
        return None
    parsed = uuid.UUID(value)
    return str(parsed) if parsed.int not in (0, (1 << 128) - 1) else None


def validate_record(record):
    if not isinstance(record, dict) or set(record) != FIELDS:
        raise IdentityError("Persistent storage identity missing; offline revalidation required")
    wwn, serial, model = (record[k] for k in ("wwn", "serial", "model"))
    if (wwn != _wwn(wwn) or serial != _text(serial) or model != _text(model) or
            not (wwn or (serial and model)) or
            not isinstance(record["filesystem_type"], str) or
            record["filesystem_type"] not in FILESYSTEMS or
            not _uuid(record["filesystem_uuid"]) or
            record["filesystem_uuid"] != _uuid(record["filesystem_uuid"])):
        raise IdentityError("Invalid persistent storage identity; offline revalidation required")
    return record


def read_inventory(run):
    try:
        data = json.loads(run(["/usr/bin/lsblk", "--json", "--list", "--output",
                              "KNAME,TYPE,MAJ:MIN,WWN,SERIAL,MODEL,UUID,FSTYPE"]))
        rows = data["blockdevices"]
        if not isinstance(rows, list) or not rows:
            raise IdentityError("Block inventory unavailable")
        required = {"kname", "type", "maj:min", "wwn", "serial", "model", "uuid", "fstype"}
        if any(not isinstance(row, dict) or not required <= row.keys() or
               not isinstance(row["kname"], str) or not isinstance(row["type"], str) or
               not isinstance(row["maj:min"], str) or
               not re.fullmatch(r"\d+:\d+", row["maj:min"]) or
               any(row[k] is not None and not isinstance(row[k], str)
                   for k in ("wwn", "serial", "model", "uuid", "fstype")) for row in rows):
            raise IdentityError("Malformed block inventory")
        if len({row["maj:min"] for row in rows}) != len(rows):
            raise IdentityError("Ambiguous block inventory")
        return rows
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise IdentityError("Malformed block inventory") from exc


def probe_filesystem(run, device):
    # -p bypasses the blkid cache and fails on ambiguous signatures.
    raw = run(["/usr/sbin/blkid", "-p", "-s", "UUID", "-s", "TYPE", "-o", "export", device])
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if key in ("UUID", "TYPE"):
            if not sep or key in fields:
                raise IdentityError("Ambiguous filesystem signature")
            fields[key] = value
    if not _uuid(fields.get("UUID")) or fields.get("TYPE") not in FILESYSTEMS:
        raise IdentityError("Missing or unsupported filesystem identity")
    return _uuid(fields["UUID"]), fields["TYPE"]


def identify(rows, disk, device_id, mount_type, probed):
    """Resolve one unique physical parent and filesystem in the current inventory."""
    if mount_type not in FILESYSTEMS:
        raise IdentityError("Only direct single-device ext4/XFS mounts supported for SMB")
    disks = [r for r in rows if r["type"] == "disk"]
    parents = [r for r in disks if r["kname"] == disk]
    selected = [r for r in rows if r["maj:min"] == device_id]
    if len(parents) != 1 or len(selected) != 1:
        raise IdentityError("Physical disk or filesystem device is ambiguous")
    parent, filesystem = parents[0], selected[0]
    if filesystem["type"] not in ("disk", "part"):
        raise IdentityError("Layered filesystem device is unsupported")
    if filesystem["type"] == "disk" and filesystem != parent:
        raise IdentityError("Filesystem and physical parent disagree")
    wwn, serial, model = (_wwn(parent["wwn"]), _text(parent["serial"]), _text(parent["model"]))
    if not (wwn or (serial and model)):
        raise IdentityError("No trustworthy WWN or model/serial identity")
    # Refuse collisions even when another identifier could disambiguate them.
    for other in disks:
        if other is not parent and ((wwn and _wwn(other["wwn"]) == wwn) or
                                    (serial and _text(other["serial"]) == serial)):
            raise IdentityError("Duplicate physical disk identifier")
    fs_uuid, fs_type = probed
    if (not _uuid(fs_uuid) or fs_type != mount_type or
            _uuid(filesystem["uuid"]) != fs_uuid or filesystem["fstype"] != fs_type):
        raise IdentityError("Mounted filesystem and probed signature disagree")
    if sum(_uuid(row["uuid"]) == fs_uuid for row in rows) != 1:
        raise IdentityError("Duplicate filesystem UUID")
    return validate_record({"wwn": wwn, "serial": serial, "model": model,
                            "filesystem_uuid": fs_uuid, "filesystem_type": fs_type})


def verify(expected, observed):
    if validate_record(expected) != validate_record(observed):
        raise IdentityError("Prepared physical disk or filesystem identity changed; offline revalidation required")
