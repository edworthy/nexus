#!/bin/sh
# Build the first-run GNOME integration package without external dependencies.
set -eu
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
OUT=${1:-"$HERE/dist"}
command -v dpkg-deb >/dev/null 2>&1 || { echo 'Missing dpkg-deb' >&2; exit 2; }
# Pin the timestamp for byte-identical DEBs when inputs are unchanged.
. "$HERE/../../packaging/versions.env"
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$NEXUS_BUILD_EPOCH}
VERSION=$NEXUS_WELCOME_VERSION
WELCOME_ASSET="$HERE/assets/welcome.html"
DEPENDENCIES="xdg-utils, bash"
if [ "${NEXUS_WELCOME_DEVELOPMENT:-0}" = 1 ]; then
  VERSION=$NEXUS_WELCOME_DEV_VERSION
  WELCOME_ASSET="$HERE/assets/welcome-development.html"
  DEPENDENCIES="xdg-utils, bash, firefox-esr"
fi
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$TMP/DEBIAN" "$TMP/usr/bin" "$TMP/usr/share/nexus/welcome" "$TMP/usr/share/applications" "$TMP/etc/xdg/autostart" "$TMP/usr/share/doc/nexus-welcome"
cat > "$TMP/DEBIAN/control" <<EOF
Package: nexus-welcome
Version: $VERSION
Section: admin
Priority: optional
Architecture: all
Maintainer: Project Nexus <noreply@github.com>
Depends: $DEPENDENCIES
Recommends: nexus-recovery
Description: Nexus GNOME welcome screen and recovery console shortcut
 Provides a non-privileged first-login welcome page and launcher for the
 local Nexus Recovery console. Does not repartition disks or expose services.
EOF
cat > "$TMP/DEBIAN/conffiles" <<'EOF'
/etc/xdg/autostart/nexus-welcome.desktop
EOF
cat > "$TMP/usr/bin/nexus-welcome" <<'EOF'
#!/bin/sh
# No privilege escalation, no network access, and no writes outside user state.
set -eu
if [ "${1:-}" = '--autostart' ]; then
  # Live sessions display the Debian Calamares installer instead.
  if grep -qE '(^| )boot=live( |$)' /proc/cmdline 2>/dev/null; then
    exit 0
  fi
  state=${XDG_STATE_HOME:-"$HOME/.local/state"}
  if [ -f "$state/nexus/welcome-shown" ]; then
    exit 0
  fi
fi
xdg-open 'file:///usr/share/nexus/welcome/index.html'
if [ "${1:-}" = '--autostart' ]; then
  state=${XDG_STATE_HOME:-"$HOME/.local/state"}
  mkdir -p "$state/nexus"
  : > "$state/nexus/welcome-shown"
fi
EOF
cat > "$TMP/usr/share/applications/nexus-recovery.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Nexus Recovery
Comment=Open the local Nexus recovery dashboard
Icon=computer
Exec=xdg-open http://127.0.0.1:8765/
Terminal=false
Categories=System;Utility;
StartupNotify=true
EOF
cat > "$TMP/usr/share/applications/nexus-welcome.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Welcome to Nexus
Comment=Get started with your Debian-based Nexus server
Icon=help-browser
Exec=nexus-welcome
Terminal=false
Categories=System;Utility;
StartupNotify=true
EOF
cat > "$TMP/etc/xdg/autostart/nexus-welcome.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Nexus first login
Comment=Show the Nexus welcome guide on first login
Exec=nexus-welcome --autostart
Terminal=false
NoDisplay=true
OnlyShowIn=GNOME;
X-GNOME-Autostart-enabled=true
EOF
# Firefox reads /etc/firefox/policies/policies.json on Linux (ESR included).
# Ship as a dpkg conffile only in the opt-in development GNOME profile, so
# the homepage is preserved on later system installations and updates.
if [ "${NEXUS_WELCOME_DEVELOPMENT:-0}" = 1 ]; then
  mkdir -p "$TMP/etc/firefox/policies"
  cp "$HERE/assets/firefox-policies.json" "$TMP/etc/firefox/policies/policies.json"
  printf '%s\n' '/etc/firefox/policies/policies.json' >> "$TMP/DEBIAN/conffiles"
  cat > "$TMP/usr/share/applications/nexus-console.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Nexus Glass Console
Comment=Open the local Nexus HTTPS console in Firefox
Icon=firefox-esr
Exec=firefox-esr https://127.0.0.1:8768/console/
Terminal=false
Categories=System;Network;
StartupNotify=true
EOF
fi
cp "$WELCOME_ASSET" "$TMP/usr/share/nexus/welcome/index.html"
cp "$HERE/LICENSE-NOTICE.txt" "$TMP/usr/share/doc/nexus-welcome/copyright"
chmod 0755 "$TMP/usr/bin/nexus-welcome"
dpkg-deb --root-owner-group --build "$TMP" "$OUT/nexus-welcome_${VERSION}_all.deb" >/dev/null
printf '%s\n' "$OUT/nexus-welcome_${VERSION}_all.deb"
