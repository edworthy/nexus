#!/bin/sh
# B007: HTTPS owner gateway with optional locally served Glass Console. No automatic start.
set -eu
umask 022
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
REPO=$(CDPATH='' cd -- "$ROOT/../.." && pwd)
DEST=${1:-"$ROOT/dist"}
. "$REPO/installer/packaging/versions.env"
VERSION=${NEXUS_AUTH_VERSION:-0.1.0-2}
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$DEST" "$TMP/DEBIAN" "$TMP/usr/lib/nexus-auth" "$TMP/usr/bin" \
  "$TMP/lib/systemd/system" "$TMP/etc/nexus-auth" "$TMP/usr/share/doc/nexus-auth"
chmod 0755 "$TMP" "$TMP/etc/nexus-auth"
install -m 0644 "$ROOT/src/nexus_auth.py" "$TMP/usr/lib/nexus-auth/nexus_auth.py"
install -m 0644 "$ROOT/src/nexus_lan.py" "$TMP/usr/lib/nexus-auth/nexus_lan.py"
install -m 0644 "$ROOT/src/nexus_build_info.py" "$TMP/usr/lib/nexus-auth/nexus_build_info.py"
install -m 0644 "$ROOT/src/nexus_urbackup_clients.py" "$TMP/usr/lib/nexus-auth/nexus_urbackup_clients.py"
install -m 0644 "$ROOT/src/nexus_backup_policy.py" "$TMP/usr/lib/nexus-auth/nexus_backup_policy.py"
install -m 0644 "$ROOT/src/nexus_backup_management.py" "$TMP/usr/lib/nexus-auth/nexus_backup_management.py"
cat > "$TMP/usr/bin/nexus-urbackup-clients" <<'SH'
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/nexus-auth/nexus_urbackup_clients.py "$@"
SH
chmod 0755 "$TMP/usr/bin/nexus-urbackup-clients"
install -m 0755 "$ROOT/src/nexus_auth_setup.py" "$TMP/usr/bin/nexus-auth-setup"
cat > "$TMP/DEBIAN/control" <<EOF
Package: nexus-auth
Version: $VERSION
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), openssl, systemd, init-system-helpers, iproute2
Recommends: nexus-core
Description: Nexus local HTTPS owner enrolment and session gateway (pre-alpha)
 Provides first-run owner setup, password authentication, same-site sessions,
 CSRF defenses and owner/viewer roles. Defaults to loopback HTTPS; separately approved private LAN access is optional.
 Privileged setup requests require the optional Suite controller.
EOF
cat > "$TMP/etc/nexus-auth/config.json" <<'EOF'
{
  "bind_host": "127.0.0.1",
  "bind_port": 8768
}
EOF
cat > "$TMP/lib/systemd/system/nexus-auth.service" <<'EOF'
[Unit]
Description=Project Nexus local HTTPS authentication gateway (B006 pre-alpha)
Documentation=https://github.com/edworthy/nexus/blob/main/services/nexus-auth/README.md
After=network.target time-set.target

StartLimitIntervalSec=0

[Service]
Type=simple
ExecStart=/usr/bin/python3 -I /usr/lib/nexus-auth/nexus_auth.py --config /etc/nexus-auth/config.json
Restart=on-failure
RestartSec=30s
DynamicUser=yes
StateDirectory=nexus-auth
StateDirectoryMode=0700
ReadOnlyPaths=/etc/nexus-auth
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectControlGroups=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
RestrictAddressFamilies=AF_INET AF_UNIX AF_NETLINK
RestrictSUIDSGID=yes
LockPersonality=yes
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0077
Environment=PYTHONDONTWRITEBYTECODE=1

[Install]
WantedBy=multi-user.target
EOF
cat > "$TMP/DEBIAN/conffiles" <<'EOF'
/etc/nexus-auth/config.json
EOF
cat > "$TMP/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  # Never start or auto-enable authentication service on fresh installation.
  # An upgrade may restart only an already-running, intentionally enabled service.
  if [ -n "${2:-}" ] && [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
    command -v systemctl >/dev/null 2>&1 && systemctl --system daemon-reload >/dev/null 2>&1 || true
    deb-systemd-invoke try-restart nexus-auth.service >/dev/null || true
  fi
fi
exit 0
EOF
cat > "$TMP/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
  deb-systemd-invoke stop nexus-auth.service >/dev/null || true
fi
exit 0
EOF
cat > "$TMP/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = purge ] && command -v deb-systemd-helper >/dev/null 2>&1; then
  deb-systemd-helper purge nexus-auth.service >/dev/null || true
fi
# Never delete TLS private keys, account database or operator-owned state.
exit 0
EOF
chmod 0755 "$TMP/DEBIAN/postinst" "$TMP/DEBIAN/prerm" "$TMP/DEBIAN/postrm"
cat > "$TMP/usr/share/doc/nexus-auth/copyright" <<'EOF'
Nexus Auth pre-alpha. Python stdlib + Debian OpenSSL. See upstream licenses.
No user passwords, authentication tokens or TLS keys ship in this package.
EOF
dpkg-deb --root-owner-group --build "$TMP" "$DEST/nexus-auth_${VERSION}_all.deb" >/dev/null
printf 'Built %s\n' "$DEST/nexus-auth_${VERSION}_all.deb"
