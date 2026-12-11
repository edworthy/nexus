# Project: Nexus — Build-by-build execution plan

**Plan issued:** 2 December 2026 · **Implementation approach updated:** 5 December 2026 · **Format:** 41 numbered, test-gated builds across the existing 0.1–1.0 release trains · **Next build:** **B001**

[Feature inventory (108 requirements)](FEATURE_INVENTORY.md) · [Quality/release gate policy](RELEASE_GATES.md) · [Master architecture](PROJECT_PLAN.md) · [Project issues](https://github.com/edworthy/nexus/issues)

> **This is a delivery plan, not a statement that these features already work.** Each B-number is a development increment (not a promised calendar date or public release number). All B001–B041 work is **planned/not signed off** as of this baseline. A previous prototype or isolated component may be reused, but does not satisfy the end-to-end acceptance test.

## Baseline before B001 (existing, partial)

- Installer composition and Ubuntu 26.04 Docker live-build route exist, but the Debian 13.8 GNOME ISO has **not** been produced and installed in UEFI/BIOS VMs here.
- `nexus-recovery` is a local-only HTTP service with real host counter reads and safe iPXE menu templates, **not** a PXE restoration service.
- Classic Glass is a standalone HTML demo with simulated status, backups, traffic, Drive Extender and Guardian views.
- `nexus-storage` Guardian policy planner has tested **dry-run, sample-data** allocation and failures, but no disk writes or verified replicas.
- Early package/policy CI exists. No authenticated unified Nexus Core, signed APT channel, installed UrBackup, live mergerfs pool or validated bare-metal restore yet.

## How a build is considered complete

A build only becomes **Done** when its PR/commit, versioned source, artefact(s), test logs, supported-platform matrix and the explicit gate below are linked in GitHub. Any UI code claiming unsupported integrations as working blocks release. High-risk builds (disk operations, backups, PXE, remote access) must be tested in disposable VMs first.

- Statuses: **Planned → In progress → Implemented / unverified → QA passed → Done**; never skip QA when writing user-visible status.
- Every build produces at least: source commit, automated regression tests, changelog entry, updated docs, install/upgrade/uninstall notes, and a runnable artefact when applicable.
- Release trains **0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 1.0** remain the product milestones; B001, B002... are internal consecutive builds, not dates or semver tags.
- Optional features remain disabled when absent or unverified; stable core installation must remain unaffected.
- Default source build host: **Ubuntu 26.04**, using the **Debian 13/Trixie** build container; image target Debian 13.8. Headless deployment must not require GNOME.

## Faster implementation: basic slices, then detail

Use the two-pass delivery strategy in the [roadmap](ROADMAP.md). After the secure foundation, establish one real, bounded workflow in each product area before expanding that area into all supported platforms and advanced options. Split large B-items into small source PRs where useful, and keep partial slices marked **implemented / unverified**. This changes implementation order, not acceptance criteria or data-safety rules.

The first Windows USB recovery slice may start after B013's Windows backup and file-restore path. It does not need to wait for B014/B015 client breadth or B016 schedules and retention. B016 remains required for full 0.2 Protection sign-off and B041. Independent storage and optional-service work can use the existing parallel lanes after their prerequisites pass.

## At-a-glance build register

| Build | Release train | Work item | Depends on | Completion evidence | Existing issue |
|---|---|---|---|---|---|
| **B001** | 0.1 | Full Debian 13.8 ISO and boot proof | Baseline | Boot+install+reboot succeed on blank qcow2 in both firmware modes; no modifications to host disks. | [#13](https://github.com/edworthy/nexus/issues/13) |
| **B002** | 0.1 | Desktop and headless install profiles | B001 | Both profiles reboot into services and owner-onboarding entry; headless dependency audit clean. | [#17](https://github.com/edworthy/nexus/issues/17) |
| **B003** | 0.1 | Safe DEB lifecycle and reproducible build chain | B001 | Fresh install/upgrade/remove in VM preserves user data; no service start in image chroot, no unintended disk changes. | [#3](https://github.com/edworthy/nexus/issues/3) |
| **B004** | 0.1 | Nexus Core technology decision and API skeleton | B003 | API contract/schema tests, cold start/reboot, missing modules gracefully reported. | [#2](https://github.com/edworthy/nexus/issues/2) |
| **B005** | 0.1 | Narrow privileged helper and audited actions | B004 | Negative tests reject arbitrary commands, symlink/UUID substitutions and unauthorised writes. | [#18](https://github.com/edworthy/nexus/issues/18) |
| **B006** | 0.1 | First-run owner, authentication and HTTPS | B004,B005 | Unauthenticated protected calls denied; no default password or public listener. | [#5](https://github.com/edworthy/nexus/issues/5) |
| **B007** | 0.1 | Connected Classic Glass web application | B004,B006 | No fake green statuses in production; missing modules and API errors visible; light/dark and mobile smoke tests. | [#4](https://github.com/edworthy/nexus/issues/4) |
| **B008** | 0.1 | Real host telemetry and diagnostics | B004,B007 | Actual host API values match reference counters; permissions and stale/error states tested. | [#4](https://github.com/edworthy/nexus/issues/4) |
| **B009** | 0.1 | Live and historic host network traffic | B008 | Known iperf3 load yields correct units; history survives restart and timezone changes; host-only scope explicit. | [#11](https://github.com/edworthy/nexus/issues/11) |
| **B010** | 0.1 | Read-only disk and SMART inventory | B005,B008 | Real device IDs remain stable across reorder; no mount, format or file writes by inventory. | [#8](https://github.com/edworthy/nexus/issues/8) |
| **B011** | 0.1 | Safe backup destination and basic SMB shares | B006,B010 | Windows/Linux access checks pass; no silent formatter; permission and capacity failures are actionable. | [#8](https://github.com/edworthy/nexus/issues/8) |
| **B012** | 0.2 | Official UrBackup server adapter and updates | B011 | Server starts after reboot, adapter reads live status, approved update and rollback plan tested; no private DB edits. | [#6](https://github.com/edworthy/nexus/issues/6) |
| **B013** | 0.2 | Windows client enrolment and file backup | B012 | Windows backup and metadata-preserving file restore pass; client disconnect and full-repository errors shown. | [#6](https://github.com/edworthy/nexus/issues/6) |
| **B014** | 0.2 | Debian/Ubuntu/Arch/Fedora Linux clients | B012 | Fresh file backup+restore on four OS families; auto-updater tested where promised; limitations recorded. | [#6](https://github.com/edworthy/nexus/issues/6) |
| **B015** | 0.2 | macOS client and optional Time Machine | B012,B011 | File restores on both architectures; Time Machine backup/restore validated separately; no generic image claim. | [#6](https://github.com/edworthy/nexus/issues/6) |
| **B016** | 0.2 | Scheduling, retention, quotas and file restores | B013,B014,B015 | Backup freshness and successful restores accurate after reboot and DST; full repo errors/permissions tested. | [#6](https://github.com/edworthy/nexus/issues/6) |
| **B017** | 0.2 | Windows image and USB bare-metal recovery | B013 | Blank-disk image restore boots Windows and recovers files; version/profile limitations published. | [#7](https://github.com/edworthy/nexus/issues/7) |
| **B018** | 0.3 | LAN netboot.xyz/iPXE boot infrastructure | B005,B007 | Isolated BIOS/UEFI clients reach signed/hashed menu; installer never changes router DHCP automatically. | [#12](https://github.com/edworthy/nexus/issues/12) |
| **B019** | 0.3 | Linux ReaR network rescue and recovery | B014,B018 | Wired PXE boot -> authorised blank-disk restore -> reboot and checksum/data checks pass. | [#7](https://github.com/edworthy/nexus/issues/7) |
| **B020** | 0.3 | Windows iPXE restore proof or clear fallback | B017,B018 | If full network restore passes, enable named test profile; otherwise keep PXE choice disabled and documented USB path. | [#7](https://github.com/edworthy/nexus/issues/7) |
| **B021** | 0.3 | Recovery Centre and restore rehearsal records | B017,B019,B020 | Unsupported/unverified modes stay disabled; destructive restore requires on-target disk serial and explicit consent. | [#7](https://github.com/edworthy/nexus/issues/7) |
| **B022** | 0.4 | Safe data-disk preparation | B010,B005 | Alpha3-76 adds an owner-only ext4/XFS wizard with two password reauthentications, a five-minute one-use disk plan and final typed stable-ID phrase. No mount automation; disposable-disk acceptance remains open. | [#14](https://github.com/edworthy/nexus/issues/14) |
| **B023** | 0.4 | Storage layout and pool configuration | B022 | Configure independent volumes or a mergerfs file-level pool; explain capacity and failure semantics, and keep ZFS profiles behind their own acceptance gates. | [#14](https://github.com/edworthy/nexus/issues/14) |
| **B024** | 0.4 | Balancing, evacuation and safe drive removal | B022,B023 | Interrupted jobs resume safely; no detach while files/copies remain or target is too full. | [#14](https://github.com/edworthy/nexus/issues/14) |
| **B025** | 0.4 | Full Samba shares, permissions and quotas | B011,B022 | Windows/Linux ACL tests pass, no unauthorized read/write, pooled path ownership survives remount. | [#8](https://github.com/edworthy/nexus/issues/8) |
| **B026** | 0.4 | Guardian live inventory and folder policy contracts | B022,B025 | No green 'protected' for unverified copies; physically identical partitions counted once; no writes yet. | [#15](https://github.com/edworthy/nexus/issues/15) |
| **B027** | 0.4 | Decide/validate actual folder-duplication engine | B026 | ADR with maintainability and deletion/rename/ACL results accepted before production writes. | [#15](https://github.com/edworthy/nexus/issues/15) |
| **B028** | 0.4 | Verified 2x/3x replication worker | B027,B024 | Drive fail/kill/reboot/corrupt-file tests retain required verified copies; 'Protected' requires observed proof. | [#15](https://github.com/edworthy/nexus/issues/15) |
| **B029** | 0.4 | Guardian repair and SMART-aware recommendations | B028,B010 | Simulated disk loss triggers accurate degraded status; repair restores requested independent copies with approval. | [#15](https://github.com/edworthy/nexus/issues/15) |
| **B030** | 0.4 | Optional SnapRAID parity for archive shares | B022,B024 | Delete/change and disk-failure recoveries tested; stale parity never shown as current or an independent backup. | [#14](https://github.com/edworthy/nexus/issues/14) |
| **B031** | 0.4 | Protected live-data volume alternative | B010,B025 | Failure and member-replacement drills pass; no silently mixing parity and Drive Extender guarantees. | [#14](https://github.com/edworthy/nexus/issues/14) |
| **B032** | 0.5 | Docker/Compose service module | B005,B025 | Create/update/restart/remove sample containers without privileged web socket exposure or data loss. | [#9](https://github.com/edworthy/nexus/issues/9) |
| **B033** | 0.5 | Reviewed applications catalogue | B032 | Each app install/update/rollback and persistent-data restore tested in VM. | [#9](https://github.com/edworthy/nexus/issues/9) |
| **B034** | 0.6 | KVM/libvirt VM management | B005,B031 | Windows/Linux guests boot; console not publicly accessible, resource limits enforceable. Alpha3-75 implements the initial host setup and existing-guest control slice; full gate remains open. | [#10](https://github.com/edworthy/nexus/issues/10) |
| **B035** | 0.6 | VM snapshots, backup and recovery | B034,B016 | Restore stopped and supported live guest to fresh VM, boot successful with metadata intact. | [#10](https://github.com/edworthy/nexus/issues/10) |
| **B036** | 0.7 | Optional whole-LAN traffic and web destinations | B009,B006 | Compare with known gateway flows; no invented URLs, duplicate interface counts or silent traffic capture. | [#11](https://github.com/edworthy/nexus/issues/11) |
| **B037** | 0.7 | Notifications, UPS and operational alerts | B008,B016,B029 | Inject power/SMART/backup failures; alerts de-duplicate and correct shutdown path verified. | [#16](https://github.com/edworthy/nexus/issues/16) |
| **B038** | 0.7 | Offsite recovery, restore drills and config export | B016,B021,B028 | Restore on fresh server without original pool; keys/tokens protected and recovery evidence recorded. | [#16](https://github.com/edworthy/nexus/issues/16) |
| **B039** | 0.7 | VPN remote management and optional stronger login | B006,B037 | No default WAN ports/UPnP; remote access requires authorized VPN; auth downgrade tests pass. | [#16](https://github.com/edworthy/nexus/issues/16) |
| **B040** | 1.0 | Signed updates, migrations and supply-chain audits | B003,B038 | Clean update on older test images, failed migration recovery, package signatures and third-party license audit pass. | [#16](https://github.com/edworthy/nexus/issues/16) |
| **B041** | 1.0 | End-to-end release and hardware compatibility gate | B001,B016,B021,B028,B033,B035,B039,B040 | All claimed platform workflows demonstrated; no unsupported green badges, data-loss regressions or unreviewed high severity security findings. | [#16](https://github.com/edworthy/nexus/issues/16) |

## Delivery phases and exact build gates

### 0.1 Genesis

Get a usable Debian installation with secure Core, local administration, real telemetry and a safe backup destination. No irreversible storage actions on install.

#### B001 — Full Debian 13.8 ISO and boot proof

**Depends on:** Baseline · **Tracking:** [#13](https://github.com/edworthy/nexus/issues/13) · **Status:** Implemented / unverified (ISO built and firmware boot-screen checks pass; installed-system QA outstanding)

**Deliver:** Build hybrid ISO from Ubuntu 26.04/Debian 13; generate hashes, boot UEFI and BIOS VMs, perform Calamares clean install.

**Pass gate:** Boot+install+reboot succeed on blank qcow2 in both firmware modes; no modifications to host disks.

#### B002 — Desktop and headless install profiles

**Depends on:** B001 · **Tracking:** [#17](https://github.com/edworthy/nexus/issues/17) · **Status:** Implemented / unverified (B001 prerequisite remains open)

**Implemented:** `--profile gnome|headless` builds separate staged Debian 13.8 images, console-first package selection, `nexus-headless` DEB with read-only `nexus-status`, Ubuntu 26.04 full-ISO workflow and 49 local passing tests (42 installer/QA + 7 Recovery).

**Deliver:** GNOME welcome and browser launch; add supported headless installer/package path without pulling a desktop. **Outstanding:** real headless ISO artifact, both firmware-mode installed-VM tests and B001 acceptance.

**Pass gate:** Both profiles reboot into services and owner-onboarding entry; headless dependency audit clean.

#### B003 — Safe DEB lifecycle and reproducible build chain

**Depends on:** B001 · **Tracking:** [#3](https://github.com/edworthy/nexus/issues/3) · **Status:** Implemented / unverified (B001/B002 VM gates outstanding)

**Implemented:** Shared package versions and deterministic timestamps, Recovery v0.1.0-3 maintainer lifecycle scripts, conffile registration, offline archive audit, 56 installer/QA + 7 Recovery passing tests. **Missing:** real installed-VM apt upgrade and state-preservation evidence; database migrations will be scoped to B004/B040 as Core evolves.

**Deliver:** Unify versioned package staging, systemd maintainer scripts, config preservation, migrations and upgrade/uninstall tests.

**Pass gate:** Fresh install/upgrade/remove in VM preserves user data; no service start in image chroot, no unintended disk changes.

#### B004 — Nexus Core technology decision and API skeleton

**Depends on:** B003 · **Tracking:** [#2](https://github.com/edworthy/nexus/issues/2) · **Status:** Implemented / unverified (B003 installed-VM and B001 acceptance pending)

**Implemented:** Python 3 stdlib Core on loopback `:8767`; GET-only versioned API, guarded SQLite schema v1→v2 migrations, capabilities catalogue with fixed localhost Recovery observation, hardening-focused `nexus-core_0.1.0-1_all.deb` package and CI. **30 local API/migration/packaging tests pass**, reproducible builds and running localhost smoke test passed. No authentication, remote listener or disk-write API. [B004 QA checklist](B004_QA.md).

**Deliver:** Resolve ASP.NET Core vs Python ADR; implement versioned API, SQLite migrations, capability discovery and systemd health.

**Pass gate:** API contract/schema tests, cold start/reboot, missing modules gracefully reported. **Still outstanding:** real Debian 13 systemd installed-VM reboot/upgrade tests.

#### B005 — Narrow privileged helper and audited actions

**Depends on:** B004 · **Tracking:** [#18](https://github.com/edworthy/nexus/issues/18) · **Status:** Implemented / unverified (Debian VM + B001–B004 gates pending)

**Implemented:** Independent `nexus-helper_0.1.0-1_all.deb`, root-only `SO_PEERCRED` local Unix socket, strict fixed action allowlist, two-phase expiring single-use plan/consent, append-only **tamper-evident** audit records, systemd sandbox and opt-in start. The only permitted mutation is an approved `systemctl try-restart nexus-recovery.service`; zero disk/storage/DHCP/HTTP operations. The pre-auth Core web service **cannot** reach the helper. 31 helper and 30 Core local tests pass.

**Deliver:** Allowlisted operations over authenticated local socket, typed dry-run plans, consent tokens and append-only tamper-evident audit entries; future externally anchored immutable audit is a separate later requirement.

**Pass gate:** Negative tests reject arbitrary commands, symlink/UUID substitutions and unauthorised writes **and** a real Debian 13 VM demonstrates root-only access, optional startup and approved restart behaviour. Offline tests alone do not satisfy Done.

#### B006 — First-run owner, authentication and HTTPS

**Depends on:** B004,B005 · **Tracking:** [#5](https://github.com/edworthy/nexus/issues/5) · **Status:** Implemented / unverified (Debian VM gates pending)

**Implemented:** A separate, unprivileged `nexus-auth` HTTPS gateway on loopback-only port 8768, local root-readable 15-minute bootstrap token, certificate-verified console owner setup, no preset password, hashed credentials, secure sessions, CSRF, login throttling, owner/viewer role permissions and account activity records. Authenticated gateway reads fixed-loopback Core capabilities only. **It cannot reach the root Helper**; no privileged web actions, WAN listener or graphical login UI are provided. 51 local HTTPS, SQLite and package tests pass.

**Deliver:** Initial admin enrolment, local certificate setup, protected sessions, RBAC, CSRF/rate limits and logout.

**Pass gate:** Unauthenticated protected calls denied; no default password or public listener **on real Debian 13 installed VMs**, with first-run, reboot, browser/SSH tunnel, key permissions, account persistence, expired token and package lifecycle checks. Offline tests are not sufficient.

[Full B006 security acceptance checklist](B006_QA.md).

#### B007 — Connected Classic Glass web application

**Depends on:** B004,B006 · **Tracking:** [#4](https://github.com/edworthy/nexus/issues/4) · **Status:** Implemented / unverified (Debian browser and earlier VM gates outstanding)

**Implemented:** React/TypeScript responsive Glass Console, local HTTPS first-run guidance/login, owner/viewer accounts, real Core capability states, safe unknown/unverified module indicators, separate static `nexus-web` DEB and B007-compatible `nexus-auth` 0.1.0-2. Auth/Core retain localhost boundaries; no Helper access.

**Deliver:** Port existing standalone UI into React/TypeScript modules and connect versioned API, login and first-run setup.

**Pass gate:** No fake green statuses in production; missing modules and API errors visible; light/dark and mobile smoke tests.

#### B008 — Real host telemetry and diagnostics

**Depends on:** B004,B007 · **Tracking:** [#4](https://github.com/edworthy/nexus/issues/4) · **Status:** Implemented / unverified (Debian VM acceptance pending)

**Implemented:** real, read-only Linux Core host metrics, local Auth HTTPS proxy, redacted owner-only support report, connected Glass cards, tested Core/Auth/Web packages and [passing B008 CI](https://github.com/edworthy/nexus/actions/runs/46966439072). Sensor absence correctly remains unavailable; SMART and physical disk inventory remain B010.

**Deliver:** CPU/RAM/uptime, temperatures, service state, OS/filesystem inventory and download-redacted support bundle.

**Pass gate:** Actual host API values match reference counters; permissions and stale/error states tested on Debian 13 installed VMs. [B008 QA](B008_QA.md).

#### B009 — Live and historic host network traffic

**Depends on:** B008 · **Tracking:** [#11](https://github.com/edworthy/nexus/issues/11) · **Status:** Implemented / unverified (controlled LAN/installed-VM QA pending)

**Implemented:** 10-second real Linux host NIC byte-delta sampling, physical vs bridge/VLAN/virtual accounting, private SQLite 5-minute/1-hour persistence, 24h/7d charts, an authenticated fixed-loopback HTTPS API, privacy-safe error states and [passing B009 CI](https://github.com/edworthy/nexus/actions/runs/46967734156). B009 does **not** determine WAN role or client/web source-destination pairs; gateway-based attribution belongs to B036.

**Deliver:** Per-interface RX/TX Mbps, restart-safe persisted 24h/7d buckets and physical-vs-virtual accounting. WAN-vs-LAN classification is not yet implemented.

**Pass gate:** Controlled iperf3 comparison on Debian 13, no double-counting, actual service restart/timezone retention checks, honest host-only scope and browser validation. [B009 QA](B009_QA.md).

#### B010 — Read-only disk and SMART inventory

**Depends on:** B005,B008 · **Tracking:** [#8](https://github.com/edworthy/nexus/issues/8) · **Status:** Planned

**Deliver:** WWN/serial/UUID inventory, SMART health, temperatures, filesystems, partitions and unassigned-device detection.

**Pass gate:** Real device IDs remain stable across reorder; no mount, format or file writes by inventory.

#### B011 — Safe backup destination and basic SMB shares

**Depends on:** B006,B010 · **Tracking:** [#8](https://github.com/edworthy/nexus/issues/8) · **Status:** In progress (experimental source implementation)

**Deliver:** Select an already-mounted data target, bootstrap Samba with a limited-share ACL, and define a backup repository outside active OS data. Alpha3-30–35 add observed-target planning, offline preview staging/status/cleanup and readiness. Alpha3-71 adds owner-confirmed console start/stop for a share that was prepared locally. The fixed setup broker requires current-password reauthentication and a typed confirmation; the controller repeats disk, account, ACL, config and private-listener checks. Account creation and ACL changes remain local-admin operations. Independent-disk, service coexistence, and Windows/Linux access/restore acceptance remain open.

**Pass gate:** Windows/Linux access checks pass; no silent formatter; permission and capacity failures are actionable.

#### Alpha3-71 — owner-controlled SMB lifecycle

**Source implemented, live SMB acceptance pending.** Shared Folders now reads a root-validated, path-free share summary for the owner and provides **Enable SMB sharing** only when a local share definition is present. The owner must re-enter the current password and type the exact confirmation phrase. Enable reruns the existing CLI's mounted-storage identity, dedicated-account, ACL, Samba configuration, RFC1918 binding and listener checks; disable stops and disables only the Nexus SMB service and its guard. The browser cannot create accounts, change ACLs, edit share definitions or change firewall rules. Real Debian install, Windows/Linux access, guest denial, read/write boundaries, reboot, disk removal and restore tests remain required before the share can be treated as usable for backups.

### 0.2 Protection

Deliver client-enrolled, file-restorable backups across Windows, Debian/Ubuntu, Arch, Fedora and macOS; validate Windows image restore separately.

#### B012 — Official UrBackup server adapter and updates

**Depends on:** B011 · **Tracking:** [#6](https://github.com/edworthy/nexus/issues/6) · **Status:** Planned

**Deliver:** Install/detect vendor Debian 13 server package; secure first admin setup, version/status adapter, backup DB/config before update.

**Pass gate:** Server starts after reboot, adapter reads live status, approved update and rollback plan tested; no private DB edits.

#### B013 — Windows client enrolment and file backup

**Depends on:** B012 · **Tracking:** [#6](https://github.com/edworthy/nexus/issues/6) · **Status:** Planned

**Deliver:** Windows 11 client install/approval, policy, progress, server-managed updates and file backup.

**Pass gate:** Windows backup and metadata-preserving file restore pass; client disconnect and full-repository errors shown.

#### B014 — Debian/Ubuntu/Arch/Fedora Linux clients

**Depends on:** B012 · **Tracking:** [#6](https://github.com/edworthy/nexus/issues/6) · **Status:** Planned

**Deliver:** Official portable Linux agent onboarding, Arch update alternative, Fedora Btrfs/SELinux checks and client versions.

**Pass gate:** Fresh file backup+restore on four OS families; auto-updater tested where promised; limitations recorded.

#### B015 — macOS client and optional Time Machine

**Depends on:** B012,B011 · **Tracking:** [#6](https://github.com/edworthy/nexus/issues/6) · **Status:** Planned

**Deliver:** Native UrBackup PKG for Intel/Apple Silicon, Full Disk Access onboarding, independent Samba Time Machine share.

**Pass gate:** File restores on both architectures; Time Machine backup/restore validated separately; no generic image claim.

#### B016 — Scheduling, retention, quotas and file restores

**Depends on:** B013,B014,B015 · **Tracking:** [#6](https://github.com/edworthy/nexus/issues/6) · **Status:** Planned

**Deliver:** Unified client backups page, schedules, exclusions, retention, audit, verified file browser/restore and warning states.

**Pass gate:** Backup freshness and successful restores accurate after reboot and DST; full repo errors/permissions tested.

#### B017 — Windows image and USB bare-metal recovery

**Depends on:** B013 · **Tracking:** [#7](https://github.com/edworthy/nexus/issues/7) · **Status:** Planned

**Deliver:** Test current UrBackup Windows image and official Restore Stick on a clean UEFI/GPT/BitLocker-aware VM. Start this as soon as the B013 Windows backup and file-restore path passes; broad client coverage and scheduling/retention can continue separately.

**Pass gate:** Blank-disk image restore boots Windows and recovers files; version/profile limitations published.

### 0.3 Recovery

Deliver honest network rescue and proven blank-disk restoration; unverified Windows PXE remains an experimental option with USB fallback.

#### B018 — LAN netboot.xyz/iPXE boot infrastructure

**Depends on:** B005,B007 · **Tracking:** [#12](https://github.com/edworthy/nexus/issues/12) · **Status:** Planned

**Deliver:** Optional TFTP/bootstrap, pinned iPXE/netboot.xyz assets, custom menu, existing-DHCP setup guidance and USB bootstrap.

**Pass gate:** Isolated BIOS/UEFI clients reach signed/hashed menu; installer never changes router DHCP automatically.

#### B019 — Linux ReaR network rescue and recovery

**Depends on:** B014,B018 · **Tracking:** [#7](https://github.com/edworthy/nexus/issues/7) · **Status:** Planned

**Deliver:** ReaR OUTPUT=PXE for validated Debian/Ubuntu ext4/LVM/UEFI clients; serve client-scoped rescue images.

**Pass gate:** Wired PXE boot -> authorised blank-disk restore -> reboot and checksum/data checks pass.

#### B020 — Windows iPXE restore proof or clear fallback

**Depends on:** B017,B018 · **Tracking:** [#7](https://github.com/edworthy/nexus/issues/7) · **Status:** Planned

**Deliver:** Evaluate exact current UrBackup Restore Stick via iPXE, UEFI/network drivers, secure credentials and restore flow.

**Pass gate:** If full network restore passes, enable named test profile; otherwise keep PXE choice disabled and documented USB path.

#### B021 — Recovery Centre and restore rehearsal records

**Depends on:** B017,B019,B020 · **Tracking:** [#7](https://github.com/edworthy/nexus/issues/7) · **Status:** Planned

**Deliver:** Connect Glass Recovery Centre to real rescue-image inventory, boot logs, success evidence, client capability matrix.

**Pass gate:** Unsupported/unverified modes stay disabled; destructive restore requires on-target disk serial and explicit consent.

### 0.4 Drive Extender

The requested feature order is storage preparation and pool configuration first, then optional Docker/Compose, then KVM/libvirt. Keep each slice implemented/unverified until its original acceptance gate passes. Alpha3-65 added local ext4/XFS preparation; alpha3-66 adds reviewed layout configuration for already-mounted ext4/XFS volumes; Alpha3-76 adds a guided two-authorisation formatting wizard. Filesystem import and automated mount management remain open.

#### B022 — Safe data-disk preparation

**Depends on:** B010,B005 · **Tracking:** [#14](https://github.com/edworthy/nexus/issues/14) · **Status:** Implemented / unverified (alpha3-76)

**Alpha3-76 implementation slice:** The owner Storage page selects one or more unmounted disks with unique reported WWID/serial identities, chooses ext4/XFS and records whether the intended layout is separate volumes or later mergerfs. The first owner-password reauthentication arms a five-minute, root-only plan after a read-only formatter preflight. A second owner-password reauthentication and a typed phrase binding every stable ID consume the plan before formatting. The fixed root broker invokes the packaged formatter without a shell; it rechecks all targets before the first write and again immediately before each GPT/filesystem operation. Local TTY formatting remains available. Format operations replace the partition table and erase all selected data; they do not mount or pool disks.

**Still outstanding:** Disposable-disk/VM, interruption/partial-failure and installed-system acceptance; filesystem import; mount-by-UUID/PARTUUID automation; and ZFS profiles. A multi-disk run is sequential, so a later disk failure can leave earlier selected disks formatted; the authorization is consumed before writes and the inventory must be refreshed to inspect actual state.

**Pass gate:** Disposable-disk tests prove the OS disk and unselected devices cannot be written, erase confirmation is explicit, and existing filesystems can be imported without formatting.

#### B023 — Storage layout and pool configuration

**Depends on:** B022 · **Tracking:** [#14](https://github.com/edworthy/nexus/issues/14) · **Status:** Implemented / unverified (alpha3-66)

**Implemented slice:** The owner Storage page prepares a local command to record independent mounted volumes or configure a local mergerfs file-level pool from two or more distinct physical disks. The packaged CLI rechecks live block identity, root-disk ancestry, filesystem UUID/type, mount state and persistent systemd mount dependencies; the operator must run it with `sudo` in a local terminal and type an exact confirmation. A pool exposes dedicated `.nexus-pool/` directories at `/srv/nexus-pool`, is enabled as a local service, and grants access only to the account that ran `sudo`. No files are moved, formatted or split.

**Limits:** Only already-mounted, writable ext4/XFS volumes under `/mnt`, `/media` or `/srv` are considered. Importing filesystems and configuring mounts are not included. Mergerfs is file-level pooling, not redundancy or block-level JBOD/RAID0: each file resides on one member and files on a failed disk become unavailable. ZFS profiles are not offered. The feature is implemented but unverified on disposable mixed-size disks and in a VM.

**Pass gate:** Disposable 4/8/12 GiB disks combine as one mergerfs path while individual files remain on underlying disks; failed-member, unmount, service-removal and reboot cases are accurately reported. No ZFS profile is offered before its own recovery tests pass.

#### B024 — Balancing, evacuation and safe drive removal

**Depends on:** B022,B023 · **Tracking:** [#14](https://github.com/edworthy/nexus/issues/14) · **Status:** Planned

**Deliver:** Capacity-plan dry run, controlled existing-file balance, checksum verify, pause/resume and whole-disk evacuation.

**Pass gate:** Interrupted jobs resume safely; no detach while files/copies remain or target is too full.

#### B025 — Full Samba shares, permissions and quotas

**Depends on:** B011,B022 · **Tracking:** [#8](https://github.com/edworthy/nexus/issues/8) · **Status:** Planned

**Deliver:** Create/edit/delete shares over pool, Windows/POSIX ACL mapping, quotas and access audit.

**Pass gate:** Windows/Linux ACL tests pass, no unauthorized read/write, pooled path ownership survives remount.

#### B026 — Guardian live inventory and folder policy contracts

**Depends on:** B022,B025 · **Tracking:** [#15](https://github.com/edworthy/nexus/issues/15) · **Status:** Planned

**Deliver:** Connect tested sample planner to read-only real inventory/copy catalogue; 1x/2x/3x desired policies; Survival Lab.

**Pass gate:** No green 'protected' for unverified copies; physically identical partitions counted once; no writes yet.

#### B027 — Decide/validate actual folder-duplication engine

**Depends on:** B026 · **Tracking:** [#15](https://github.com/edworthy/nexus/issues/15) · **Status:** Planned

**Deliver:** Compare Greyhole SMB-backed copies against a constrained Nexus worker; prototype chosen backend with failure/crash tests.

**Pass gate:** ADR with maintainability and deletion/rename/ACL results accepted before production writes.

#### B028 — Verified 2x/3x replication worker

**Depends on:** B027,B024 · **Tracking:** [#15](https://github.com/edworthy/nexus/issues/15) · **Status:** Planned

**Deliver:** Transactional copy queue, physical-drive separation, checksum+metadata validation, atomic publish and replay-safe bookkeeping.

**Pass gate:** Drive fail/kill/reboot/corrupt-file tests retain required verified copies; 'Protected' requires observed proof.

#### B029 — Guardian repair and SMART-aware recommendations

**Depends on:** B028,B010 · **Tracking:** [#15](https://github.com/edworthy/nexus/issues/15) · **Status:** Planned

**Deliver:** Degraded/repairing states, verified repair queue, capacity pressure alerts and opt-in preemptive evacuation recommendations.

**Pass gate:** Simulated disk loss triggers accurate degraded status; repair restores requested independent copies with approval.

#### B030 — Optional SnapRAID parity for archive shares

**Depends on:** B022,B024 · **Tracking:** [#14](https://github.com/edworthy/nexus/issues/14) · **Status:** Planned

**Deliver:** Scheduled parity sync/scrub, dedicated parity drive capacity checks and exclude active backups/VM/DB.

**Pass gate:** Delete/change and disk-failure recoveries tested; stale parity never shown as current or an independent backup.

#### B031 — Protected live-data volume alternative

**Depends on:** B010,B025 · **Tracking:** [#14](https://github.com/edworthy/nexus/issues/14) · **Status:** Planned

**Deliver:** Optional ZFS mirrored or tested Btrfs RAID1 managed volume for VMs, databases and backup repositories.

**Pass gate:** Failure and member-replacement drills pass; no silently mixing parity and Drive Extender guarantees.

### 0.5 Applications

Optional, permission-aware Docker engine and curated apps; no Docker dependency for Core.

#### B032 — Docker/Compose service module

**Depends on:** B005,B025 · **Tracking:** [#9](https://github.com/edworthy/nexus/issues/9) · **Status:** Planned

**Deliver:** Optional Docker runtime detection/install, isolated adapter, Compose lifecycle, volumes, ports and resource monitoring. Alpha3-67 adds owner-only Debian 13 Engine/Compose installation, a constrained sample web service, observed CPU/memory status and fixed lifecycle actions. See [B032 Docker/Compose module](B032_DOCKER_COMPOSE.md).

**Pass gate:** Create/update/restart/remove sample containers without privileged web socket exposure or data loss.

**Status:** Implemented in alpha3-67; live Debian 13 and disposable-VM lifecycle acceptance is pending.

#### B033 — Reviewed applications catalogue

**Depends on:** B032 · **Tracking:** [#9](https://github.com/edworthy/nexus/issues/9) · **Status:** In progress; the Alpha3-68 OwnTone foundation is unverified and does not complete B033.

**Deliver:** Curated Jellyfin, Home Assistant, Immich and Nextcloud templates with permissions, upgrades and restore docs.

**Pass gate:** Each app install/update/rollback and persistent-data restore tested in VM.

**Optional native media-service lane:** [Nexus Music Server](MUSIC_SERVER.md) is planned as **Alpha3-56–60** after the Alpha3-53–55 backup priorities. Alpha3-68 adds owner-confirmed OwnTone service management; alpha3-69 adds a read-only approved library and live index status; alpha3-70 adds opt-in DAAP/Bonjour sharing bound to one selected private IPv4 address, with separate generated passwords. Its independent service does **not require Docker** and preserves B006/B007 authentication and B005 privileged-action controls. **Status: implemented in source / unverified; DAAP client, Avahi, playback and B033 acceptance gates remain open.**

**Linux client setup slice (Alpha3-72):** the Nexus console can prepare a one-use, ten-minute UrBackup client enrollment code after owner reauthentication and typed confirmation. The Linux Client checks the Nexus certificate fingerprint, preflights existing client configuration and requires local PolicyKit approval before applying the generated settings. Same-subnet discovery stays automatic. This does not complete B014: official-client installation remains operator initiated, and real VPN, first backup, file restore and supported-distribution acceptance are open.

**Linux Client update slice (Alpha3-73):** the server download page displays its HTTPS origin and certificate fingerprint. The client can pin that origin, check the bundled checksum, compare package versions, download the DEB, verify its SHA-256 and package identity, and install it after local administrator approval. New enrollments store the trusted update origin. Existing clients need one manual install of Client 0.1.0-11 to gain the updater. Direct private HTTPS is required; Cloudflare Access is not supported for the pinned update request. The package checks do not replace live desktop, VPN, upgrade, backup or restore acceptance.

**Component status slice (Alpha3-74):** the owner Components page checks Nexus Suite, UrBackup, Docker/Compose, OwnTone, QEMU, libvirt/KVM and SMB in one refreshable summary. It distinguishes running, installed/stopped, not installed/setup planned and unavailable states, and links to current setup/management sections. The QEMU/libvirt probe reads only dpkg, systemd, binaries, architecture and `/dev/kvm`. Alpha3-75 adds the first VM host setup and existing-guest lifecycle controls (see B034 below). Components still does not inspect package update candidates or upgrade host packages. A safe next update slice should show repository freshness and per-component candidate versions, preview package changes/removals, then require an owner-approved update one component at a time.

### 0.6 Virtualisation

Optional KVM/libvirt guest lifecycle and tested VM restore, without public VM consoles.

#### B034 — KVM/libvirt VM management

**Depends on:** B005,B031 · **Tracking:** [#10](https://github.com/edworthy/nexus/issues/10) · **Status:** Partial implementation in Suite alpha3-75; host/guest acceptance and remaining create/console workflow are open

**Deliver:** Optional KVM/QEMU/libvirt host setup, VM inventory and create/start/shutdown, disk/network choices and guarded console. Alpha3-75 adds clean Debian 13 amd64 package setup and live inventory/control for existing system libvirt guests.

**Alpha3-75 implementation boundary:** installation is offered only when all managed packages and libvirt services are absent on Debian 13 amd64; existing or partial setups require manual review. Inventory is limited to system `qemu:///system` guests, capped at 64. Owners can start stopped/crashed guests and request graceful shutdown of running guests after reauthentication and typed confirmation. No guest creation, resource or storage configuration, forced shutdown, browser console, VM backup/restore, or successful guest acceptance is claimed. See [Alpha3-75 VM status](ALPHA3_75_VIRTUAL_MACHINES.md).

**Pass gate:** Windows/Linux guests boot; console not publicly accessible, resource limits enforceable.

#### B035 — VM snapshots, backup and recovery

**Depends on:** B034,B016 · **Tracking:** [#10](https://github.com/edworthy/nexus/issues/10) · **Status:** Planned

**Deliver:** VM-specific backup schedules, guest-aware snapshots and restore workflows distinct from client UrBackup.

**Pass gate:** Restore stopped and supported live guest to fresh VM, boot successful with metadata intact.

### 0.7 Connected

Optional privacy-aware gateway insights, offsite recovery, UPS notifications and secure opt-in remote management.

#### B036 — Optional whole-LAN traffic and web destinations

**Depends on:** B009,B006 · **Tracking:** [#11](https://github.com/edworthy/nexus/issues/11) · **Status:** Planned

**Deliver:** Opt-in gateway NetFlow/IPFIX/sFlow or validated router adapter; client/IP attribution and optional DNS enrichment.

**Pass gate:** Compare with known gateway flows; no invented URLs, duplicate interface counts or silent traffic capture.

#### B037 — Notifications, UPS and operational alerts

**Depends on:** B008,B016,B029 · **Tracking:** [#16](https://github.com/edworthy/nexus/issues/16) · **Status:** Planned

**Deliver:** Event rules for backup/storage/network failure, mail/webhooks, UPS/power-loss states, quiet hours and audit logs.

**Pass gate:** Inject power/SMART/backup failures; alerts de-duplicate and correct shutdown path verified.

#### B038 — Offsite recovery, restore drills and config export

**Depends on:** B016,B021,B028 · **Tracking:** [#16](https://github.com/edworthy/nexus/issues/16) · **Status:** Planned

**Deliver:** Offsite encrypted copy workflow, tested disaster recovery, Nexus config export/import and 3-2-1 Guardian hints.

**Pass gate:** Restore on fresh server without original pool; keys/tokens protected and recovery evidence recorded.

#### B039 — VPN remote management and optional stronger login

**Depends on:** B006,B037 · **Tracking:** [#16](https://github.com/edworthy/nexus/issues/16) · **Status:** Planned

**Deliver:** Opt-in VPN-only remote administration, device trust review, optional second-factor feasibility and secure access logs.

**Pass gate:** No default WAN ports/UPnP; remote access requires authorized VPN; auth downgrade tests pass.

### 1.0 Stable

Signed deliverables, migration support and full acceptance matrix for only the capabilities actually verified.

#### B040 — Signed updates, migrations and supply-chain audits

**Depends on:** B003,B038 · **Tracking:** [#16](https://github.com/edworthy/nexus/issues/16) · **Status:** Planned

**Deliver:** Signed APT release channel, SBOM/licenses, state backups/migrations, rollback playbooks and supported upgrade policy.

**Pass gate:** Clean update on older test images, failed migration recovery, package signatures and third-party license audit pass.

#### B041 — End-to-end release and hardware compatibility gate

**Depends on:** B001,B016,B021,B028,B033,B035,B039,B040 · **Tracking:** [#16](https://github.com/edworthy/nexus/issues/16) · **Status:** Planned

**Deliver:** Cross-platform installer/backup/restore/storage/security/accessibility matrix, docs, known limitations and candidate release.

**Pass gate:** All claimed platform workflows demonstrated; no unsupported green badges, data-loss regressions or unreviewed high severity security findings.

## Critical path, safe parallel work and decisions

- **No release-gate bypass:** B001 (ISO install) → B003–B007 (packages/Core/privileged boundary/auth/UI) → B010–B013 (inventory, safe backup destination, UrBackup and first Windows backup/restore). B017 may proceed after B013; B014–B016 remain required for full Protection sign-off, and B041 remains the final proof gate.
- **Storage can advance in parallel only after privileged safety:** B022–B025 (mergerfs/drive lifecycle/SMB) require B005/B010 and disposable test disks; B027 duplication backend decision blocks B028 replica writes; B028 verified data copies block B029 Guardian repair claims.
- **Core architecture decision in B004:** the plan presently proposes ASP.NET Core for the unified API, but the existing Recovery/Guardian modules are Python. Prove interoperability or deliberately choose a single core runtime before expanding service code; do not leave competing auth models.
- **Disk ownership decision:** keep OS disk, Drive Extender, active backup repository, database and VM protected volumes separately configured; do not assume SnapRAID is a live backup engine.
- **Optional integration exceptions:** Windows iPXE restoration in B020 and router flow integration in B036 may be reported as *experimental/not supported* if the test gate does not pass, without blocking tested USB/host-only fallback. A failed required restore claim blocks that release.
- **Guardian truthfulness:** B026 may have a functioning real inventory and simulated placement calculation, but cannot show **Protected 2x/3x** until B028 verifies physical independence and integrity and B029 repair state handling.

## Prioritized next builds

1. **B001–B007:** Complete the install, package, secure Core, owner-auth and connected-console foundation. B001 remains the formal release gate.
2. **B008–B013:** Deliver basic truthful host/storage visibility, a safe shared-folder planning slice and one real Windows backup/file restore.
3. **B017:** Start the first Windows USB image-recovery path after B013, while B014–B016 broaden clients and backup operations.
4. **B022–B023:** Continue the requested storage-first work: the B023 alpha3-66 slice configures already-mounted persistent volumes, while B022 import/mount and both builds' VM acceptance remain open. ZFS stays behind separate recovery gates.
5. **B032:** Follow storage with optional Docker/Compose management in a disposable VM.
6. **B034:** Follow Docker with optional KVM/libvirt guest management and a private console.
7. **B024–B041:** Deepen storage, backup, recovery, apps, VMs and connected operations section-by-section, then complete B040–B041 release proof.

## Build changes and planning updates

After each build, change the corresponding entry in [build manifest](../planning/builds.json), add the evidence URL, update [feature inventory](FEATURE_INVENTORY.md), link tests in the owning GitHub issue, and update `README.md` only when the feature's actual implementation supports the advertised claim. Do not advance a build on a prototype-only screenshot.
