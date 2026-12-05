# Alpha3-22 — Hardware & Performance

## Ryzen 4600H / Debian 13

GNOME's native performance profile and CPUFreq's performance governor are
different. The daemon may advertise only balanced and power-saver when it
cannot use a CPU/platform-specific backend. Some Zen 2 CPUs use the legacy
ACPI driver when CPPC is unavailable or not exposed. The actual driver's
identity, supported governors, firmware profiles and operating state must
be measured rather than inferred from a CPU model.

References:
- https://sources.debian.org/src/power-profiles-daemon/0.30-2/README.md
- https://docs.kernel.org/admin-guide/pm/cpufreq.html
- https://docs.kernel.org/admin-guide/pm/amd-pstate.html

## Glass

Server Setup > Hardware & performance uses a dedicated owner-only status
endpoint and only polls the hardware snapshot while that tab is mounted.
The existing setup broker, owner reauthentication, CSRF and same-origin
checks govern the two mutations. The snapshot includes:

- CPU model, logical CPUs, P-state driver status, CPUFreq policy driver,
  governor, advertised governors, reported/hardware frequencies, min/max
  configured and hardware limits, energy performance preference and boost;
- advertised native profiles, driver names and reported degraded state;
- firmware ACPI/class platform profile choices and DMI manufacturer, model,
  board, BIOS version/date (no machine serials);
- Linux RAM/swap, readable temperature/fan sensors, DRM graphics IDs and
  driver-reported utilisation/VRAM/power level;
- bounded block-device capacity/model/scheduler/readonly/rotational state,
  physical network link/driver/speed/duplex/carrier and AC/battery status.

Unknown observations are not zero. Inventory is bounded and not exhaustive.
See existing disks/network/power pages for more detailed domain-specific
information. No fan/thermal/boost/voltage/firmware/boot or disk settings
are modified, no firmware CPPC or amd_pstate mode is forced.

## Controls

Native profiles use the existing running power-profiles-daemon through
powerprofilesctl and may only select a profile it currently advertises.
No automatic daemon installation, activation or replacement.

A distinct legacy ACPI CPU governor control is offered if all observed
policies are acpi-cpufreq and share the requested safe governor. The native
daemon must either be absent or positively report only placeholder drivers,
and known competing tuning service states must be clear. Modern EPP-based
drivers stay under their own profile manager. No driver/module loading or
frequency limits are modified. Direct governor changes are runtime only:
they are not reapplied after reboot. They can increase power use and heat;
they are not proof of sustained boost, and kernel/firmware limits remain
in force. Each write is checked; a partial failure attempts to restore the
previous values without overwriting an observed concurrent external change.
Other tools can still change the runtime configuration later.

Local CLI (only when the respective setting is advertised and admitted):

    sudo nexus-hardware status
    sudo nexus-hardware profile --value balanced --confirm 'PROFILE NEXUS HARDWARE'
    sudo nexus-hardware governor --value performance --confirm 'GOVERNOR NEXUS HARDWARE'

No profile/governor change is made automatically by installation.

## Verification

11 isolated tests passed using source and fixture matching the committed
Git blobs f4b788fc9d3cdcb3f49d45b916c0b020167fe9ed and
b0a131059e2cea189f07033aaef3815ffd2dbad2. A read-only inventory invocation
also returned valid JSON in the sandbox (no CPUFreq policies or active
native profile service there). No real CPU policy, systemd service, storage
or production host was changed.

Acceptance still requires the full Python/TypeScript suites and DEB build,
Debian 13 package upgrade and a real owner-authorised browser action,
including native and legacy CPU cases, competing manager refusal,
reboot/runtime reset, actual frequency/thermal observations and RDP/web
continuity. GitHub DNS prevented a full local checkout. Prior GNOME native
RDP, power/wake and B011 hardware gates remain open. No automatic merge.
