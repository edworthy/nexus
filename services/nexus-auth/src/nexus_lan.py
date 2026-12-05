"""Opt-in private IPv4 management listener policy. No automatic LAN exposure."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

POLICY = Path("/etc/nexus-auth/lan.json")
PRIVATE = tuple(ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def candidates():
    result = subprocess.run(["/usr/bin/ip", "-j", "-4", "addr", "show", "up"],
                            capture_output=True, text=True, timeout=5, check=True)
    rows = []
    for interface in json.loads(result.stdout):
        for addr in interface.get("addr_info", []):
            if addr.get("scope") != "global" or addr.get("family") != "inet":
                continue
            try:
                ip = ipaddress.IPv4Interface(f"{addr['local']}/{addr['prefixlen']}")
                if (ip.network.prefixlen < 16 or ip.network.prefixlen > 30 or
                        ip.ip in (ip.network.network_address, ip.network.broadcast_address) or
                        not any(ip.network.subnet_of(net) for net in PRIVATE)):
                    continue
                rows.append({"address": str(ip.ip), "network": str(ip.network),
                             "interface": interface["ifname"]})
            except (KeyError, ValueError):
                continue
    return rows


def select(address, observed):
    address = str(ipaddress.IPv4Address(address))
    matches = [row for row in observed if row["address"] == address]
    if len(matches) != 1:
        raise ValueError("Select one currently assigned, unambiguous RFC1918 IPv4 address (/16 to /30)")
    return matches[0]


def read_policy(path=POLICY, *, observed=None):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "r", encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_nlink != 1:
            raise ValueError("Untrusted LAN policy")
        data = json.loads(file.read(4097))
    if not isinstance(data, dict) or set(data) != {"address", "network", "interface"}:
        raise ValueError("Invalid LAN policy")
    actual = select(data["address"], candidates() if observed is None else observed)
    if actual != data:
        raise ValueError("LAN interface or subnet changed; local reapproval required")
    return data


def peer_allowed(policy, peer):
    try:
        network = ipaddress.IPv4Network(policy["network"])
        ip = ipaddress.IPv4Address(peer)
        return (16 <= network.prefixlen <= 30 and any(network.subnet_of(net) for net in PRIVATE)
                and ip in network and ip not in (network.network_address, network.broadcast_address))
    except (KeyError, ValueError, TypeError):
        return False


def write_policy(record):
    parent = POLICY.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise ValueError("Unsafe LAN policy directory")
    if POLICY.is_symlink():
        raise ValueError("Refusing symlinked LAN policy")
    fd, name = tempfile.mkstemp(dir=POLICY.parent, prefix=".lan-")
    try:
        with os.fdopen(fd, "w") as f:
            os.fchmod(f.fileno(), 0o644)
            json.dump(record, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, POLICY)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan")
    parser.add_argument("--local-only", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0 or (args.lan and args.local_only):
        parser.error("Local root approval required")
    if args.local_only:
        if POLICY.is_symlink():
            raise ValueError("Unsafe LAN policy")
        POLICY.unlink(missing_ok=True)
        print("Loopback-only selected.")
        return 0
    rows = candidates()
    if args.lan:
        selected = select(args.lan, rows)
    elif POLICY.exists() or POLICY.is_symlink():
        selected = read_policy(observed=rows)
        print("Existing approved LAN address:", selected["address"])
        return 0
    elif not rows:
        print("No eligible private IPv4 address; loopback/SSH setup retained.")
        return 0
    else:
        print("Optional direct LAN HTTPS management. No firewall changes are made.")
        for row in rows:
            print(f"  {row['address']} ({row['interface']}, {row['network']})")
        address = input("Enter the server IP to permit LAN access, or press Enter for local/SSH only: ").strip()
        if not address:
            return 0
        selected = select(address, rows)
    print("Only clients in", selected["network"], "may connect. Do not forward this port on your router.")
    if input("Type ENABLE LAN to approve: ").strip() != "ENABLE LAN":
        raise ValueError("LAN approval cancelled")
    write_policy(selected)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError, TypeError, KeyError):
        raise SystemExit("LAN configuration refused; review the interface or select --local-only.")
