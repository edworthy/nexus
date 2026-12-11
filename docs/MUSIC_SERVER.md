# Nexus Music Server — optional Applications workstream

**Status:** The first OwnTone service foundation is implemented / unverified in Suite alpha3-68. Library, DAAP, Nexus playback and speaker output remain planned. **Proposed pre-alpha sequence:** Alpha3-56–60. **Formal product area:** Applications 0.5 / B033. **Roadmap:** [ROADMAP.md](ROADMAP.md). **Feature register:** F100–F107 in [FEATURE_INVENTORY.md](FEATURE_INVENTORY.md).

## Goal and supported scope

Provide a simple **Applications → Music Server** experience for locally owned, non-DRM music: choose an existing approved music folder, index it, share it with compatible desktop music clients, browse/play in Nexus, and optionally send audio to supported speakers. Use **OwnTone** as the playback/DAAP/AirPlay/Chromecast engine instead of trying to install or emulate Apple iTunes on Debian. Optional **Gerbera** supplies a separate DLNA/UPnP path when validated.

A DAAP/iTunes-compatible library is **not** a real Apple iTunes server, an Apple Music subscription bridge, an Apple-device sync/backup engine, an iTunes Store downloader or a bypass for DRM/protected media. Client behavior varies by version; support is claimed only for tested, documented clients and media formats.

OwnTone documents Spotify Premium streaming integration, but this is playback through OwnTone while connected to Spotify; it does not make offline files. Nexus will not download Spotify tracks or remove DRM. The current Nexus slice does not configure Spotify at all. OwnTone's current documentation also identifies a limitation affecting some accounts created after November 2025; verify compatibility against the [official Spotify integration notes](https://owntone.github.io/owntone-server/integrations/spotify/) before planning that later work.

## Architecture and trust boundaries

- **Native optional service, not a core dependency:** Alpha3-68 pins the OwnTone project's Debian 13 `trixie` release `29.4.143.gite2a3915-1+trixie` for amd64/arm64 and verifies its SHA-256 before APT installation. The helper installs a Nexus-owned non-root service configuration and keeps OwnTone disabled until a separate owner action. OwnTone is not in Debian's official repository; its package depends on `avahi-daemon`, which the owner sees before install. Upgrade/rollback and live service acceptance remain open. Nexus must remain healthy when OwnTone is absent, stopped or broken.
- **Nexus UI:** Applications → Music Server: status and setup, Library, Playlists, Devices and Settings. Render only provider-observed data. First setup should be a GUI flow without routine terminal commands.
- **Management boundary:** unprivileged Core may read bounded, allowlisted status. An authenticated, owner-only, CSRF-protected control boundary must review any service or config mutations. Do not grant a browser access to an unrestricted service-admin endpoint, Docker socket, root shell or arbitrary filesystem paths.
- **Storage:** allow only existing, explicitly selected, resolved and administrator-approved music directories on local filesystems or separately mounted SMB shares. OwnTone reads music as a restricted service user. No write access to source music by default; guard symlinks, mount changes, path traversal, ACL violations and removal/race cases. Server data/config/cache remain on distinct protected paths. Alpha3-68's empty placeholder library path is mounted read-only in the service namespace; folder selection is not yet implemented.
- **Network:** local management stays on existing authenticated Nexus HTTPS; no new public admin listener. DAAP/mDNS and speaker discovery require explicit network opt-in and documented firewall/VLAN boundaries. **No default WAN exposure or UPnP router changes.**
- **Privacy and correctness:** never manufacture album counts, running states, output presence or playback success. Unsupported/stale/failed-provider states are visible and non-green. No background scanning of unrelated shares.

## Five basic-first delivery slices

| Pre-alpha slice | Initial deliverable | Acceptance evidence |
|---|---|---|
| **Alpha3-56 — Music Server foundation** | Alpha3-68 provides optional owner-confirmed OwnTone install/status/enable/disable/restart. Service stays stopped by default, runs as `owntone`, binds to `127.0.0.1:3689`, and suppresses DAAP/web/RSP announcements. | Still open: disposable Debian 13 install/reboot/stop/start/upgrade/uninstall, process privileges, no base Core regression or unapproved network access. |
| **Alpha3-57 — Music library** | Approved local/SMB folder picker, initial scan/rescan, indexed artists/albums/tracks and genuine progress. | Read-only directory permissions; tests for empty/missing/offline shares, Unicode filenames, duplicates, symlinks and large libraries; no source mutation. |
| **Alpha3-58 — iTunes/DAAP sharing** | Opt-in DAAP/Bonjour advertising, friendly library name, bounded client/access settings and discovery diagnostics. | Test supported iTunes/Apple Music desktop clients on actual supported OS versions; test advertised and unreachable states, VLAN firewall and permissions; document unsupported clients. |
| **Alpha3-59 — Nexus web player** | Library search/browse, artwork, real web playback, queue and basic playlists through approved API/media proxy. | Supported audio formats, seek/stop/next, media streaming isolation and response limits, HTTPS auth/roles/CSRF, browser and accessibility checks; no third-party admin API exposure. |
| **Alpha3-60 — speaker and DLNA support** | Supported OwnTone AirPlay/Chromecast output selection; optional separately managed Gerbera DLNA; output status. | Real playback on named receiver models, discovery failure/timeout handling, volume/output authorization, firewall review, service restart and rollback. |

## Later enhancements, not part of Alpha3-56–60 acceptance

Rich metadata editing with safe file backups; advanced library matching, podcasts, internet radio, audiobook chapters, video and offsite/mobile streaming are **future proposals**, not implied by the iTunes sharing goal. Any remote streaming proposal must be designed around authenticated access (prefer opt-in VPN) with explicit data and egress risks.

## QA and roadmap integration

- Keep Alpha3-53–55 allocated to backup management, independent restore verification and consolidated backup status. Music begins at Alpha3-56 and must not alter backup source/destination semantics.
- The B032 Docker/Compose lifecycle and B033 reviewed app catalogue gates remain intact. A native media service does not become a required Docker dependency.
- Prefer one fully working basic local library/DAAP path before broad protocol support. Never report "Online", "Connected" or "Playing" from hardcoded sample results.
- Record a code commit, package provenance, install/upgrade/removal verification, supported-client matrix and actual on-device playback proof for each implemented slice. Alpha3-68 has not passed disposable-VM install/reboot or media playback acceptance. Planning notes and mockups are not QA evidence.
- Keep manual-only CI and the existing Nexus build/check process. Do not produce Debian artifacts simply to change the roadmap.

## References

- [OwnTone project](https://github.com/owntone/owntone-server)
- [Gerbera project](https://github.com/gerbera/gerbera)
- [Nexus delivery roadmap](ROADMAP.md)
- [Nexus B001–B041 build plan](BUILD_BY_BUILD.md)
