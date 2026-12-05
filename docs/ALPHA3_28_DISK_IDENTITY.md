# Alpha3-28 — disk inventory identity checks

The Drive Extender inventory is an observation view; it cannot authorise a
storage action or establish that a disk is suitable for backups.

## Changes

- Compare every reported WWID and serial for collisions, including a secondary
  serial on a disk that also has a WWID. Equivalent 16- or 32-digit hexadecimal
  WWNs with common `0x`, `eui.`, `naa.` or `wwn-0x` prefixes compare as the
  same reported identifier. Comparisons are case-insensitive; a conservative
  conflict can require manual investigation even if a device treats case as
  significant.
- Common unknown, empty, all-zero and all-F hardware placeholders do not become
  stable IDs. A duplicate identifier withholds the stable ID and any associated
  SMART verdict. The optional SMART sampler also declines to probe disks
  without an eligible reported identity.
- When the 128-disk inventory limit is exceeded, the displayed inventory is
  explicitly incomplete and cannot assert uniqueness or associate SMART data.
  An unreadable `/sys/class/block` directory is unavailable, not an observed
  empty inventory. Invalid or non-finite SMART snapshot timestamps are ignored.
- The web console reports disk counts, identity conflicts and SMART states
  separately, shows an incomplete-inventory warning, and exposes the reported
  WWID and serial for inspection. Counts concern displayed observations only.

These checks use cached/read-only OS metadata and cannot prove identity,
physical independence, real disk health, backup safety or safety to format a
particular device. USB bridges and unusual drivers may omit or duplicate IDs.
Existing separate SMB physical-disk and filesystem revalidation is unchanged.
No disk format, mount, share, SMART self-test or privileged action is added.

## Verification boundary

Fixtures exercise duplicate primary and secondary IDs, equivalent WWN forms,
placeholder IDs, the inventory cap, unreadable sysfs, malformed timestamps,
SMART-association withholding and the existing SMB identity checks. Actual
hardware/USB bridge behaviour, installed Debian upgrades, SMART probe sandbox
permissions and browser rendering require separate acceptance testing.
