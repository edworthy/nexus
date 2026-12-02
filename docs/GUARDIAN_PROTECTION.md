# Nexus Guardian — modern Drive Extender protection

**Date:** 2026-12-02. **Status:** interactive prototype and tested read-only policy planner, not active file duplication.

## What makes it modern

Windows Home Server offered selectable shared-folder duplication. Nexus Guardian expands that idea into a user-visible **Protection Contract** per folder, a **Survival Lab** and a future **verified repair loop**:

- Select 1x, 2x or 3x desired physical copies for individual ordinary shared folders. Targets are not proof that any copies exist.
- Add different-size disks to a mergerfs-backed pool, preview prospective new replica placement, and check if enough space exists.
- Preview losing any one physical disk. Reports exclude all partitions on that failed drive and display where reported copies would be missing.
- Future Guardian: use SMART/capacity signals to recommend early evacuation and a reviewed repair; never silently wipe a disk.
- Future family-heirloom preset: favour photos and documents, while keeping replaceable media at 1x and recommending separate offsite backup.
- Future verified status: per-file manifests, hashes, replicas on different physical disks, verification timestamps, and independent backup/restore evidence.

This combination of failure simulation and evidence-based protection is the proposed modern differentiator. Only the UI and read-only planning calculations exist today.

## Implemented

- [x] Classic Glass Storage -> Nexus Guardian with per-share 1x/2x/3x desired policies.
- [x] Shared Folders -> Policy editor and active-backup/application workload warning.
- [x] Simulated 2/4/8/12/16/20 TB new drives and single-physical-disk failure.
- [x] Read-only Python engine with supplied stable physical IDs, healthy/mounted filters, critical-first order, capacity reservations, drive add/loss what-if mode, and transparent unmet policies.
- [x] Automated tests in GitHub CI (including partitions belonging to the same failed disk and allocation capacity).
- [x] No actual mounts, files, copies, checksums, Samba updates or formatting operations.

[Policy engine](../services/nexus-storage/README.md) | [Interactive Storage demo](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#storage)

## Evidence boundaries

The engine is deliberately conservative: it plans a whole logical folder as one candidate replica which must fit on an eligible destination. A future file-by-file planner may spread files across disks. The engine's placement heuristic is **not** mergerfs's pfrd algorithm.

An input's reported copies are unverified declarations. The engine returns mode=dry_run_only and integrity_verified=false, and no UI may translate a feasible proposal into a green Protected badge. No independent restore test is performed.

The five user-visible states must remain separate:

1. **Desired** copies: what user requests (1–3).
2. **Reported** copies: unverified disk-location claims.
3. **Verified** physical replicas: actual checked hashes and file metadata on independent disks (future).
4. **Repair status**: pending, degraded, repairing, or failure (future).
5. **Independent backup**: a separately verified backup and restore, including offsite destination (future).

## Proposed active worker — not implemented

1. Read-only inventory with WWN/serial and SMART health, never relying solely on /dev/sdX.
2. Reliable copy catalogue with path generations, physical disk IDs, last successful checksums and tombstones for renames/deletions.
3. Constrained worker with staged temporary replica, fsync, checksum/metadata verification, atomic publication and crash-safe queue replay.
4. Copy data in a manner that prevents mergerfs search policy from presenting stale duplicate paths; choose Greyhole for SMB-specific duplication or a carefully designed hidden-replica namespace after tests.
5. Reviewable early evacuation triggered by verified disk-health warnings and policy gaps; don't auto-delete the only healthy copy.
6. Simulate disk loss and safe repair before carrying out any changes. Provide independent backups for critical folders.

Asynchronous file copies are **not** suitable as blanket protection for active VM images, databases, container state or UrBackup's live repository. Offer dedicated protected volumes (validated ZFS mirror or Btrfs RAID1) and independent backups.

## Required tests

- No unattended changes during ISO installation, module installation or boot.
- Correct capacity/identity/health handling, including two partitions of one failed physical drive.
- Full-disk, missing disk, interrupted copy, corrupt file, reboot, failed metadata preservation, hardlink/symlink/ACL/xattr and concurrent updates.
- Content hashing and independent physical replicas before claiming 2x/3x verified.
- Never evacuate a disk if doing so would leave a share with fewer verified copies than requested.
- Separate parity, replica count, pool capacity and offsite backup statuses.
- Use disposable loopback disks/VMs to validate actual write workflows before exposing them.

[Overall Drive Extender plan](DRIVE_EXTENDER.md) | [Issue #14](https://github.com/edworthy/nexus/issues/14)
