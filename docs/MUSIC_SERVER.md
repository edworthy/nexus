# Nexus Music Server — optional Applications workstream

**Status:** OwnTone service management, one approved music folder with live index status, and opt-in DAAP/Bonjour sharing are implemented / unverified in Suite alpha3-70. Nexus browsing/playback and speaker output remain planned. **Pre-alpha sequence:** Alpha3-56–60. **Formal product area:** Applications 0.5 / B033. **Roadmap:** [ROADMAP.md](ROADMAP.md). **Feature register:** F100–F107 in [FEATURE_INVENTORY.md](FEATURE_INVENTORY.md).

## Goal and supported scope

Provide a simple **Applications → Music Server** experience for locally owned, non-DRM music: choose an existing approved music folder, index it, share it with compatible desktop music clients, browse/play in Nexus, and optionally send audio to supported speakers. Use **OwnTone** as the playback/DAAP/AirPlay/Chromecast engine instead of trying to install or emulate Apple iTunes on Debian. Optional **Gerbera** supplies a separate DLNA/UPnP path when validated.

A DAAP/iTunes-compatible library is **not** a real Apple iTunes server, an Apple Music subscription bridge, an Apple-device sync/backup engine, an iTunes Store downloader or a bypass for DRM/protected media. Client behavior varies by version; support is claimed only for tested, documented clients and media formats.

OwnTone documents Spotify Premium streaming integration, but this is playback through OwnTone while connected to Spotify; it does not make offline files. Nexus will not download Spotify tracks or remove DRM. The current Nexus slice does not configure Spotify at all. OwnTone's current documentation also identifies a limitation affecting some accounts created after November 2025; verify compatibility against the [official Spotify integration notes](https://owntone.github.io/owntone-server/integrations/spotify/) before planning that later work.

## Architecture and trust boundaries

- **Native optional service, not a core dependency:** Alpha3-68 pins the OwnTone project's Debian 13 `trixie` release `29.4.143.gite2a3915-1+trixie` for amd64/arm64 and verifies its SHA-256 before APT installation. The helper installs a Nexus-owned non-root service configuration and keeps OwnTone disabled until a separate owner action. OwnTone is not in Debian's official repository; its package depends on `avahi-daemon`, which the owner sees before install. Upgrade/rollback and live service acceptance remain open. Nexus must remain healthy when OwnTone is absent, stopped or broken.
- **Nexus UI:** Applications → Music Server: status and setup, Library, Playlists, Devices and Settings. Render only provider-observed data. First setup should be a GUI flow without routine terminal commands.
- **Management boundary:** unprivileged Core may read bounded, allowlisted status. An authenticated, owner-only, CSRF-protected control boundary must review any service or config mutations. Do not grant a browser access to an unrestricted service-admin endpoint, Docker socket, root shell or arbitrary filesystem paths.
- **Storage:** Alpha3-69 accepts one exact directory path under `/srv`, `/mnt` or `/media`, rejects symlink components, and requires an active ext4, XFS, Btrfs, ZFS, mergerfs, SMB/CIFS or NFS mount with a persistent systemd mount unit (or the Nexus mergerfs pool service). The `owntone` account must already be able to read and traverse it. Nexus does not change source permissions. A recursive `BindReadOnlyPaths=` exposes the selected directory tree to OwnTone as read-only, and `RequiresMountsFor=` orders service startup after the selected mount. The UI never lists or scans unrelated folders.
- **Network:** management in Nexus remains on its authenticated HTTPS console. DAAP sharing is off by default; an owner can bind OwnTone to one currently assigned RFC1918 IPv4 address (10/8, 172.16/12 or 192.168/16), never a wildcard or public address. The existing OwnTone web/API listener shares TCP 3689 with DAAP. Nexus sets `trusted_networks` to `localhost`, generates separate random DAAP and web-admin passwords, and disables the OwnTone websocket port. The DAAP password is shown only to the authenticated owner; the separate admin password is kept root-owned and is not shown. Nexus makes no firewall/router changes. Bonjour requires a running Avahi service, is reported as configured but not verified from a client, and normally does not cross subnets without an mDNS reflector. Direct routed access still needs TCP 3689 allowed. OwnTone uses unencrypted HTTP, so use a trusted LAN only; do not port-forward it or expose it through Cloudflare.
- **Privacy and correctness:** never manufacture album counts, running states, output presence or playback success. Unsupported/stale/failed-provider states are visible and non-green. No background scanning of unrelated shares.

## Five basic-first delivery slices

| Pre-alpha slice | Initial deliverable | Acceptance evidence |
|---|---|---|
| **Alpha3-56 — Music Server foundation** | Alpha3-68 provides optional owner-confirmed OwnTone install/status/enable/disable/restart. Service stays stopped by default, runs as `owntone`, binds to `127.0.0.1:3689`, and suppresses DAAP/web/RSP announcements. | Still open: disposable Debian 13 install/reboot/stop/start/upgrade/uninstall, process privileges, no base Core regression or unapproved network access. |
| **Alpha3-57 — Music library** | Alpha3-69 accepts one owner-confirmed mounted server path, binds it read-only inside OwnTone, supports a rescan request and reports provider-observed track/artist/album counts plus the scan-in-progress flag. This is a path field rather than a graphical folder picker. | Still open: empty/missing/offline shares, Unicode filenames, duplicates, large-library behavior, source mutation checks, mount-order behavior and disposable Debian VM acceptance. |
| **Alpha3-58 — iTunes/DAAP sharing** | Alpha3-70 adds owner-confirmed DAAP/Bonjour opt-in on one observed private IPv4 address, a friendly library name, generated separate DAAP/web-admin passwords, Avahi state and an honest unverified discovery status. The service stays loopback-only unless sharing is enabled. | Still open: test supported iTunes/Apple Music desktop clients on actual supported OS versions; verify Bonjour discovery, passwords, VLAN/firewall behavior, DHCP changes and disable/rollback. Nexus does not open ports. |
| **Alpha3-59 — Nexus web player** | Library search/browse, artwork, real web playback, queue and basic playlists through approved API/media proxy. | Supported audio formats, seek/stop/next, media streaming isolation and response limits, HTTPS auth/roles/CSRF, browser and accessibility checks; no third-party admin API exposure. |
| **Alpha3-60 — speaker and DLNA support** | Supported OwnTone AirPlay/Chromecast output selection; optional separately managed Gerbera DLNA; output status. | Real playback on named receiver models, discovery failure/timeout handling, volume/output authorization, firewall review, service restart and rollback. |

## Later enhancements, not part of Alpha3-56–60 acceptance

Rich metadata editing with safe file backups; advanced library matching, podcasts, internet radio, audiobook chapters, video and offsite/mobile streaming are **future proposals**, not implied by the iTunes sharing goal. Any remote streaming proposal must be designed around authenticated access (prefer opt-in VPN) with explicit data and egress risks.

## QA and roadmap integration

- Keep Alpha3-53–55 allocated to backup management, independent restore verification and consolidated backup status. Music begins at Alpha3-56 and must not alter backup source/destination semantics.
- The B032 Docker/Compose lifecycle and B033 reviewed app catalogue gates remain intact. A native media service does not become a required Docker dependency.
- Prefer one fully working basic local library/DAAP path before broad protocol support. Never report "Online", "Connected" or "Playing" from hardcoded sample results.
- Record a code commit, package provenance, install/upgrade/removal verification, supported-client matrix and actual on-device playback proof for each implemented slice. Alpha3-70 has not passed disposable-VM installation, password/authentication, Avahi discovery, VLAN or client playback acceptance. The web/admin and DAAP paths share the listener, and HTTP traffic is unencrypted. Planning notes and mockups are not QA evidence.
- Keep manual-only CI and the existing Nexus build/check process. Do not produce Debian artifacts simply to change the roadmap.

## References

- [OwnTone project](https://github.com/owntone/owntone-server)
- [Gerbera project](https://github.com/gerbera/gerbera)
- [Nexus delivery roadmap](ROADMAP.md)
- [Nexus B001–B041 build plan](BUILD_BY_BUILD.md)
