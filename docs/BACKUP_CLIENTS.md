# Project: Nexus — Backup client compatibility matrix

**Status:** Alpha3-48 adds a source-implemented, operator-guided Linux file-backup path; no Linux client installation, backup or restore has yet been accepted on a real Nexus system. Remaining OS profiles are planned.

Nexus will enrol and monitor **Windows, macOS, Debian/Ubuntu, Arch Linux and Fedora** clients. Supporting a client agent is **not** equivalent to guaranteeing complete-disk imaging or bare-metal restoration. Each platform will have a tested capability profile. Optional netboot.xyz/iPXE recovery is a **boot transport**, not a new backup engine; see [Network Recovery](NETWORK_RECOVERY.md).

## Supported client families — proposed

| Platform | Official install path | File backups | Disk images / snapshots | Recovery and notes |
|---|---|---|---|---|
| Windows 10/11 and supported Server editions | UrBackup Windows EXE/MSI | UrBackup (verify) | UrBackup Windows volume images (test VSS/UEFI) | Windows recovery USB/blank disk test required |
| Debian / Ubuntu | Official UrBackup portable Linux binary `.sh`; Alpha3-48 gives manual setup guidance | **Linux file-only flow in source; real backup and restore unverified** | Depends on supported filesystem/snapshot method; no Linux image support asserted by Nexus | Manual different-folder file restore + SHA-256 test; ReaR/bare-metal profiles not validated |
| Arch Linux | **Preferred:** portable Linux binary `.sh`; **alternative:** AUR client | UrBackup (verify) | Investigate Btrfs, LVM, ext4 and encryption support | Test pacman/kernel/bootloader interactions; no blanket image or bare-metal guarantee |
| Fedora | **Preferred:** portable Linux binary `.sh` | UrBackup (verify) | Investigate Btrfs/LVM, SELinux constraints | Test SELinux, service permissions and dnf/kernel updates; no blanket bare-metal guarantee |
| macOS Intel / Apple Silicon | Official UrBackup macOS `.pkg` | UrBackup (verify Full Disk Access and APFS restrictions) | Upstream reports APFS root snapshot via `tmutil`, **not** independently verified as a complete restorable disk image | Restore individual files in Nexus; use separate Time Machine SMB target for Apple's supported recovery workflow |

### macOS important update

The UrBackup project [released macOS Client 2.5.29 on 2026-02-07](https://www.urbackup.org/2026/02/07/urbackup-client-2.5.29-macos.html), bringing macOS back into official client support. Its [2.5.29 changelog](https://www.urbackup.org/client_changelog.html) notes Intel/arm64 fat binaries, Full Disk Access handling and `tmutil` snapshot integration. This **does not establish universal macOS image restore**.

In addition to the UrBackup agent, Nexus will optionally provide a dedicated, quota-limited **Samba Time Machine** share (using `vfs_fruit` and `fruit:time machine = yes`) with discovery and setup instructions. This is a separate workflow, not data managed or deduplicated by UrBackup. Validate this against supported macOS releases and recovery flows.

Reference: [Samba vfs_fruit](https://www.samba.org/samba/docs/current/man-html/vfs_fruit.8.html).

### Arch Linux and Fedora

The [UrBackup download page](https://www.urbackup.org/download.html#linux_all_binary) lists a portable Linux installer and Arch AUR alternatives. **Only the portable Linux binary is declared upstream to support UrBackup-server-driven client auto-updates.**

- **Arch:** recommend the portable binary if automatic client updates through Nexus/UrBackup are desired. If user opts for an AUR package, show `pacman`/AUR-managed updates and do **not** enable two competing update mechanisms.
- **Fedora:** recommend portable Linux installer, with supported snapshot selection; verify its systemd integration and SELinux contexts. Do not claim a Fedora-native RPM exists without verifying its source and maintenance.
- For both: detect Btrfs/ext4/LVM/LUKS and kernel differences. File backups can operate without full image support; never silently claim that entire-system recovery works.

## Alpha3-49 easy Linux first-run update

The Linux screen now provides a small quick-setup view, copy-once
local privileged command for fixed safe folder presets, LAN/VLAN
discovery assistance and a single checkbox for the first file-backup
start. It **does not automatically install a client**, find an
unreachable server, validate scheduled server configuration, or
certify a recovered file. See
[Alpha3-49 scope and QA](ALPHA3_49_LINUX_EASY_SETUP.md).

## Alpha3-48 Linux basic-first implementation

The implemented **Computer Backups → Linux backups** mode guides a
manual installation of the official UrBackup Linux CLI client, selection
of a small disposable backup directory, and a user-confirmed full
**file** backup through the same protected Nexus Auth start endpoint
used for Windows. This path reuses per-client progress, recent history,
privacy-filtered job warnings and browser-local SHA-256 restore comparison.
It is not the future automatic **Add computer** enrolment wizard below.

Linux OS classification is explicitly operator-supplied, **not**
attested by UrBackup's filtered client list. Client installation,
permissions, filesystem snapshots, image backup and bare-metal recovery
are not automatically configured. Read
[Alpha3-48 Linux workflow](ALPHA3_48_LINUX_FILE_BACKUP.md).

## Client onboarding UI

Nexus Glass Console → **Computers & Backup → Add computer**:
1. Select **Windows / macOS / Debian & Ubuntu / Arch Linux / Fedora / Other Linux**.
2. Show architecture, distro/version, backup type support (verified / experimental / unsupported), and prerequisites.
3. Offer official, version-pinned, integrity-checked installer; explicit local installation and permission steps.
4. For macOS, guide the user through granting Full Disk Access and offer a separate Time Machine destination setup.
5. For Linux, explain snapshot configuration and filesystem constraints; select a tested profile or file-only fallback.
6. Enrol/approve the client; report connection state, recent backup, backup scope, client version, updater method and last verified restore.

## Compatibility acceptance tests

Each platform's **file-backup support** needs an end-to-end backup and file restore with metadata/permission checks:

- [ ] Windows 11 (file + image, UEFI/GPT restore; PXE path experimental until current UrBackup Restore Stick works over network).
- [ ] Debian 13 GNOME and headless client (ReaR `OUTPUT=PXE` rescue network boot and successful blank-disk restore on tested profile).
- [ ] Ubuntu LTS client.
- [ ] Arch Linux up-to-date client (Btrfs and ext4 fixtures; check bootloader + package update interactions).
- [ ] Fedora recent stable client (default Btrfs; SELinux enforcing).
- [ ] macOS Intel x86_64 (UrBackup native client, Full Disk Access and file restore).
- [ ] macOS Apple Silicon arm64 (same, plus APFS snapshot behavior).
- [ ] Dedicated SMB Time Machine backup and restore tested for supported macOS builds.
- [ ] Portable Linux client's server-side update tested on Debian/Ubuntu, Arch and Fedora disposable clients.
- [ ] Incompatible installer/snapshot configurations show warnings, never green protection claims.

## UI health terminology

- **Connected:** agent recently checked in.
- **Backed up:** last successful backup completed within policy.
- **Recovery tested:** documented restore verification completed.
- **At risk:** failed backup, stale backup, insufficient space or unverified intended recovery capability.

Do not label a machine **fully protected** solely because its agent is online or a single file backup succeeds.

## References

- [UrBackup downloads: Windows, Linux portable, macOS, Arch](https://www.urbackup.org/download.html)
- [UrBackup client support statement](https://www.urbackup.org/system_support.html)
- [UrBackup 2.5.29 release notes](https://www.urbackup.org/client_changelog.html)
- [Samba Time Machine shares](https://www.samba.org/samba/docs/current/man-html/vfs_fruit.8.html)

## Network-recovery transport status (planned)

- **Debian/Ubuntu:** ReaR-generated PXE rescue images, validated first for wired x86_64 UEFI with ext4/LVM profiles.
- **Windows:** UrBackup restore media via netboot.xyz/iPXE under investigation; USB recovery remains the baseline until end-to-end PXE works.
- **Arch/Fedora:** filesystem-specific rescue and restore testing required before exposing a live PXE menu entry.
- **macOS:** use Time Machine / supported Apple recovery methods, **not** generic PC iPXE bare-metal recovery.
- **All platforms:** require explicit local disk selection and erasure warning; a booted menu does not prove a backup is recoverable.

See [NETWORK_RECOVERY.md](NETWORK_RECOVERY.md).
