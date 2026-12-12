# Project: Nexus — Delivery roadmap

These are **feature gates, not promised release dates**. Existing pre-alpha prototypes/components are recorded separately; a release train becomes complete only after its end-to-end test gate passes.

**Execution plan:** [B001–B041 with dependencies and pass gates](BUILD_BY_BUILD.md) · [108 feature requirements](FEATURE_INVENTORY.md) · [Release QA standards](RELEASE_GATES.md) · [Build tracker JSON](../planning/builds.json) · [Master issue #16](https://github.com/edworthy/nexus/issues/16).

**First active target:** B001 — full ISO build and verified UEFI/BIOS VM clean install. B010/B011 intentionally establish read-only device inventory and a safe backup repository before B012 UrBackup integration, even though advanced Drive Extender ships in the later 0.4 train.

**Feature priority after the foundation gates:** (1) storage: safely import or format selected data disks as ext4/XFS, then configure independent volumes or validated pooling profiles; (2) optional Docker/Compose management; (3) optional KVM/libvirt virtual machines. Disk identity, explicit erase consent and tested recovery remain prerequisites for every destructive storage action.

## Alpha3-80 — Integration, reliability and native console setup

Development source candidate: integrate the maintenance centre into the Classic
Glass navigation, restore the Applications tab and use the existing signed-in
owner session for bounded setup actions. Refresh/review require one click;
package application and reboot require review and backup/workload approval.
Keep disk erase, account changes, separate UrBackup credentials and remote-access
security changes protected. See [Alpha3-80 integration](ALPHA3_80_CONSOLE_INTEGRATION.md).
Full build and disposable Debian 13 acceptance remain pending.

## Linux Client 0.1.0-7 — GTK4 viewport regression

**Source fix ready, real desktop verification pending.** The 0.1.0-6 GTK
Client could display the Classic Glass banner and *Backup setup* heading
but leave the remaining window blank. The vertical `Gtk.ScrolledWindow`
did not have `vexpand` enabled after refactoring from a single child
window to the banner + content box. The new client expands the viewport,
fills content width and avoids selectable static headings. A dedicated
opt-in GTK smoke test verifies actual widget allocation and all three
pages, supplementing the existing headless source and package checks.

Only the standalone client version advances to `0.1.0-7`.
Install and visually check on Debian/Ubuntu GUI endpoints before closing
the regression. The server Suite and backup permissions are unchanged.

## Linux Client 0.1.0-6 — Guided Classic Glass pages

**Source implemented, full build and live GUI acceptance pending.** The
standalone GTK4 backup client replaces its long single-page form with
**Connect**, **Folders**, and **Companion** navigation. The status tile
remains above the sections and uses explicitly qualified UrBackup-reported
connection badges. An unknown/failed probe never leaves an old green
connection state on screen.

The client header shows the version from its own DEB package. A tested
package audit checks the embedded version matches the Debian control
metadata and that the CSS and read-only presenter are shipped. Existing
single-operation PolicyKit approval rules, no-auto-retry pairing and
folder selection restrictions remain unchanged. Linux Client package
`0.1.0-6`; Suite/Web versions remain unchanged.

**Required acceptance:** headless presentation/navigation tests, full
byte-identical client and Suite DEB rebuild, install/upgrade on a Linux
desktop, keyboard navigation and window-resize checks, connected/offline
UrBackup cases and independent backup/restore evidence before claiming
protection.

## Linux Client Classic Glass visual refresh (0.1.0-5)

**Source implemented, graphical installation testing pending.** The standalone
Linux Client now uses the Nexus dark blue banner, native GTK4 status and
setup tiles, matching rounded actions and clearer grouped pairing/folder/tray
steps. The actual GTK4 desktop program and its packaged stylesheet change;
installing the server Suite alone does not update the endpoint UI.
The client remains unprivileged with unchanged local PolicyKit confirmation,
and showing a configured folder is not a verified backup.

Run headless client regression, package audit and fast/full build, then confirm
appearance and accessibility in Debian 13.8 and Ubuntu 26.04 GUI sessions.

## Alpha3-55 — Back Up Now (basic-first development)

**In progress; no backup functionality newly certified.** Build on the
existing client status and confirmed UrBackup start API. Ship one selected
online Linux/Windows **full file backup** request, with owner+CSRF,
client revalidation, restricted one-time credentials, explicit confirmation,
no automatic retries and truthful *accepted/unknown/failed* results.
Follow with optional manual progress refresh; never equate acceptance
with completed or restorable backup. Advanced cancellation and independently
verified restore evidence are separate acceptance gates.

[Alpha3-55 scope and test gates](ALPHA3_55_BACKUP_NOW.md).

## Alpha3-54 — Add Computer and optional Linux tray companion

**Source implemented, pending integrated verification.** The Computers &
Backup console adds a prominent **Add computer** journey that watches
UrBackup's native same-LAN client discovery for a time-limited, user-approved
65-second window. It only displays provider-reported clients and does not
automatically trust an unknown server. Existing cross-VLAN IP-hint and
Internet-client pairing paths remain available with explicit approval.

The standalone Linux Client version 0.1.0-4 adds an optional GTK3/Ayatana
AppIndicator (separate from its GTK4 window). The icon reports local client
connection state and opens backup setup or a user-configured HTTPS console
for authenticated backup/restore access. Login autostart is opt-in. Starting
backup jobs or restoring files directly from the icon is **not yet enabled**.

The roadmap has since advanced to Suite alpha3-76. The Components page
summarises live installed/running/setup state for the core, backup, application,
virtualisation and SMB services. Alpha3-75 adds an initial VM host setup and
existing system guest inventory/start/graceful-shutdown workflow. Alpha3-76 adds
a two-authorisation ext4/XFS storage-format wizard; disk and VM acceptance is
still open; guest creation,
private console and general package updates remain future work. The Linux Client now has
a guided install path and one-use, certificate-pinned setup codes for VPN or
routed-subnet enrollment, with local administrator approval before changing
client settings. Alpha3-73 adds pinned server updates with checksum/package
verification and administrator-approved installation. New enrollments save
the update source; existing clients need one manual bootstrap install. This is
an implemented source slice, not proof of a working VPN connection, client
upgrade, completed backup or restore. OwnTone supports
owner-approved indexing of one read-only music folder and opt-in DAAP/Bonjour
sharing bound to one selected private IPv4 address with generated credentials.
Alpha3-71 adds owner-confirmed start/stop controls for a locally prepared SMB
share. Samba installation, account/ACL setup, actual client access, SMB reboot
and disk-removal tests remain open. Actual DAAP discovery, supported-client
playback and disposable-VM acceptance also remain open. Earlier Alpha3-55–58
backup priorities remain separate planned work and are not evidence of completed
backup or restore. See
[Alpha3-69 music library](ALPHA3_69_OWNTONE_MUSIC_LIBRARY.md) and
[Alpha3-70 DAAP sharing](ALPHA3_70_OWNTONE_DAAP_SHARING.md) and
[Alpha3-71 SMB lifecycle controls](ALPHA3_71_SMB_CONSOLE.md) and
[Alpha3-72 Linux client setup](ALPHA3_72_LINUX_CLIENT_SETUP.md) and
[Alpha3-73 Linux client updates](ALPHA3_73_CLIENT_UPDATES.md).

See [Alpha3-74 component status](ALPHA3_74_COMPONENT_STATUS.md) for its live
observations, current update boundary and a suggested safe per-component update
workflow.

[Alpha3-54 scope and QA](ALPHA3_54_ADD_COMPUTER_TRAY.md).

## Alpha3-53 — automatic backup management and local folder review

**Source implemented; live UrBackup acceptance pending.** Nexus Console
owners can review per-client file schedule, exclusion globs and maximum
backup-count retention, then approve bounded changes with an up-to-date
policy revision, restricted credentials and strict post-save readback.
The existing server scheduler remains responsible for actual backup jobs.
Windows image policy, global settings and server repository are unchanged.

The standalone GTK4 Linux Client 0.1.0-3 adds a clipboard report of the
local UrBackup directory list. Nexus allows an owner to review this report
beside the selected computer, but does **not** misrepresent a pasted report
as authenticated client attestation or proof of a completed backup.
Maximum counts are not days of retention and reductions may lead UrBackup
to prune old backups.

[Alpha3-53 management scope and QA](ALPHA3_53_BACKUP_MANAGEMENT.md).

## Alpha3-52 — guided Linux server pairing and truthful connection status

**Implemented in source, pending real Desktop/UrBackup acceptance.**
The standalone Nexus Linux Client 0.1.0-2 adds GTK4 server hostname,
Internet-client port (default **55415**, distinct from web **55414**),
server-generated client name and auth key, one-time local consent and
PolicyKit-backed settings submission. Only a fresh client reporting no
existing server can be paired; unknown or already-connected states are
blocked and failures are never silently retried.

The GUI distinguishes Internet connectivity from an empty server list,
checks for a matching provider-reported connected server and improves
UrBackup backup-directory table parsing. **No backup or recovery is
verified** just because client pairing settings are accepted. Client
keys remain under UrBackup management, and the upstream set-settings
CLI briefly receives its key in process arguments. More secure upstream
credential handling is a hardening goal.

[Alpha3-52 scope and QA](ALPHA3_52_LINUX_PAIRING.md).

## Alpha3-51 — local Linux client GUI (first usable path)

**Built prototype, pending Debian/Ubuntu desktop acceptance:** standalone
`nexus-linux-client_0.1.0-1_all.deb` with GTK4 folder picker, per-change
local consent, authenticated fixed PolicyKit helper and read-only UrBackup
client/status/folder inspection. The client does not require terminal commands
for routine folder setup. It intentionally supports only regular, non-hidden
home subfolders; it never writes server configuration or starts a backup.

**Next milestones:** Alpha3-52 guided server pairing/connection assurance;
Alpha3-53 effective folder/schedule verification; Alpha3-54 independently
verified file restores; Alpha3-55 simple consolidated protection dashboard.
No machine is called **protected** until a real job and restore test pass.

[Alpha3-51 scope, QA and constraints](ALPHA3_51_LINUX_CLIENT_GUI.md).

## Alpha3-50 — console-first backup setup and dark default

Glass now defaults to **dark mode** (including initial login/setup), with
light mode still selectable. The owner gets a simple **Set up automatic
backups** form to select an observed client, choose files or a supported
Windows C: image, select a safe scheduling profile and confirm one
per-client policy save. Auth checks owner+CSRF, fresh client identity,
restricted provider permissions, fixed localhost, a bounded settings
allowlist, cooldown and server readback; no general settings, backup
destination, users, client files or raw settings can be modified.

**Critical distinction:** server schedule readback is not proof that
source paths, actual automatic jobs, global Windows image availability,
repository safety or independent restores work. Linux UrBackup
**cannot perform image backups**. See
[Alpha3-50 console setup scope and QA](ALPHA3_50_CONSOLE_BACKUP_SETUP.md).

### Next: Nexus local Linux GUI/helper for genuine one-click setup

Develop a **locally installed graphical client helper** (GTK4 on
Debian/Ubuntu first), with a guided folder picker, locally approved
privileged UrBackup folder changes, secure server pairing, effective
backup scope and schedule status. Pair this with console-driven
policy/retention and a proof-of-restore status. The helper must never
run arbitrary shell commands received from the server. Separately
prototype/test Linux whole-system recovery (ReaR or a validated
alternative), because UrBackup Linux image backups are unsupported.

## Alpha3-49 — Easy Linux backups: set up once, UrBackup schedules later

Simplify Alpha3-48's Linux workflow to a three-stage quick setup, a fixed
one-time local sudo folder command to copy, actionable LAN/VLAN discovery
guidance for `servers: []`, one explicit checkbox + button for the
first full-file request, and collapsed advanced diagnostics. UrBackup's
normal server policy—not a Nexus cron task—handles subsequent
incremental/full backups once a real client and repository are connected.
Preserve the original owner/CSRF, explicit backend confirmation,
rate limiting and source/restore verification boundaries.

**Real first-run feedback:** the Linux folder was successfully added
with `sudo`, but the local client currently reports no discovered
server and no completed backup. Prioritise client discovery and actual
server scheduling verification before further advanced backup features.

[Alpha3-49 scope, QA and limitations](ALPHA3_49_LINUX_EASY_SETUP.md).

### Next Linux UX gate — true single-click pairing

An optional, **locally installed** Linux GUI/helper should let users
select protected folders, approve client/server identity, connect using
a short-lived pairing mechanism, and hand recurring scheduling to
UrBackup. Nexus must confirm actual server configuration and a real
successful restore before it displays "Protected". This is a *future
design gate*, not a feature in Alpha3-49.

## Alpha3-48 — Linux file backups (B015 basic first)

Add Linux to the owner-only Computer Backups platform selector. The first
Linux client path covers official portable client onboarding, snapshot and
backup-directory considerations, operator-confirmed client selection,
an exact `START LINUX FILE BACKUP` full-file start through the existing
owner/CSRF and 60-second cooldown API, and the previously integrated
progress, history, job warnings, local restore-file comparison and
manual evidence views. The Windows workflow remains supported.

This introduces **no remote Linux software installation**, image backups,
privileged new service or automatic OS inference from client names.
See [Alpha3-48 Linux scope and acceptance](ALPHA3_48_LINUX_FILE_BACKUP.md)
and the [backup client matrix](BACKUP_CLIENTS.md).

**Source implemented.** Full build and disposable Debian 13/Ubuntu
Linux backup + independent restore are required before declaring B015
accepted. B011 repository/SMB sign-off remains separate.

## Alpha3-47 — unblock fast/full build and add --preflight

Fix the outdated Alpha3-46 source integration assertion that still required
the removed `test_b012_urbackup_clients.py` fast-mode selector. The real
fast build now correctly executes the complete Auth test suite. Add a
dependency-light `bash ./build-next-deb.sh --preflight` command for Python
syntax, integrated source and Auth integrity guards **before** Node and
Debian package dependencies. Exercise the actual command in regression
tests and run it as a separate early CI step.

See [Alpha3-47 build and acceptance guide](ALPHA3_47_PREFLIGHT_BUILD.md).
**No installed-system release or Windows restore acceptance is claimed.**
The next stage remains full build reproducibility and Debian 13/Windows
backup recovery testing rather than expanding the unverified feature set.

## Alpha3-46 — integrate stacked backup features and repair build gates

Integrate source from Alpha3-41–45 **directly into main**, because their
original pull requests merged into predecessor branches rather than main.
Add an early integration-completeness check, run all Auth safety tests in
fast mode, eliminate duplicate TypeScript compilation and repair the
full Debian install workflow's stale Alpha3-25/older Core package pins.
See [Alpha3-46 integration and QA](ALPHA3_46_INTEGRATION_BUILD.md).

**This is a release-engineering increment.** Feature scope remains the
one-time UrBackup observations, owner-confirmed file start, history,
diagnostics, SHA-256 comparison, manual evidence and fleet overview.
It does not sign off a real Windows backup or recovery, SMB access,
disk selection, or an installed Debian release. Require fast+full CI and
disposable Debian 13/Windows acceptance before calling the build stable.

## Alpha3-45 — consolidated Computer Backups overview

Replace the duplicate status client list with a compact, authenticated,
one-time fleet overview showing selected-client drilldown, provider-reported
recent file backups, client attention, unknown states and 30-minute
snapshot expiry. All classifications are **UrBackup observations only**;
history/logs/restore evidence remain separate, owner-authorised checks.
No backend privileges, automatic polling or backup success claims.
See [Alpha3-45 implementation and QA](ALPHA3_45_BACKUP_FLEET_OVERVIEW.md).
**Source implemented, complete build and Windows restore still unverified.**

### Integration gate before additional backup features

Alpha3-40 through Alpha3-45 are stacked source branches. Before declaring
Computer Backups complete, merge in dependency order with full package
CI and real Debian 13 + Windows client backup and independent restore
acceptance. Keep B011 storage/SMB checks open until physically tested.

## Alpha3-44 — privacy-filtered job warnings and errors

The Computer Backups page can now request selected-client UrBackup
`logs` warning/error **counts** through a one-time restricted account.
No raw log messages, file paths or other-client activity are exposed.
The provider's limited recent list supports failure triage but cannot
verify backup completion or recovery success. See
[Alpha3-44 scope and QA](ALPHA3_44_BACKUP_LOG_DIAGNOSTICS.md).
**Source implemented; full build and installed-system testing pending.**

## Alpha3-43 — recovery evidence review without false success

Join the selected Windows client's UrBackup recent file-backup metadata
with its local original-vs-restored SHA-256 comparison, require explicit
operator assertions for backup source and different restore destination,
and allow opt-in copying of a minimal JSON evidence summary. Evidence
remains local and **never sets backup integrity or restore verification
to true**. No backend privileges or provider controls are added.
See [Alpha3-43 scope and QA](ALPHA3_43_RECOVERY_EVIDENCE.md).
**Source implemented; complete release and real Windows acceptance pending.**

## Alpha3-42 — recent file-backup activity and warnings

Add a one-time authenticated read of UrBackup `lastacts`, filtered to the
selected client and to limited file-backup metadata (record ID, kind,
reported size and duration). A separate `status` snapshot exposes clear
offline/old/missing/problem and nonzero-issue warnings without granting
`browse_backups` access or exposing provider logs. A provider history entry
is **not independent evidence of a completed and restorable backup**.
See [Alpha3-42 QA](ALPHA3_42_HISTORY_WARNINGS.md).
**Source implemented; full build and Windows acceptance pending.**

## Alpha3-41 — observed file progress and local restore-content comparison

A one-time owner-authorised read of the UrBackup `progress` API now shows
file-backup actions for the selected Windows test client, with separately
scoped `status` and `progress` permissions. A local browser-only SHA-256
comparison can test whether two disposable original/restored files have
matching bytes without uploading them. No backed-up file provenance or
successful restoration is automatically certified. Source implemented,
installed-system acceptance pending.
See [Alpha3-41 QA](ALPHA3_41_PROGRESS_RESTORE_CHECK.md).

## Alpha3-40 — one confirmed Windows file-backup start

A Nexus owner may request one `full_file` backup for an explicitly selected
online client with one-time UrBackup credentials and exact confirmation. The
backend verifies current provider identity and adds a short cooldown.
**Acceptance and independent restore remain unverified**; status reports
request acceptance only. See
[Alpha3-40 implementation and QA](ALPHA3_40_CONFIRMED_BACKUP_START.md).

## Alpha3-39 — Windows first-file-backup basic workflow

The Windows first-backup guide is in source, alongside the B012 UrBackup
status panel: operator-selected client, live reported file timestamp, clear
failure/age states and a manual restore-check procedure. It never launches
backup actions or asserts independent restore. See
[Alpha3-39 scope and QA](ALPHA3_39_WINDOWS_FIRST_BACKUP.md).
**No installed Windows backup/restore has been signed off.**

## Latest basic-first source increment

Alpha3-38 adds one-time owner-authorised UrBackup client status and last-reported
file/image backup timestamps using a dedicated status-only account. This is
**implemented/unverified**, not proof of completed backups or restores. Client
credentials are never stored by Nexus. See
[Alpha3-38 scope and QA](ALPHA3_38_URBACKUP_CLIENT_STATUS.md).
B011 real SMB-client/destination testing and B012/B013 actual backup/restore
acceptance remain outstanding.

## Faster delivery: basic function first, detail second

Build each section in two passes. First deliver one small, usable end-to-end path for a single supported setup. Then add broader platform support, options, automation and operational polish. This shortens feedback loops without weakening the existing B001–B041 acceptance gates: a basic slice stays **implemented / unverified** until its full gate passes.

Keep the secure install, package, Core, authentication and console foundation (B001–B007). After that, use this section-first sequence. Independent work can proceed in parallel once its declared dependencies are met; risky disk, network and restore work remains confined to disposable test systems until accepted.

| Area | Basic function first | Build out in detail |
|---|---|---|
| Host and storage visibility | B008–B010: truthful live host readings, network status and read-only disk inventory. | More host diagnostics, long-run history, device edge cases and installed-system validation. |
| Shared folders | B011: review a mount, stage an inactive preview, then allow the owner to enable/disable a locally provisioned share after reauthentication, typed confirmation and server-side revalidation. No browser account/ACL provisioning or client-access claim. | B025: multiple shares, ACLs, quotas, rollback, and Windows/Linux access tests. |
| Backup | B012–B013: detect/manage one compatible server and prove one Windows file backup plus file restore. | B014–B016: broaden client OS support, then scheduling, exclusions, retention, quotas and restore workflows. |
| Recovery | B017: prove one Windows image restore from USB on a blank UEFI/GPT test disk as soon as B013 passes. | B018–B021: network boot, Linux rescue, Windows PXE evaluation and recorded restore rehearsals. |
| Drive Extender | B022: Alpha3-76 adds the first owner-facing ext4/XFS disk-format wizard with two separate owner reauthentications and a five-minute, one-use server-side preflight plan; disk writes are still unverified on disposable drives. Mount management is open. B023 configures already-mounted independent volumes or a mergerfs file-level pool; ZFS remains behind separate acceptance gates. | B024–B031: evacuation, balancing, full share permissions, verified duplication, repair and parity options. |
| Applications | B032: alpha3-67 implements owner-mediated optional Docker/Compose setup and one sample with persistent data; Debian 13 disposable-VM lifecycle acceptance remains open. Alpha3-68 adds OwnTone service management; alpha3-69 adds one read-only music folder and live index status; alpha3-70 adds private-IPv4-only opt-in DAAP/Bonjour with separate generated passwords; alpha3-71 adds guarded owner start/stop for a locally provisioned SMB share. | B033: reviewed catalogue, multiple apps, upgrades, rollback and data restore; Music Server Alpha3-59–60 continues with Nexus web player and output acceptance gates. DAAP/SMB client and discovery acceptance is still open. |
| Virtualisation | Alpha3-75 implements the first B034 slice: clean Debian 13 amd64 host setup and owner-confirmed management of existing system guests. Next: create one Linux guest, configure storage/network/resources and add a private console after B031. | B035: snapshots, backup and tested VM recovery. |
| Connected operations | Start with one truthful local alert for an observed failure after B008, B016 and B029. | B036–B039: gateway flows, broader alert rules/UPS, offsite recovery and opt-in VPN management. |
| Stable release | No partial stable claim. | B040–B041: signed updates, migration/release hardening and the complete cross-platform acceptance matrix. |

### Delivery rules

- Keep each source increment to one visible workflow and its required API/CLI boundary; reuse the same Core/Auth/Glass patterns.
- Establish one honest happy path and actionable failure states before adding configuration breadth. Prefer a supported test profile over a simulated success badge.
- Keep privileged operations local and explicit. The console may start or stop only a locally provisioned SMB share through the fixed root broker after owner reauthentication, typed confirmation and CLI revalidation. It does not install Samba, create SMB accounts, grant ACLs, prepare disks or alter network/firewall rules.
- Begin the first Windows USB recovery work after B013; do not make it wait for B014/B015 client breadth or B016 scheduling/retention detail. B016 still gates full Protection sign-off and B041.
- Keep B001 as the formal release gate. Alpha/source slices can gather feedback sooner, but they do not replace install, upgrade, security or restore acceptance.
- Record basic slices as **implemented / unverified**. Mark a numbered build done only after its original pass gate and evidence are complete.

| Version | Codename | Objective | Acceptance gate |
|---|---|---|---|
| 0.0 | Foundation | Plan, CI, package design, API contract, threat model | Docs and architecture review complete |
| 0.1 | Genesis | Optional Debian 13.8 GNOME/Calamares ISO + modular DEBs, then secure Nexus Core and real Console | Boot/install/reboot/upgrade in disposable Debian VM; auth and telemetry for Core |
| 0.2 | Protection | UrBackup managed clients: Windows, macOS, Debian/Ubuntu, Arch and Fedora; optional Time Machine | File restores tested per OS; Windows image test, macOS Time Machine validation |
| 0.3 | Recovery | Optional netboot.xyz/iPXE PXE service, ReaR Linux and candidate UrBackup Windows recovery, with USB fallback | Network boot + blank-disk restore tested per advertised profile |
| 0.4 | **Drive Extender** | WHS-style mixed-size mergerfs pool, guarded balancing/evacuation, optional SnapRAID and verified per-share duplication | Non-destructive installation; real tests of add/remove, balancing, failure handling and claimed copy counts |
| 0.5 | Applications | Optional Docker/Compose catalogue plus an independent native OwnTone-based Music Server | App lifecycle/data restoration plus tested DAAP library/client, web-player and optional speaker compatibility |
| 0.6 | Virtualisation | Optional KVM/libvirt and Windows guests | VM lifecycle and recovery test |
| 0.7 | Connected | Offsite backups, alerts, secure VPN access | Offsite recovery exercise and security review |
| 1.0 | Stable | Signed deliveries, docs, reliability and security | Test matrix, repeatable restoration and upgrades |

## Version 0.1 checklist

### B009 — Host network live + historic data (CI passed)

- [x] Sample real Linux RX/TX bytes using monotonic 10-second deltas; classify physical, wireless, bridge, VLAN and virtual interfaces without double-counting in physical totals.
- [x] Store bounded 5-minute and hourly samples in a separate private Core StateDirectory SQLite database, with 24-hour and 7-day windows.
- [x] Handle NIC disappearance, negative/reset counters, reboot ID changes, suspend gaps, stale data, timezone-safe epoch buckets and a failed history DB.
- [x] Fixed read-only Core endpoints exposed via authenticated, localhost-only B006 HTTPS; owner/viewer reading allowed; no root Helper access.
- [x] Glass overview live RX/TX and network page with truthful per-interface table, 24h/7d traffic-volume charts, missing-data gaps and source/destination limitation text.
- [x] [B009 CI passed](https://github.com/edworthy/nexus/actions/runs/46967734156): Python, React, TypeScript, browser tests, audited reproducible Core/Auth/Web packages.
- [ ] Validate controlled iperf3 bytes/rates on Debian 13, historical persistence across real service reboot, bridge/VLAN physical sums and actual Firefox/Chromium accessibility.
- [ ] Client/source/destination traffic and network gateway export remain **B036** optional, not B009.

[B009 quality gates](B009_QA.md) · [Network issue #11](https://github.com/edworthy/nexus/issues/11).

### B008 — Real read-only Linux host telemetry (source published; CI passed)

- [x] Core Linux CPU/RAM/uptime/temperatures/root-filesystem/service telemetry, unavailable states and redacted diagnostics.
- [x] Auth fixed-loopback authenticated telemetry + owner-only diagnostic report, connected Glass readouts.
- [x] [B008 CI passed](https://github.com/edworthy/nexus/actions/runs/46966439072) for actual source and packages.
- [ ] Debian 13 installed-VM systemd/permissions/host sensor and browser validation.

[B008 acceptance checklist](B008_QA.md).

### B007 — Connected Classic Glass frontend

- [x] React/TypeScript console source connected to same-origin B006 authenticated HTTPS endpoints.
- [x] Role-aware login and account screens, responsive blue-glass layout, light/dark, accessible focus and status labels.
- [x] Replace sample health with real Core capability state; explicitly label unverified/unintegrated modules.
- [x] B007-compatible Auth static asset serving whitelist and CSP; no browser connection to root Helper.
- [x] Web-only DEB + package audit and 65 local Python HTTPS/static/package tests pass.
- [ ] GitHub React/Vite TypeScript/browser/DEB build completes; commit and review transitive npm lockfile.
- [ ] Debian 13 GNOME/headless real browser, accessibility and package-upgrade tests; prerequisite VM gates.

[Web source](../web/nexus-web/README.md) · [QA](B007_QA.md) · [Issue #4](https://github.com/edworthy/nexus/issues/4).


### B006 owner onboarding, local HTTPS, sessions and roles — pre-alpha

- [x] Optional `nexus-auth` Debian package and unprivileged local HTTPS listener on `127.0.0.1:8768`; not auto-enabled or started.
- [x] No default owner/password. Root-readable 15-minute bootstrap secret and pinned-certificate local-console `nexus-auth-setup` create exactly one initial owner.
- [x] Self-signed localhost/IP SAN TLS identity with private 0600 key, explicit renewal limitation, origin/host validation and no LAN bind.
- [x] Private SQLite account/session DB, salted PBKDF2-HMAC-SHA256 hashes, 8-hour secure cookies, CSRF headers, login throttle and session revocation.
- [x] Explicit owner/viewer roles: viewers read only; owner manages viewers and can inspect password-free local account events.
- [x] Authenticated fixed-loopback read-only Core capabilities; no proxy to privileged B005 Helper, disks, Docker, backup or router.
- [x] **51 local B006 tests passed** including real HTTPS API and package reproducibility; `nexus-auth` added to read-only Debian package audit and CI.
- [ ] Verify account creation, package lifecycle, stable TLS/certificate, logout and real web browser on disposable Debian 13 GNOME/headless VMs.
- [ ] Complete B001–B005 VM acceptance before marking B006 Done; B007 adds the Glass login UI and future broker/security work remains separate.

[Auth instructions](../services/nexus-auth/README.md) · [B006 QA](B006_QA.md) · [Issue #5](https://github.com/edworthy/nexus/issues/5).

### B005 Secure Operations helper — pre-alpha

- [x] Separate opt-in root-owned systemd package with private AF_UNIX socket; no HTTP access or Core write endpoint.
- [x] Fixed, schema-validated root-only peer credentials; rejects network, shell, disk/UUID and arbitrary service targets.
- [x] Two-phase, time-limited single-use consent restricted to `systemctl try-restart nexus-recovery.service`; plans never execute.
- [x] Application-append-only hash chain and fsync audit; refuses corrupt logs, but **not** immutable against root compromise.
- [x] Reproducible Debian package, safe conffile and no automatic service enable on install.
- [x] 31 B005 tests + 30 B004 Core regressions passed locally; combined package auditor passed.
- [ ] Test root socket, actual service restart, non-root rejection and log integrity on disposable Debian 13 GNOME/headless VMs.
- [ ] Complete B001–B004 dependencies and record systemd security review before marking B005 Done.
- [ ] B006 must implement a separate authenticated owner/session broker; HTTP Core has **no** privileged endpoint today.

[Implementation guide](../services/nexus-helper/README.md) · [QA gate](B005_QA.md) · [Issue #18](https://github.com/edworthy/nexus/issues/18).



### B004 Nexus Core API and configuration schema

- [x] Accept Python stdlib + SQLite Core runtime and document ADR-005 with boundaries to Recovery and Guardian.
- [x] Add `nexus-core_0.1.0-1_all.deb`, hardened systemd unit, local-only service and read-only `nexus-core-status` CLI.
- [x] Versioned local API, fixed Recovery probe and honest missing-module states; HTTP write methods disabled.
- [x] Transactional SQLite v1/v2 migrations, checksum ledger, pre-upgrade local snapshot and fail-closed future schema handling.
- [x] 30 local API/schema/packaging tests plus live localhost HTTP smoke; deterministic DEB archive rebuilt identically.
- [ ] Debian 13 GNOME/headless VM install, reboot, modified-config upgrade and removal checks, with B003 prerequisite gates.
- [ ] No remote admin, authentication, TLS or privileged disk operations before B005/B006.

[Core source](../services/nexus-core/README.md) · [B004 QA gate](B004_QA.md) · [Core issue #2](https://github.com/edworthy/nexus/issues/2).


### B003 safe DEB install, upgrade and config preservation

- [x] Pin Recovery/Welcome/Headless versions and deterministic source timestamp in one manifest.
- [x] Recovery DEB 0.1.0-3 uses Debian service helpers; initial install starts only under a running systemd instance and upgrade uses `try-restart` (not force-start).
- [x] Preserve administrator-edited `/etc` files as declared conffiles, including GNOME autostart and headless login hint.
- [x] Preserve operator-created rescue images on remove/purge; no unattended storage or DHCP actions.
- [x] Read-only `dpkg-deb` policy auditor detects unsafe special files/privileges and untracked `/etc` configuration.
- [x] 56 installer/packaging tests and 7 Recovery tests passed locally, including byte-identical repeated DEB builds.
- [ ] Install the earlier Recovery DEB, edit configuration/create a dummy rescue file, then upgrade to 0.1.0-3 in a disposable Debian 13 VM.
- [ ] Validate actual systemd service enable/disable, apt purge/reinstall, retained operator data and reboot.
- [ ] Complete B001/B002 installed-VM prerequisites before B003 is marked Done.

[Full B003 acceptance checklist](../installer/B003_QA.md) · [Packaging issue #3](https://github.com/edworthy/nexus/issues/3).



### Installer build 0.1.0-alpha1 (separate from Nexus Core)

- [x] Source builder for Debian 13.8 GNOME ISO using upstream live-build.
- [x] Calamares and Debian d-i live-mode package configuration staged.
- [x] Build `nexus-recovery` and `nexus-welcome` DEBs offline and stage in ISO root filesystem.
- [x] GNOME first-login launcher and local recovery console link.
- [x] 15 installer and 7 recovery local tests passed.
- [x] B001 source: full Ubuntu 26.04 Docker ISO GitHub Actions workflow; ISO structure/sha256 verifier and non-destructive BIOS/UEFI QEMU screenshot smoke tooling.
- [x] B001 offline verification: 27 installer/QA tests and 7 recovery service tests passed locally.
- [x] **Build GNOME ISO** on Ubuntu 26.04 in GitHub Actions; ISO/sha256, El Torito BIOS+UEFI structure and firmware boot-screen tests passed in [B001 run](https://github.com/edworthy/nexus/actions/runs/46937072752).
- [ ] Complete real Calamares disk installation/reboot in BIOS and UEFI VMs; artifact success alone does not satisfy B001.
- [ ] **Boot** on disposable x86_64 UEFI and BIOS VMs and validate Calamares installation.
- [ ] After install verify first-login welcome, service startup, local-only access and APT upgrades.
- [ ] Audit image signing, Secure Boot support and installer error handling.

See [installer source](../installer/README.md). The alpha is **not** a complete working backup appliance or a verified ISO.

### B002 installer profiles — implementation in progress

- [x] Add `--profile gnome|headless` to existing actions, with GNOME still the default.
- [x] Separate headless Debian live-build package list and staging directory; console-first Debian Installer path with no Calamares/GNOME package selection.
- [x] Build `nexus-headless_0.1.0-1_all.deb`: local login hint and read-only `nexus-status`; no SSH server or default Nexus credentials.
- [x] Add headless full ISO Ubuntu 26.04 Actions workflow and fail-closed QA artifacts.
- [x] 42 installer/profile and 7 recovery offline tests passed.
- [ ] Build and structurally validate a real headless ISO, then boot and install to disposable BIOS and UEFI VMs.
- [ ] Reboot installed headless Debian, verify service, status CLI, APT and no unauthorized remote listeners.
- [ ] Complete B001 acceptance before B002 can be signed off.

[Detailed B002 test gates](../installer/B002_QA.md) · [Issue #17](https://github.com/edworthy/nexus/issues/17).


- [ ] Define API schema, privilege boundary and first-run auth flow.
- [ ] Create solution/source scaffold and CI.
- [ ] Build unprivileged `nexus-core` systemd service.
- [ ] Implement CPU, RAM, network, storage and uptime telemetry.
- [ ] Port Glass Console into version-controlled web source.
- [ ] Connect UI cards to real APIs; proper unavailable/error states.
- [ ] Package `nexus-core`, `nexus-web` and optional desktop launcher.
- [ ] Test install/upgrade/remove in clean Debian 13 headless and GNOME VMs.
- [ ] Document admin setup, safe access and logs.

## Version 0.2 checklist

- [ ] Evaluate UrBackup server/client versions and upstream integration interfaces.
- [ ] Define client enrolment and trust model.
- [ ] Show backed-up clients and age of last successful backup.
- [ ] Manage scheduled file backups and supported Windows images.
- [ ] Support official macOS UrBackup client enrolment on Intel and Apple Silicon with Full Disk Access guidance.
- [ ] Offer optional separate Samba Time Machine backup share with tested recovery instructions.
- [ ] Enrol Arch Linux portable client (record rolling-release snapshot and AUR differences).
- [ ] Enrol Fedora portable client (SELinux enforcing and Btrfs-default test fixture).
- [ ] Publish [client support matrix](BACKUP_CLIENTS.md) with distinct file, image and bare-metal recovery statuses.
- [ ] Browse/restore individual files in disposable test clients.
- [ ] Define disk space/retention and alert behavior.

## Version 0.3 checklist

- [ ] Package optional `nexus-recovery` service with self-hosted netboot.xyz/iPXE menu and safe Debian 13 install/upgrade lifecycle.
- [ ] Offer wizard for existing DHCP next-server/boot-file options, opt-in proxyDHCP lab mode or iPXE USB bootstrap; never start a competing DHCP server automatically.
- [ ] Serve version-pinned BIOS/UEFI bootloaders and integrity-checked recovery images; display Secure Boot, Ethernet and RAM limitations.
- [ ] Publish ReaR `OUTPUT=PXE` rescue images and successfully network-boot a Debian x86_64 UEFI rescue.
- [ ] Validate current UrBackup Restore Stick network boot before enabling Windows iPXE recovery in normal mode.
- [ ] Require disk identity and explicit on-target confirmation; retain USB/ISO fallback.
- [ ] Validate Windows image recovery onto blank UEFI disk.
- [ ] Track implementation details in [netboot.xyz/iPXE recovery design](NETWORK_RECOVERY.md).
- [ ] Develop ReaR-assisted Linux restore flow with supported ext4/LVM/UEFI matrix.
- [ ] Store recovery material securely and document secrets.
- [ ] Publish verified OS/filesystem/boot mode compatibility chart.
- [ ] Simulate failed and interrupted restore; error handling.

## Version 0.4 checklist — Drive Extender

### Guardian 0.7 prototype and read-only planner

- [x] Editable requested 1x, 2x, 3x per ordinary share in Glass Console Storage and Shared Folders.
- [x] Add/lost disk what-if preview, reporting reduced physical capacity, reported copies and hypothetical new placements.
- [x] Python policy-engine dry-run on supplied sample data; physical-disk independence and conservative reserve checks.
- [x] Automated storage policy tests via GitHub Actions.
- [ ] Read actual physical inventory + copy catalogue and verify integrity (not just reported locations).
- [ ] Select/test real duplication backend and atomic, resumable multi-copy repair worker.
- [ ] SMART-aware reviewed evacuation proposals and offsite backup awareness.
- [ ] Verify folder 2x/3x against an actual failed disk in a disposable VM.
- [ ] Add Nexus storage package to Debian installer only after safe write-path QA.

See [Guardian design](GUARDIAN_PROTECTION.md) and [issue #15](https://github.com/edworthy/nexus/issues/15).



- [ ] Read-only physical disk inventory, SMART/temperature, serial/UUID, capacity and membership labels.
- [ ] Samba share create/edit/remove with ACL rights, no hidden writable pools.
- [ ] Install `nexus-storage` optional Debian package without formatting or mounting unapproved disks.
- [x] B023 local command to configure independent mounted volumes or a mergerfs service for already-mounted ext4/XFS disks, with a dedicated pool path and persistent-mount dependencies (alpha3-66; unverified).
- [ ] Mixed 4/8/12 GiB disposable fixtures; verify per-file placement, failed-member/unmount behavior and reboot recovery before enabling the production gate.
- [ ] Wizard: import existing filesystems and add formatted drives; B022 has an implemented/unverified local ext4/XFS formatting command with exact stable-ID confirmation, but does not mount or pool the disk.
- [ ] Wizard: capacity-checked disk evacuation, checksum verification and safe removal.
- [ ] Separate existing-file rebalance job with plan, bandwidth limits, progress, interrupted-job recovery and parity-staleness reporting.
- [ ] Dedicated 1x/2x/3x per-share duplication **evaluation**: Greyhole vs validated Nexus replication worker; do not claim protection before hard failure tests.
- [ ] Optional SnapRAID for **static** files, with sync/scrub and parity at least as large as the largest protected data disk; exclude active backup/VM/DB.
- [ ] Separate ZFS mirror/Btrfs RAID1 study for active protected workloads.
- [ ] Validate capacity and degraded states with simulated lost disk, bad SMART, full filesystem, failed file move and insufficient replicas.
- [ ] Expose independent backup warning, disk-identity confirmation and install/upgrade non-destructive guarantees.
- [ ] Documentation and tests in [Drive Extender plan](DRIVE_EXTENDER.md).

## Later stages

- **0.5:** Docker Engine/Compose optional integration, vetted templates, persistent volumes and permissions.
- **0.6:** KVM/libvirt VM workflows, Windows guest setup, backup and console access security.
- **0.7:** notifications, offsite backups and secure opt-in access.
- **1.0:** hardening, signing, installer QA, restore test matrix, licensing and documentation.

## Order of operations

The critical path is **Debian packages → secure core → Glass Console/real status → client backup → verified recovery**. Storage provisioning, containers and VMs are parallel optional workstreams after the foundation is trustworthy.
