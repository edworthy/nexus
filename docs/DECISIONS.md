# Project: Nexus — Architecture decision record

Decisions below record the current project direction as of 2026-12-02. Status is either **Accepted (planning)** or **Proposed**; implementation may change following benchmarks and testing.

## ADR-001 — Debian 13 is the base (Accepted, planning)

**Decision:** Target Debian 13 Trixie. GNOME is supported, not required; support headless servers.  
**Reason:** stable apt ecosystem, long-running server suitability, common upstream packaging.  
**Consequences:** maintain compatibility with Debian package/library versions; test upgrade paths.

## ADR-002 — Modular Debian packages (Accepted, planning)

**Decision:** Distribute a lightweight meta package and core/web package, with feature packages that install only on opt-in.  
**Reason:** preserve modular package/update architecture; the optional Debian live-build ISO adds a convenient full-system installation path without changing the package model.  
**Consequences:** package relationships and maintainer scripts need thorough testing.

## ADR-003 — Glass Console (Accepted, planning)

**Decision:** Preserve the distinct blue, WHS-inspired classic glass identity, with accessible light/dark themes, mobile layouts and honest health states.  
**Reason:** recognisable and friendly user experience.  
**Consequences:** no fake health data in production; contrast and keyboard support required.

## ADR-004 — Reuse existing service engines (Accepted, planning)

**Decision:** integrate UrBackup, ReaR, Samba, Docker, ZFS and libvirt rather than build proprietary replacements.  
**Reason:** smaller risk, proven ecosystem and easier future maintenance.  
**Consequences:** adapter versioning, licensing audit, support matrices and integration testing essential.

## ADR-005 — Backend technology (Accepted at B004, pre-alpha)

**Decision:** use **Python 3 standard library + SQLite** as the first-party `nexus-core` orchestration/API runtime on Debian 13, packaged as a systemd-managed, unprivileged Debian DEB. The API is read-only and bound to `127.0.0.1:8767` until the separate B005/B006 security layers ship. Keep the interface versioned (`/api/v1`) with explicit capability states, schema migrations and status reasons. No dynamic loading of untrusted Python plugins or arbitrary shell execution.

**Why this replaces the earlier proposed ASP.NET Core API:** the existing Recovery service and Guardian planner are already Python; Debian ships Python/SQLite; using one language with no extra .NET runtime shortens packaging, migration and support work. Python standard-library network serving is sufficient for a local bootstrap/status API; authentication, reverse-proxy and long-lived high-concurrency architecture will be reviewed before opening any wider access.

**Constraints:** B004 has no privileged disk operations or authentication. Use a fixed localhost Recovery status probe only; avoid SSRF, silent module activation and an independently authorised plugin runtime. A narrow privileged helper is B005. Local owner login, HTTPS and session security are B006; React Glass Console integration is B007. `nexus-core` must remain functional when Recovery, Guardian, Docker or KVM is absent.

**Evidence:** [Core source, package, tests](../services/nexus-core/README.md) · [B004 test gates](B004_QA.md). Installed-VM QA is pending; this is an accepted engineering direction, **not** a claim of production readiness.

## ADR-006 — Drive Extender storage architecture (Accepted, planning)

**Decision:** implement WHS-style mixed-size, one-namespace file pooling using **mergerfs** as the initial default Nexus storage backend, integrated with Samba. Provide separately managed existing-file balancing and evacuation. Evaluate **Greyhole** for WHS-like per-share duplication versus a verified Nexus replication service; SnapRAID is optional scheduled parity for relatively static content. Keep separate ZFS mirror/Btrfs RAID1 options for high-churn protected datasets.

**Reason:** mergerfs retains ordinary per-disk files and allows flexible drive add/remove without pool-wide failure inherent in linear block JBOD. New-file placement policies do not rebalance existing files. SnapRAID parity, continuous duplication, and backups have different semantics.

**Constraints:** safe disk identity, no installer-time formatting, data recovery and separate failure tests are release gates. Don't advertise per-folder 1x/2x/3x protection without proven independent replicas. See [DRIVE_EXTENDER.md](DRIVE_EXTENDER.md).

## ADR-007 — Network/security defaults (Accepted, planning)

**Decision:** local access by default, no UPnP, short-lived setup process, HTTPS/auth, privileged operations behind an allowlist.  
**Reason:** home servers contain sensitive personal data and backups.

## ADR-008 — Recovery support claims (Accepted, planning)

**Decision:** advertise a platform's bare-metal recovery only after successful isolated blank-disk restore and boot tests.  
**Reason:** a backup that cannot restore is not protection.

## ADR-009 — Licensing (Open)

**Decision pending:** select Nexus source license and review all integrated engine redistribution / network-service obligations before publishing binaries.  
**Note:** acknowledging upstream projects does not itself satisfy licensing obligations.

## ADR-010 — Project identity (Accepted, planning)

**Decision:** use **Project: Nexus** publicly as working product identity and **Genesis** as 0.1 milestone codename.  
**Note:** perform trademark/branding review before a commercial launch.

## ADR-011 — Official UrBackup Linux binary client + APT-managed server (Accepted, planning)

**Decision:** Nexus will use the upstream Debian 13 UrBackup server DEB, but the Linux endpoints will use UrBackup's official self-updating portable binary installer from https://www.urbackup.org/download.html#linux_all_binary. Nexus will not create a second updater for the portable clients. Server updates are version-pinned, integrity checked, and applied via APT upon a supported update policy; the alpha starts with explicit approval.

**Reason:** this reduces package maintenance and preserves the vendor's server-driven signed client update mechanism.

**Consequences:** Nexus needs a verified server artifact catalog or signed APT repo for automatic server updates (installing a downloaded local DEB alone does not subscribe to upgrades); snapshot compatibility, database migrations, restore tests, update approval and release/licensing audits remain essential.

See [UrBackup integration](URBACKUP_INTEGRATION.md).

## ADR-012 — Optional netboot.xyz/iPXE recovery (Accepted, planning)

**Decision:** Add a modular `nexus-recovery` service with locally hosted netboot.xyz custom menus and iPXE for wired network rescue. Preserve existing router DHCP by default, and keep USB fallback. Linux PXE recovery uses supported ReaR `OUTPUT=PXE` artifacts; Windows UrBackup network boot remains gated by end-to-end tests with the current restore image. macOS remains a separate Apple recovery workflow.

**Reason:** enable convenient WHS-style disk recovery without local USB media while reusing proven restore engines rather than inventing one.

**Risks:** network/DHCP conflicts, unauthenticated TFTP/HTTP, unverified boot images, UEFI/Secure Boot, sensitive keys, unattended disk erasure. All need explicit mitigations and lab tests.

See [NETWORK_RECOVERY.md](NETWORK_RECOVERY.md).

## ADR-013 — Debian 13.8 GNOME/Calamares ISO build (Accepted, initial implementation)

**Decision:** Supply a complete, bootable installation image assembled from **Debian 13.8 / Trixie**, GNOME and upstream **Calamares**, using Debian **live-build**. Maintain modular `.deb` packages and existing Debian APT updates; do not fork Debian. Support GNOME installation media in addition to a future headless DEB path.

**Initial implementation:** [installer/](../installer/README.md) builds `nexus-recovery` and `nexus-welcome` packages and stages GNOME live ISO configuration offline. The image will be built on a connected Debian 13 builder; no ISO has yet been generated or boot-tested. The first alpha excludes unimplemented UrBackup, storage provisioning, Docker, VM management and full Nexus Core.

**Safety:** Leave all disk partitioning/account creation to the verified upstream Calamares installer; no silent changes to disks, DHCP, firewall or network access. Services remain localhost-bound and no default account is introduced by Nexus.

**Verification gates:** complete ISO build + checksums; fresh UEFI and BIOS virtual-machine boot/install/reboot; first-login welcome, recovery service, upgrade and filesystem privacy tests.

**Note:** targeting the `trixie` package archive uses updates after 13.8 as they arrive; a pinned point-in-time 13.8 snapshot build is a separate reproducibility task.

## ADR-014 — Gated, build-by-build delivery plan (Accepted, planning)

**Decision:** Maintain one complete [99-requirement feature inventory](FEATURE_INVENTORY.md), a [41-build dependency sequence](BUILD_BY_BUILD.md) (B001–B041), a [machine-readable tracker](../planning/builds.json) and [test/claims release gates](RELEASE_GATES.md). Each B-number is a QA-controlled increment rather than a promised date or a public semver release.

**Critical path:** Prove Debian 13.8 ISO + install first (B001); harden Core/helper/auth, connect UI/telemetry, provide safe disk inventory and backup target, then integrate UrBackup, restore workflows, Drive Extender, applications and optional connectivity.

**Rationale:** Disciplined incremental delivery prevents a mock UI, reported file replicas, bootable menu or passing unit tests from being mistaken for a secure, restorable home-server product. Optional modules do not block Core availability, but must be advertised as unsupported until their own evidence is linked.

**Risk gate:** Reject any unattended disk formatting/evacuation, router DHCP rewrites, public remote listening, unverified 2x/3x copy claims, or universal bare-metal restore promises. Revisit this ADR whenever the build sequence or supported OS matrix materially changes.

**Tracking:** [Master GitHub issue #16](https://github.com/edworthy/nexus/issues/16).

## ADR-016 — Root-only consented operations boundary (Accepted at B005, pre-alpha)

**Decision:** isolate privileged actions in an independent, opt-in `nexus-helper` Python service accessed over a `0600` Unix-domain socket inside a `0700` root-owned runtime directory. Authenticate callers using kernel `SO_PEERCRED`; **UID 0 only** until a separately threat-reviewed, authenticated privilege broker is implemented after B006; B006 itself deliberately does not bridge the helper. No general-purpose shell command endpoint, configurable service targets or directory/disk actions. Only an exact, manually consented `systemctl try-restart nexus-recovery.service` action is available.

**Safety:** a plan is a dry run; application requires a short-lived, random, single-use token and exact typed consent, verified before execution and recorded in an fsynced hash-chain log. The log is tamper-evident but **not immutable against root**; an externally signed/WORM audit destination remains a future requirement. B005's installer does **not** auto-enable its root daemon.

**Reason:** avoids connecting the unauthenticated B004 Core API to privileged shell or disk operations, while permitting a reviewable, testable capability boundary before B006 authentication and later storage actions.

**Remaining gates:** installed Debian 13 systemd permissions, service control, audit failure drills, package lifecycle and security review on disposable VMs. [Source](../services/nexus-helper/README.md) · [B005 QA](B005_QA.md) · [Issue #18](https://github.com/edworthy/nexus/issues/18).

## ADR-017 — Separate authenticated HTTPS gateway for Genesis (Accepted at B006, pre-alpha)

**Decision:** ship `nexus-auth` as an independent unprivileged Python 3 HTTPS account/session gateway on `127.0.0.1:8768`. Continue operating B004 `nexus-core` as a **separate** read-only loopback HTTP service on 8767. Enrol the first owner only with a short-lived, local-console/root-readable bootstrap token and pinned-certificate setup CLI. Secure same-site cookies, session-hash storage, CSRF and origin validation, rate limiting, and owner/viewer RBAC protect Auth endpoints. The initial certificate is **self-signed and localhost only**, with no automatic public CA trust or renewal.

**Privilege separation:** the B005 root `nexus-helper` socket remains **inaccessible** from both Core and this gateway. Authentication does **not** imply authority to issue root operations; a separately designed, audited broker must be reviewed before introducing privileged web actions. No CORS or WAN listeners are enabled.

**Why a separate service:** avoids widening the unauthenticated B004 Core API or granting its DynamicUser access to the root-only Helper. B007 can build the visible Glass login experience against a single secure localhost gateway without reusing plaintext credentials.

**Boundaries:** only one initial owner, owners can create/revoke viewer accounts (not additional owners); no MFA/password recovery/FQDN remote access today; account events are ordinary SQLite records and **not immutable**. [B006 source](../services/nexus-auth/README.md) · [QA](B006_QA.md) · [Issue #5](https://github.com/edworthy/nexus/issues/5). Debian installed-VM/security review pending.

## ADR-018 — Connected Classic Glass via same-origin local HTTPS (Accepted at B007, pre-alpha)

**Decision:** the B007 React/TypeScript Console ships as an optional compiled static `nexus-web` Debian package, served over the existing B006 HTTPS Auth origin at `https://localhost:8768/console/`. Auth revision 0.1.0-2 allows only fixed-root HTML and whitelisted compiled JS/CSS under `/console/assets/`, with CSP, no-store, symlink refusal and no arbitrary file paths. The frontend uses B006 credentialled APIs rather than talking to B004 Core or B005 root Helper directly.

**Integrity:** Never present simulated backup, storage, Guardian, restore or network information as live. Render actual Core capability states and explicitly show unknown/unverified/unintegrated/error conditions. The login shell itself is public static content; account information is never compiled into it and all data endpoints require a session.

**Packaging:** the `nexus-web` DEB installs only static files, contains no passwords, sockets, service lifecycle scripts or Node runtime dependency. B007/Auth remain disabled/loopback-only until operator setup. A complete frontend transitive npm lockfile/license audit and browser/installed-VM QA remain required for release. [Source](../web/nexus-web/README.md) · [QA](B007_QA.md) · [Issue #4](https://github.com/edworthy/nexus/issues/4).

## ADR-019 — Host-only read-only network history and honest traffic scope (Accepted at B009, pre-alpha)

**Decision:** collect `/proc/net/dev` RX/TX byte counters at 10-second monotonic intervals from unprivileged Core, distinguish physical/wireless NICs from bridges, VLANs, bonds and virtual overlay interfaces, and persist observed byte *deltas* to private SQLite 5m and hourly buckets retained for 24h and seven days respectively. Use the existing authenticated B006 same-origin HTTPS gateway for Glass charts. Invalid, reset, stale, unsampled or missing readings remain unavailable/gapped; never fabricate zeros or interpolate historical traffic.

**Physical totals:** only physical/wireless NICs, never add logical overlay counters a second time. Virtual-only traffic is independently visible but not part of physical total. Do **not** advertise these as the user's full household, ISP or web traffic. WAN/LAN roles and router/gateway/client attribution are separate B036 work.

**Privacy and failure:** do not capture payloads, IP/MAC addresses, DNS, HTTPS URLs or source/destination identities. Disallow arbitrary network requests and HTTP writes. A broken or future-version history DB degrades only network monitoring and must not be silently reset. Real Debian 13 controlled-traffic and reboot retention acceptance remains open.

[Source](../services/nexus-core/src/nexus_network.py) · [Acceptance matrix](B009_QA.md) · [Issue #11](https://github.com/edworthy/nexus/issues/11).
