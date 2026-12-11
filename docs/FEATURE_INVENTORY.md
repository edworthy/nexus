# Project: Nexus — Complete feature inventory

**Scope baseline:** 2 December 2026 · **Source of truth:** [Build-by-build execution plan](BUILD_BY_BUILD.md) · **Architecture:** [Master plan](PROJECT_PLAN.md)

> This is a product requirements register, **not** a list of completed features. It covers the currently requested feature set and intentional future enhancement ideas. Feature ownership/status must be updated with actual test evidence, not inferred from a demo screenshot.

## What actually exists today

| Asset | Verified state | Not yet proven |
|---|---|---|
| Debian 13.8 installer | GNOME/Calamares live-build source + Ubuntu 26.04 Docker builder; package tests | Full ISO successfully assembled, installed and booted on UEFI/BIOS |
| Nexus Recovery | Debian DEB and local-only read-only host metrics + safe sample iPXE HTTP menu | Bootloader/TFTP/PXE, ReaR rescue, Windows restore |
| Classic Glass | Standalone interactive HTML views for overview, backups, networking, storage, Guardian, recovery, apps and VMs | Connected production UI, authentication or live third-party adapters |
| Guardian and Suite formatter | Sample-inventory, dry-run Python replica planner; alpha3-76 adds a guided owner wizard for ext4/XFS formatting with separately reauthenticated approvals | Formatter remains unverified on disposable disks/VMs; no filesystem import, mount management, or independent verified replicas |
| GitHub | Documentation, issues and CI checks for early packages/planner | Proven product integration, signed APT releases, recovery tests |

## Status terminology

- **Built/verified:** runnable code and cited passing tests for the exact claim; full release still gated.
- **Prototype:** interactive UI with sample/illustrative data, not a backend service.
- **Dry run:** validated calculations on supplied inventory; no disk writes or replica verification.
- **Planned:** no working integrated feature exists yet.
- **Experimental:** a supported upstream capability may need a version-specific recovery test before Nexus can advertise it.

## Feature register (108 requirements)

### Platform and installation

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F001 | Debian 13.8/Trixie installation base | B001 | Core | ISO source exists; ISO not validated |
| F002 | ISO builder on Ubuntu 26.04 via Debian 13 container | B001 | Core | Builder available; end-to-end build unverified |
| F003 | UEFI and BIOS hybrid-ISO boot and Calamares | B001 | Core | Pending VM validation |
| F004 | GNOME desktop first-login welcome and launcher | B002 | Core | Welcome DEB exists; first-login not installed-VM verified |
| F005 | Headless/no-desktop installation path | B002 | Core | Headless ISO profile and console helper built; actual installation unverified |
| F006 | Modular Debian packages with safe service lifecycle | B003 | Core | Recovery 0.1.0-3 and other DEBs build/audit offline; install/upgrade VM tests pending |
| F007 | Installer and package upgrade/migration preservation | B003,B040 | Core | Conffile preservation and lifecycle helper tests pass; real apt migration/upgrade pending |
| F008 | Signed APT repository, checksums and release channels | B040 | Core | Planned |
| F009 | Install/restore Nexus configuration independently of data | B039 | Core | Planned |

### Core architecture, security and accounts

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F010 | Resolve core technology ADR (ASP.NET proposal vs existing Python recovery) | B004 | Core | ADR-005 accepted: Python standard-library Core; production auth and privilege boundaries planned |
| F011 | Versioned API, SQLite schema and systemd nexus-core | B004 | Core | Read-only v1 API, migration v1/v2 and DEB built/tested; installed-VM QA pending |
| F012 | Capability discovery for missing optional modules | B004 | Core | Static typed catalogue + fixed localhost Recovery probe implemented; integrated live adapters later |
| F013 | Privileged helper using narrow allowlisted actions | B005 | Core | Root-only allowlisted helper DEB and protocol tested; Debian VM integration pending |
| F014 | Immutable audit and dry-run/consent tokens | B005 | Core | Single-use plans and append-only hash audit implemented; true root-immutable external audit still outstanding |
| F015 | First-run local owner creation | B006 | Core | Root-console one-time HTTPS owner enrolment implemented; VM acceptance pending |
| F016 | Secure sessions, CSRF/rate limiting, roles and permissions | B006 | Core | 8-hour cookies, CSRF, throttle, owner/viewer roles and account events tested locally; no Helper broker |
| F017 | Local HTTPS/certificate onboarding | B006 | Core | Self-signed localhost TLS and pinned console setup CLI; production trust/renewal and VM tests pending |
| F018 | Optional strong second factor / passkeys feasibility | B039 | Enhancement | Design decision/test needed |
| F019 | Server API security and least-privilege test suite | B005,B041 | Core | 31 helper tests and 30 Core regressions pass locally; Debian VM security review pending |

### Glass Console and user experience

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F020 | React/TypeScript connected Classic Glass interface | B007 | Core | Real React source and local Auth/Core capability connection implemented; VM/browser validation pending |
| F021 | Responsive GNOME/browser/mobile layouts and dark/light | B007,B041 | Core | Responsive light/dark UI source built; real browser/accessibility QA pending |
| F022 | First-run onboarding and feature setup cards | B006,B007 | Core | B007 graphical login and server-console setup instructions exist; broader setup cards remain planned |
| F023 | True status with age/unknown/unsupported/error badges | B007,B008 | Core | Authenticated Core states and refresh time visible; B008 real host metrics still pending |
| F024 | Accessibility, contrast, keyboard/screen reader support | B007,B041 | Core | Focus, semantic labels, skip link, reduced motion provided; actual browser/contrast QA pending |
| F025 | Action approvals, non-destructive previews and audit history | B005,B007 | Core | Root-only plan/approval/audit protocol implemented; authenticated Glass integration B006/B007 pending |

### Host health, networking and observability

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F026 | CPU/RAM/uptime and network host telemetry | B008 | Core | Read-only Core/Auth live CPU/RAM/uptime and service metrics implemented; Debian VM QA pending |
| F027 | Device temperature, SMART and disk inventory | B010 | Core | Planned |
| F028 | Live RX/TX Mbps with correct byte deltas | B009 | Core | Real 10-second monotonic Linux NIC deltas and connected Glass cards, CI passed; iperf3 QA pending |
| F029 | Persistent 24h/7d historic network charts | B009 | Core | Private bounded SQLite 5m/1h buckets with 24h/7d visualisation, CI passed; real long-run QA pending |
| F030 | Per-interface rates, bridges and VLAN accounting | B009 | Core | Per-interface live status and physical-only aggregate excludes bridge/VLAN/virtual; WAN role unimplemented |
| F031 | Optional router/gateway flow exports and integrations | B036 | Optional | Requires compatible network device |
| F032 | Per-client traffic attribution and source/destination tables | B036 | Optional | Simulated prototype only |
| F033 | Privacy-aware DNS destination naming, without HTTPS URL claims | B036 | Optional | Planned |
| F034 | Health warnings, logs, alerts and diagnostic support bundle | B037 | Core | Planned |
| F035 | UPS/power-loss monitoring and safe shutdown | B037 | Optional | Planned |

### Users, shares and permissions

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F036 | Named user accounts and folder permission model | B006,B025 | Core | Planned |
| F037 | Samba SMB file sharing and client discovery | B011,B025 | Core | In progress; owner-confirmed console start/stop for a locally prepared share, plus isolated CLI provisioning. Account/ACL changes remain local; real-client acceptance pending |
| F038 | Share create/edit/remove with POSIX/Windows ACL tests | B025 | Core | Simulated prototype only |
| F039 | Folder quotas/capacity and safe ownership changes | B025 | Core | Planned |
| F040 | Separate backup target from ordinary pooled shares | B011 | Core | Planned |

### Backup and protection

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F041 | Official Debian UrBackup server package/install/update adapter | B012 | Core | Integration specification exists |
| F042 | Service readiness, authentication and safe configuration | B012 | Core | Planned |
| F043 | Windows 10/11 file backup and restore | B013,B016 | Core | Planned validation |
| F044 | Windows image backup, VSS and UEFI/GPT USB restore | B017 | Core | Planned validation |
| F045 | Debian/Ubuntu portable Linux clients | B014 | Core | Planned validation |
| F046 | Arch Linux portable client and AUR update-policy alternative | B014 | Core | Planned validation |
| F047 | Fedora portable client, Btrfs and SELinux checks | B014 | Core | Planned validation |
| F048 | macOS Intel/Apple Silicon native UrBackup PKG | B015 | Core | Planned validation |
| F049 | Optional macOS Samba Time Machine destination | B015 | Optional | Separate service from UrBackup |
| F050 | Schedules, retention, policies and per-client exclusions | B016 | Core | Planned |
| F051 | Backup repository space, error alerts and verification | B016 | Core | Planned |
| F052 | Browse/restore files with ownership/metadata tests | B016 | Core | Planned |
| F053 | Client enrolment, approval and version-aware updates | B013,B014,B015 | Core | Alpha3-73 adds root-pinned HTTPS update checks, SHA-256 and package-identity verification, and administrator-approved Linux Client installation; enrollment saves the update pin. Existing clients need one bootstrap install. VPN, live update, backup and restore acceptance remain open |

### Network and bare-metal recovery

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F054 | Optional self-hosted netboot.xyz and iPXE boot menu | B018 | Core | Local HTTP boot menu exists; no PXE bootstrap |
| F055 | BIOS/UEFI PXE assets and explicit DHCP wizard | B018 | Core | Planned; no router changes automatically |
| F056 | ReaR Linux OUTPUT=PXE and recovery of Debian/Ubuntu profiles | B019 | Core | Planned blank-disk proof |
| F057 | Windows UrBackup Restore Stick PXE proof of concept | B020 | Experimental | Not yet verified over iPXE |
| F058 | Windows USB restore fallback | B017,B021 | Core | Planned validation |
| F059 | Secure Boot/NIC/RAM/encryption recovery matrix | B021 | Core | Planned |
| F060 | Recovery disk identity, authorization and wipe confirmation | B019,B020,B021 | Core | Planned |
| F061 | Restore rehearsals with real boot success evidence | B021,B041 | Core | Planned |
| F062 | macOS native recovery, not generic PC iPXE | B015,B021 | Constraint | No macOS PXE claim |

### Drive Extender and base storage

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F063 | Mixed-capacity single namespace with mergerfs | B023 | Core | Implemented / unverified in alpha3-66: local mergerfs service command for existing persistent ext4/XFS mounts; no import or failure/reboot acceptance |
| F064 | Independent per-disk storage, UUID/WWN identity | B010,B023 | Core | Implemented / unverified in alpha3-66: local layout manifest records selected mounted volumes; automated UUID mount management remains open |
| F065 | New-write placement policy pfrd/mfs with test fixtures | B022 | Core | Planned |
| F066 | Add formatted mixed-size drives without reformatting others | B023 | Core | Partially implemented / unverified in alpha3-66: configure an already-mounted volume into a mergerfs pool without formatting; import, failure, unmount and reboot acceptance remain open |
| F067 | Explicit optional disk formatting with verified disk identity | B022 | Core | Alpha3-76 adds an owner-only wizard for one or more unmounted unique-ID disks, ext4/XFS, a root-only five-minute preflight plan and separate owner reauthentications plus a final stable-ID phrase; local TTY path remains. Formatting is destructive and unverified on disposable drives; mounting, import and ZFS remain open |
| F068 | Safely remove/evacuate disks using free-space validation | B024 | Core | Planned |
| F069 | Existing-file balance (not automatic new-write placement) | B024 | Core | Simulated in Glass prototype |
| F070 | Samba shares over the Drive Extender namespace | B025 | Core | Planned |
| F071 | Optional SnapRAID scheduled parity/scrub for static data | B030 | Optional | Not real-time, not a backup |
| F072 | Separate ZFS mirror/Btrfs RAID1 for live VM/backup databases | B031 | Optional | Planned distinct volume type |
| F073 | SMART/wear/temp capacity charts and disk failure state | B010,B029 | Core | Planned |

### Guardian folder-specific protection

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F074 | Per-folder requested 1x/2x/3x copies | B026 | Core | Interactive demo and dry-run planner exist |
| F075 | Read-only physical-device independent placement planning | B026 | Core | Python planner tested with sample inventory |
| F076 | Disk-loss and disk-add Survival Lab | B026 | Core | Prototype with simulated inventory |
| F077 | Verify physically separate copy locations and checksums | B028 | Core | Not implemented |
| F078 | Select duplication backend (Greyhole vs constrained Nexus worker) | B027 | Core | Design decision open |
| F079 | Transactional crash-safe replica creation/rename/delete handling | B028 | Core | Not implemented |
| F080 | Guardian degraded state and reviewed repair queue | B029 | Core | Planned |
| F081 | Predictive alerts based on SMART, capacity and history | B029,B037 | Enhancement | Planned; no unattended erasure |
| F082 | Optional family-heirloom/offsite protection insight | B038 | Enhancement | Planned |
| F083 | Keep per-share target, actual verified copies and independent backup separate | B026,B028,B038 | Core | Critical truthfulness gate |

### Applications and virtualisation

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F084 | Optional Docker Engine + Compose module | B032 | Optional | Implemented / unverified in alpha3-67: owner-mediated Debian 13 install and one constrained Compose sample; VM lifecycle acceptance pending |
| F085 | Curated Jellyfin/Home Assistant/Immich/Nextcloud catalogue | B033 | Optional | Simulated prototype |
| F086 | Application persistence, updates, logs and isolation | B033 | Optional | Planned |
| F087 | KVM/QEMU/libvirt VM inventory and lifecycle | B034 | Optional | Alpha3-75 adds owner-mediated Debian 13 amd64 host setup, read-only system guest inventory, start and graceful shutdown; real lifecycle acceptance remains open |
| F088 | Windows/Linux VM create/start/stop/console | B034 | Optional | Partial in alpha3-75: start or gracefully shut down existing system libvirt guests; guest creation, resource configuration and private console remain planned |
| F089 | VM snapshots, restore and backup workflow | B035 | Optional | Planned |
| F090 | Safe VNC/SPICE access and guest resource constraints | B034,B035 | Optional | Planned |

### Connectivity, maintenance and release

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F091 | Encrypted optional VPN-based remote management | B039 | Optional | No WAN exposure by default |
| F092 | Notifications for backup/disk/network/events | B037 | Core | Planned |
| F093 | Offsite backups, periodic test restores and 3-2-1 insight | B038 | Core | Planned |
| F094 | Nexus configuration export/recovery | B038 | Core | Planned |
| F095 | Storage-aware update/maintenance and service restart windows | B040 | Core | Planned |
| F096 | SBOM, licenses, security updates and vulnerability reporting | B040 | Core | Planned |
| F097 | Automated cross-platform release smoke and VM install matrix | B041 | Core | Current local unit CI only |
| F098 | Operator documentation, accessible UX and support diagnostics | B041 | Core | Planned |
| F099 | v1.0 stable release criteria and compatibility claims | B041 | Core | Planned |

### Optional Music Server slices (Alpha3-56–60)

These requirements track a native OwnTone-based Applications lane. Alpha3-68 implements only the first service foundation; the remaining slices are not implied by that package. Their target slices are not additional signed-off B-number release gates; B033 application acceptance and platform/security requirements remain applicable. See [Music Server design and QA](MUSIC_SERVER.md).

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F100 | Opt-in native OwnTone service lifecycle and honest health in Nexus | Alpha3-56 / B033 | Optional | Implemented / unverified in Suite alpha3-68: pinned Debian 13 package, owner-only install and lifecycle, non-root loopback service; playback and live VM acceptance remain open |
| F101 | Approved local/SMB music folder selection and read-only indexing | Alpha3-57 / B033 | Optional | Implemented / unverified in alpha3-69: owner-confirmed mounted-path configuration, read-only service bind, live counts and scan status; path, mount-order and media acceptance remain open |
| F102 | iTunes-compatible DAAP library advertisement via mDNS/Bonjour | Alpha3-58 / B033 | Optional | Implemented / unverified in alpha3-70: owner opt-in, one assigned private IPv4 listener, generated DAAP password, Avahi state and configured/unverified discovery status; actual client, VLAN, DHCP-change and playback tests remain open |
| F103 | Authenticated Nexus music browsing, artwork and browser playback | Alpha3-59 / B033 | Optional | Planned; restricted media proxy, no direct admin API |
| F104 | Playlist browsing and management without silent tag mutations | Alpha3-59 / B033 | Optional | Planned; metadata editing deferred |
| F105 | Supported AirPlay and Chromecast playback/output management | Alpha3-60 / B033 | Optional | Planned; receiver-specific compatibility testing |
| F106 | Optional separate Gerbera DLNA/UPnP serving | Alpha3-60 / B033 | Optional | Planned; default disabled; explicit LAN access |
| F107 | Least-privilege packaging, path/role/network controls and regression tests | Alpha3-56–60 / B033 | Core gate for optional feature | Alpha3-70 adds explicit private-IPv4 binding, separate random DAAP/admin passwords, localhost-only trust and a disabled websocket; unencrypted HTTP, Avahi advertisement, disposable VM and playback acceptance remain unverified |

### Operational status and updates

| ID | Feature | Target build(s) | Priority | Present state / boundary |
|---|---|---|---|---|
| F108 | Unified installed-component status and refresh | Alpha3-74 | Core | Implemented / unverified: live observations for Nexus, UrBackup, Docker/Compose, OwnTone, QEMU, libvirt/KVM and SMB; package update candidates and host package upgrades are not included |

## Invariants that every build must maintain

1. **Backups are not replicas, parity or snapshots.** Show these separately, including last restore test.
2. **A folder's requested 2x/3x policy is not verified redundancy** until independent physical disk placement, file integrity and repair tests prove it.
3. **A boot menu is not a bare-metal restore.** Only tested restore-and-reboot profiles can be called supported.
4. **UrBackup client availability does not guarantee all OS imaging.** The compatibility table remains specific to each OS, filesystem and encryption profile.
5. **Host NIC counters do not show all household clients.** Source/destination attribution needs a supported, configured gateway/flow source. HTTPS metadata does not expose complete URLs.
6. **No automatic disk formatting, DHCP changes, UPnP publication or WAN exposure.** Disks/clients/routers are changed only after explicit preflight and authorization.
7. **Core always works without optional GNOME, UrBackup, Docker, KVM, PXE or pool providers.** Missing modules display unavailable status, not an error-induced crash.
8. **Every build produces test evidence and an installable/upgradable artifact** as defined in [release quality gates](RELEASE_GATES.md).

## Features intentionally outside the v1.0 promise

- Kubernetes and high-availability clustering.
- Full native macOS PXE/image restoration via generic PC iPXE.
- Universal Linux disk imaging across every filesystem/boot/encryption combination.
- A new deduplication/filesystem engine or root-owned all-in-one web service.
- Cloud-required accounts or public-internet management enabled by default.
- Silent, unreviewed Guardian disk evacuation or deletion based solely on SMART predictions.

## Related specifications

[Backup clients](BACKUP_CLIENTS.md) · [UrBackup integration](URBACKUP_INTEGRATION.md) · [Network monitoring](NETWORK_MONITORING.md) · [PXE recovery](NETWORK_RECOVERY.md) · [Drive Extender](DRIVE_EXTENDER.md) · [Guardian](GUARDIAN_PROTECTION.md) · [Detailed build plan](BUILD_BY_BUILD.md)
