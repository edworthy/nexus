# Alpha3-29 — read-only disk activity

Drive Extender's existing disk inventory shows per-device read and write
throughput based on completed Linux block I/O. The panel uses the existing
inventory refresh, normally about 30 seconds; it shows the measured interval
rather than assuming a particular refresh rate.

## Measurement and boundaries

- Each reported, non-conflicting disk uses fixed sysfs `stat`, `dev` and
  `queue/iostats` observations. Linux block-stat sectors are 512 bytes,
  regardless of a drive's logical block size. Rates are delta bytes divided by
  elapsed monotonic time between two samples. The first sample is warming up.
- I/O accounting must be observed enabled. Missing, malformed, disabled or
  inaccessible counters are unavailable. A zero rate is shown only after
  two valid samples have actually recorded no completed I/O.
- Baselines are in memory only and belong to one running Core process. A
  changed name, major/minor, reported identity, sysfs target or capacity,
  missing device, conflicting ID, disabled accounting, counter reset, clock
  rollback or gap exceeding 120 seconds resets the baseline. A sub-second
  refresh remains sampling and retains the previous baseline unless counters
  reset. WWID and serial are rechecked around the counter read, including
  identifiers available only in udev. Identical identifiers and rapid reattachments cannot prove physical
  identity; this is observational and is never an authorisation to format or
  disconnect a disk.
- Rates are whole host block-device counters, not filesystem-cache hits,
  application-level I/O, disk utilisation, latency or proof of drive health.
  Virtual devices can be reported as host block devices. Rates from multiple
  layers must not be added as a physical total. No new persistent history,
  device open, root access, kernel write or storage action is introduced.
- Auth forwards the existing read-only disk inventory response unchanged; old
  Core versions without the optional activity field remain usable. A collector
  error leaves the rest of the disk inventory available. If the optional
  readings would exceed Auth's response-size limit, Core drops the activity
  data and explains this when there is room in the original response.

Kernel references: [block-stat field definitions](https://docs.kernel.org/block/stat.html)
and [block I/O accounting](https://docs.kernel.org/6.18/admin-guide/abi-stable.html).

## Validation boundary

Disposable sysfs fixtures exercise zero, valid rates, units, resets, short and
long intervals, device changes, disappearing disks, identity conflicts,
disabled/missing counters, response-size fallback and error isolation. Tests also
exercise the Core route, Auth proxy and console states. Actual Debian systemd sandbox, physical
and virtual disk behaviour, upgrade/reboot and browser rendering need separate
acceptance testing. No DEB was built for this source change.
