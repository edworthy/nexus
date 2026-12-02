# Project: Nexus — Architecture

**Status:** B004 Python Core implementation available; integrated secure production architecture remains in development.

**Build integration note:** [Feature inventory](FEATURE_INVENTORY.md), [granular build execution](BUILD_BY_BUILD.md) and [release quality gates](RELEASE_GATES.md) track the accepted implementation sequence. **B004 accepted a Python 3 standard-library Core API (ADR-005)**, with SQLite schema tracking and read-only module detection. This replaces the earlier proposed ASP.NET Core runtime. B005 has an isolated root-only Helper and B006 now adds a separate local HTTPS authentication gateway; **an authenticated privilege broker is not yet shipped**. The diagrams below depict the **target** end state rather than functionality already shipped.

### Implemented B005 privilege boundary (pre-alpha)

- Unprivileged, read-only B004 `nexus-core` continues at `127.0.0.1:8767` and **does not** have permission to connect to the B005 privileged helper.
- B005 `nexus-helper` is a separate, **opt-in** root service with a private `AF_UNIX` socket. `SO_PEERCRED` allows **root UID 0 only** until a separately reviewed authenticated broker is built after B006.
- Strict fixed-action protocol: plan → exact operator consent + single-use expiring token → one `systemctl try-restart nexus-recovery.service`; no user-controlled executable, flags, disk target, file path or DNS target.
- Fsynced append-only **hash-chain audit log** detects accidental/malicious alteration, but is not immutable against a compromised root account; independent signed/WORM audit is future work.
- No new HTTP/remote management, no automatic DNS/DHCP changes, no filesystem formatting, mounting or replication.
- See [B005 design and package](../services/nexus-helper/README.md) and [security acceptance matrix](B005_QA.md). Full installed-VM validation remains outstanding.

### Actual pre-alpha service topology (B004/B005/B006)

- `nexus-core` (B004): unauthenticated **read-only** API on `http://127.0.0.1:8767`, not LAN exposed.
- `nexus-auth` (B006): separate local-only **HTTPS** gateway at `https://127.0.0.1:8768` with first-owner bootstrap, cookies, CSRF, RBAC and fixed-Core capabilities proxy. No remote/WAN binding and no graphical login yet.
- `nexus-helper` (B005): **root-only Unix socket**; Auth/Core do not connect to it; still requires a reviewed owner-to-privilege broker.
- The following system overview describes a **future connected** implementation, not the working topology. See [B006 QA](B006_QA.md) and [ADR-017](DECISIONS.md).

### B007 Connected Glass and local HTTPS boundary (pre-alpha)

The compiled React/TypeScript Glass Console is a separate optional `nexus-web` DEB with no daemon or credentials. B007-compatible `nexus-auth` serves the UI from `https://localhost:8768/console/` on **loopback only**, with strict static allowlisting and CSP. Account/Core status requests stay on the same HTTPS origin and require B006 sessions and role checks. B004 Core remains an unauthenticated **local-only read-only** service; browser clients never connect directly to port 8767. B005 root Helper remains inaccessible from the web.

The standalone 158 KB Classic Glass demo still has example fixtures; the actual B007 application **never imports them**. Status cards display only what Core reports, with separate unverified, unavailable and unknown labels. Real CPU/network monitoring, Drive Extender and backup integration are later builds. Full Debian installed-VM and browser security QA remain open.

### B008/B009 implemented host-observability path (pre-alpha)

```text
Linux /proc, /sys and systemd (read-only)
       |                               |
B008 host sensor collector       B009 network sampler
       |                               |-- private bounded SQLite history (5m/1h)
       +------------- B004 Core local API :8767 --------+
                              |
                 B006 Auth HTTPS :8768 (session required)
                              |
                     B007/B008/B009 Glass Console
```

B009 collects only **host NIC byte counters**, with physical/wireless totals excluding bridge/VLAN/bond/virtual overlays. Its persistent 5m/1h history has a separate schema and degrades gracefully when unavailable. No IPs, MACs, packet contents, DNS or remote destinations are captured. It provides live per-interface rates and aggregated physical NIC history; **per-client and website attribution is NOT implemented** and requires optional gateway telemetry B036.

No listener on LAN/WAN, no B005 privileged Helper integration, and no disk provisioning. [Network QA](B009_QA.md) · [Design](NETWORK_MONITORING.md).

## Overview

```text
GNOME launcher (optional)            Any LAN browser
              \                       /
               \          HTTPS      /
                    Nexus Web UI
                         |
               Authenticated HTTPS API
                         |
                  nexus-core
        (unprivileged; structured logs)
           /         |         \
   Read-only     versioned       audited
   telemetry     adapters        operations
      |          /  |  \             |
 Debian host  UrBackup Samba Docker  privileged helper
                           libvirt  (allowlisted actions)
```

The UX must remain usable if Docker, GNOME, UrBackup or KVM is not installed. Services advertise capability discovery (available / not installed / unsupported / error / running).

## Components

### `nexus-web`
- Static compiled React/TypeScript assets, served locally via the backend or a locked-down proxy.
- Classic Glass design; contrast and screen-reader support; responsive layout.
- Typed API client; no root-level credentials or arbitrary command execution.
- Explicitly label/demo-mode data when displaying fixtures.

### `nexus-core`
- Python 3 standard-library read-only HTTP API on `127.0.0.1:8767`, Debian `nexus-core` DEB and sandboxed systemd unit with DynamicUser and private StateDirectory.
- SQLite migrations v1/v2 with checksum ledger and local upgrade snapshots. No remote user data, backup payloads or credentials stored yet.
- Read-only fixed-localhost Recovery adapter and a capability catalogue that never reports unverified Guardian replicas as protected.
- **Now:** B005 root-only Helper and separate B006 HTTPS Auth gateway exist. No trusted bridge between Auth and Helper is implemented; B004's read-only HTTP API remains loopback only. Do not expose Core on the LAN.
- Resource APIs read Linux system interfaces and invoke narrow subsystem adapters.
- Systemd watchdog/health endpoint and structured, redactable diagnostic export.
- Versioned APIs; authenticate management actions and restrict remote exposure by default.

### `nexus-helper`
- Separate privileged service with a fixed allowlist of operations (e.g. query SMART, set Samba share, manage selected services).
- Unix socket or D-Bus with strict peer authentication and policy checks; no generic run-command endpoint.
- Request validation, device-path canonicalization, immutable audit entries and explicit consent tokens for destructive operations.
- Test handling of symlinks, shell metacharacters, race conditions and privilege escalation.

### Packages
- `homeserver-nexus` = metadata/meta package
- `nexus-core`, `nexus-web`, `nexus-desktop` = initial packages
- `nexus-backup`, `nexus-storage`, `nexus-docker`, `nexus-vm` = later opt-in integration packages

Debian packages must specify `Depends`, `Recommends`, `Conflicts` and service behavior accurately. Do **not** embed interactive, destructive disk operations in postinst scripts. Default GNOME installation is supported, but required dependencies must not pull the desktop onto headless installations.

## Backup architecture

1. Nexus discovers and integrates UrBackup via a version-aware service adapter, **not** by directly editing its private database.
2. Client support varies. Windows file and image workflows must be tested independently from Linux file and snapshot-dependent image workflows.
3. Recovery is a separate feature with bootable USB/ISO **and optional netboot.xyz/iPXE PXE** menus; Linux rescue uses ReaR `OUTPUT=PXE` on validated profiles. The UrBackup restore stick's PXE compatibility must be tested before enabling Windows network restore.
4. VM backups initially use native libvirt/QEMU capabilities or supported guest tools; PBS is evaluated separately rather than assumed to be a drop-in backend.
5. No single globally deduplicated backup store is promised across UrBackup, ReaR and other optional engines.

## Storage and apps

- Inventory: `/proc`, `/sys`, udev, lsblk, smartmontools, and supported filesystem APIs, with permission boundaries.
- Shares: Samba and validated POSIX/Windows ACL mapping.
- **Drive Extender pool (first-class):** mergerfs over separately mounted stable-ID disks; safe new-file placement plus independently initiated/scheduled balance/evacuation worker. Samba shares view the pooled mount.
- **Protection is optional and separate:** SnapRAID scheduled parity for static/archive files; test Greyhole's per-share Samba duplication vs verified Nexus file-copy worker before offering selectable copy counts. No implied auto-duplication from mergerfs.
- **Protected high-churn workloads:** evaluate separate ZFS mirror / Btrfs RAID1 volumes for live VMs, databases and active backup repositories. No automatic conversion of existing data disks.
- [Full Drive Extender design](DRIVE_EXTENDER.md), including disk-level failure gates and capacity accounting.
- Containers: Docker Engine + Compose plugin as opt-in module; do not mount unrestricted Docker socket into the frontend. Warn users about host-root-equivalent Docker privileges.
- VMs: libvirt/QEMU/KVM; validate CPU acceleration and keep console endpoints non-public by default.

## Optional network recovery

- `nexus-recovery` integrates self-hosted netboot.xyz custom menus, iPXE bootloader assets and per-client rescue-image manifests.
- Use LAN-only TFTP bootstrap, HTTP(S) for image delivery where supported, and existing DHCP/router settings by **explicit** administrator configuration. Never start/alter DHCP by default.
- Restrict boot menu content to pinned, checksum-verified images; guard access to rescue and backup storage. Require fresh authentication in the recovery environment and explicit, local disk-wipe consent.
- Boot service must be optional and independent of Docker; an official netboot.xyz Docker helper can be offered only when Docker is enabled.
- Do not claim iPXE supports macOS native recovery, universal UEFI Secure Boot or automatic Windows PXE restore.
- See [Network recovery architecture](NETWORK_RECOVERY.md).

## Networking and authentication

- First setup uses a locally constrained bootstrap process or short-lived setup token, never an indefinite default admin password.
- HTTPS by default, with an explicit LAN access/certificate setup strategy.
- Protect sessions using secure cookies, SameSite and CSRF defenses; rate-limit authentication.
- Authorization enforced server-side for reads and writes; log administrative changes without sensitive payloads.
- No automatic UPnP, WAN publication or cloud registration.

## Test strategy

- Unit: adapters, API schema, policy enforcement and input parsing.
- Integration: clean Debian 13 GNOME/headless VMs, API/service lifecycle, package upgrade/remove.
- Security: unprivileged execution, shell/ACL abuse, auth failures and CSRF.
- Storage: disposable virtual disks only; destructive operations guarded in fixtures.
- Recovery: isolated Windows/Linux test VMs, blank-disk restore and boot verification.
- UI: Firefox/Chromium, desktop/mobile, dark/light, keyboard and screen readers.
- Release: signed artifacts (future), reproducible builds, dependencies/license inventory and migration tests.

## Out of scope for initial release

- HA clustering, Kubernetes, unbounded hardware compatibility.
- Universal Linux disk image recovery.
- Writing a new filesystem or backup deduplication engine.
- Fully remote internet-accessible management by default.
- Guaranteed 1:1 WHS Drive Extender folder duplication semantics before a validated implementation.
