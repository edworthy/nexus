# Alpha3-70 — opt-in OwnTone DAAP/Bonjour sharing

Suite `0.1.0~alpha3-70` adds owner-confirmed DAAP and Bonjour sharing for the
approved OwnTone music folder. Sharing is disabled by default. The owner
selects one current private IPv4 address on the server and a client-facing
library name. Nexus rejects public, loopback, link-local and unassigned
addresses, then binds OwnTone to that exact address rather than a wildcard.

Enabling sharing requires an indexed library, a running managed OwnTone service
and an active Avahi daemon. The setup action reauthenticates the Nexus owner,
generates separate random DAAP and web-admin passwords, restricts the web
websocket port, and restarts OwnTone with DAAP mDNS enabled while keeping web
and RSP announcements suppressed. The DAAP password is shown to the owner for
compatible music clients. The separate admin password is stored in the
root-owned service state and protects the OwnTone web/API listener; Nexus does
not display it. Disabling sharing restores the loopback-only configuration.

OwnTone's DAAP, web interface and JSON API share TCP port 3689. Nexus makes no
firewall or router changes. The UI reports Avahi and the configured
advertisement, but does not claim a client discovered or reached it. Bonjour
discovery normally stays on one subnet. Routed/VLAN access requires explicit
TCP 3689 firewall permission; discovery across subnets needs an mDNS reflector.
The protocol uses unencrypted HTTP, so share only on a trusted LAN and never
port-forward or expose it through Cloudflare. Nexus playback, remote access,
Spotify setup/downloads and DRM removal are not added.

## Build and verification

- Web `0.1.0-53`, Auth `0.1.0-40`, Core `0.1.0-28`, Suite
  `0.1.0~alpha3-70`; Linux Client `0.1.0-9` is rebuilt and bundled.
- Web production build and Suite package archive/policy QA: passed.
- Suite package SHA-256: `b237de9caecc3abb7ffe121c7050ac9fcf4ebd23bb62ea9caf8e676b1ecbedb0`.
- Linux Client package SHA-256: `2d585bb2fa0af277b0cc4737fa904d48208b7d9beacfd9e65f0741d5a646d80c`.
- No install on a disposable Debian VM, cross-subnet DAAP client, mDNS client
  discovery, rollback, restart-after-DHCP-change, or actual music playback was
  performed. The release is not production-verified.
