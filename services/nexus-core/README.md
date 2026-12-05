# Nexus Core — B004 (pre-alpha)

**Implemented source and DEB; real Debian 13 installed-VM QA pending.** The first single-process Nexus Core is a **Python 3 standard-library** API with guarded SQLite migrations, accurate per-module capability reporting, and a systemd service which can run without Recovery/Guardian/Docker/UrBackup. This resolves the earlier proposed ASP.NET Core backend for Genesis: existing Recovery and Guardian code is Python, and adding .NET now would add a large runtime and duplicate integration patterns. We can revisit based on benchmarks, but **only one component will own authentication and system configuration**.

## Build on Ubuntu 26.04 or Debian 13

From the Nexus repository root:

```sh
python3 -m unittest discover -s services/nexus-core/tests -v
./services/nexus-core/packaging/build-deb.sh ./out/nexus-core
python3 installer/qa/package_audit.py out/nexus-core/nexus-core_0.1.0-1_all.deb
```

The result is `nexus-core_0.1.0-1_all.deb`. This package is **not yet integrated into the ISO** pending B001–B003 installed-VM validation. Install only on a disposable Debian 13 system:

```sh
sudo apt install ./out/nexus-core/nexus-core_0.1.0-1_all.deb
systemctl status nexus-core --no-pager
curl -fsS http://127.0.0.1:8767/api/v1/about
curl -fsS http://127.0.0.1:8767/api/v1/capabilities
nexus-core-status
```

The service is **localhost-only**. There is no remote web console, login, HTTPS endpoint or privileged command interface in this build. Do not expose or reverse proxy the unauthenticated pre-alpha API to another machine or the public internet.

## API contract (read-only)

| Endpoint | Purpose | Important limit |
|---|---|---|
| `GET /healthz` | Process liveness, plain text | Not a database integrity or module health check |
| `GET /readyz` | DB version/integrity readiness | `503` when missing/corrupt/unrecognised |
| `GET /api/v1/health` | JSON readiness and current schema | Does not imply any backup/restoration succeeded |
| `GET /api/v1/about` | Version, schema, security state | Explicit `authentication: not_implemented` |
| `GET /api/v1/capabilities` | Typed module states, no fake healthy services | Recovery adapter only checks its fixed localhost endpoint |

All POST/PUT/PATCH/DELETE requests are refused with `405`; no CORS/credentials/default accounts; strict loopback binding; reject unapproved Host headers and arbitrary query parameters. No module can register arbitrary executable code or user-provided URLs.

## SQLite migrations and safety

- Database lives at `/var/lib/nexus-core/state.sqlite3` under a systemd-managed private `StateDirectory=`, with DB file mode 0600. WAL and foreign-key constraints enabled.
- Schema v1 creates a migrations ledger and `settings`, schema v2 adds future `module_preferences`. **No HTTP API mutates them yet.**
- Migrations are transactional, recorded with SHA-256 checksums, and validated on startup. Older DBs receive a separate local SQLite backup before migration. Unknown future schemas or mismatched migration ledgers stop startup; **never silently reset or downgrade an existing database**.
- This local pre-upgrade snapshot is not an independent disaster recovery backup. Later B038 adds export/offsite restoration and B040 adds signed migration/rollback procedure.
- Operator-edited `/etc/nexus-core/config.json` is a Debian conffile. On package removal, the service stops, but its `/var/lib/nexus-core` data is **not** automatically deleted by package scripts.

## Module boundaries

The B004 capability catalogue covers Core, Recovery, UrBackup, Drive Extender, Guardian, network flows, applications and VMs. The Recovery adapter reads **only** the existing local Recovery status JSON. If reachable, it is labelled **`detected_unverified`**—not "PXE configured" or "bare-metal recovery tested". Guardian's existing policy planner remains a separate **dry-run** tool, not a replication daemon. Missing optional packages cannot stop Core from starting.

Next: B005 audited, allowlisted privileged helper; B006 first owner login, HTTPS and authenticated sessions; B007 connected Glass interface. This unprivileged Core is an API foundation, **not** a complete secure management server.

## Validation checklist

- [x] Local API unit/integration tests, POST rejection, unknown hosts and missing module tests.
- [x] SQLite v1→v2 migration, preservation, checksum, future-schema and corruption tests.
- [x] Reproducible, conffile-aware Debian package and safe systemd lifecycle script tests.
- [ ] Install/upgrade/remove in GNOME and headless Debian 13 VMs; verify service starts only when configured and never binds a LAN interface.
- [ ] Power-loss/kill interruption followed by DB integrity and migration recovery.
- [ ] B001/B002/B003 installer and package acceptance gates passed.
- [ ] Add an authenticated front-end (B006/B007) before enabling remote management.

[Core issue #2](https://github.com/edworthy/nexus/issues/2) · [B004 build plan](../../docs/BUILD_BY_BUILD.md) · [Architecture decisions](../../docs/DECISIONS.md)

## B008 real host telemetry integration (source built; VM QA pending)

**`nexus-core_0.1.0-2_all.deb`** adds `nexus_telemetry.py`, loaded from a fixed sibling path because Core's Debian systemd unit runs `python3 -I`. Run the B008 tests in `docs/B008_QA.md`. After installing on disposable Debian 13 hardware:

```sh
curl -fsS http://127.0.0.1:8767/api/v1/metrics
curl -fsS http://127.0.0.1:8767/api/v1/diagnostics
```

Real kernel CPU deltas (first sample *warming_up*), memory, uptime, root filesystem, optional hwmon/thermal sensors, OS/kernel, and fixed Nexus systemd active states are returned as **read-only local** JSON. `diagnostics` excludes raw logs/identifiers and redacts raw sensor names. No IP/MAC, personal files or disk SMART are collected; B010 handles physical disk inventory, B009 traffic history. Calls are intended for the B006/B008 same-origin Auth gateway, not public reverse proxy. The **VM upgrade and browser acceptance tests remain outstanding**.

## B009 host-only live and historic network traffic (pre-alpha)

`nexus-core_0.1.0-3_all.deb` adds the **read-only** `nexus_network.py` sampler; it uses `/proc/net/dev` cumulative RX/TX bytes and `/sys/class/net` to separate physical NICs from bridge, VLAN, bond and virtual overlays. The systemd Core process remains unprivileged, binds to **localhost only**, and samples every ten seconds. **First samples are warming up**, counter resets and unobserved downtime create gaps instead of invented rates.

Nexus stores only measured interface byte deltas and observed sample durations in `network-history.sqlite3` under `StateDirectory=nexus-core` (mode `0600`). Five-minute history covers 24h; hourly history covers seven days; data retention is bounded. Database schema corruption/future versions cause **network monitoring to become unavailable**, not a wipe or a Core outage. No IPs, MACs, DNS, destinations, or packet content is read.

Core routes: `/api/v1/network/live`, `/api/v1/network/history/24h`, `/api/v1/network/history/7d`. These unauthenticated **loopback-only** read endpoints must not be made public; the B009 Auth HTTPS gateway routes implement the protected browser boundary. [Build tests](../../docs/B009_QA.md).

## B011 local SMB share planning — v0.1.0-alpha3-7 (dry-run only)

Core `0.1.0-8` adds **`nexus-smb-plan`**, a normal-user, read-only preview tool that consumes the already-mounted Linux destination observations from `nexus-backup-targets`:

```bash
nexus-backup-targets --json
nexus-smb-plan --target /srv/backup-drive --share PrivateBackups --user backupuser --minimum-free-gib 100 --json
```

It accepts **only existing approved-for-review** (not approved-for-write) mount observations and returns either `manual_review_required` or `blocked`. The command enforces strict share and dedicated username validation, rejects reserved/system accounts, checks the mounted volume and free space, and proposes a **read-only, named-user-only, non-browsable and guest-disabled** SMB policy. The result always states `automatic_configuration_approved=false`, `independent_physical_disk_verified=false` and `changes_performed=false`.

The dry run **never generates a deployable Samba configuration, creates a user, sets ACLs, enables `smbd`, opens a firewall, creates a repository, formats or writes to a disk**. It does not require Samba to be installed. An invalid argument exits with an error; an unsafe or nonexistent mount prints warnings and exits status `2`. A no-warning result is still **not approval**. See [B011 acceptance checklist](../../docs/B011_QA.md).


## B011 inactive Samba configuration staging — v0.1.0-alpha3-8

Core `0.1.0-9` additionally packages `nexus-smb-stage` for *offline*, opt-in review of a private SMB configuration proposal:

```bash
# Prints a read-only example without modifying any local file.
nexus-smb-stage preview --target /srv/existing-disk --share PrivateBackups --user backupuser --minimum-free-gib 100

# **Only after** reviewing the mount, account and storage identity:
sudo nexus-smb-stage stage --target /srv/existing-disk --share PrivateBackups --user backupuser --minimum-free-gib 100 --confirm 'STAGE PrivateBackups OFFLINE'

# Undo the inactive preview. Never touches a live Samba daemon.
sudo nexus-smb-stage discard --share PrivateBackups --confirm 'DISCARD PrivateBackups PREVIEW'
```

The root-only stage writes only a `0600` JSON preview under `/var/lib/nexus-smb-stage` (`0700`), not an enabled `smb.conf` include; it refuses unsafe paths, forged approvals, untrusted mount observations, overwrites, symlinks, weak permissions, and insufficient capacity. The installer does not run it, there is **no Samba runtime dependency**, no automatically created account and no network port opened. A warning-free preflight still **does not** establish independent physical-disk identity, secure ACLs, backup protection or a functioning SMB share. See [B011 QA](../../docs/B011_QA.md).

## B011 experimental isolated Samba service (alpha3-13)

The Core package contains a disabled-by-default `nexus-smb.service`, a separately opt-in 5-second mount guard, root-only `nexus-smbctl` (prepare/activate/disable/rollback/remove-share), `nexus-smbaccess` (dedicated credential and mount-root ACL), and `nexus-smbrepo` (empty repository preparation without formatting). A local GET-only `/api/v1/smb/status` endpoint feeds the authenticated Glass status card and lists only safe inactive-preview filenames. Core's `nexus-smb-status` supplementary group can list filenames but cannot read root-only preview files. Post-install setup prepares only this metadata directory; it never stages or activates shares. No HTTP endpoint can start Samba, modify ACLs or accept a password.

**This remains experimental source** until real Debian 13 testparm/systemd tests and Windows/Linux SMB3 denial, access, disconnect, reboot, rollback and restore pass. Package installation only ships the units; it never invokes Samba or enables any network listener. Refer to [full B011 operator workflow](../../docs/B011_SMB_MANAGEMENT.md) and [QA acceptance evidence](../../docs/B011_QA.md).
