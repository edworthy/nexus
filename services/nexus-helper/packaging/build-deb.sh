#!/bin/sh
# Nexus B005 privileged helper; installed disabled until operator opt-in.
set -eu
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
REPO=$(CDPATH='' cd -- "$ROOT/../.." && pwd)
DEST=${1:-"$ROOT/dist"}
. "$REPO/installer/packaging/versions.env"
VERSION=${NEXUS_HELPER_VERSION:-0.1.0-1}
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
mkdir -p "$DEST" "$WORK/DEBIAN" "$WORK/usr/lib/nexus-helper" \
  "$WORK/usr/bin" "$WORK/lib/systemd/system" "$WORK/etc/nexus-helper" \
  "$WORK/usr/share/doc/nexus-helper"
install -m 0644 "$ROOT/src/nexus_helper.py" "$WORK/usr/lib/nexus-helper/nexus_helper.py"
install -m 0755 "$ROOT/src/nexus_helperctl.py" "$WORK/usr/bin/nexus-helperctl"
cat > "$WORK/DEBIAN/control" <<EOF
Package: nexus-helper
Version: $VERSION
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), systemd, init-system-helpers
Description: Nexus Secure Operations root-only helper (pre-alpha)
 Restricted AF_UNIX peer-authenticated two-step operation planner. Only a
 confirmed try-restart of nexus-recovery.service is supported. No web access,
 disk management, shell execution or default service auto-enable.
EOF
cat > "$WORK/etc/nexus-helper/config.json" <<'EOF'
{
  "socket_path": "/run/nexus-helper/control.sock",
  "audit_path": "/var/log/nexus-helper/audit.jsonl"
}
EOF
cat > "$WORK/lib/systemd/system/nexus-helper.service" <<'EOF'
[Unit]
Description=Project Nexus Secure Operations (root-only; opt-in pre-alpha)
Documentation=https://github.com/edworthy/nexus/blob/main/services/nexus-helper/README.md
After=systemd-journald.service
ConditionPathExists=/etc/nexus-helper/config.json

[Service]
Type=simple
User=root
Group=root
ExecStart=/usr/bin/python3 -I /usr/lib/nexus-helper/nexus_helper.py --config /etc/nexus-helper/config.json
Restart=on-failure
RestartSec=5s
RuntimeDirectory=nexus-helper
RuntimeDirectoryMode=0700
LogsDirectory=nexus-helper
LogsDirectoryMode=0700
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectControlGroups=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectClock=yes
ProtectHostname=yes
RestrictAddressFamilies=AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native
CapabilityBoundingSet=
AmbientCapabilities=
Environment=PYTHONDONTWRITEBYTECODE=1

[Install]
WantedBy=multi-user.target
EOF
cat > "$WORK/DEBIAN/conffiles" <<'EOF'
/etc/nexus-helper/config.json
EOF
cat > "$WORK/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
# The root helper must only run after an explicit operator opt-in.
# No enable/start/restart in package installation or upgrade chroots.
if [ "$1" = configure ] && [ -d /run/systemd/system ] && command -v systemctl >/dev/null 2>&1; then
    systemctl --system daemon-reload >/dev/null 2>&1 || true
fi
exit 0
EOF
cat > "$WORK/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
    deb-systemd-invoke stop nexus-helper.service >/dev/null || true
fi
exit 0
EOF
cat > "$WORK/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = purge ] && command -v deb-systemd-helper >/dev/null 2>&1; then
    deb-systemd-helper purge nexus-helper.service >/dev/null || true
fi
# Never remove audit logs, future operator-created state, backup images or disks.
exit 0
EOF
cat > "$WORK/usr/share/doc/nexus-helper/copyright" <<'EOF'
Project Nexus Secure Operations B005. Python standard library only.
All Debian dependencies retain their upstream licenses.
EOF
chmod 0755 "$WORK/DEBIAN/postinst" "$WORK/DEBIAN/prerm" "$WORK/DEBIAN/postrm"
dpkg-deb --root-owner-group --build "$WORK" "$DEST/nexus-helper_${VERSION}_all.deb" >/dev/null
printf 'Built %s\n' "$DEST/nexus-helper_${VERSION}_all.deb"
