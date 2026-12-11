# Alpha3-69 — OwnTone music library

Suite `0.1.0~alpha3-69` adds one owner-confirmed folder to the optional
OwnTone service. The source folder must already be mounted on the Nexus server
under `/srv`, `/mnt` or `/media`, use ext4, XFS, Btrfs, ZFS, mergerfs, SMB/CIFS
or NFS, and be readable and searchable by the `owntone` service account.
Nexus does not change its ownership or permissions.

The setup broker reauthenticates the owner and validates the exact path,
filesystem, mount unit and service-user access. Symlink components are
rejected. The OwnTone systemd namespace receives the selected directory through
a recursive read-only `BindReadOnlyPaths=` bind and waits for the selected mount with
`RequiresMountsFor=`. A mergerfs source also orders against and binds to the
Nexus storage-pool service. If OwnTone is enabled, changing the folder restarts
it to begin scanning; a failed start attempts to restore the previous config.
If OwnTone is disabled, Nexus saves the selection for the next start.

Applications reports the provider's current track, artist and album counts,
scan-in-progress flag and last update time. Owners can request a rescan. These
values come from OwnTone's local API; Nexus does not proxy its admin API to the
network. The listener remains on `127.0.0.1:3689`, and DAAP/mDNS, the Nexus
player and Spotify setup are not enabled in this increment.

## Build and verification

- Web `0.1.0-52`, Auth `0.1.0-39`, Core `0.1.0-28`, Suite
  `0.1.0~alpha3-69`; Linux Client `0.1.0-9` is rebuilt and bundled.
- Web TypeScript production build completed. Python syntax and planning JSON
  checks completed. The Suite archive integrity/policy audit and both package
  identity/checksum checks passed.
- Suite SHA-256: `977abb260692cd10e230a110f2a5048a4fca98b71b4034998a702f3ed45bce09`.
- Linux Client SHA-256: `2d585bb2fa0af277b0cc4737fa904d48208b7d9beacfd9e65f0741d5a646d80c`.
- The QA report records `archive_only_requires_apt_and_real_system_testing`
  and `ready_for_production: false`. No APT installation, real mount,
  OwnTone index, service lifecycle or disposable-VM acceptance was performed.

This adds indexing of one local library folder only. Nexus does not provide
Spotify file downloads or DRM removal.
