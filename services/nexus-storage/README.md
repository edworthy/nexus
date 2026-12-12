# Nexus Guardian — Drive Extender policy planner (0.4 pre-alpha)

This is a real, **read-only** planning library/CLI for the WHS-inspired Drive Extender roadmap. It checks whether selected folders could obtain 1x, 2x, or 3x copies on **independent physical drives**, given a *supplied* inventory, drive health/mount status and free capacity. It can also simulate the loss of one physical disk or addition of a fresh drive. It does not discover disks automatically or create, move, duplicate, hash, mount, format, or remove any file or drive.

## Try it on Debian 13 or Ubuntu 26.04

Run from the repository root:

    python3 -m unittest discover -s services/nexus-storage/tests -v
    python3 services/nexus-storage/policy_engine.py services/nexus-storage/sample-inventory.json
    python3 services/nexus-storage/policy_engine.py services/nexus-storage/sample-inventory.json --fail-drive drive-4tb
    python3 services/nexus-storage/policy_engine.py services/nexus-storage/sample-inventory.json --add-gib 8192

The JSON results show **reported** independent copies, **proposed** placements, unmet policies and available space after reservations. A proposal is never labelled as real protection, and input copy declarations are never independently verified by this module. Use disposable, anonymised sample inventory; do not supply secrets or sensitive filenames.

Inputs are in **GiB**, not TB. Drives require stable IDs and a *physical* identifier such as WWN/serial; two partitions on one disk cannot count as independent. Simulating a drive failure excludes every partition on that physical device. Folder priority is critical, normal or archive; desired copies 1–3. Placement uses a deterministic most-space-left-first heuristic, **not** mergerfs' actual pfrd policy.

## Not yet implemented

- No file scanner, copy verification, transactional replication or monitoring agent.
- No real mergerfs branch add/remove, disk evacuation, balancing or SnapRAID.
- No authentication, API daemon, disks or Samba wiring.
- No automatic SMART-triggered migration or actual restore testing.

Future backend integration needs physical disk inventory, a verified-copy catalogue, constrained privileged worker, crash-safe copy queues, and separate off-site backup status. **Never represent this output as proof of protection.**

The Nexus Suite includes a separate `nexus-storage-format` command for destructive filesystem creation. The owner-only web page requires two current-password checks, an independent-backup acknowledgement, and exact typed confirmations before it can format a disk. The formatter revalidates stable identity and active use; it remains separate from importing an existing filesystem.

The alpha3-81 Suite also packages `drive_extender.py` as `nexus-drive-extender`. The owner-only Drive Extender page can import an existing, unmounted ext4/XFS filesystem without formatting, create a persistent UUID-based systemd mount, create a mergerfs file pool, reserve application directories, validate managed state, and recover a saved configuration. Each change requires two owner password checks and a one-use review plan. Application reservations do not move existing data or change application data roots. MergerFS has no redundancy. This workflow has not yet been accepted on disposable disks or in a VM; see [the feature guide](../../docs/DRIVE_EXTENDER.md).

[Design and safety requirements](../../docs/DRIVE_EXTENDER.md)

