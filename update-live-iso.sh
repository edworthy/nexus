#!/usr/bin/env bash
# Rebuild Nexus's latest integrated Debian Live ISO. No USB/disk writes.
# Run as a normal user: bash update-live-iso.sh [--profile gnome|headless] [--test]
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PROFILE=gnome
TEST=0
NO_PULL=0

usage() {
  cat <<'HELP'
Nexus Live ISO updater (Debian 13.8 development bundle)

Usage:
  bash update-live-iso.sh                    Update sources and rebuild GNOME Live ISO
  bash update-live-iso.sh --test             Rebuild and boot it in a diskless QEMU VM
  bash update-live-iso.sh --profile headless Build the console/headless Live ISO
  bash update-live-iso.sh --no-pull          Build from current local source edits

Run WITHOUT sudo. The ISO builder asks for sudo only when needed.
This script does not install Nexus, modify an existing system or flash a USB.
HELP
}

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

while (( $# )); do
  case "$1" in
    --profile)
      (( $# >= 2 )) || die '--profile requires gnome or headless'
      PROFILE=$2; shift 2 ;;
    --test) TEST=1; shift ;;
    --no-pull) NO_PULL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "Unknown option: $1 (use --help)" ;;
  esac
done

case "$PROFILE" in
  gnome|headless) ;;
  *) die "Unknown profile '$PROFILE' (use gnome or headless)" ;;
esac

(( EUID != 0 )) || die 'Run without sudo: bash update-live-iso.sh'
[[ -f "$ROOT/installer/build-iso.sh" ]] || die 'Run from the Nexus repository checkout'
command -v git >/dev/null || die 'Install git first'
command -v npm >/dev/null || die 'Install Node.js 22 and npm first'
command -v sudo >/dev/null || die 'sudo is required for the ISO build'
command -v sha256sum >/dev/null || die 'sha256sum is missing'

cd "$ROOT"

# Fetch upstream only on a clean main checkout; never overwrite local work.
if (( ! NO_PULL )); then
  if [[ "$(git branch --show-current 2>/dev/null || true)" == main ]] &&
     [[ -z "$(git status --porcelain 2>/dev/null)" ]]; then
    printf 'Updating Nexus source from origin/main...\n'
    git pull --ff-only origin main || die 'Cannot fast-forward main. Resolve Git state or use --no-pull.'
  else
    printf 'Local edits or non-main branch detected: preserving files and building current checkout.\n'
  fi
else
  printf 'Using current checked-out Nexus source (--no-pull).\n'
fi

printf '\n[1/3] Building latest Classic Glass web assets...\n'
(
  cd web/nexus-web
  npm ci --no-audit --no-fund
  npm run build
)

printf '\n[2/3] Building %s development Live ISO...\n' "$PROFILE"
# The existing builder chooses Ubuntu 26.04/Docker or Debian 13/native.
# Its --build step already packages, audits and verifies the ISO.
sudo ./installer/build-iso.sh --build --profile "$PROFILE" --bundle development

printf '\n[3/3] Checking resulting ISO and checksum...\n'
WORKDIR="$ROOT/out/nexus-installer"
[[ -s "$WORKDIR/BUILD-INFO.txt" ]] || die 'The ISO build did not create BUILD-INFO.txt'
ISO_NAME="$(sed -n 's/^Output target: //p' "$WORKDIR/BUILD-INFO.txt" | tail -n 1)"
[[ "$ISO_NAME" =~ ^nexus-[A-Za-z0-9._-]+-development\.iso$ ]] ||
  die 'Unexpected ISO output filename in BUILD-INFO.txt'

DIST="$WORKDIR/dist"
ISO="$DIST/$ISO_NAME"
[[ -s "$ISO" && -s "$ISO.sha256" && -s "$ISO.qa.json" ]] ||
  die 'Missing ISO, checksum or structural verification report'
( cd "$DIST" && sha256sum -c -- "$ISO_NAME.sha256" )

printf '\nNexus Live ISO ready:\n  %s\n' "$ISO"
printf 'This ISO is a pre-alpha live test image; real installed-system QA remains separate.\n'
printf 'For a physical USB, replace the ISO file on an existing Ventoy USB,\n'
printf 'or flash it manually with a trusted image-writing tool (erases that USB).\n'

if (( TEST )); then
  command -v qemu-system-x86_64 >/dev/null ||
    die 'ISO built, but QEMU is missing: sudo apt install qemu-system-x86'
  printf '\nBooting the ISO in a diskless test VM. Close the QEMU window to exit.\n'
  # No -drive argument = no host or guest writable disk attached.
  ACCEL=tcg
  [[ -r /dev/kvm && -w /dev/kvm ]] && ACCEL=kvm
  qemu-system-x86_64 -accel "$ACCEL" -m 4096 -smp 4 \
    -cdrom "$ISO" -boot order=d -nic user,model=virtio-net-pci -vga virtio
fi
