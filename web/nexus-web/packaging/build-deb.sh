#!/bin/sh
# B008 compiled UI package. No install scripts, daemons, or credentials.
set -eu
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
REPO=$(CDPATH='' cd -- "$ROOT/../.." && pwd)
DEST=${1:-"$ROOT/dist-deb"}
. "$REPO/installer/packaging/versions.env"
VERSION=${NEXUS_WEB_VERSION:-0.1.0-2}
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}
WEB="$ROOT/dist"
[ -f "$WEB/index.html" ] || { echo 'Build the React/TypeScript UI with npm run build first' >&2; exit 2; }
[ -d "$WEB/assets" ] || { echo 'Missing compiled assets' >&2; exit 2; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$DEST" "$TMP/DEBIAN" "$TMP/usr/share/nexus-web/assets" "$TMP/usr/share/doc/nexus-web"
# Whitelist Vite's compiled payload. No source maps, arbitrary paths or symlinks.
python3 - "$WEB" "$TMP/usr/share/nexus-web" <<'PY'
from pathlib import Path
import re, stat, sys
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
assets = src / 'assets'
expected = re.compile(r'^[A-Za-z0-9_-]+\.(?:js|css)$')
items = list(src.iterdir())
if set(p.name for p in items) != {'index.html', 'assets'}:
    raise SystemExit('Unapproved entry in built web root')
files = list(assets.iterdir())
if not files or not any(p.suffix == '.js' for p in files) or not any(p.suffix == '.css' for p in files):
    raise SystemExit('Missing compiled JavaScript/CSS')
for source in [src / 'index.html', *files]:
    if not source.is_file() or source.is_symlink() or source.stat().st_size > 4 * 1024 * 1024:
        raise SystemExit('Unsafe asset: ' + source.name)
    if source.name != 'index.html' and not expected.fullmatch(source.name):
        raise SystemExit('Unsafe asset name: ' + source.name)
    target = dst / ('index.html' if source.name == 'index.html' else 'assets/' + source.name)
    target.write_bytes(source.read_bytes())
    target.chmod(0o644)
html = (dst / 'index.html').read_text(encoding='utf-8')
if '/console/assets/' not in html or '/src/' in html or '<script>' in html or 'http://' in html or 'https://' in html:
    raise SystemExit('HTML must use prebuilt local modules with no inline/external scripts')
PY
cat > "$TMP/DEBIAN/control" <<EOF
Package: nexus-web
Version: $VERSION
Section: web
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: nexus-auth (>= 0.1.0-28)
Description: Nexus Classic Glass console with client backup monitoring (alpha)
 Serves a local HTTPS login and read-only module dashboard through the
 existing Nexus Auth gateway. Does not ship credentials, sample data,
 privileged actions, an HTTP server or external network listeners.
EOF
cat > "$TMP/usr/share/doc/nexus-web/copyright" <<'NOTICE_EOF'
Nexus pre-alpha frontend. React, React DOM, Vite and TypeScript are upstream projects.
Production bundles must be accompanied by their transitive license manifest
and version-locked dependency audit before a stable release.
NOTICE_EOF
# Fixed timestamps/uid/gid for reproducible dpkg-deb archive output.
find "$TMP" -exec touch -d "@$SOURCE_DATE_EPOCH" '{}' +
dpkg-deb --root-owner-group --build "$TMP" "$DEST/nexus-web_${VERSION}_all.deb" >/dev/null
printf 'Built %s\n' "$DEST/nexus-web_${VERSION}_all.deb"
