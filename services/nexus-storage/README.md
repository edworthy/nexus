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

The Nexus Suite alpha3-65 also includes a separate `nexus-storage-format` local command. The owner-only web page can prepare its command for ext4 or XFS, but does not execute it. The CLI requires a local root terminal, revalidates unique stable identity and active use, and asks for the exact `ERASE <stable ID>` before creating a GPT partition and filesystem. It does not mount, import, or pool disks. This formatter is implemented but still needs disposable-disk and VM acceptance; it is not part of this policy planner.

[Design and safety requirements](../../docs/DRIVE_EXTENDER.md)
