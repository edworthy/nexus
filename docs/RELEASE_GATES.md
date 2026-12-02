# Project: Nexus — Quality gates, release discipline and definition of Done

**Applies to every B001–B041 increment** · [Build sequence](BUILD_BY_BUILD.md) · [Feature requirements](FEATURE_INVENTORY.md)

## Mandatory build evidence

A build is Done only after its source commit, CI link, log or reproducible report, package/ISO details (where applicable), manual test notes and issue completion are recorded. A working HTML preview or successful unit suite alone is **Implemented / unverified**, not release qualification.

| Gate | Required tests and evidence | Blocks |
|---|---|---|
| R0 — Build inputs | Source pinned, dependencies, licenses, version/manifest and checksums recorded | Every build |
| R1 — Install and lifecycle | Fresh install, unattended package action, reboot, upgrade and safe uninstall on Debian 13 | 0.1 and all packages |
| R2 — Security | API negative tests, least privilege, protected credentials, CSRF/rate limits, local TLS, audit trail | Authenticated functions and privileged helper |
| R3 — UI quality | Accurate service state, disabled capability status, keyboard access, high contrast, responsive screens | Connected Glass Console |
| R4 — Backup truth | Actual file backup and **file restore**, metadata/permissions checked, retention and corrupt/full repository errors | Every supported client OS |
| R5 — Bare-metal recovery | Blank-disk restore, boot OS and verify data using published recovery/profile matrix | Any image/recovery claim |
| R6 — Storage data safety | Disposable drives, stable physical ID, checksum-verified copy/move, crash/reboot tests, no unrelated disk changes | Every drive/replica write path |
| R7 — Guardian redundancy | Replicas on **distinct physical disks**, verified content and metadata, disk-failure recovery and repair state | 2x/3x protected badges |
| R8 — Network and remote | Correct host counters, opt-in gateway telemetry, privacy controls and VPN-only remote access | Network attribution / connected features |
| R9 — Release | Signed packages, SBOM/license checks, migration/rollback instructions, complete docs and compatibility table | v1.0 stable |

## Supported test environments

| Domain | Baseline matrix | Additional scenarios |
|---|---|---|
| Build host | Ubuntu 26.04 with Debian 13 container; Debian 13 native | Airgapped/failed DNS, disk-full, interrupted build |
| ISO installer | x86_64 UEFI/OVMF and BIOS/SeaBIOS on disposable qcow2 | Calamares partition controls, live boot, system reboot, Secure Boot where supported |
| Runtime | Debian 13 GNOME and headless | Upgrade to latest supported Debian 13 maintenance updates, non-root services |
| Backup clients | Windows 11, Debian 13, Ubuntu LTS, Arch, Fedora, macOS Intel and Apple Silicon | Btrfs/ext4/LVM/APFS, SELinux, VSS, sleep/disconnect, encrypted-disk boundaries |
| Storage | 4+8+12 GiB loopback/virtual disks, with optional added 8 GiB, one disk missing | Full disk, reordering, SMART warning, two partitions one disk, xattrs, ACL, Unicode, interrupted copy |
| Network recovery | BIOS and UEFI wired PXE in isolated VLAN/VM | Router DHCP coexistence, UEFI/Secure Boot capability, unreachable server, USB fallback |
| Apps and VMs | Docker Compose, Jellyfin/Home Assistant/Immich/Nextcloud, Linux+Windows libvirt guests | Data-volume backup/restore, console isolation, low RAM and missing modules |
| UI | Firefox and Chromium desktop; narrow/mobile; keyboard and screen readers | Dark/light, focus, color contrast, error/unknown states |

## Claim taxonomy (mandatory in UI and docs)

- **Installed** means package/service exists; not healthy by itself.
- **Connected** means successful authenticated contact, not current backup or verified recovery.
- **Backed up** means the configured backup job finished successfully in its freshness window.
- **Restored** means a test restore produced expected content and metadata.
- **Bare-metal validated** means target disk was rebuilt and the OS rebooted successfully on that exact profile.
- **Pooled** means one logical namespace; not redundant by itself.
- **Copy policy** means a desired 1x/2x/3x state; only a fully checked replica manifest can show **Verified**.
- **SnapRAID parity current** means the last scheduled parity was up to date; not continuous protection or offsite backup.
- **Web destinations** are an attributed endpoint/IP/domain if supported by the collector; no complete HTTPS URL claim.
- **Demo** and **Dry run** must remain visibly labelled and cannot be counted in production health figures.

## Build artefact contract

- Commits/PR tagged with B-number and issue reference; one controlled scope per build.
- CI reports unit, integration and targeted VM/security tests; attach raw outputs and minimized reproducible fixtures.
- Installer/DEB versions and hashes; no blindly downloaded privileged scripts; package install preserves unrelated state.
- Updated feature status and build manifest with evidence and next-unblocked build.
- Changelog and update/rollback notes in repository; user docs identify currently unsupported OS/profile combinations.
- For failed QA, build stays **implemented_unverified** or **blocked**, not done.

## Release-train exit criteria

| Train | Gate |
|---|---|
| 0.1 Genesis | Real Debian ISO + GNOME/headless install, secure owner login, actual host telemetry, safe package lifecycle and basic backup destination |
| 0.2 Protection | File backups+restores proven across advertised clients, plus Windows image blank-disk USB restore before image confidence claim |
| 0.3 Recovery | ReaR Linux network rescue boot and tested restore; Windows PXE only where version-specific proof exists; USB fallback otherwise |
| 0.4 Drive Extender | Mixed-disk pool, add/remove/rebalance verified; folder 2x/3x only if replica-copy engine survives disk loss and restarts |
| 0.5 Applications | Reviewed Docker applications install/update/restore persistent data with permissions tests |
| 0.6 Virtualisation | Windows/Linux guests lifecycle plus recovery tested; no default public console |
| 0.7 Connected | Optional LAN flow attribution and VPN access; offsite copy and alert drill evidence |
| 1.0 Stable | R0–R9 passed where applicable; no unsupported claims; long-run install/upgrade/restoration matrix and release security review |

## Scope exclusions and approvals

Unapproved write to disks, automatic network DHCP changes, silent UPnP/public WAN exposure, default passwords, unchecked third-party images, encryption-key URLs, unverified data replication and hidden background restore/format are disallowed. Early safe prototypes and planners remain valuable but do not satisfy production-data release gates.
