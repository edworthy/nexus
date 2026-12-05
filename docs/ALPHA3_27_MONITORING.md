# Alpha3-27 — detailed host monitoring

The Server overview now has an expandable **CPU & graphics details** section.
It builds on the existing authenticated, read-only host metrics endpoint and
continues the Classic Glass appearance introduced in alpha3-26.

## Observations

- CPU activity is calculated from consecutive Linux `/proc/stat` samples for
  each logical CPU thread, not the lifetime total. New, reset or reappearing
  counters warm up before showing a percentage. Failed reads and long gaps do
  not become zero. Up to 128 threads are shown, with an explicit truncation
  notice if more are present. The frequency is the kernel's reported
  `scaling_cur_freq`; it may differ from the actual instantaneous clock.
- For DRM devices using `amdgpu`, the collector attempts read-only,
  device-local hwmon graphics/memory clocks, on-die temperature, reported
  average SoC power, fan RPM and memory activity. Values are attributed only
  to that device and absent, ambiguous, inaccessible or invalid sensors are
  unavailable. The AMD driver's reported SoC power can include the CPU on
  an APU. A valid zero remains a zero. The fan, memory clock and power sensor
  may not exist on integrated graphics.
- Detailed sensors for other graphics drivers are not implemented. Existing
  GPU identification and load cards continue to show their independently
  observed state. This does not add Intel PMU or NVIDIA NVML collection.
- The details are visible to already-authenticated owners and viewers through
  the existing host metrics endpoint. They add no root access, device-node
  access, settings changes or new listener. Expanded data are omitted from the
  existing redacted support bundle. Browser-session trends remain ephemeral.

Kernel reference: [AMD hwmon and power monitoring](https://docs.kernel.org/6.12/gpu/amdgpu/thermal.html) and [Linux `/proc/stat`](https://docs.kernel.org/6.1/filesystems/proc.html).

## Validation boundaries

Unit fixtures verify sampling, reset/hotplug, bounds, sensor units, ambiguous
hardware, redaction and graceful failure; React tests cover measured zero,
missing sensors and older Core responses. Real installed Debian hardware,
systemd sandbox permissions, browser rendering, installation and upgrade
remain acceptance checks. This is a pre-alpha test build.
