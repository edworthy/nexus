#!/usr/bin/env bash
# Standalone endpoint package: never installs/enables services.
set -euo pipefail
umask 022
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
source "$ROOT/installer/packaging/versions.env"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}"
VERSION="$NEXUS_LINUX_CLIENT_VERSION"
[[ "$VERSION" =~ ^[0-9A-Za-z.+~:-]+$ ]] || { echo 'Invalid client version' >&2; exit 2; }
DEST="${1:-$ROOT/out/nexus-client}"
mkdir -p -- "$DEST"
DEST="$(cd -- "$DEST" && pwd -P)"
STAGE="$(mktemp -d)"
trap 'rm -rf -- "$STAGE"' EXIT
BASE="$ROOT/packages/nexus-linux-client/src"
install -D -m 0644 "$BASE/client_core.py" "$STAGE/usr/lib/nexus-linux-client/client_core.py"
install -D -m 0644 "$BASE/client_presentation.py" "$STAGE/usr/lib/nexus-linux-client/client_presentation.py"
install -D -m 0644 "$BASE/client_pair.py" "$STAGE/usr/lib/nexus-linux-client/client_pair.py"
install -D -m 0644 "$BASE/client_enrollment.py" "$STAGE/usr/lib/nexus-linux-client/client_enrollment.py"
install -D -m 0644 "$BASE/client_update.py" "$STAGE/usr/lib/nexus-linux-client/client_update.py"
install -D -m 0644 "$BASE/folder_report.py" "$STAGE/usr/lib/nexus-linux-client/folder_report.py"
install -D -m 0644 "$BASE/tray_config.py" "$STAGE/usr/lib/nexus-linux-client/tray_config.py"
install -D -m 0644 "$BASE/client_tray.py" "$STAGE/usr/lib/nexus-linux-client/client_tray.py"
install -D -m 0755 "$BASE/nexus-client-tray" "$STAGE/usr/bin/nexus-client-tray"
install -D -m 0644 "$BASE/org.nexus.LinuxClient.tray.desktop" "$STAGE/usr/share/applications/org.nexus.LinuxClient.tray.desktop"
install -D -m 0644 "$BASE/client_gui.py" "$STAGE/usr/lib/nexus-linux-client/client_gui.py"
install -D -m 0644 "$BASE/classic-glass.css" "$STAGE/usr/lib/nexus-linux-client/classic-glass.css"
# The installed client displays the actual DEB version, not a baked-in mock.
printf '%s\n' "$VERSION" > "$STAGE/usr/lib/nexus-linux-client/VERSION"
install -D -m 0755 "$BASE/add_folder.py" "$STAGE/usr/lib/nexus-linux-client/add_folder.py"
install -D -m 0755 "$BASE/pair_server.py" "$STAGE/usr/lib/nexus-linux-client/pair_server.py"
install -D -m 0755 "$BASE/update_client.py" "$STAGE/usr/lib/nexus-linux-client/update_client.py"
install -D -m 0755 "$BASE/nexus-linux-client" "$STAGE/usr/bin/nexus-linux-client"
install -D -m 0644 "$BASE/org.nexus.LinuxClient.desktop" "$STAGE/usr/share/applications/org.nexus.LinuxClient.desktop"
install -D -m 0644 "$BASE/org.nexus.linux-client.policy" "$STAGE/usr/share/polkit-1/actions/org.nexus.linux-client.policy"
install -D -m 0644 "$BASE/org.nexus.linux-client.pair.policy" "$STAGE/usr/share/polkit-1/actions/org.nexus.linux-client.pair.policy"
install -D -m 0644 "$BASE/org.nexus.linux-client.enroll.policy" "$STAGE/usr/share/polkit-1/actions/org.nexus.linux-client.enroll.policy"
install -D -m 0644 "$BASE/org.nexus.linux-client.update.policy" "$STAGE/usr/share/polkit-1/actions/org.nexus.linux-client.update.policy"
install -D -m 0644 "$ROOT/packages/nexus-linux-client/README.md" "$STAGE/usr/share/doc/nexus-linux-client/README.md"
install -d -m 0755 "$STAGE/etc/nexus-linux-client"
mkdir -p "$STAGE/DEBIAN"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: nexus-linux-client
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-4.0 (>= 4.10), pkexec
Recommends: gir1.2-gtk-3.0, gir1.2-ayatanaappindicator3-0.1
Suggests: gnome-shell-extension-appindicator
Description: Nexus GTK4 UrBackup setup and server-backed client updates (alpha)
 A local GTK4 wizard for setup, pairing, backup folders and Nexus server updates.
 HTTPS update sources are pinned; installation and trust changes require
 local administrator approval.
 Does not start backup jobs or certify a restore.
EOF
# Do not ship maintainer scripts, postinst service starts or privileged files.
find "$STAGE" -exec touch -d "@$NEXUS_BUILD_EPOCH" '{}' +
DEB="$DEST/nexus-linux-client_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB" >/dev/null
(cd "$DEST" && sha256sum "nexus-linux-client_${VERSION}_all.deb" > "nexus-linux-client_${VERSION}_all.deb.sha256")
printf 'Built standalone Linux endpoint GUI: %s\n' "$DEB"
