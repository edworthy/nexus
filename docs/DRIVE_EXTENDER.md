# Nexus Drive Extender — mixed-disk pooling, balancing and protection

**Design status:** The alpha3-81 Drive Extender management slice adds guided non-destructive import, persistent mounting, graphical mergerfs setup, application directory allocation, two-step owner authorisation, and checksummed configuration snapshots. It has not been tested on disposable disks or accepted for production. Balancing, replication, parity and evacuation remain planned. **Baseline:** Debian 13.8 (Trixie). **Date:** 2026-12-12.

See [Guardian folder protection and Survival Lab](GUARDIAN_PROTECTION.md) and [tested read-only planning CLI](../services/nexus-storage/README.md).

### B022 guided formatter slice (alpha3-76)

The authenticated owner Storage page now offers an ext4/XFS wizard for one or more unmounted data disks with unique WWID/serial identities. The first current-password reauthentication and typed phrase request a read-only formatter preflight and create a root-only, five-minute one-use plan. After reviewing all disks, a second current-password reauthentication and a typed phrase binding every stable ID consume the plan and request formatting through the fixed setup broker. The formatter rechecks the complete plan before writes and each disk immediately before use. It refuses incomplete or duplicate identities, the active root disk, mounted filesystems, active swap and block devices with holders. It creates one GPT partition and filesystem, then stops: it does not mount the filesystem, import existing data or configure a pool. The slice is implemented but not verified on disposable disks or in a VM; formatting is destructive and multi-disk operations are sequential.

### B024 guided import, mounting, pooling and allocation (alpha3-81)

The owner Storage page imports an unmounted existing ext4/XFS filesystem by its unique physical disk ID and filesystem UUID. It refuses the OS disk, incomplete or duplicate identities, removable/read-only disks, failed SMART, unknown mount state and unsupported filesystems. Import writes a root-owned checksummed Nexus configuration and a systemd mount unit using `/dev/disk/by-uuid/`; it never formats, partitions, copies or moves existing data. No `fstab` entries are replaced.

Every import, pool, allocation or recovery action has two owner password checks. The first requests a read-only preflight and creates a five-minute root-only plan. The console shows the observed change and exact confirmation phrase. The second password check and phrase consume the one-use plan; the helper rechecks the live identity, filesystem and configuration before applying it. Package installation does not import disks or start a storage writer.

Mergerfs setup is graphical and requires at least two imported physical disks, installed `mergerfs`/`fuse3`, and an unused `/srv/nexus-pool` path. It creates a dedicated `.nexus-pool/` branch on each drive and a systemd service bound to the persistent member mounts. This is **file-level pooling**, not block-level JBOD/RAID0 and not redundancy: each file remains on one disk, so a failed member makes its files unavailable.

Application allocation reserves per-service directories for backups, Docker, virtual machines and media and records the target in the managed configuration. It does not relocate existing application data, change service data roots, or claim that a backup is running. Use each application's own configuration to adopt the reserved path after reviewing its existing data.

Before each managed change Nexus stores a root-owned snapshot of the prior config and managed systemd units. The Storage page validates the config checksum, mount UUID/type, unit checksums, pool state, allocation directories and snapshot checksums. Recovery can restore a selected snapshot after a second review; it does not format disks or move user files. A corrupt current configuration can still be recovered from a valid snapshot. Recovery refuses to overwrite a systemd unit whose content no longer matches Nexus's saved checksum.

The workflow is implemented but **unverified on disposable mixed-size disks or in a VM**. Existing B023 terminal-managed pools are not automatically imported or migrated. Balancing, evacuation, replication, parity, network shares and ZFS profiles remain separate work. Mergerfs has no redundancy; maintain independent backups.

## Product promise

Recreate the useful behavior of **Windows Home Server v1 Drive Extender** (WHS released in 2007, based on Windows Server 2003): a single large storage namespace; add or remove different-size disks; distribute files; and optionally maintain multiple copies of **specific shared folders** on physically different drives. Do not describe it as identical to Microsoft's implementation unless proven through testing.

The default Linux engine is **mergerfs** over independent, per-disk filesystems. This is **file-level JBOD pooling**, **not** block-level linear JBOD or RAID0. Optional SnapRAID parity and per-share duplication are separate features with separate recovery semantics.

## Technical engine selection

| Feature | Preferred engine | Important distinction |
|---|---|---|
| Combine 4 TB + 8 TB + 12 TB into one 24 TB raw logical pool | `mergerfs` (Debian Trixie package) over individual ext4/XFS/Btrfs filesystems | Each file lives entirely on **one** disk; cannot create a single file larger than available space on one eligible disk |
| Automatically place new files | `mergerfs` creation policy, configurable `pfrd` or `mfs` following validation | Placement is **not** an operation that moves existing files |
| Redistribute existing files | Guarded `mergerfs.balance` / `rsync` maintenance worker | Opt-in/idle-window, with move plan, dry run, I/O load limits, snapshots or recoverability gates; avoid live open files |
| Optional parity for seldom-changing data | SnapRAID scheduled `sync`, `scrub` and health metrics | Requires dedicated parity capacity at least equal to largest protected data disk; not continuous protection |
| WHS-like 2x or 3x selected-folder copies | Investigate Greyhole's per-share duplication **or** a purpose-built, verified duplication worker using independent per-disk copies | `mergerfs` **does not** enforce replicas; `mergerfs.dup` is a manual/batch tool, not an instant transactional replication engine |
| Always-on high-churn VM, databases, active backup repositories | Separate ZFS mirror/Btrfs RAID1 or other validated protected volumes | Do not recommend SnapRAID parity or batch file-copy scheme for constantly changing files |
| Traditional linear JBOD / RAID0 | Not a default mode | A failed constituent can destroy a shared logical filesystem; avoid preventable pool-wide failure |
| Alternate all-in-one SMB pool + per-share copies | Greyhole feasibility track | Closer to WHS semantics but Samba VFS and MariaDB dependencies complicate generic local storage and upgrades |

**Current package evidence:** Debian 13 Trixie provides `mergerfs` and `snapraid`. Greyhole has an actively updated upstream project with Debian Trixie/Samba 4.22 support, but remains **evaluation-only** until the integration and regression matrix is complete.

## Proposed disk architecture

```text
Debian 13 system disk (OS) — not part of Drive Extender
  /srv/nexus/disks/<stable-disk-id>/         mounted using UUID/PARTUUID
    disk-4tb/           4 TB ext4, individual ordinary files
    disk-8tb/           8 TB ext4, individual ordinary files
    disk-12tb/         12 TB ext4, individual ordinary files
                       |
                  mergerfs (FUSE)
                       |
               /srv/nexus/storage/
                       |
                 Samba shares
              Media, Documents, Photos
```

- Expose each data disk's **physical ID, serial, size, health, filesystem, mount status and percent full**. Use stable `/dev/disk/by-id` or UUID references rather than trusting `/dev/sdX` ordering.
- Total raw logical capacity = sum of data-disk filesystem capacity, **less** filesystem overhead/reserved space. Effective user capacity is further reduced by duplication copies or separate parity disks.
- Pool status must distinguish **online / degraded / insufficient capacity / balancing / replication behind / parity stale**.
- If one disk fails, files stored on remaining individual disks remain accessible **only when those files are independent and uncorrupted**; files unique to failed disk are lost without replication, parity recovery or backup.
- Adding disks is non-destructive **only if already formatted/mounted**. Initial formatting of a blank disk is destructive and requires explicit identification and confirmation.
- Never include OS volume in the pool by default. Do not automatically repartition disks from installer or web UI.

## User flows in the Glass Console

### Drive Extender page (Storage)

A **WHS-style storage overview** containing:
- One large *Nexus Storage Pool* indicator: 24 TB raw in example; available space excludes copies/parity/reserved.
- Individual drive tiles, model/serial, filesystem, SMART health, temperature, physical capacity, % full and active data.
- **Prepare disks first:** inspect stable identity, SMART and mount state; import an existing unmounted ext4/XFS filesystem without formatting, or use the separate destructive formatting wizard; then verify the UUID mount and configuration.
- **Configure the layout second:** choose independent volumes or a mergerfs file-level pool (JBOD-style at the file layer, not block-level JBOD). Offer ZFS profiles only after their capacity, disk-failure and recovery gates pass. Traditional linear JBOD/RAID0 is not the default.
- Drive-remove wizard → calculate remaining per-drive space, evacuate files, verify checksums and copy redundancy, remove branch only after success.
- *Balancing*: default policy on **new writes**, separate **Rebalance existing files** queue with preflight and progress; optional schedule if pool is significantly imbalanced.
- Folder protection selection: **1 copy (no redundancy), 2 copies, 3 copies**, only if physically distinct devices, capacity and an actually implemented/tested replication backend permit the selection. Until then show "Planned / not enabled" rather than a false healthy indicator.
- A separate *Parity* panel (optional SnapRAID) with last sync/scrub and protected/not-yet-protected data; warnings if parity stale.
- Per-share storage policy must distinguish **redundancy (copies/parity)** from **independent backup**.

### Balancing policy

- Initial defaults to evaluate: `category.create=pfrd` (probability weighted by percentage free) vs `mfs` (most absolute free space); choose based on real mixed-capacity disk fixtures and path behavior.
- Existing-file rebalance is explicitly a separate job; upstream `mergerfs.balance` uses file copies/moves via `rsync`. Dry-run before job, protect hardlinks/symlinks/ACLs/xattrs and verify integrity.
- Prioritise low-I/O windows. Never rebalance live databases or VM disks, and avoid rebalancing backup engine data during jobs.
- On a SnapRAID pool, rebalancing or other large moves changes parity state: schedule/check `sync` after the move and show "parity stale" until completed.

### Folder protection (future)

- Greyhole is an especially close WHS alternative for **Samba shares**, because it already supports multiple separate-drive copies per share and its own balance jobs.
- Do **not** claim that `mergerfs + SnapRAID` automatically duplicates specified shared folders; they solve different problems.
- If we retain mergerfs as default, evaluate a tested duplication service: per-file metadata, atomic copy publication, deletion/rename handling, safe queue replay after restart, file-open behavior, drives failing during copying, full-disk rollback, verified independent replicas, and integrity checks. `mergerfs.dup` can be used only as a consciously initiated batch operation, not evidence of continuous 2x protection.
- Mark a share **unprotected / replication pending / protected & last verified** distinctly.

## Installation and upgrade design

- Keep pool management as an **optional `nexus-storage` module** using Debian APT dependencies `mergerfs`, `fuse3`, `smartmontools` and carefully packaged balancing helpers. The B022 formatter remains available as a one-disk local TTY command and also supports a fixed, broker-authorised preflight/commit path; it is never called by package maintainer scripts or given an arbitrary command/path from the web process.
- Installation should provision no disks, add no members and not start storage writers automatically.
- Use a restricted privileged helper; web UI receives inventory and requests **typed, allowlisted actions** only, not shell commands.
- Never overwrite preexisting `fstab`, Samba config or mount flags without an explicit migration/rollback plan; preserve manually managed disks.
- Feature detection, transaction logging, read-only mode and repeated-operation idempotency are required.
- Do not bundle Greyhole in the base ISO until licensing, Samba module compatibility and maintenance behavior are tested.

## Prototype milestones and acceptance gates

**Storage 0.4a — discover + pool:** read-only inventory, safe mergerfs mount/unmount, simulated UI first; then disposable-loopback disk integration test with 4/8/12 GiB images.

**Storage 0.4b — expand/evacuate:** add mixed-size drives without losing other disks; dry-run and real verified evacuation; reject removal when insufficient capacity or copies would be lost.

**Storage 0.4c — balance:** prove new-write placement in multiple policies, run a test rebalance of existing files, interrupt/restart safely and prove checksums, hardlinks, ACLs/xattrs and file ownership.

**Storage 0.4d — duplication:** compare Greyhole vs separate Nexus replication worker; test per-share 1x/2x/3x and single-disk-failure recovery. Do not expose "Protected" before proof.

**Storage 0.4e — optional SnapRAID:** parity sync/scrub/recovery, stale parity messaging and dedicated parity capacity validation on static file fixtures.

**Safety gates:**
- [ ] No automatic storage modification during Debian ISO setup, upgrade or initial Nexus boot.
- [ ] Never identify a drive by `/dev/sdX` alone.
- [ ] Create, remove, interrupt and remount from disposable virtual disks without losing unaffected data.
- [ ] Confirm only **whole uncommitted physical disks** count toward copies: partitions of one disk do not constitute multiple replicas.
- [ ] Verify that losing one data disk never falsely leaves unprotected files labelled "healthy".
- [ ] Reject 2x and 3x copy policies when fewer independent disks or insufficient capacity.
- [ ] Empty/full/missing branches and hardlink/cross-filesystem behavior have regression tests.
- [ ] SnapRAID protection excludes active VM images and constantly updated backup repositories by default.
- [ ] Rebalance of a synced parity pool explicitly refreshes parity before claiming the pool current.
- [ ] Provide independent off-server backups; disk duplication/parity is **not** an independent backup.

## References

- [Original Windows Home Server review — Drive Extender](https://arstechnica.com/information-technology/2007/10/windows-home-server-the-ars-technica-review/)
- [mergerfs official documentation](https://trapexit.github.io/mergerfs/latest/)
- [mergerfs-tools — balance and dup](https://github.com/trapexit/mergerfs-tools)
- [SnapRAID manual](https://www.snapraid.it/manual)
- [Greyhole official](https://www.greyhole.net/)
- [Greyhole upstream releases](https://github.com/gboudreau/Greyhole/releases)
- [Debian Trixie mergerfs package](https://packages.debian.org/trixie/mergerfs)
- [Debian Trixie SnapRAID package](https://packages.debian.org/trixie/snapraid)

