#!/bin/sh
# Build a safe, dependency-light Project Nexus pre-alpha Debian package.
set -eu
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
DEST=${1:-"$ROOT/dist"}
VERSION=0.1.0-2
PKG=nexus-recovery
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
mkdir -p "$DEST" "$WORK/DEBIAN" "$WORK/usr/lib/nexus-recovery" "$WORK/usr/share/nexus-recovery" "$WORK/lib/systemd/system" "$WORK/etc/nexus-recovery" "$WORK/var/lib/nexus-recovery/images"
install -m 0644 "$ROOT/src/nexus_recovery.py" "$WORK/usr/lib/nexus-recovery/nexus_recovery.py"
install -m 0644 "$ROOT/web/index.html" "$WORK/usr/share/nexus-recovery/index.html"
cat > "$WORK/DEBIAN/control" <<'EOF'
Package: nexus-recovery
Version: 0.1.0-2
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), systemd, init-system-helpers
Description: Project Nexus iPXE recovery menu and read-only local status (pre-alpha)
 Provides a local management console and safe iPXE menu over a separate
 configurable HTTP listener. No TFTP, DHCP, images or disk restorations are
 provisioned automatically. Intended for Debian 13 testing.
EOF
cat > "$WORK/etc/nexus-recovery/config.json" <<'EOF'
{
  "admin_host": "127.0.0.1",
  "admin_port": 8765,
  "boot_host": "127.0.0.1",
  "boot_port": 8766,
  "advertise_host": "127.0.0.1",
  "image_dir": "/var/lib/nexus-recovery/images",
  "manifest": "/etc/nexus-recovery/images.json",
  "web_file": "/usr/share/nexus-recovery/index.html"
}
EOF
cat > "$WORK/etc/nexus-recovery/images.json" <<'EOF'
[]
EOF
cat > "$WORK/lib/systemd/system/nexus-recovery.service" <<'EOF'
[Unit]
Description=Project Nexus recovery bootstrap (pre-alpha)
Documentation=https://github.com/edworthy/nexus/blob/main/docs/NETWORK_RECOVERY.md
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /usr/lib/nexus-recovery/nexus_recovery.py --config /etc/nexus-recovery/config.json
Restart=on-failure
RestartSec=3s
DynamicUser=yes
StateDirectory=nexus-recovery
StateDirectoryMode=0750
ReadOnlyPaths=/etc/nexus-recovery
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectControlGroups=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
RestrictAddressFamilies=AF_INET AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0027
Environment=PYTHONDONTWRITEBYTECODE=1

[Install]
WantedBy=multi-user.target
EOF
cat > "$WORK/DEBIAN/conffiles" <<'EOF'
/etc/nexus-recovery/config.json
/etc/nexus-recovery/images.json
EOF
cat > "$WORK/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
# Respect Debian policy-rc.d and image-building chroots. The helper handles
# enabling installed services without bypassing invoke-rc.d policy.
if [ "$1" = configure ]; then
  if command -v deb-systemd-helper >/dev/null 2>&1; then
    deb-systemd-helper unmask nexus-recovery.service >/dev/null || true
    deb-systemd-helper enable nexus-recovery.service >/dev/null || true
  fi
  if command -v deb-systemd-invoke >/dev/null 2>&1; then
    deb-systemd-invoke start nexus-recovery.service || true
  fi
fi
exit 0
EOF
cat > "$WORK/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
  deb-systemd-invoke stop nexus-recovery.service || true
fi
exit 0
EOF
cat > "$WORK/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = purge ] && command -v deb-systemd-helper >/dev/null 2>&1; then
  deb-systemd-helper purge nexus-recovery.service >/dev/null || true
fi
# Deliberately leave administrator-created recovery images/state for cleanup.
exit 0
EOF
chmod 0755 "$WORK/DEBIAN/postinst" "$WORK/DEBIAN/prerm" "$WORK/DEBIAN/postrm"
# These files are immutable package artifacts; DynamicUser will read the files
# inside StateDirectory, and administrators must reassert ownership after adding
# custom rescue files. The stock manifest stays empty.
chmod 0755 "$WORK/var/lib/nexus-recovery" "$WORK/var/lib/nexus-recovery/images"
chmod 0644 "$WORK/etc/nexus-recovery/images.json"
dpkg-deb --root-owner-group --build "$WORK" "$DEST/${PKG}_${VERSION}_all.deb"
printf '\nBuilt %s\n' "$DEST/${PKG}_${VERSION}_all.deb"
