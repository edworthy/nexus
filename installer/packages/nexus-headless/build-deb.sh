#!/bin/sh
# Non-privileged, console-only Nexus starter. Does not create accounts/services.
set -eu
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
OUT=${1:-"$HERE/dist"}
command -v dpkg-deb >/dev/null 2>&1 || { echo 'Missing dpkg-deb' >&2; exit 2; }
# Pin the timestamp for byte-identical DEBs when inputs are unchanged.
. "$HERE/../../packaging/versions.env"
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}
VERSION=$NEXUS_HEADLESS_VERSION
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$TMP/DEBIAN" "$TMP/usr/bin" "$TMP/etc/profile.d" "$TMP/usr/share/doc/nexus-headless"
cat > "$TMP/DEBIAN/control" <<CONTROL
Package: nexus-headless
Version: $VERSION
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), ca-certificates
Recommends: nexus-recovery
Description: Nexus headless first-login information and read-only status command
 Provides an optional console-only status helper and login message. It never
 configures SSH, creates a user, edits disks, or binds to an external interface.
CONTROL
cat > "$TMP/DEBIAN/conffiles" <<'EOF'
/etc/profile.d/90-nexus-headless.sh
EOF
cat > "$TMP/usr/bin/nexus-status" <<'PY'
#!/usr/bin/python3
"""Read-only health summary for the pre-alpha Nexus headless profile."""
import json
import sys
from urllib.error import URLError
from urllib.request import urlopen

URL = 'http://127.0.0.1:8765/api/v1/status'

def main():
    print('Project Nexus / Debian 13 (headless pre-alpha)')
    print('Local management console: http://127.0.0.1:8765/')
    print('Remote management is not enabled by this installer.')
    try:
        with urlopen(URL, timeout=2) as response:
            info = json.load(response)
        if not isinstance(info, dict):
            raise ValueError('Invalid status response')
    except (URLError, ValueError, OSError) as exc:
        print('Recovery status: unavailable (' + type(exc).__name__ + ')')
        print('Inspect: systemctl status nexus-recovery --no-pager')
        return 1
    print('Recovery API: reachable (status is read-only; no restore service is active)')
    host = info.get('host') or {}
    if isinstance(host, dict):
        for key in ('hostname', 'uptime_seconds', 'memory_available_bytes'):
            if key in host and isinstance(host[key], (str, int, float)):
                print(key + ': ' + str(host[key]))
    print('Restore tested: NO (this is a read-only pre-alpha service)')
    return 0

if __name__ == '__main__':
    sys.exit(main())
PY
cat > "$TMP/etc/profile.d/90-nexus-headless.sh" <<'SH'
# Simple non-intrusive login hint for interactive local shell sessions only.
case $- in
  *i*) if [ -t 1 ] && [ "${NEXUS_SUPPRESS_LOGIN_HINT:-0}" != 1 ]; then
    printf '\nNexus headless (pre-alpha): run nexus-status for server health.\n'
    printf 'Nexus never enables remote SSH or formats data disks by default.\n\n'
  fi ;;
esac
SH
cat > "$TMP/usr/share/doc/nexus-headless/README.Debian" <<'DOC'
Nexus headless profile — initial installation guidance

This profile provides a local text console with a read-only `nexus-status`
command. There is no default Nexus admin password or public web interface.
Debian Installer creates the user during installation, with explicit disk
selection. SSH is not automatically installed or configured by Nexus.

After logging in locally:
    nexus-status
    systemctl status nexus-recovery --no-pager
    sudo apt update && sudo apt upgrade

To enable SSH later, review your firewall and access policy first, then
install/configure openssh-server using Debian's official documentation.
Actual backup, storage pooling and bare-metal recovery are not connected.
DOC
chmod 0755 "$TMP/usr/bin/nexus-status"
chmod 0644 "$TMP/etc/profile.d/90-nexus-headless.sh"
dpkg-deb --root-owner-group --build "$TMP" "$OUT/nexus-headless_${VERSION}_all.deb" >/dev/null
printf '%s\n' "$OUT/nexus-headless_${VERSION}_all.deb"
