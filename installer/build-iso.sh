#!/usr/bin/env bash
# Nexus Installer -- Debian 13.8 GNOME ISO build pipeline, pre-alpha.
# Uses upstream Debian live-build + Calamares. This is NOT a disk installer itself.
set -euo pipefail

HERE=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
REPO=$(CDPATH='' cd -- "$HERE/.." && pwd)
WORKDIR=${NEXUS_WORKDIR:-"$REPO/out/nexus-installer"}
LIVE="$WORKDIR/live"
DIST="$WORKDIR/dist"
VERSION=0.1.0-alpha1
BASELINE=13.8.0
ISO_NAME="nexus-${BASELINE}-gnome-amd64-${VERSION}.iso"

usage() {
  cat <<'EOF'
Project Nexus ISO builder (Debian 13.8 / trixie)

Usage:
  ./installer/build-iso.sh --prepare   Build Nexus DEBs and stage ISO config offline
  sudo ./installer/build-iso.sh --build Build a bootable Debian GNOME/Calamares ISO
  ./installer/build-iso.sh --check     Validate files and local dependencies

Environment:
  NEXUS_WORKDIR=/path/to/output      Build workspace, default ./out/nexus-installer

--build requires a Debian 13 Trixie host, root, live-build/debootstrap/xorriso
and access to the Debian APT mirrors. It can consume multiple GiB of downloads.

IMPORTANT: No script partitions disks, configures DHCP, or fetches/executes
unverified third-party installers. The actual installation is interactive
through Debian's official Calamares installer inside the live image.
EOF
}
require_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "Missing build tool: $1" >&2; exit 2; }; }

check() {
  require_cmd dpkg-deb
  require_cmd sha256sum
  require_cmd cp
  require_cmd bash
  test -f "$REPO/services/nexus-recovery/src/nexus_recovery.py"
  test -f "$REPO/services/nexus-recovery/web/index.html"
  test -x "$REPO/services/nexus-recovery/packaging/build-deb.sh"
  test -x "$HERE/packages/nexus-welcome/build-deb.sh"
  test -f "$HERE/packages/nexus-welcome/assets/welcome.html"
  test -f "$HERE/package-lists/desktop.list.chroot"
  printf 'OK: Nexus source and local packaging tools available\n'
}

prepare() {
  check
  mkdir -p "$LIVE/config/packages.chroot" "$LIVE/config/package-lists" "$LIVE/config/hooks/live" "$LIVE/config/includes.chroot/etc" "$DIST"
  # Prevent old Debian package revisions from being included in SHA256SUMS.
  rm -f "$DIST"/nexus-recovery_*.deb "$DIST"/nexus-welcome_*.deb
  "$REPO/services/nexus-recovery/packaging/build-deb.sh" "$DIST"
  "$HERE/packages/nexus-welcome/build-deb.sh" "$DIST"
  find "$LIVE/config/packages.chroot" -maxdepth 1 -name 'nexus-*.deb' -type f -delete
  cp "$DIST/nexus-recovery_0.1.0-2_all.deb" "$LIVE/config/packages.chroot/"
  cp "$DIST/nexus-welcome_0.1.0-1_all.deb" "$LIVE/config/packages.chroot/"
  cp "$HERE/package-lists/"*.list.chroot "$LIVE/config/package-lists/"
  cp "$HERE/hooks/"*.hook.chroot "$LIVE/config/hooks/live/"
  chmod 0755 "$LIVE/config/hooks/live/"*.hook.chroot
  cat > "$LIVE/config/includes.chroot/etc/nexus-release" <<EOF
NAME="Project Nexus"
VERSION="$VERSION"
DEBIAN_BASELINE="$BASELINE"
DEBIAN_CODENAME="trixie"
# Debian repositories are rolling point-release updates; this baseline does
# not imply that package versions remain pinned to a November 2026 snapshot.
EOF
  cat > "$WORKDIR/BUILD-INFO.txt" <<EOF
Project Nexus installer
Target: Debian $BASELINE (trixie), amd64, GNOME + Calamares
Nexus components: nexus-recovery 0.1.0-2, nexus-welcome 0.1.0-1
Output target: $ISO_NAME
Stage: configuration prepared; ISO is not built until --build succeeds.
Safety: upstream Debian installer manages all disk selections and confirmations.
EOF
  (cd "$DIST" && sha256sum ./*.deb > SHA256SUMS)
  printf '\nPrepared offline installer inputs at %s\n' "$WORKDIR"
  printf 'Nexus packages:\n'; ls -lh "$DIST/"*.deb
  printf 'To create ISO on connected Debian 13: sudo %s --build\n' "$0"
}

build_iso() {
  # No package installation on the build host. Prerequisites are explicit.
  if [ "$(id -u)" -ne 0 ]; then echo 'ISO build requires root (sudo).' >&2; exit 3; fi
  if ! grep -q '^VERSION_CODENAME=trixie$' /etc/os-release; then
    echo 'Build the Debian 13.8 installer on Debian 13 Trixie (VM recommended).' >&2
    exit 3
  fi
  for cmd in lb debootstrap xorriso mksquashfs; do require_cmd "$cmd"; done
  prepare
  (
    cd "$LIVE"
    # Debian stable is currently 13.8, released 2026-11-21. Security updates
    # after this point release remain enabled. Builds are not bit-reproducible.
    lb config \
      --mode debian \
      --distribution trixie \
      --architectures amd64 \
      --linux-flavours amd64 \
      --binary-images iso-hybrid \
      --debian-installer live \
      --archive-areas 'main non-free-firmware' \
      --apt-recommends true \
      --iso-application 'Project Nexus' \
      --iso-publisher 'Project Nexus' \
      --iso-volume 'NEXUS_13_8' \
      --bootappend-live 'boot=live components' \
      > "$WORKDIR/lb-config.log" 2>&1
    printf 'Building Debian GNOME ISO; see %s/lb-build.log\n' "$WORKDIR"
    if ! lb build > "$WORKDIR/lb-build.log" 2>&1; then
      echo 'live-build failed. Last build messages:' >&2
      tail -n 45 "$WORKDIR/lb-build.log" >&2
      exit 5
    fi
  )
  local iso
  iso=$(find "$LIVE" -maxdepth 1 -type f -name '*.iso' -print -quit)
  if [ -z "$iso" ]; then echo 'No ISO produced by live-build.' >&2; exit 6; fi
  cp "$iso" "$DIST/$ISO_NAME"
  (cd "$DIST" && sha256sum "$ISO_NAME" > "$ISO_NAME.sha256")
  printf 'Created: %s\n' "$DIST/$ISO_NAME"
  printf 'Verify using: sha256sum -c %s.sha256\n' "$DIST/$ISO_NAME"
}

case "${1:-}" in
  --check) check ;;
  --prepare) prepare ;;
  --build) build_iso ;;
  --help|-h) usage ;;
  *) usage; exit 2 ;;
esac
