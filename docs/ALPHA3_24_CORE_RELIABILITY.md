# Alpha3-24 — Core startup reliability

## Confirmed regression

On the Debian HM60 Ryzen 4600H test host, alpha3-23 Core repeatedly exited
with "Refusing to open a symlinked database path". systemd had created
/var/lib/nexus-core -> private/nexus-core for DynamicUser and StateDirectory.
The operator confirmed the legitimate root-owned link and temporarily
configured /var/lib/private/nexus-core/state.sqlite3. Core then reported
schema 2 ready and Glass showed real CPU, RAM, AMD Renoir GPU and sensor
readings. This is acceptance evidence for the workaround, not for alpha3-24.

## Fix

- Preserve DynamicUser, StateDirectoryMode=0700, PrivateDevices and all other
  Core sandbox controls. Normalize only the exact default systemd-managed
  database alias, with expected STATE_DIRECTORY context, link ownership,
  exact target, private directory permissions and service UID. The explicit
  private-path workaround remains supported. All other symlinked ancestors,
  database files and SQLite sidecars are refused. No state move, deletion,
  ownership change or config rewrite. Network history uses the same
  canonical directory.
- Type=notify, NotifyAccess=main: initialize and verify the database, start
  the loopback API and verify its health before announcing readiness. Exit
  status 78 for validation failures prevents automatic retry; transient
  failures have bounded restart attempts. No automatic timer reset of failed
  Core. The timer may start an inactive, enabled Core when 8767 is unoccupied,
  independent of TLS clock plausibility. Disabled/masked Core is not enabled.
- Restore already-enabled Core and Recovery at package upgrade, including
  formerly failed services. Respect Debian service policy and preserve
  disabled/masked settings. Postinstall checks Core API readiness and emits
  an explicit warning on failure, rather than claiming a successful start.
- Service status uses a bounded batched systemctl show by exact unit identity.
  If the restricted Core observer cannot read a status, an authenticated owner
  can receive a fixed read-only fallback through the existing peer-verified
  setup controller. Missing or failed observations remain unknown; viewer
  access does not gain the privileged fallback. No arbitrary systemctl commands
  or service mutations through this endpoint.
- System Health displays observed Core readiness, API/schema and unit exit
  status. The overview provides a local diagnostic command, reports the Debian
  point release if exposed by /etc/debian_version, isolates optional GPU/host
  identity probe failures and uses a smaller welcome banner.

Run after installing:

    sudo nexus-doctor core-check
    curl -sS --max-time 5 http://127.0.0.1:8767/api/v1/health

The local command exits successfully only when the observed unit is active
and the fixed Core API returns a valid ready response. If it fails, inspect:

    sudo journalctl -b -u nexus-core.service -n 80 --no-pager

Do not change ownership, remove the SQLite files, disable DynamicUser,
or reverse the previously successful configuration workaround.

## Verification

16/16 targeted tests passed on exact Git blobs:
- nexus_runtime.py adfb1ece7a6783a866380d2d130137e9053b695a
- nexus_service_state.py b668c1c0005641fddf89f3da4d996c9ec50faf93
- test_runtime_reliability.py 963c197c01254942c33b19d56281e5adebe987be

Includes retained SQLite contents and inode, fresh/relative/absolute
systemd layouts, unsafe aliases and sidecars, private permissions, real
Unix datagram readiness, HTTP health contract and systemctl result parsing.
Additional integration, telemetry, Auth and recovery fixtures added to manual
CI but not run here. GitHub DNS prevents full local checkout; no full DEB,
live systemd/ID-mapped mount, browser, upgrade or reboot verification in this
sandbox. Test both default and direct-path config on Debian, with existing
SQLite settings and network history retained. No merge or host mutation.
Advanced telemetry/history and B011 storage acceptance remain separate.

## Follow-up: alpha3-25 CPU team identity (dashboard refinement)

The host identity row includes a compact Team Red / AMD or Team Blue / Intel
badge and matching CPU-card accent, derived exclusively from the kernel's
observed CPU vendor_id (AuthenticAMD or GenuineIntel). Missing, mixed or
unrecognized values leave the badge absent. Graphics vendor is independent;
no setting changes, no model-name guessing, no new support-bundle identifier.
The rest of the Classic Glass theme is unchanged. Both themes have dedicated
badge contrast colors. Eight hardware tests and nine Node presentation tests
passed on byte-matched committed files (hardware source 1fa0e5ccc8a181e6c00b39bb715d3552fb18a742,
fixture 530abe78a8bb9e0396a36b5a437e72e8dbe7e37a; presentation source
8fbf34017466a94a8f2d16453b4c13fd049dbdf0, fixture e707a42f5205bbdc1b52da495738ebf9d9475c16).
React integration and rendered light/dark responsive appearance still need verification.
