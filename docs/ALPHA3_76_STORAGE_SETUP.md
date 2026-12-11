# Alpha3-76 — Guided storage setup

Suite `0.1.0~alpha3-76` adds an owner-only storage wizard to Drive Extender.
It presents eligible, unmounted disks as unchecked cards with their reported
identity, size and current partition/filesystem observations. The owner can
choose ext4 or XFS and indicate separate-volume or later mergerfs use. ZFS is
shown as unavailable in this build.

## Formatting flow

1. The owner selects one or more disks and confirms that important data is backed
   up. The browser sends a first exact phrase and current owner password.
2. The setup broker asks the fixed storage formatter for a read-only preflight.
   It records a root-only authorization plan for five minutes. The plan includes
   the stable IDs, block device numbers, sizes, filesystem and observed layouts.
3. The page displays each target again. To format, the owner re-enters the current
   password and types `FORMAT <stable ID> ...`, binding the second approval to all
   selected disks. The broker consumes the plan before invoking the formatter.
4. The formatter checks the whole selection against the plan before writing and
   checks each disk again immediately before replacing its partition table. It
   creates one GPT partition and the chosen filesystem on each target.

Both actions require owner reauthentication through Nexus Auth. The browser
cannot choose a command or path to execute. Formatting still erases the selected
drives, so the UI never preselects a drive and excludes mounted, ambiguous,
read-only, removable, unknown-mount and SMART-failed devices. The packaged local
TTY formatter remains available for one disk at a time.

## Scope and limits

The wizard does not mount filesystems, import existing data, configure fstab,
create a mergerfs pool or create ZFS pools. “mergerfs” is a later file-level
pool preference; it is not block-level JBOD or redundancy. ZFS, automated mount
management, multi-disk interruption recovery and disposable-disk/VM acceptance
remain open. Formatting several disks is sequential, so an error on a later disk
may leave earlier disks formatted. The one-use authorization is consumed before
any write; refresh the disk inventory to inspect state after a failure.

The release build includes the React production build, package assembly and
archive/dependency-policy audit. It does not run automated feature tests or
format a physical disk. Test the workflow only on disposable virtual disks
before using it with data-bearing drives.
