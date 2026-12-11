# Alpha3-68 — OwnTone service foundation

**Status:** Implemented / unverified. This is the first Native Music Server slice under B033. It does not complete the B033 application catalogue or the OwnTone playback acceptance gates.

## What changed

- Applications now reports OwnTone's observed package, systemd and local API state.
- An owner can install the optional OwnTone package, enable/start it, restart it, or stop/disable it. Every operation requires owner password reauthentication and an exact confirmation phrase through the local setup broker.
- The installer supports Debian 13 (Trixie) on amd64 and arm64. It fetches the OwnTone project's pinned `dpkg_rev15` package, checks SHA-256 and package identity, then installs through APT with no removals, upgrades or recommended packages.
- APT may still install required dependencies. The upstream package depends on `avahi-daemon`; the console warns before install. OwnTone remains disabled until the owner enables it.
- Nexus supplies a loopback-only config at `127.0.0.1:3689`, runs the service as the dedicated `owntone` account, mounts its empty placeholder library directory read-only inside the service, disables DAAP/web/RSP mDNS announcements, and keeps a disabled marker until the owner starts the service. On Nexus package removal, an enabled managed service is stopped and disabled; its package, config and state are retained.
- The suite source advances to `alpha3-68` (Core `0.1.0-28`, Auth `0.1.0-38`, Web `0.1.0-51`). Linux Client remains `0.1.0-9` and is rebuilt and bundled with this Suite release.

## Deliberate limits

This slice does not select music folders, index or browse a library, share a DAAP library, or provide a Nexus player. It does not configure Spotify. OwnTone documents Spotify Premium streaming integration; it does not provide downloadable local Spotify tracks. Nexus will not download Spotify music or remove DRM. See the [official OwnTone Spotify notes](https://owntone.github.io/owntone-server/integrations/spotify/) and [Nexus Music Server plan](MUSIC_SERVER.md).

## Verification boundary

The web production build, component package builds, client package audit, Suite package assembly and Suite archive policy audit are run for this release. These are build and archive checks only. No automated feature tests, Debian 13 install, service lifecycle, LAN scan, client playback or disposable-VM acceptance is performed here. Treat OwnTone and the overall Suite as unverified and not production-ready.
