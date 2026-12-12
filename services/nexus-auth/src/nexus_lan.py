"""Private IPv4 management policy, enabled by the explicit first-run launcher."""
import argparse
import ipaddress
import json
import os
import re
import socket
import ssl
import time
from pathlib import Path
import stat
import subprocess
import tempfile

POLICY = Path("/etc/nexus-auth/lan.json")
BUILD_CLOCK_FLOOR = 1796169600  # Suite release build epoch; not a substitute for NTP.
PRIVATE = tuple(ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
# Routed private clients, including common VPN overlays, can reach the selected
# HTTPS management address without opening the listener to public networks.
PRIVATE_PEERS = PRIVATE + (ipaddress.ip_network("100.64.0.0/10"),)


def clock_plausible(now=None):
    """Reject a clock older than this release before minting TLS identities."""
    return (time.time() if now is None else now) >= BUILD_CLOCK_FLOOR


def certificate_report(path, address, *, names=(), now=None):
    """Report only public certificate metadata; no key or subprocess stderr."""
    now = time.time() if now is None else now
    path = Path(path)
    report = {"state": "missing", "not_before": None, "not_after": None,
              "days_remaining": None, "fingerprint": None}
    if not path.is_file():
        return report
    env = {**os.environ, "LC_ALL": "C"}
    try:
        process = subprocess.run(["/usr/bin/openssl", "x509", "-in", str(path),
                                  "-noout", "-dates", "-fingerprint", "-sha256"],
                                 capture_output=True, text=True, timeout=5, check=True, env=env)
        fields = dict(line.split("=", 1) for line in process.stdout.splitlines() if "=" in line)
        start = int(ssl.cert_time_to_seconds(fields["notBefore"]))
        end = int(ssl.cert_time_to_seconds(fields["notAfter"]))
        fp = next(value for key, value in fields.items() if key.lower() == "sha256 fingerprint")
        if not re.fullmatch(r"(?:[A-Fa-f0-9]{2}:){31}[A-Fa-f0-9]{2}", fp):
            raise ValueError("Invalid fingerprint")
        report.update(not_before=start, not_after=end,
                      days_remaining=int((end - now) // 86400), fingerprint=fp.upper())
        if now < start:
            report["state"] = "not_yet_valid"
            return report
        if now >= end:
            report["state"] = "expired"
            return report
        checks = [("-verify_ip", str(ipaddress.IPv4Address(address)))]
        checks.extend(("-verify_hostname", name) for name in names)
        for flag, expected in checks:
            checked = subprocess.run(["/usr/bin/openssl", "verify", "-attime", str(int(now)),
                                      "-CAfile", str(path), flag, expected, str(path)],
                                     capture_output=True, text=True, timeout=5, env=env)
            if checked.returncode:
                report["state"] = "ip_or_chain_invalid" if flag == "-verify_ip" else "hostname_or_chain_invalid"
                return report
        report["state"] = "valid"
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
        report["state"] = "unreadable"
    return report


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


def _read_policy_details(path=POLICY, *, observed=None):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None, False
    with os.fdopen(fd, "r", encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_nlink != 1:
            raise ValueError("Untrusted LAN policy")
        data = json.loads(file.read(4097))
    if data == {"local_only": True}:
        return None, False
    required = {"address", "network", "interface"}
    if not isinstance(data, dict) or set(data) not in (required, required | {"allow_external"}):
        raise ValueError("Invalid LAN policy")
    allow_external = data.get("allow_external", True)
    if type(allow_external) is not bool:
        raise ValueError("Invalid external-access policy")
    identity = {key: data[key] for key in required}
    actual = select(identity["address"], candidates() if observed is None else observed)
    if actual != identity:
        raise ValueError("LAN interface or subnet changed; local reapproval required")
    return actual, allow_external


def read_policy(path=POLICY, *, observed=None):
    """Return the approved listener identity, excluding source-network policy."""
    return _read_policy_details(path, observed=observed)[0]


def external_access_enabled(path=POLICY):
    """Whether explicitly private routed/VPN source ranges are accepted."""
    return _read_policy_details(path)[1]


def hostname_aliases(hostname=None):
    """Use only the actual short, ASCII host label; reject arbitrary domains."""
    name = (socket.gethostname() if hostname is None else hostname).lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name) or name == "localhost" or re.fullmatch(r"\d+", name):
        return ()
    return (name, name + ".local")


def peer_allowed(policy, peer):
    try:
        network = ipaddress.IPv4Network(policy["network"])
        ip = ipaddress.IPv4Address(peer)
        return (16 <= network.prefixlen <= 30 and any(network.subnet_of(net) for net in PRIVATE)
                and ip in network and ip not in (network.network_address, network.broadcast_address))
    except (KeyError, ValueError, TypeError):
        return False


def management_peer_allowed(policy, peer):
    """Accept the selected LAN and, by default, routed private/VPN clients."""
    try:
        current, allow_external = _read_policy_details()
        if current is None or current != policy:
            return False
        ip = ipaddress.IPv4Address(peer)
        if ip in ipaddress.IPv4Network(current["network"]):
            # Do not let the routed-private fallback re-admit this LAN's
            # own network or broadcast address.
            return peer_allowed(current, peer)
        return allow_external and any(
            ip in network and ip not in (network.network_address, network.broadcast_address)
            for network in PRIVATE_PEERS
        )
    except (KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError):
        return False


def write_policy(record):
    parent = POLICY.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise ValueError("Unsafe LAN policy directory")
    if POLICY.is_symlink():
        raise ValueError("Refusing symlinked LAN policy")
    if record == {"local_only": True}:
        value = record
    else:
        required = {"address", "network", "interface"}
        if (not isinstance(record, dict) or
                set(record) not in (required, required | {"allow_external"}) or
                type(record.get("allow_external", True)) is not bool):
            raise ValueError("Invalid LAN policy")
        value = {**{key: record[key] for key in required},
                 "allow_external": record.get("allow_external", True)}
    fd, name = tempfile.mkstemp(dir=POLICY.parent, prefix=".lan-")
    try:
        with os.fdopen(fd, "w") as f:
            os.fchmod(f.fileno(), 0o644)
            json.dump(value, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, POLICY)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def default_candidate(rows, routes):
    """Prefer one unambiguous default-route interface; never bind wildcard."""
    devices = {route.get("dev") for route in routes if route.get("dev")}
    preferred = [row for row in rows if row["interface"] in devices]
    if len(preferred) == 1:
        return select(preferred[0]["address"], rows)
    if not preferred and len(rows) == 1:
        return select(rows[0]["address"], rows)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan")
    parser.add_argument("--local-only", action="store_true")
    parser.add_argument("--auto-default", action="store_true", help="noninteractive first-install default; never overwrite a saved policy")
    args = parser.parse_args()
    if os.geteuid() != 0 or sum(bool(x) for x in (args.lan, args.local_only, args.auto_default)) > 1:
        parser.error("Local root setup required")
    if args.local_only:
        write_policy({"local_only": True})
        print("Loopback-only selected and saved.")
        return 0
    rows = candidates()
    if args.lan:
        selected = select(args.lan, rows)
    elif POLICY.exists() or POLICY.is_symlink():
        try:
            selected = read_policy(observed=rows)
        except ValueError:
            print("Previous LAN address changed; specify --lan IP or --local-only.")
            return 0
        if not selected:
            print("Existing loopback-only preference retained.")
            return 0
        print("Existing management LAN address:", selected["address"])
        return 0
    elif not rows:
        print("No eligible private IPv4 address; loopback/SSH setup retained.")
        return 0
    else:
        routes = json.loads(subprocess.run(["/usr/bin/ip", "-j", "-4", "route", "show", "default"],
                                          capture_output=True, text=True, timeout=5, check=True).stdout)
        selected = default_candidate(rows, routes)
        if not selected:
            if args.auto_default:
                print("No unambiguous management LAN; keeping loopback. Run sudo nexus-suite-setup --lan IP.")
                return 0
            print("Multiple eligible interfaces; choose the management LAN explicitly.")
            for row in rows:
                print(f"  {row['address']} ({row['interface']}, {row['network']})")
            address = input("Enter the server IP, or press Enter for local/SSH only: ").strip()
            if not address:
                write_policy({"local_only": True})
                return 0
            selected = select(address, rows)
    print("Default LAN HTTPS:", selected["address"], "subnet:", selected["network"])
    print("Clients on the selected LAN and private routed/VPN ranges may connect.")
    print("Public source addresses remain blocked. Do not forward these ports on your router.")
    write_policy(selected)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError, TypeError, KeyError) as exc:
        raise SystemExit(f"LAN configuration refused ({type(exc).__name__}): {exc}")
