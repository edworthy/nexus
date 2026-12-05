# Project: Nexus — Master development plan

**Status:** Pre-alpha, 2 December 2026. **Product:** Debian-based home server delivered as modular Debian packages, with a Debian 13.8 GNOME/Calamares live installation ISO builder; Nexus remains on Debian, not a fork.

## Definitive feature and build tracking

This master architecture document describes **what** Nexus will do. The granular implementation order, dependencies and acceptance evidence are maintained in [Build-by-build plan B001–B041](BUILD_BY_BUILD.md), while the [99-feature inventory](FEATURE_INVENTORY.md) and [release quality gates](RELEASE_GATES.md) define coverage. [planning/builds.json](../planning/builds.json) is the machine-readable execution tracker; [master issue #16](https://github.com/edworthy/nexus/issues/16) records release-train progress.

**Immediate critical path:** B001 (ISO build/VM boot) → B002/B003 (profiles/packages) → B004/B005/B006 (core/helper/auth) → B007–B010 (UI/telemetry/safe inventory) → B011 (safe backup repository) → B012 (UrBackup). This is a dependency-driven order; feature labels 0.2/0.3/0.4 are still the planned release trains, not a mandate to delay basic read-only storage until 0.4.

## 1. North star

Recreate the best of the original Windows Home Server (WHS): unattended computer backups, straightforward full-system recovery, shared folders, helpful health notifications and administration understandable to non-specialists. Add Linux, Docker, modern filesystems and KVM guests. Provide one coherent, polished Glass Console, not a collection of unrelated web dashboards.

### Users and jobs
- **Household administrator:** can add Windows, macOS, Debian/Ubuntu, Arch Linux and Fedora computers, see backup freshness, recover files or supported system profiles, and identify failed disks.
- **Enthusiast:** can add disks/shares, install container apps, run an optional Windows VM, review logs and troubleshoot.
- **Headless user:** manages the same system from a browser without GNOME.

### Key principles
1. **Recovery before features:** a successful restore is the product's most important proof.
2. **Local-first and least privilege:** no internet account or automatic port forwarding; web app must not run as root.
3. **Existing, supported engines:** integrate, do not rewrite storage, backup, Docker or virtualization subsystems.
4. **Honest platform support:** differentiate Windows image backups, Linux file backups, snapshot-dependent Linux imaging and ReaR recovery.
5. **Preserve Debian:** no unprompted partitioning, network rewrites or APT repository replacement.
6. **Modularity:** base packages have minimal dependencies; install optional capabilities only when requested.
7. **Observability:** show actual values, age of readings, failures and diagnostics; never report a simulated healthy state as real.

## 2. Baseline decisions

| Area | Initial approach | Qualification |
|---|---|---|
| OS | Debian 13.8 Trixie initial ISO baseline; GNOME optional outside the installer | Headless Debian installations supported by DEB path |
| Packaging | Modular Debian DEBs and a new live-build/Calamares GNOME ISO composition project | Initial ISO stages `nexus-recovery` and `nexus-welcome`; signed APT repo later |
| Backend | **Python 3 standard-library Nexus Core** (B004) with separate future privileged helper | Read-only, loopback-only v1 API and SQLite migrations now built; B005/B006 required before management writes or remote access |
| Frontend | React/TypeScript Glass Console | Accessibility, keyboard navigation, mobile layouts |
| Local state | SQLite for configuration and inventory | Never store raw backup payloads here |
| Backups | UrBackup for supported clients | Windows images and Linux capability matrix needed |
| Linux recovery | Relax-and-Recover (ReaR), including PXE outputs for verified profiles | Only validated test profiles advertised |
| Network recovery | Optional netboot.xyz + iPXE custom menu with TFTP/HTTP LAN boot | No automatic DHCP change; wired Ethernet; Windows PXE experimental until tested |
| VM backup | libvirt/QEMU integration first | PBS is an optional future integration, not a native guaranteed libvirt drop-in |
| Fileshares | Samba | ACL/access controls explicitly tested |
| Storage | **Nexus Drive Extender:** mixed-disk mergerfs JBOD pooling, new-write placement and separate guarded rebalance; optional SnapRAID, duplication backend review, separate ZFS protected storage | File copies, scheduled parity and independent backup must be clearly differentiated |
| Docker | optional Docker Engine + Compose plugin | Isolate privileged Docker socket from frontend |
| VMs | optional KVM/QEMU via libvirt | Check virtualization support before enabling |

## 3. MVP — Nexus 0.1 Genesis

**Scope:** Install on a clean Debian 13 GNOME or headless host, start a protected system service, open the Glass Console in a browser, complete first-run owner enrolment, and show honest real-time system inventory.

### Deliverables
- Repository conventions, CI and reproducible build instructions.
- [Initial Debian 13.8 Installer](../installer/README.md): live-build + Calamares alpha, staging recovery/welcome packages; real ISO/VM boot validation is pending.
- `nexus-core` service with systemd unit, structured logs, health endpoint and minimal API.
- `nexus-web` bundled assets with responsive Classic Glass UI; dark/light modes.
- Authentication and initial admin provisioning, secure sessions, TLS strategy, CSRF and brute-force throttling.
- Read-only CPU, memory, uptime, OS, IP/interfaces and filesystem usage endpoints.
- Optional `nexus-desktop` GNOME launcher to open local UI; must not be required by server.
- Initial `.deb` packages with correct dependencies, upgrade/uninstall behaviour and no automatic disk modifications.
- Explicit unsupported/disabled status for incomplete backup/storage/Docker/VM screens.

### Definition of done
- Fresh Debian VM install and upgrade tests pass; service survives reboot.
- Headless installation passes; GNOME launcher passes in a GNOME environment.
- Unauthenticated calls to protected API fail; any elevated action requires explicit authorization.
- UI values originate from the host with timestamps and error states, not hardcoded samples.
- Package upgrade preserves configuration and access; clean removal doesn't delete unrelated user data.
- Technical docs, logs and a repeatable installation guide exist.

## 4. Backup MVP — Nexus 0.2 Protection

### Features
- Install or detect UrBackup server with a version-aware adapter and documented support boundaries.
- Enrol Windows, macOS, Debian/Ubuntu, Arch Linux and Fedora clients, with OS-specific installers, snapshot capability reporting, update mechanisms and live backup status.
- On macOS, integrate the official UrBackup client plus an optional separate Samba Time Machine destination; validate both Intel and Apple Silicon.
- On Arch Linux and Fedora, prefer the upstream portable Linux client for UrBackup-managed updates; document AUR alternative on Arch and Fedora SELinux/Btrfs constraints.
- Maintain [the backup client matrix](BACKUP_CLIENTS.md) with file, image, recovery and test-status distinctions.
- Configure file backup schedules and retention with safe defaults.
- Browse/restore files with test fixtures and verify ownership/permissions.
- Secure client registration and approval flow; no blind network trust.
- Storage quota/space-pressure alerts and immutable/offsite strategy design.

### Done when
- Windows 11 file + image backup and file backup/restore for Debian/Ubuntu, Arch, Fedora and macOS (Intel and Apple Silicon) are reproduced end to end, with capability limitations documented.
- A macOS Time Machine destination is validated separately; no universal macOS bare-metal guarantee.
- Failure to reach clients, missing disks and full repository produce actionable warnings.
- Backup age and last success shown accurately across time zones and restarts.
- Source/tool license audit completed and written down.

## 5. Recovery — Nexus 0.3

- Provide optional `nexus-recovery` feature package with **netboot.xyz + iPXE** boot menus and a Glass Console network-recovery wizard.
- Keep the existing router's DHCP authoritative; configure boot filename/next-server with explicit admin consent. Optional proxyDHCP is advanced and isolated.
- Publish Linux ReaR `OUTPUT=PXE` rescue assets and validated client-specific recovery profiles; Debian/Ubuntu first.
- Investigate version-specific UrBackup Restore Stick network boot for Windows but keep experimental until BIOS/UEFI/driver/image restore has passed.
- Provide Secure Boot compatibility status, Ethernet requirement, tamper-resistant images, and no embedded recovery secrets.
- Test Windows recovery media with blank target disk, UEFI/GPT and a supported Windows image profile.
- Generate and test ReaR-based Linux recovery on documented Debian and Ubuntu ext4/LVM/UEFI profiles first.
- Expand supported matrix to other filesystems/encryption only with completed restore evidence.
- Document encryption keys and recovery secret handling; do not store plaintext keys.
- Offer restore rehearsals and checksum/integrity reporting.
- Keep an independently accessible/off-site copy to address server failure.

**Gate:** no broad bare-metal recovery claim until a complete restore-and-boot test passes for the claimed configuration.

## 6. Storage — Nexus 0.4 / Drive Extender

**Key requirement:** WHS-inspired Drive Extender with a **single expandable mixed-capacity storage pool**, Samba shares, reliable drive add/remove, safe automatic **new-file placement**, optional scheduled **existing-file balancing**, and separately verified **per-share duplication**.

- **Phase A — inventory:** physical disks, stable IDs, SMART/temperature/health, mount points, share discovery and ACLs. Show simulated UI first; never modify disks merely by discovering them.
- **Phase B — mergerfs pool:** user-approved member add, mounted independent filesystems, single pool path (e.g. `/srv/nexus/storage`), safe initial file-placement policies `pfrd` or `mfs` selected after tests, Samba sharing. Keep system disk out of pool.
- **Phase C — rebalance and evacuation:** `mergerfs.balance` or controlled `rsync` with dry run, checksums, interruption/resume and capacity verification. Adding a disk **does not** itself redistribute old files. Remove wizard must evacuate files before detaching disk.
- **Phase D — protection:** investigate dedicated Greyhole Samba share duplication **versus** a validated Nexus multi-copy service. A command such as `mergerfs.dup` provides batch copies, not a continuously enforced per-share replication guarantee. Do not advertise 1x/2x/3x as healthy until proven across distinct physical disks.
- **Phase E — optional SnapRAID:** scheduled parity for relatively static media/archive files, with parity disks at least as large as the largest protected data disk; never conflate with real-time RAID or backup. Keep active VM/DB and frequently changing backup repositories on appropriately protected independent volumes such as ZFS mirror/Btrfs RAID1.
- **Phase F — alternative ZFS:** protected storage and lifecycle management for users who prefer live redundancy to flexible independent-disk pooling; not automatically composed with the same mergerfs pool.
- Pool resilience, per-share duplication, disk failure recovery and independent off-server backups are **different** guarantees. Never allow storage operations during unattended installer setup; present disk serial/UUID and explicit destructive-action consent.

See [Nexus Drive Extender architecture](DRIVE_EXTENDER.md) for data model, UI, release gates and failure tests.

## 7. Apps — Nexus 0.5

- Optional Docker Engine + Compose, version-pinned app templates, resource graphs and safe persistent volumes.
- Curated catalogue begins with Jellyfin, Home Assistant, Immich and Nextcloud after licensing/upgrade testing.
- Container privilege/network/volume access is clearly disclosed before deployment.
- Docker API access only through authenticated, constrained backend operations; protect root-equivalent socket.

## 8. Virtualisation — Nexus 0.6

- Detect CPU KVM support; libvirt/QEMU status and VM inventory.
- Create/start/stop/console of Windows and Linux guests with explicit storage/network choices.
- VM backup/recovery design and test matrix; optional PBS investigation only after verified compatibility with chosen workflow.
- Avoid accidentally exposing SPICE/VNC consoles.

## 9. Connected + stable — Nexus 0.7 to 1.0

- Secure remote access with opt-in VPN, no default WAN port-forwarding.
- Notifications, UPS monitoring, verified offsite backup copies and tested restore workflow.
- Signed APT channel, release/version policy, migrations, rollback documentation, SBOM and vulnerability management.
- Accessibility and security audit, clean install and upgrade paths, hardware matrix and a complete administrator guide.

## 10. Suggested project layout

```
apps/web/                  # React Glass Console
services/nexus-core/       # unprivileged server/API
services/nexus-helper/     # restricted privileged operations
integrations/urbackup/
integrations/storage/
integrations/docker/
integrations/libvirt/
packaging/debian/
docs/
tests/{unit,integration,restore,e2e}/
.github/workflows/
```

Directory names are **proposed**, not existing code.

## 11. Engineering workstreams

| Workstream | First deliverable | Quality gate |
|---|---|---|
| Platform | Bootable Debian service + DEB | Install, reboot, upgrade, uninstall |
| UX | Glass Console + setup wizard | Responsive, accessible, keyboard usable |
| Security | Auth + privilege boundary | Security review, negative tests |
| Monitoring | Real hardware API | No simulated production status |
| Backups | UrBackup + macOS Time Machine adapter | Windows, macOS, Debian/Ubuntu, Arch and Fedora file restores |
| Recovery | netboot.xyz/iPXE network boot + ReaR and UrBackup rescue integration | Verified network boot and blank-disk restore |
| Storage | Inventory, SMART, Samba | Non-destructive defaults |
| Applications | Docker integration | Container isolation and upgrades |
| Virtualisation | libvirt adapter | Successful create/stop/recover |
| Delivery | CI, signed packages later | Reproducible artifacts |

## 12. Major risks and mitigations

| Risk | Mitigation |
|---|---|
| Silent data loss from storage operations | All writes opt-in; dry-run/preflight and device identity checks; integration tests |
| Misleading backup confidence | Display last verified success, age, limitations and restore rehearsal |
| Root compromise through web/daemon | Unprivileged API, narrowly-scoped helper, audited actions, no direct arbitrary shell |
| Unsupported Linux snapshots | Support matrix; ReaR alternatives; never generalize tested configurations |
| Third-party API changes | Version-aware adapters and pinned integration tests |
| Incompatible dependency licensing | Review licenses and redistribution before packaging |
| Resource contention on small servers | Optional feature packages, quotas and observability |
| Upgrades break server | State migrations, rollback plans, unattended install/upgrade testing |

## 13. Immediate implementation order — basic slices first

The formal next release gate remains B001. To get useful feedback sooner, implement one small, end-to-end function per area before expanding each area into all options and platforms. The [delivery roadmap](ROADMAP.md) defines the basic-first passes; the [B001–B041 plan](BUILD_BY_BUILD.md) keeps the dependencies and acceptance gates.

1. **B001:** Produce a real Debian 13.8 installation ISO using Ubuntu 26.04 Docker builder; prove UEFI + BIOS install/reboot.
2. **B002:** Validate GNOME first-login and headless installation profiles.
3. **B003:** Implement upgradeable, safe Debian packaging and preserve configuration.
4. **B004:** Decide Core runtime/adapter boundary and deliver versioned core API.
5. **B005–B006:** Narrow privileged helper, owner authentication, HTTPS and audited consent.
6. **B007–B010:** Connect Glass UI to actual hardware/network telemetry, including read-only disk inventory.
7. **B011–B013:** Deliver safe backup-target review and one Windows backup/file-restore path.
8. **B017:** Prove the first Windows USB image restore after B013; do not wait for B014/B015 breadth or B016 scheduling/retention detail.
9. **B022–B023:** In a separate disposable-storage lane, prove the basic mixed-size pool and explicit add-drive path once B005/B010 pass.
10. **Detail pass:** Expand clients, retention, recovery, pool lifecycle, apps, VMs and connected operations without relaxing each original acceptance gate.

No build is **Done** until its specific acceptance gate passes; existing prototypes are partial assets rather than signed-off builds.

## 14. Success measures

- **Genesis:** install, reboot, update, authenticate, display real status, and uninstall safely in test VMs.
- **Protection:** fresh backup and file restoration of at least one Windows and one supported Linux client.
- **Recovery:** blank disk restores successfully boot for each advertised platform profile.
- **Stable:** reproducible release and recovery tests across the supported hardware/OS matrix.

No calendar dates or estimates are promises until a baseline implementation exists.
