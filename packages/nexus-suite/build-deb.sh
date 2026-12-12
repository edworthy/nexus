#!/bin/sh
# Build ONE Debian-owned Nexus package from separately audited modules.
# Build-only: no host package installation, service activation or disk writes.
set -eu
umask 022
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
DEST=${1:-"$ROOT/out/nexus-suite"}
. "$ROOT/installer/packaging/versions.env"
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}

command -v dpkg-deb >/dev/null 2>&1 || { echo "Missing dpkg-deb" >&2; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "Missing python3" >&2; exit 2; }
[ -s "$ROOT/web/nexus-web/dist/index.html" ] || {
  echo "Build Glass assets first: (cd web/nexus-web && npm ci && npm run build)" >&2
  exit 2
}
[ -d "$ROOT/web/nexus-web/dist/assets" ] || {
  echo "Missing precompiled Glass assets" >&2
  exit 2
}
mkdir -p "$DEST"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
mkdir -p "$WORK/components" "$WORK/staging"

# Publish the same standalone Linux Client DEB with every server release.
# The Suite embeds it as a passive download; no maintainer script installs it.
CLIENT_DEST="$ROOT/out/nexus-client"
bash "$ROOT/packages/nexus-linux-client/build-deb.sh" "$CLIENT_DEST"
CLIENT_DEB="$CLIENT_DEST/nexus-linux-client_${NEXUS_LINUX_CLIENT_VERSION}_all.deb"
python3 "$ROOT/packages/nexus-linux-client/qa/verify_client.py" "$CLIENT_DEB"

"$ROOT/services/nexus-recovery/packaging/build-deb.sh" "$WORK/components"
"$ROOT/services/nexus-core/packaging/build-deb.sh" "$WORK/components"
"$ROOT/services/nexus-helper/packaging/build-deb.sh" "$WORK/components"
"$ROOT/services/nexus-auth/packaging/build-deb.sh" "$WORK/components"
"$ROOT/web/nexus-web/packaging/build-deb.sh" "$WORK/components"
NEXUS_WELCOME_DEVELOPMENT=1 \
  "$ROOT/installer/packages/nexus-welcome/build-deb.sh" "$WORK/components"

python3 "$ROOT/installer/qa/package_audit.py" "$WORK/components/"*.deb > "$WORK/components-audit.json"
python3 "$ROOT/packages/nexus-suite/packaging/assemble.py" \
  --components "$WORK/components" --staging "$WORK/staging" --repo "$ROOT" \
  --linux-client "$CLIENT_DEB"

OUTPUT="$DEST/nexus-suite_${NEXUS_SUITE_VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$WORK/staging" "$OUTPUT" >/dev/null
(cd "$DEST" && sha256sum "nexus-suite_${NEXUS_SUITE_VERSION}_all.deb" > "nexus-suite_${NEXUS_SUITE_VERSION}_all.deb.sha256")
python3 "$ROOT/packages/nexus-suite/packaging/build_update_archive.py" "$OUTPUT" "$DEST"
python3 "$ROOT/packages/nexus-suite/qa/verify_suite.py" "$OUTPUT" \
  --components "$WORK/components-audit.json" \
  --output "$DEST/nexus-suite_${NEXUS_SUITE_VERSION}_all.deb.qa.json"
python3 "$ROOT/packages/nexus-suite/qa/verify_alpha3_79.py" "$OUTPUT" --client "$CLIENT_DEB"
printf 'Built: %s\n' "$OUTPUT"
printf 'Owner-upload update archive: %s\n' "$DEST/nexus-suite-update_$NEXUS_SUITE_VERSION.zip"
printf 'Bundled client download: %s\n' "$CLIENT_DEB"
printf 'Next on clean Debian 13.8: sudo apt install ./%s\n' "nexus-suite_${NEXUS_SUITE_VERSION}_all.deb"
printf 'Then, from local terminal: sudo nexus-suite-setup\n'
