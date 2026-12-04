#!/usr/bin/env bash
# Nexus Installer -- Debian 13.8 GNOME and headless ISO builder, pre-alpha.
# Uses upstream Debian live-build + Calamares. This is NOT a disk installer itself.
set -euo pipefail

HERE=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
REPO=$(CDPATH='' cd -- "$HERE/.." && pwd)
WORKDIR=${NEXUS_WORKDIR:-"$REPO/out/nexus-installer"}
# Docker volume mounts require absolute paths. Keep custom workspaces supported.
case "$WORKDIR" in
  /*) ;;
  *) WORKDIR="$PWD/$WORKDIR" ;;
esac
VERSION=0.1.0-alpha1
BASELINE=13.8.0
. "$HERE/packaging/versions.env"
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}

# B002 baseline remains unchanged; B011 development ISO is explicitly opt-in.
COMMAND=${1:-}
if [ "$#" -gt 0 ]; then shift; fi
PROFILE=gnome
BUNDLE=base
while [ "$#" -gt 0 ]; do
  case "$1" in
    --profile)
      [ "$#" -ge 2 ] || { echo 'Missing --profile value' >&2; exit 2; }
      PROFILE=$2; shift 2 ;;
    --bundle)
      [ "$#" -ge 2 ] || { echo 'Missing --bundle value' >&2; exit 2; }
      BUNDLE=$2; shift 2 ;;
    *)
      echo "Unknown builder argument: $1 (use --profile and --bundle)" >&2
      exit 2 ;;
  esac
done
case "$BUNDLE" in
  base|development|suite) ;;
  *) echo "Unsupported bundle: $BUNDLE (use base, development or suite)" >&2; exit 2 ;;
esac
case "$PROFILE" in
  gnome)
    LIVE="$WORKDIR/live"
    PROFILE_LABEL='GNOME + Calamares'
    PROFILE_PACKAGE="nexus-welcome_${NEXUS_WELCOME_VERSION}_all.deb"
    PROFILE_LIST='desktop.list.chroot'
    ISO_VOLUME='NEXUS_13_8'
    ;;
  headless)
    LIVE="$WORKDIR/live-headless"
    PROFILE_LABEL='Headless (Debian Installer, local console first)'
    PROFILE_PACKAGE="nexus-headless_${NEXUS_HEADLESS_VERSION}_all.deb"
    PROFILE_LIST='headless.list.chroot'
    ISO_VOLUME='NEXUS_H_13_8'
    ;;
  *) echo "Unsupported ISO profile: $PROFILE (choose gnome or headless)" >&2; exit 2 ;;
esac
if [ "$BUNDLE" = development ]; then
  # Keep the legacy minimal staging trees and artifact names untouched.
  LIVE="$WORKDIR/live-$PROFILE-development"
  VERSION=0.1.0-alpha2
  if [ "$PROFILE" = gnome ]; then
    PROFILE_PACKAGE="nexus-welcome_${NEXUS_WELCOME_DEV_VERSION}_all.deb"
  fi
fi
if [ "$BUNDLE" = suite ]; then
  if [ "$PROFILE" != gnome ]; then
    echo 'The pre-alpha3 Suite Live ISO supports the minimal GNOME profile only.' >&2
    exit 2
  fi
  LIVE="$WORKDIR/live-gnome-suite"
  VERSION=0.1.0-alpha3
  ISO_VOLUME='NEXUS_SUITE'
fi
DIST="$WORKDIR/dist"
ISO_NAME="nexus-${BASELINE}-${PROFILE}-amd64-${VERSION}.iso"
if [ "$BUNDLE" = development ]; then
  ISO_NAME="nexus-${BASELINE}-${PROFILE}-amd64-${VERSION}-development.iso"
elif [ "$BUNDLE" = suite ]; then
  ISO_NAME="nexus-${BASELINE}-gnome-amd64-${VERSION}-suite.iso"
fi

usage() {
  cat <<'EOF'
Project Nexus ISO builder (Debian 13.8 / trixie; GNOME + headless)

Usage:
  ./installer/build-iso.sh --check            Check local source and packaging tools
  ./installer/build-iso.sh --prepare          Build Nexus DEBs and stage ISO inputs offline
  ./installer/build-iso.sh --doctor           Check operating system and build backend
  ./installer/build-iso.sh --verify-iso       Check boot records, rootfs, SHA-256 of built ISO
  ./installer/build-iso.sh --build            Auto: Ubuntu 26.04 Docker / Debian 13 native
  ./installer/build-iso.sh --build-container  Force isolated Debian 13 Docker builder
  sudo ./installer/build-iso.sh --build-native  Native Debian 13 only (advanced)

All actions accept: --profile gnome|headless (default: gnome)
and --bundle base|development|suite (default: base).
Examples:
  ./installer/build-iso.sh --prepare --profile headless
  sudo ./installer/build-iso.sh --build --profile headless
  (cd web/nexus-web && npm ci && npm run build)
  ./installer/build-iso.sh --prepare --profile gnome --bundle development
  sudo ./installer/build-iso.sh --build --profile gnome --bundle development
  # Minimal GNOME + one preinstalled Nexus Suite alpha3-2 DEB:
  sudo ./installer/build-iso.sh --build --profile gnome --bundle suite

Environment:
  NEXUS_WORKDIR=/path/to/workspace  Output (default ./out/nexus-installer)
  NEXUS_DOCKER_TAG=local/nexus-iso-builder:trixie   Docker image tag

Ubuntu 26.04: install docker.io, start Docker and run --build. The script builds
its tool image from installer/container/Dockerfile (Debian 13 Trixie with modern
live-build) then runs the ISO builder inside a disposable privileged container.
No Debian OS installation, VM or host live-build package is needed.

CAUTION: Building a live ISO needs privileged mounts inside Docker. Only run
this source on a trusted machine. The Docker daemon and privileged builder
have root-equivalent access on the host. The image does not modify DHCP or
partition disks; Calamares performs interactive installation later.

--build needs Debian mirror connectivity and significant free disk space.
ISO output base: out/nexus-installer/dist/nexus-13.8.0-{gnome,headless}-amd64-0.1.0-alpha1.iso
ISO output development: ...-0.1.0-alpha2-development.iso
ISO output minimal Suite: ...-0.1.0-alpha3-suite.iso (GNOME only)
The Suite image includes one consolidated Nexus package plus Firefox ESR and
essential GNOME/Calamares; it does not add office apps or developer tools.
Development requires prebuilt local web/nexus-web/dist assets (npm ci && npm run build).
It includes Recovery, Core, Helper, Auth, Web and profile-specific login UX.
Auth, Helper and SMART probing remain opt-in; no installed Nexus APT feed yet.
The headless variant contains no GNOME or Calamares and uses a Debian Installer boot entry.
SSH is deliberately not installed or enabled by Nexus headless; use its local console.
Only the upstream Debian Installer asks for users and partitioning.
The 13.8.0 tag identifies the initial target baseline, not pinned package
versions; Trixie security and subsequent point-release updates may be present.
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
  test -x "$HERE/packages/nexus-headless/build-deb.sh"
  test -f "$HERE/packaging/versions.env"
  test -f "$HERE/package-lists/$PROFILE_LIST"
  test -f "$HERE/package-lists/firmware.list.chroot"
  if [ "$BUNDLE" = development ] || [ "$BUNDLE" = suite ]; then
    if [ "$BUNDLE" = development ]; then
      test -f "$HERE/package-lists/development.list.chroot"
    else
      test -f "$REPO/packages/nexus-suite/build-deb.sh"
      test -f "$REPO/packages/nexus-suite/qa/verify_suite.py"
    fi
    for module in nexus-core nexus-helper nexus-auth; do
      test -x "$REPO/services/$module/packaging/build-deb.sh" || {
        echo "Missing executable $module packaging script" >&2; exit 2;
      }
    done
    test -x "$REPO/web/nexus-web/packaging/build-deb.sh"
    test -s "$REPO/web/nexus-web/dist/index.html" || {
      echo 'Development ISO needs compiled Glass assets. Run: (cd web/nexus-web && npm ci --no-audit --no-fund && npm run build)' >&2
      exit 2
    }
    test -d "$REPO/web/nexus-web/dist/assets"
    test -f "$HERE/development/UPGRADE.md"
    if [ "$PROFILE" = gnome ]; then
      test -f "$HERE/packages/nexus-welcome/assets/welcome-development.html"
    fi
  fi
  printf 'OK: Nexus source and local packaging tools available\n'
}

prepare() {
  check
  mkdir -p "$LIVE/config/packages.chroot" "$LIVE/config/package-lists" "$LIVE/config/hooks/live" "$LIVE/config/includes.chroot/etc" "$DIST"
  # Each bundle stages exactly the Debian packages that the rootfs must own.
  find "$LIVE/config/packages.chroot" -maxdepth 1 -name 'nexus-*.deb' -type f -delete
  if [ "$BUNDLE" = suite ]; then
    # One real DEB, containing all six implemented modules with a single dpkg
    # ownership identity; do NOT stage any of the conflicting split packages.
    bash "$REPO/packages/nexus-suite/build-deb.sh" "$DIST"
    local suite_package="nexus-suite_${NEXUS_SUITE_VERSION}_all.deb"
    cp "$DIST/$suite_package" "$LIVE/config/packages.chroot/"
    python3 "$REPO/packages/nexus-suite/qa/verify_suite.py" \
      "$LIVE/config/packages.chroot/$suite_package" \
      --output "$WORKDIR/SUITE-PACKAGE-AUDIT.json" > /dev/null
  else
    # Preserve the legacy base/development staging behavior.
    rm -f "$DIST"/nexus-recovery_*.deb "$DIST"/nexus-welcome_*.deb "$DIST"/nexus-headless_*.deb
    if [ "$BUNDLE" = development ]; then
      rm -f "$DIST"/nexus-core_*.deb "$DIST"/nexus-helper_*.deb "$DIST"/nexus-auth_*.deb "$DIST"/nexus-web_*.deb
    fi
    "$REPO/services/nexus-recovery/packaging/build-deb.sh" "$DIST"
    if [ "$PROFILE" = gnome ]; then
      if [ "$BUNDLE" = development ]; then
        NEXUS_WELCOME_DEVELOPMENT=1 "$HERE/packages/nexus-welcome/build-deb.sh" "$DIST"
      else
        "$HERE/packages/nexus-welcome/build-deb.sh" "$DIST"
      fi
    else
      "$HERE/packages/nexus-headless/build-deb.sh" "$DIST"
    fi
    cp "$DIST/nexus-recovery_${NEXUS_RECOVERY_VERSION}_all.deb" "$LIVE/config/packages.chroot/"
    cp "$DIST/$PROFILE_PACKAGE" "$LIVE/config/packages.chroot/"
    if [ "$BUNDLE" = development ]; then
      "$REPO/services/nexus-core/packaging/build-deb.sh" "$DIST"
      "$REPO/services/nexus-helper/packaging/build-deb.sh" "$DIST"
      "$REPO/services/nexus-auth/packaging/build-deb.sh" "$DIST"
      "$REPO/web/nexus-web/packaging/build-deb.sh" "$DIST"
      for module in core helper auth web; do
        name="NEXUS_${module^^}_VERSION"
        ver="${!name}"
        cp "$DIST/nexus-$module"_"$ver"_all.deb "$LIVE/config/packages.chroot/"
      done
      python3 "$HERE/qa/package_audit.py" "$LIVE/config/packages.chroot/"*.deb > "$WORKDIR/DEV-PACKAGE-AUDIT.json"
    fi
  fi
  # Remove stale GNOME/headless lists before applying the selected variant.
  find "$LIVE/config/package-lists" -maxdepth 1 -name '*.list.chroot' -type f -delete
  cp "$HERE/package-lists/$PROFILE_LIST" "$LIVE/config/package-lists/"
  cp "$HERE/package-lists/firmware.list.chroot" "$LIVE/config/package-lists/"
  if [ "$BUNDLE" = development ]; then
    cp "$HERE/package-lists/development.list.chroot" "$LIVE/config/package-lists/"
    mkdir -p "$LIVE/config/includes.chroot/usr/share/doc/nexus-development"
    cp "$HERE/development/UPGRADE.md" "$LIVE/config/includes.chroot/usr/share/doc/nexus-development/UPGRADE.md"
  fi
  cp "$HERE/hooks/"*.hook.chroot "$LIVE/config/hooks/live/"
  chmod 0755 "$LIVE/config/hooks/live/"*.hook.chroot
  cat > "$LIVE/config/includes.chroot/etc/nexus-release" <<EOF
NAME="Project Nexus"
VERSION="$VERSION"
DEBIAN_BASELINE="$BASELINE"
DEBIAN_CODENAME="trixie"
NEXUS_INSTALL_PROFILE="$PROFILE"
NEXUS_BUNDLE="$BUNDLE"
NEXUS_SUITE_VERSION="$NEXUS_SUITE_VERSION"
# Debian repositories are rolling point-release updates; this baseline does
# not imply that package versions remain pinned to a November 2026 snapshot.
EOF
  cat > "$WORKDIR/BUILD-INFO.txt" <<EOF
Project Nexus installer
Target: Debian $BASELINE (trixie), amd64, $PROFILE_LABEL
Profile: $PROFILE
Nexus components: nexus-recovery $NEXUS_RECOVERY_VERSION, $PROFILE_PACKAGE
Nexus bundle: $BUNDLE (Suite $NEXUS_SUITE_VERSION; Core $NEXUS_CORE_VERSION, Helper $NEXUS_HELPER_VERSION, Auth $NEXUS_AUTH_VERSION, Web $NEXUS_WEB_VERSION)
Security: Core/Recovery are loopback services. Owner Auth setup and root SMART/helper remain opt-in.
Output target: $ISO_NAME
Stage: configuration prepared; ISO is not built until --build succeeds.
Safety: upstream Debian installer manages all disk selections and confirmations.
EOF
  # Hash only the packages actually going into this profile, not stale artifacts
  # from a previous build/profile sharing the output directory.
  (cd "$LIVE/config/packages.chroot" && sha256sum ./*.deb > "$DIST/SHA256SUMS-$PROFILE-$BUNDLE")
  if [ "$BUNDLE" = base ]; then
    # Preserve B001/B002's historical checksum output/contract unchanged.
    (cd "$DIST" && sha256sum "nexus-recovery_${NEXUS_RECOVERY_VERSION}_all.deb" "$PROFILE_PACKAGE" > SHA256SUMS)
  fi
  printf '%s\n' "$VERSION" > "$DIST/nexus-$PROFILE-$BUNDLE-version.txt"
  printf '\nPrepared offline installer inputs at %s\n' "$WORKDIR"
  printf 'Nexus packages in this profile:\n'; ls -lh "$LIVE/config/packages.chroot/"*.deb
  printf 'To create ISO on Ubuntu 26.04: %s --build --profile %s (Docker required)\n' "$0" "$PROFILE"
  printf 'To create ISO on Debian 13: sudo %s --build --profile %s\n' "$0" "$PROFILE"
}

# The native branch is deliberately restricted to Debian 13. It must never
# inadvertently use Ubuntu's much older live-build 3.0 package series.
host_os() {
  local osfile="${NEXUS_OS_RELEASE_FILE:-/etc/os-release}"
  [ -f "$osfile" ] || { echo "Cannot read OS release: $osfile" >&2; exit 3; }
  # Subshell avoids importing the OS-release variables into builder state.
  ( . "$osfile"; printf '%s:%s\n' "${ID:-unknown}" "${VERSION_CODENAME:-unknown}" )
}

# Optional on Ubuntu. Uses the exact same Debian Trixie package set as native.
container_build() {
  require_cmd docker
  [ -f "$HERE/container/Dockerfile" ] || { echo 'Missing Nexus builder Dockerfile' >&2; exit 2; }
  if ! docker info >/dev/null 2>&1; then
    echo 'Docker is unavailable. On Ubuntu 26.04 install/start docker.io and check permissions:' >&2
    echo '  sudo apt install docker.io && sudo systemctl enable --now docker' >&2
    echo '  sudo ./installer/build-iso.sh --build' >&2
    echo 'Alternatively configure your account for Docker access (root-equivalent privilege).' >&2
    exit 3
  fi
  mkdir -p "$WORKDIR"
  local work_abs repo_abs img
  work_abs=$(cd "$WORKDIR" && pwd -P)
  repo_abs=$(cd "$REPO" && pwd -P)
  img=${NEXUS_DOCKER_TAG:-local/nexus-iso-builder:trixie}
  printf 'Building Nexus %s ISO from Ubuntu using Debian 13 Docker environment.\n' "$PROFILE"
  printf 'Source: %s\nWorkspace: %s\nImage: %s\n' "$repo_abs" "$work_abs" "$img"
  # Package download cache is in Docker layers for fast incremental builds.
  docker build --tag "$img" --file "$HERE/container/Dockerfile" "$HERE/container"
  # Privileged mounts are required for live-build chroots. Do not use host
  # networking, and never mount the Docker socket inside this container.
  docker run --rm --privileged --init \
    --mount "type=bind,source=$repo_abs,target=/nexus-src,readonly" \
    --mount "type=bind,source=$work_abs,target=/nexus-work" \
    --env NEXUS_WORKDIR=/nexus-work \
    --env DEBIAN_FRONTEND=noninteractive \
    --workdir /nexus-src \
    "$img" /nexus-src/installer/build-iso.sh --build-native --profile "$PROFILE" --bundle "$BUNDLE"
  # A successful Docker exit is not proof of an ISO. Fail closed if no file,
  # checksum or structural evidence was actually produced.
  if [ ! -f "$DIST/$ISO_NAME" ] || [ ! -f "$DIST/$ISO_NAME.sha256" ] || [ ! -f "$DIST/$ISO_NAME.qa.json" ]; then
    echo 'Docker returned without a complete ISO + checksum + QA report.' >&2
    exit 7
  fi
  (cd "$DIST" && sha256sum -c "$ISO_NAME.sha256")
  printf '\nISO output: %s/dist/%s\n' "$work_abs" "$ISO_NAME"
  printf 'Docker runs as root: output files may need ownership adjustment.\n'
}

doctor() {
  printf 'Host: %s\nProfile: %s (%s)\n' "$(host_os)" "$PROFILE" "$PROFILE_LABEL"
  case "$(host_os)" in
    ubuntu:resolute)
      printf 'Backend: Docker running Debian 13 / Trixie\n'
      if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
        printf 'Docker: available\n'
      else
        printf 'Docker: missing or inaccessible\n'
        printf 'Install on Ubuntu: sudo apt install docker.io && sudo systemctl enable --now docker\n'
      fi
      ;;
    debian:trixie)
      printf 'Backend: native Debian 13 live-build\n'
      for tool in lb debootstrap xorriso mksquashfs; do
        command -v "$tool" >/dev/null 2>&1 || printf 'Missing tool: %s\n' "$tool"
      done
      ;;
    *) printf 'Unsupported direct build OS; use --build-container with Docker.\n' ;;
  esac
}

build_auto() {
  case "$(host_os)" in
    ubuntu:resolute) container_build ;;
    debian:trixie) build_iso ;;
    *)
      echo "Unsupported host $(host_os). Use Ubuntu 26.04 or Debian 13, or --build-container." >&2
      exit 3
      ;;
  esac
}

verify_iso() {
  require_cmd sha256sum
  require_cmd python3
  [ -s "$DIST/$ISO_NAME" ] || { echo "ISO is missing: $DIST/$ISO_NAME" >&2; exit 6; }
  [ -s "$DIST/$ISO_NAME.sha256" ] || { echo 'ISO checksum missing' >&2; exit 6; }
  ( cd "$DIST" && sha256sum -c "$ISO_NAME.sha256" )
  python3 "$HERE/qa/verify_iso.py" "$DIST/$ISO_NAME" --output "$DIST/$ISO_NAME.qa.json"
}

build_iso() {
  # No package installation on the native host. Prerequisites are explicit.
  if [ "$(id -u)" -ne 0 ]; then echo 'Native ISO build requires root (sudo).' >&2; exit 3; fi
  if [ "$(host_os)" != 'debian:trixie' ]; then
    echo 'Native ISO assembly needs Debian 13 Trixie. On Ubuntu use --build (Docker).' >&2
    exit 3
  fi
  for cmd in lb debootstrap xorriso mksquashfs; do require_cmd "$cmd"; done
  prepare
  # Do not report a previous ISO as the result of a failed new build.
  rm -f -- "$DIST/$ISO_NAME" "$DIST/$ISO_NAME.sha256" "$DIST/$ISO_NAME.qa.json"
  find "$LIVE" -maxdepth 1 -type f -name '*.iso' -delete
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
      --bootloaders "syslinux grub-efi" \
      --debian-installer live \
      --archive-areas 'main non-free-firmware' \
      --apt-recommends "$([ "$BUNDLE" = suite ] && printf false || printf true)" \
      --iso-application 'Project Nexus' \
      --iso-publisher 'Project Nexus' \
      --iso-volume "$ISO_VOLUME" \
      --bootappend-live 'boot=live components' \
      > "$WORKDIR/lb-config.log" 2>&1
    printf 'Building Debian %s ISO; see %s/lb-build.log\n' "$PROFILE" "$WORKDIR"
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
  verify_iso
  printf 'Created: %s\n' "$DIST/$ISO_NAME"
  printf 'Verify using: sha256sum -c %s.sha256\n' "$DIST/$ISO_NAME"
}

case "$COMMAND" in
  --check) check ;;
  --prepare) prepare ;;
  --doctor) doctor ;;
  --verify-iso) verify_iso ;;
  --build) build_auto ;;
  --build-container) container_build ;;
  --build-native) build_iso ;;
  --help|-h) usage ;;
  *) usage; exit 2 ;;
esac
