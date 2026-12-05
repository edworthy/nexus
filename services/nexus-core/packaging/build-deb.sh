#!/bin/sh
# B004: reproducible local-only Nexus Core DEB, safe Debian service helpers.
set -eu
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
REPO=$(CDPATH='' cd -- "$ROOT/../.." && pwd)
DEST=${1:-"$ROOT/dist"}
. "$REPO/installer/packaging/versions.env"
VERSION=${NEXUS_CORE_VERSION:-0.1.0-1}
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
mkdir -p "$DEST" "$WORK/DEBIAN" "$WORK/usr/lib/nexus-core" "$WORK/usr/bin" \
  "$WORK/lib/systemd/system" "$WORK/etc/nexus-core" "$WORK/usr/share/doc/nexus-core"
install -m 0644 "$ROOT/src/nexus_core.py" "$WORK/usr/lib/nexus-core/nexus_core.py"
install -m 0644 "$ROOT/src/nexus_runtime.py" "$WORK/usr/lib/nexus-core/nexus_runtime.py"
install -m 0644 "$ROOT/src/nexus_service_state.py" "$WORK/usr/lib/nexus-core/nexus_service_state.py"
install -m 0644 "$ROOT/src/nexus_telemetry.py" "$WORK/usr/lib/nexus-core/nexus_telemetry.py"
install -m 0644 "$ROOT/src/nexus_host_hardware.py" "$WORK/usr/lib/nexus-core/nexus_host_hardware.py"
install -m 0644 "$ROOT/src/nexus_host_detail.py" "$WORK/usr/lib/nexus-core/nexus_host_detail.py"
install -m 0644 "$ROOT/src/nexus_network.py" "$WORK/usr/lib/nexus-core/nexus_network.py"
install -m 0644 "$ROOT/src/nexus_disks.py" "$WORK/usr/lib/nexus-core/nexus_disks.py"
install -m 0644 "$ROOT/src/nexus_backup_targets.py" "$WORK/usr/lib/nexus-core/nexus_backup_targets.py"
install -m 0644 "$ROOT/src/nexus_smb_plan.py" "$WORK/usr/lib/nexus-core/nexus_smb_plan.py"
install -m 0644 "$ROOT/src/nexus_smb_stage.py" "$WORK/usr/lib/nexus-core/nexus_smb_stage.py"
install -m 0644 "$ROOT/src/nexus_smb_runtime.py" "$WORK/usr/lib/nexus-core/nexus_smb_runtime.py"
install -m 0644 "$ROOT/src/nexus_smb_identity.py" "$WORK/usr/lib/nexus-core/nexus_smb_identity.py"
install -m 0644 "$ROOT/src/nexus_smb_access.py" "$WORK/usr/lib/nexus-core/nexus_smb_access.py"
install -m 0644 "$ROOT/src/nexus_smb_repository.py" "$WORK/usr/lib/nexus-core/nexus_smb_repository.py"
install -m 0644 "$ROOT/src/nexus_smb_status.py" "$WORK/usr/lib/nexus-core/nexus_smb_status.py"
install -m 0644 "$ROOT/src/nexus_urbackup.py" "$WORK/usr/lib/nexus-core/nexus_urbackup.py"
install -m 0755 "$ROOT/src/nexus_disk_probe.py" "$WORK/usr/lib/nexus-core/nexus_disk_probe.py"
cat > "$WORK/DEBIAN/control" <<EOF
Package: nexus-core
Version: $VERSION
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), systemd, init-system-helpers, adduser
Recommends: smartmontools, pci.ids
Suggests: samba, samba-common-bin, acl, iproute2, util-linux
Description: Nexus Core local API, guarded SQLite and read-only host telemetry
 Supplies a read-only, local-only versioned API and a private SQLite
 configuration schema. This alpha does not expose remote administration,
 perform privileged writes, manage backups, or modify disk contents.
EOF
cat > "$WORK/etc/nexus-core/config.json" <<'EOF'
{
  "bind_host": "127.0.0.1",
  "bind_port": 8767,
  "database_path": "/var/lib/nexus-core/state.sqlite3"
}
EOF
cat > "$WORK/lib/systemd/system/nexus-core.service" <<'EOF'
[Unit]
Description=Project Nexus Core local API (read-only pre-alpha)
Documentation=https://github.com/edworthy/nexus/blob/main/services/nexus-core/README.md
After=network.target
StartLimitIntervalSec=120s
StartLimitBurst=3

[Service]
Type=notify
NotifyAccess=main
TimeoutStartSec=30s
ExecStart=/usr/bin/python3 -I /usr/lib/nexus-core/nexus_core.py --config /etc/nexus-core/config.json
Restart=on-failure
RestartSec=10s
RestartPreventExitStatus=78
DynamicUser=yes
SupplementaryGroups=nexus-smb-status
StateDirectory=nexus-core
StateDirectoryMode=0700
ReadOnlyPaths=/etc/nexus-core /var/lib/nexus-smb-stage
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
UMask=0077
Environment=PYTHONDONTWRITEBYTECODE=1

[Install]
WantedBy=multi-user.target
EOF
# B011 separate, root-operated SMB daemon. NEVER auto-enabled during installation.
# Does not alter the distribution's existing /etc/samba/smb.conf or smbd unit.
cat > "$WORK/lib/systemd/system/nexus-smb.service" <<'EOF'
[Unit]
Description=Nexus isolated, opt-in SMB share service (experimental B011)
Documentation=https://github.com/edworthy/nexus/blob/main/docs/B011_QA.md
Wants=network-online.target
After=network-online.target
ConditionPathExists=/etc/nexus-smb/smb.conf

[Service]
Type=exec
User=root
Group=root
ExecStartPre=/usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_runtime.py verify-installed
ExecStart=/usr/sbin/smbd --foreground --no-process-group --configfile=/etc/nexus-smb/smb.conf
Restart=on-failure
RestartSec=5s
RuntimeDirectory=nexus-smb
RuntimeDirectoryMode=0700
StateDirectory=nexus-smb
StateDirectoryMode=0700
CacheDirectory=nexus-smb
CacheDirectoryMode=0700
LogsDirectory=nexus-smb
LogsDirectoryMode=0700
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=strict
ReadWritePaths=/srv /mnt /media /var/lib/nexus-smb /var/cache/nexus-smb /var/log/nexus-smb /run/nexus-smb
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
# ip address validation uses netlink in ExecStartPre.
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
Environment=PYTHONDONTWRITEBYTECODE=1

[Install]
WantedBy=multi-user.target
EOF

# Five-second mount/config guard. Timer is NEVER automatically enabled.
cat > "$WORK/lib/systemd/system/nexus-smb-guard.service" <<'EOF'
[Unit]
Description=Nexus SMB physical mount and configuration guard (B011)
After=nexus-smb.service

[Service]
Type=oneshot
User=root
Group=root
ExecStart=/usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_runtime.py guard
NoNewPrivileges=yes
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=strict
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
UMask=0077
EOF
cat > "$WORK/lib/systemd/system/nexus-smb-guard.timer" <<'EOF'
[Unit]
Description=Opt-in Nexus SMB mount/configuration safety polling

[Timer]
OnActiveSec=5s
OnUnitActiveSec=5s
AccuracySec=1s
Persistent=false
Unit=nexus-smb-guard.service

[Install]
WantedBy=timers.target
EOF

# The SMART probe is a separately executed, OPT-IN systemd oneshot.
# Core remains DynamicUser, PrivateDevices=yes and does not access devices.
cat > "$WORK/lib/systemd/system/nexus-disk-probe.service" <<'EOF'
[Unit]
Description=Project Nexus optional read-only SMART snapshot (B010)
Documentation=https://github.com/edworthy/nexus/blob/main/docs/B010_QA.md
After=systemd-udevd.service
ConditionPathExists=/usr/sbin/smartctl

[Service]
Type=oneshot
User=root
Group=root
ExecStart=/usr/bin/python3 -I /usr/lib/nexus-core/nexus_disk_probe.py
RuntimeDirectory=nexus-disk-probe
RuntimeDirectoryMode=0755
RuntimeDirectoryPreserve=yes
ReadWritePaths=/run/nexus-disk-probe
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=no
ProtectSystem=strict
ProtectHome=yes
ProtectControlGroups=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
ProtectKernelLogs=yes
RestrictAddressFamilies=AF_UNIX
IPAddressDeny=any
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native
UMask=0022
TimeoutStartSec=90s
Environment=PYTHONDONTWRITEBYTECODE=1
EOF
cat > "$WORK/lib/systemd/system/nexus-disk-probe.timer" <<'EOF'
[Unit]
Description=Optional periodic Nexus read-only SMART snapshot (B010)
Documentation=https://github.com/edworthy/nexus/blob/main/docs/B010_QA.md

[Timer]
OnBootSec=3min
OnUnitInactiveSec=5min
AccuracySec=1min
Persistent=false
Unit=nexus-disk-probe.service

[Install]
WantedBy=timers.target
EOF

cat > "$WORK/usr/bin/nexus-core-status" <<'PY'
#!/usr/bin/python3
"""Nexus Core diagnostics. Never sets module state or requires sudo."""
import json
import sys
from urllib.error import URLError
from urllib.request import urlopen

try:
    with urlopen('http://127.0.0.1:8767/api/v1/capabilities', timeout=2) as reply:
        if reply.status != 200:
            raise OSError('Nexus Core API is unavailable')
        payload = json.loads(reply.read(65536))
        for item in payload['data']:
            print('{:<18} {}'.format(item['id'], item['state']))
except (OSError, ValueError, KeyError, URLError) as exc:
    print('Nexus Core unavailable: {}'.format(exc), file=sys.stderr)
    sys.exit(1)
PY
chmod 0755 "$WORK/usr/bin/nexus-core-status"
# Local, non-privileged read-only backup target preflight.
cat > "$WORK/usr/bin/nexus-backup-targets" <<'SH'
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_backup_targets.py "$@"
SH
chmod 0755 "$WORK/usr/bin/nexus-backup-targets"
# B012: read-only package/unit discovery, no privileged operations.
cat > "$WORK/usr/bin/nexus-urbackup-status" <<'SH'
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_urbackup.py "$@"
SH
chmod 0755 "$WORK/usr/bin/nexus-urbackup-status"
# B011 Samba share plan is a dry run, never creates shares or accounts.
cat > "$WORK/usr/bin/nexus-smb-plan" <<'SH'
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_plan.py "$@"
SH
chmod 0755 "$WORK/usr/bin/nexus-smb-plan"
# Inactive, root-only file staging only. No Samba package or service dependency.
cat > "$WORK/usr/bin/nexus-smb-stage" <<'SH'
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_stage.py "$@"
SH
chmod 0755 "$WORK/usr/bin/nexus-smb-stage"
# Separate root-only, explicitly confirmed management; not invoked by postinst.
for mapping in smbctl:nexus_smb_runtime smbaccess:nexus_smb_access smbrepo:nexus_smb_repository; do
  cli=${mapping%%:*}
  module=${mapping#*:}
  cat > "$WORK/usr/bin/nexus-$cli" <<SH
#!/bin/sh
exec /usr/bin/python3 -I /usr/lib/nexus-core/$module.py "\$@"
SH
  chmod 0755 "$WORK/usr/bin/nexus-$cli"
done
cat > "$WORK/usr/share/doc/nexus-core/copyright" <<'EOF'
Nexus Core pre-alpha. No additional third-party Python runtime dependencies.
The Debian base system and upstream dependency licenses apply.
EOF
cat > "$WORK/DEBIAN/conffiles" <<'EOF'
/etc/nexus-core/config.json
EOF
cat > "$WORK/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  # Core may list staged preview filenames. Preview contents stay root-only.
  if ! getent group nexus-smb-status >/dev/null 2>&1; then
    addgroup --system --quiet nexus-smb-status
  fi
  if ! /usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_stage.py status-access >/dev/null 2>&1; then
    echo 'Nexus staged-preview status is unavailable; inspect /var/lib/nexus-smb-stage permissions.' >&2
  fi
  if command -v deb-systemd-helper >/dev/null 2>&1; then
    if [ -z "${2:-}" ]; then
      deb-systemd-helper unmask nexus-core.service >/dev/null || true
      deb-systemd-helper enable nexus-core.service >/dev/null || true
    elif systemctl is-enabled --quiet nexus-core.service; then
      deb-systemd-helper enable nexus-core.service >/dev/null || true
    else
      deb-systemd-helper update-state nexus-core.service >/dev/null || true
    fi
  fi
  # Restore enabled Core after upgrades, including when the old process failed.
  # Do not enable disabled/masked services; respect Debian policy-rc.d.
  if [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
    command -v systemctl >/dev/null 2>&1 && systemctl --system daemon-reload >/dev/null 2>&1 || true
    if [ -z "${2:-}" ]; then
      deb-systemd-invoke start nexus-core.service || echo "Nexus Core failed startup; inspect systemctl status nexus-core" >&2
    elif systemctl is-enabled --quiet nexus-core.service; then
      if systemctl is-failed --quiet nexus-core.service; then
        systemctl reset-failed nexus-core.service || true
      fi
      deb-systemd-invoke restart nexus-core.service || echo 'Nexus Core failed startup; inspect systemctl status nexus-core' >&2
    else
      deb-systemd-invoke try-restart nexus-core.service || echo 'Nexus Core restart failed' >&2
    fi
  fi
fi
exit 0
EOF
cat > "$WORK/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if { [ "$1" = remove ] || [ "$1" = upgrade ]; } && [ -d /run/systemd/system ] && command -v deb-systemd-invoke >/dev/null 2>&1; then
  deb-systemd-invoke stop nexus-smb-guard.timer nexus-smb-guard.service >/dev/null || true
  deb-systemd-invoke stop nexus-smb.service >/dev/null || true
  deb-systemd-invoke stop nexus-disk-probe.timer >/dev/null || true
  deb-systemd-invoke stop nexus-disk-probe.service >/dev/null || true
  deb-systemd-invoke stop nexus-core.service >/dev/null || true
fi
exit 0
EOF
cat > "$WORK/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && command -v deb-systemd-helper >/dev/null 2>&1; then
  deb-systemd-helper mask nexus-core.service >/dev/null || true
fi
if [ "$1" = purge ] && command -v deb-systemd-helper >/dev/null 2>&1; then
  deb-systemd-helper purge nexus-smb-guard.timer nexus-smb-guard.service >/dev/null || true
  deb-systemd-helper purge nexus-smb.service >/dev/null || true
  deb-systemd-helper purge nexus-disk-probe.timer >/dev/null || true
  deb-systemd-helper purge nexus-disk-probe.service >/dev/null || true
  deb-systemd-helper purge nexus-core.service >/dev/null || true
fi
# Never remove /var/lib/nexus-core: user config/state remains the operator's.
exit 0
EOF
chmod 0755 "$WORK/DEBIAN/postinst" "$WORK/DEBIAN/prerm" "$WORK/DEBIAN/postrm"
dpkg-deb --root-owner-group --build "$WORK" "$DEST/nexus-core_${VERSION}_all.deb" >/dev/null
printf 'Built %s\n' "$DEST/nexus-core_${VERSION}_all.deb"
