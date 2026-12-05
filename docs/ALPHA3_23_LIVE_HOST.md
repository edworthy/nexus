# Alpha3-23 — Live Host Readings

## Classic Glass dashboard

The connected overview reuses the original Classic Glass design vocabulary
from docs/prototype/network-preview.svg and docs/prototype/index.html:
compact glazed metric cards, restrained blue/violet/teal accents, header
bands and small trend graphs. The prototype's demonstration figures are
never used in the connected console.

- Actual CPU model from /proc/cpuinfo and manufacturer/product from
  DMI sysfs (no hostnames, serials, UUIDs or PCI addresses collected).
- CPU load, memory, root filesystem, uptime and temperature/service
  observations remain the existing read-only Linux telemetry.
- One card per detected DRM GPU, including integrated graphics. PCI IDs
  are resolved with the optional locally installed pci.ids database;
  missing names fall back to vendor/device ID. Up to eight devices.
- GPU utilisation uses the driver's gpu_busy_percent sysfs attribute.
  AMD amdgpu is the first supported load backend. GPU identification is
  separate from counter availability. Unsupported drivers, missing
  permissions or invalid values remain unavailable, not 0%. This does
  not implement Intel PMU or NVIDIA NVML/nvidia-smi telemetry, and does
  not open /dev/dri or weaken Core's PrivateDevices sandbox. Reported
  VRAM is driver-specific and is not total shared system memory.
- Overview host polling is independent of the 30-second capability,
  storage and network refresh, targeting five seconds while open.
  The graph uses only actual samples from this mounted browser view,
  bounded to 25 samples / two minutes. Missing observations, time
  discontinuities and duplicate timestamps never create invented lines.
  One point displays collecting trend; no synthetic data. Display
  sampled_at and continue to distinguish unavailable from zero.
- Installed build is read by the existing HTTPS Auth service from the
  Debian package database using fixed dpkg-query arguments. The actual
  installed nexus-suite version is preferred, with clearly marked
  nexus-web version for split-package installs. If neither is verifiable,
  show Build unavailable. This works independently of Core, on all
  authenticated pages, including mobile. No branch/version constant is
  substituted; package version is not a claim about in-memory processes.

Core remains unprivileged, all endpoints remain read-only and authenticated
through Auth; support export strips the newly added hardware and graphics
inventory to preserve the prior redacted bundle. No storage, network,
firmware, driver, power or RDP settings are changed.

References:
- https://docs.kernel.org/gpu/amdgpu/driver-misc.html
- https://packages.debian.org/trixie/pci.ids

## Validation

Executed against byte-matched committed source and fixtures:
- Host hardware 7/7: source 35588f5fe1a9157f84eb309598d6192653277361,
  fixture 99ded95762aefd3e15fccb77c584b401f5d60673.
- Installed build 6/6: source 220f30e0a822d17135f2ff60822172e627e5eadc,
  fixture 235390ef7f2befb66f87ed45abe9573660f71d4a.
- Native Node trend/version tests 8/8: source
  c70dc5825ae4bedc8477465e39d2bc7e4a50a253, fixture
  413e240f7cda5e1f8832eea6fb87729792101656.

Full integration Python, React/Vitest, TypeScript, compiled DEB, rendered
browser comparison, Debian 13.8 AMD Renoir iGPU counter accessibility,
additional GPU backends, responsive/theme acceptance and reboot/upgrade
remain pending; GitHub/npm DNS unavailable in the local environment.
Manual-only CI includes the native Node checks, package install verification
and previous full suite. No production service activation or automatic
merge. Prior B011 hardware and other release gates remain open.
