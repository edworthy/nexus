# UrBackup integration — simple installation and managed updates

**Project: Nexus | Design note | 2026-12-02 | Planned, not implemented**

## Source distinction

The requested [UrBackup Linux portable binary download](https://www.urbackup.org/download.html#linux_all_binary) is the **Linux CLIENT** installer, not the server. The vendor explicitly states this particular client can be automatically updated by an UrBackup server.

- **Server on Nexus host:** use upstream **Debian 13 (Trixie) `urbackup-server` .deb**, not a custom source build by default.
- **Linux backup endpoints:** use upstream **portable Linux binary `.sh` installer**, preserving its server-delivered auto-update capability.
- **Windows endpoints:** use official UrBackup MSI or EXE installers; use supported server-managed updates.
- **macOS endpoints:** use the upstream UrBackup macOS PKG (2.5.29 restored support in February 2026), tested on Intel/Apple Silicon; guide users through Full Disk Access. Additionally offer a **separate** Samba Time Machine share (not part of UrBackup).
- **Arch Linux endpoints:** use the portable Linux binary if UrBackup-managed updates are desired; optional AUR-managed packages must not simultaneously use the portable auto-updater.
- **Fedora endpoints:** prefer the portable Linux binary; test Btrfs defaults, systemd and SELinux enforcement. Do not presume image/bare-metal support.
- Do not repackage the portable Linux client as a normal Debian-managed software payload: it has its own updater and we must not have two package managers rewriting its executable.
- Do not install the **client** on the Nexus server merely to host backups; the server and client are separate products.

### Upstream baseline (checked 2026-12-02)

| Component | Current checked upstream release | Upstream reference |
|---|---|---|
| UrBackup server | 2.5.38 | https://www.urbackup.org/download.html |
| Trixie AMD64 server package | 2.5.38 | https://hndl.urbackup.org/Server/latest/debian/trixie/ |
| Portable Linux client | 2.5.31 | https://www.urbackup.org/download.html#linux_all_binary |
| Windows client | 2.5.32 | https://www.urbackup.org/download.html |
| macOS client | 2.5.29 (restored client support February 2026) | https://www.urbackup.org/2026/02/07/urbackup-client-2.5.29-macos.html |

These version numbers are **examples at this date**, not hardcoded upgrade targets.

## Installation model

1. User installs `nexus-core` and `nexus-web` through APT.
2. In Nexus, open **Backups → Install backup engine** (or opt in to the `nexus-backup` feature package).
3. Nexus detects Debian version and CPU architecture, checks storage and connectivity, and presents explicit choices.
4. A narrow privileged package helper downloads the approved upstream Trixie server `.deb`, validates its expected SHA-256 using a trusted version manifest, and lets APT install it with dependencies. It must not fetch-and-execute arbitrary URLs. An upstream server version is only offered after it passes Nexus tests.
5. Keep backup repository data and server database in user-selected persistent locations; never default to repartitioning or silently deleting data. Detect an existing UrBackup install, offer adoption, and preserve settings.
6. Protect UrBackup's admin web service (normally TCP 55414): create a secure administrator, restrict direct access while provisioning, and prefer access through Nexus's authenticated local management interface.
7. Verify service health and report precise error state. Web UI should not claim backups are operational until a test client has actually completed a backup.

### Server update options

**MVP:** on-demand Nexus-managed update using upstream version-pinned Trixie DEBs installed with APT. Local `.deb` files do **not** automatically get new upstream versions from `apt upgrade` unless a proper configured repository supplies them.

**Stable release:** publish a signed Nexus APT repository containing Nexus packages and, **if legally permitted with full upstream notices and license compliance**, approved vendor-server packages. Alternatively configure a verified upstream repository when maintained for target Debian release. Avoid an unauthenticated, mutable `latest` URL and avoid executing remote scripts in package maintainer hooks.

Upgrade flow:
- **Check for updates** → detect upstream server release and review its advisory/changelog.
- **Stage** → verify artifact origin/hash, available space and prerequisites, collect service/database backup.
- **Approve** → pause scheduled backup jobs, safely stop services, install the new version, restart.
- **Verify** → health checks, database access, client enumeration and a test backup/restore.
- **Recover** → keep previous artifact/config and documented database restoration steps; simple binary downgrade is **not** guaranteed safe after a schema migration.

Nexus's own `.deb` upgrades and UrBackup server upgrades can be independently scheduled; show both versions clearly.

## Client enrolment

Under **Computers & Backup → Add computer**, choose Windows, macOS, Debian/Ubuntu, Arch Linux or Fedora. For Linux platforms:

1. User chooses LAN or approved remote/VPN connection, architecture and distribution.
2. Nexus offers a **verified, pinned official UrBackup portable installer**, with an audit-friendly download link. The user installs it with administrator privileges **on the client**, not automatically on arbitrary remote machines.
3. The official client installer may prompt for a snapshot backend. Show an explanation of supported choices based on filesystem, LVM and boot scheme; don't claim `dm-snapshot` support universally or introduce untested DKMS modules.
4. After client approval, configure backup paths and schedule; display last successful backup, client version, filesystem/snapshot capability and warnings.
5. UrBackup's **server-driven signed client updates** handle client binaries. Nexus displays policy and rollout status but does not overwrite client software via `apt` or an independent updater.

**macOS:** provide the upstream PKG and onboarding for Full Disk Access, APFS-related limitations and both architectures. Do not assume the portable Linux auto-update channel applies to macOS. Offer a separate, quota-limited Samba Time Machine destination; its success, storage and restore status must remain distinct from UrBackup.

**Arch/Fedora:** support portable Linux binary enrolment and server-driven updates on both. Arch AUR is an optional alternative with package-manager updates; Fedora requires SELinux/systemd/Btrfs integration tests. See [backup client compatibility matrix](BACKUP_CLIENTS.md) for explicit test profiles.

Suggested update-policy UI:
- **Notify only** (default for early alpha; allow testing first).
- **Approve after validation** (server-managed staged rollout).
- **Automatic** (opt in after Nexus establishes compatibility and backup/restore reliability).

For a first prototype, link to the official installer rather than constructing a secret-bearing script. When generating customised client setup commands later, issue short-lived credentials, never embed permanent keys in public pages or logs, and validate installer integrity before elevation.

## Integration boundaries

- Use UrBackup's supported API/CLI and documented configuration mechanisms where available; adapter must be tested against each supported release.
- Avoid direct edits to UrBackup's private database.
- Keep server backup data directory separate from Nexus config; provide independent protection for both.
- Disable redundant server management exposure: an upstream admin page should not become an unauthenticated bypass to Nexus login.
- Treat Linux file backup and Linux bare-metal recovery as separate features; ReaR and documented restore tests remain required.
- Never indicate protection is complete until at least one verified restore has been performed on the target profile.

## Definition of done (0.2 Protection)

- [ ] One-click install and detection on clean Debian 13 (amd64) and service reboot verification.
- [ ] Adoption path for preinstalled UrBackup server without loss of existing backups.
- [ ] Version-aware update check and approved server-package upgrade with database backup.
- [ ] Linux portable installer onboarding and server-driven signed client update exercised on disposable VM.
- [ ] Windows client enrolment and file/image backup workflow demonstrated.
- [ ] Debian/Ubuntu, Arch Linux and Fedora file backup and file restore demonstrated.
- [ ] macOS Intel and Apple Silicon native client file backups and restores validated.
- [ ] Optional Samba Time Machine share and documented recovery workflow validated independently.
- [ ] Linux client portable auto-updates verified on Arch and Fedora, including local update policy and conflict-free AUR handling.
- [ ] Capabilities/test status exposed per OS/filesystem in [BACKUP_CLIENTS.md](BACKUP_CLIENTS.md).
- [ ] No root web service, no unexpected internet exposure, no mutable/unverified binaries executed.
- [ ] Backup repository and server database survive Nexus and UrBackup updates.
- [ ] Test matrix records filesystem and snapshot limitations.

## PXE network restore coordination

The optional [Nexus network recovery subsystem](NETWORK_RECOVERY.md) will use netboot.xyz/iPXE to boot separately validated rescue environments. Installing UrBackup's server or portable clients alone does **not** enable PXE or bare-metal recovery. The current UrBackup Restore Stick must be retested for iPXE UEFI compatibility and successful blank-disk restoration before its PXE entry is offered without an experimental warning. Keep USB/ISO fallback.

## Official references

- Download client/server: https://www.urbackup.org/download.html
- Trixie server packages: https://hndl.urbackup.org/Server/latest/debian/trixie/
- Admin manual and client update policies: https://www.urbackup.org/administration_manual.html
- Server upgrade advisory: https://www.urbackup.org/update_server.html
- Server changelog: https://www.urbackup.org/server_changelog.html
