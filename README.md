# Project: Nexus

**The home server. Reimagined.**

Project: Nexus is an in-development, Debian-based home-server management platform inspired by the clarity and convenience of the original Windows Home Server Console. Nexus aims to make **automatic computer backups, reliable recovery, shared storage, Docker applications and optional virtual machines** accessible through one polished, browser-based interface.

> **Project status: Pre-alpha.** The installer source and initial Recovery service are runnable components, while most integrated home-server features remain planned. Do not store your only backup in an untested Nexus build.


## Complete feature roadmap and sequential builds

**[99-feature inventory](docs/FEATURE_INVENTORY.md)** · **[B001–B041 build-by-build plan](docs/BUILD_BY_BUILD.md)** · **[Release/QA acceptance gates](docs/RELEASE_GATES.md)** · **[Machine-readable build tracker](planning/builds.json)** · **[Master GitHub issue #16](https://github.com/edworthy/nexus/issues/16)**

Nexus is divided into **41 individually test-gated builds** across the existing Genesis (0.1), Protection (0.2), Recovery (0.3), Drive Extender (0.4), Applications (0.5), Virtualisation (0.6), Connected (0.7), and Stable (1.0) release trains. **B001 is next:** build the complete Debian 13.8 GNOME/Calamares ISO on Ubuntu 26.04 and prove a clean UEFI/BIOS VM install/reboot. Existing standalone components and simulated UI screens do not count as completed end-to-end builds.

An early **read-only disk inventory and safe backup destination** is scheduled before UrBackup; advanced mixed-drive mergerfs balancing and real Guardian duplication remain in Storage 0.4. All versions remain planned milestones without promised dates.

## Nexus Suite — single-file Debian installer (preferred development path)

The current preference is **a complete `nexus-suite_0.1.0~alpha3-1_all.deb` for a clean Debian 13.8 GNOME install**, instead of iterating on the Live ISO. The [suite source/build instructions](packages/nexus-suite/README.md) and [one-file .deb CI](.github/workflows/suite-ci.yml) are separate from the shelved ISO work.

This one real Debian package consolidates Recovery, Core, HTTPS Auth, Secure Helper, compiled Classic Glass and the Welcome launcher. Firefox ESR is the only browser explicitly required, defaulting to the localhost Glass Console. Core/Recovery start locally after install; `sudo nexus-suite-setup` creates the first owner and enables HTTPS Auth. Secure Helper and root SMART probe remain off by default. No backups, pool writes or restores are implemented or claimed.

Once the verified artifact is downloaded, use `sudo apt install ./nexus-suite_0.1.0~alpha3-1_all.deb`, then `sudo nexus-suite-setup`. The Debian OS stays installed across later suite `.deb` upgrades. This consolidated archive conflicts with the old separate Nexus packages; do not migrate existing Nexus installs without dedicated testing.

## One-command Live ISO refresh

On Ubuntu 26.04 with Docker and Node.js/npm installed, clone the repo once and run:

```bash
git clone https://github.com/edworthy/nexus.git
cd nexus
bash update-live-iso.sh
```

This safely fast-forwards a clean `main` checkout, recompiles Classic Glass, rebuilds the latest GNOME **development Live ISO**, and checks its SHA-256. Use `bash update-live-iso.sh --test` to launch it in a **diskless QEMU VM** (install `qemu-system-x86` first), or `--profile headless` for the console image. If you're developing with uncommitted changes, the script preserves them and builds the current checkout instead. `--no-pull` always skips Git updates.

The resulting ISO is under `out/nexus-installer/dist/`. Replacing a Live ISO on USB needs a separate deliberate action (e.g., copying a replacement image onto an existing Ventoy USB, or re-flashing the USB). **This script never writes to a USB drive or changes an installed Debian OS.** Any changes made in a non-persistent live session are lost at reboot. Only verified, real installed-system test results can qualify the pre-alpha ISO for wider use.

## Minimal GNOME Live + Firefox Console

The GNOME Live ISO is built from a minimal GNOME session instead of Debian's full desktop task: **no LibreOffice or other office suite, no extra graphical browser**, and no bundled Node/npm development toolchain. Firefox ESR is the only graphical browser, with its default homepage set to the local Classic Glass Console at `https://127.0.0.1:8768/console/`. The homepage is editable after installation and the development Welcome package retains its settings as a Debian conffile.

The Console still requires local Auth to be started and a first owner to be enrolled (`sudo systemctl start nexus-auth && sudo nexus-auth-setup` for a temporary Live session). Firefox will not bypass login or the self-signed HTTPS certificate warning. The ISO package verification explicitly checks these expectations in the assembled Live filesystem; install/reboot testing is still required.

## Nexus integrated development ISO — 0.1.0-alpha2 (build verification pending)

**[Development ISO and acceptance guide](installer/DEV_ISO_QA.md)** · **[Installed-system upgrade guide](installer/development/UPGRADE.md)** · **[GitHub development image workflow](.github/workflows/development-iso.yml)**

The optional `--bundle development` mode stages **all currently installable Nexus DEBs** inside Debian 13.8 GNOME or headless ISO images: Recovery, profile-specific Welcome/Headless UX, Core (B004/B008/B009/B010), Secure Operations helper, first-owner Auth HTTPS and compiled Classic Glass. The GNOME development Welcome corrects the older prototype-only copy. **The original base installer remains the default and its artifacts remain separate.**

On Ubuntu 26.04, compile Glass first with `(cd web/nexus-web && npm ci && npm run build)`, then use `./installer/build-iso.sh --prepare --profile gnome --bundle development` and `sudo ./installer/build-iso.sh --build --profile gnome --bundle development`. The image is expected at `out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha2-development.iso` only **after a successful real ISO build**. Actions will upload short-lived ISO artifacts, SHA256 and reports if the build succeeds. These are **pre-alpha installer candidates**, not installed-VM validated releases.

After installing into a disposable Debian VM, independently verify the six Nexus packages, then use local `sudo systemctl enable --now nexus-auth && sudo nexus-auth-setup` to enrol the first owner. Auth, root Helper and SMART polling are not auto-enabled. Later Nexus packages can be upgraded in place through operator-reviewed local `.deb` transactions; **Debian `apt upgrade` alone does not fetch Nexus updates** without a future signed repository. Guardian, UrBackup, Drive Extender and KVM remain not integrated.

## B010 — Disk, filesystem and optional SMART inventory (implemented; VM QA pending)

**[B010 QA and risk checklist](docs/B010_QA.md)** · **[Draft implementation PR #19](https://github.com/edworthy/nexus/pull/19)** · [Storage issue #8](https://github.com/edworthy/nexus/issues/8)

The unprivileged Linux **Core disk API** reports observed host block disks, partition sizes, candidate filesystem types/UUIDs from the OS udev cache, and mount locations visible in Core's own mount namespace. Duplicate WWIDs or serials are flagged and **never** treated as unique identities. Devices with no visible use are never labelled safe to format or added to Drive Extender; `eligible_for_pool` is always false.

A separate optional **SMART sampler** uses fixed read-only `smartctl` arguments against only kernel-name and major:minor-verified real device nodes, with limited runtime and no SMART self-tests. It writes recent health/temperature observations to a root-owned runtime cache; the Core process has **no device access** and refuses stale, untrusted or mismatched snapshots. The timer is **disabled by default**, and smartmontools/bridge limitations are explicitly shown rather than inventing healthy states.

The connected Glass Storage view displays disk identity confidence, observed temperatures, SMART pass/fail/unknown, partition metadata and mount scope. Core package **0.1.0-4**, Auth **0.1.0-5**, Web **0.1.0-4**. Fixture regressions and GitHub Actions are part of the PR; **real Debian 13.8 UEFI/headless VM, actual SMART hardware and systemd sandbox QA are not signed off**. This root probe is deliberately opt-in and subject to security review. No storage writes, backups or replication are implemented in B010.

## B009 — Live and historical network traffic (CI passed; Debian VM QA pending)

**[B009 build and test checklist](docs/B009_QA.md)** · **[Network monitoring design](docs/NETWORK_MONITORING.md)** · **[B009 CI — passed](https://github.com/edworthy/nexus/actions/runs/46967734156)** · **[Networking issue #11](https://github.com/edworthy/nexus/issues/11)**

Nexus Core now samples **actual host network-interface RX/TX byte counters** from Linux `/proc/net/dev` every 10 seconds. The read-only Core/Auth APIs and connected Glass Console show live upload/download Mbps and individual NIC/bridge/VLAN/virtual-interface readings, plus a private SQLite time series: **5-minute buckets retained for 24 hours; hourly buckets for 7 days**. UI charts never fill unmeasured intervals with fake traffic, and reset/reboot/suspend handling prevents invented spikes.

**Physical-interface totals** count wired/wireless NICs only, without re-adding bridge, VLAN or virtual overlay counters. Client device attribution, website/source/destination analysis, WAN/Internet identification and router/gateway telemetry remain **unimplemented** until B036; a server host does not see all traffic on the LAN. Nexus never captures packets or records IP/MAC addresses or destinations in B009. A corrupt history DB degrades network reporting without wiping data or taking Core offline.

**Packages:** `nexus-core_0.1.0-3_all.deb`, `nexus-auth_0.1.0-4_all.deb`, `nexus-web_0.1.0-3_all.deb`. GitHub verified the Python/backend tests, React/TypeScript/Vitest interface, static security checks, reproducible builds and Debian archive audit. **B009 remains implemented/unverified** until real Debian 13 systemd, controlled iperf3 throughput, browser and 24h/7d history retention checks pass.

## B008 — Linux host telemetry (published and CI passed; VM QA pending)

**[B008 tests](docs/B008_QA.md)** · **[B008 GitHub CI](https://github.com/edworthy/nexus/actions/runs/46966439072)**

The previous B008 local source has now been **committed**. Core/Auth/Web have verified package builds, real read-only CPU/memory/uptime/root-filesystem/temperature/service-state sampling, an owner-only redacted support bundle and honest unavailable values. **Real Debian 13 installation and browser acceptance remain pending.**

## B007 — Connected Classic Glass Console (source implemented; VM QA pending)

**[React/TypeScript app](web/nexus-web/README.md)** · **[B007 QA checklist](docs/B007_QA.md)** · **[Frontend GitHub CI](https://github.com/edworthy/nexus/actions/workflows/web-ci.yml)** · **[Glass issue #4](https://github.com/edworthy/nexus/issues/4)**

A real connected Classic Glass app is now implemented with responsive blue-glass UI, light/dark themes, local HTTPS login and first-run instructions, owner-only account management, account activity and **real authenticated Core capability states**. It replaces simulated module health with accurate **not connected / not integrated / detected but recovery unverified** states. It does not claim live disk metrics, file copies, backup jobs, network traffic or VM instances that are not yet integrated.

The new opt-in `nexus-web_0.1.0-1_all.deb` installs only compiled React assets and pairs with `nexus-auth_0.1.0-2_all.deb` to serve `https://localhost:8768/console/` on the **server's loopback interface**. No Node runtime is needed after installation. The static assets are served by the existing Auth gateway using an allowlist and CSP, without opening Core or privileged Helper to browsers.

**Verification:** 60 Auth/static HTTPS tests, five web DEB package checks, 11 React/TypeScript browser and unit tests, audited identical package builds, plus actual compiled JS/CSS served over HTTPS with unauthenticated API requests denied. **[B007 GitHub CI passed with the committed npm lockfile](https://github.com/edworthy/nexus/actions/runs/46955045119).** Real Debian 13 installed-VM browser/accessibility/upgrade checks, dependency SBOM and licence review remain open.

## B006 — Owner authentication and local HTTPS (implemented; VM QA pending)

**[Auth source and setup guide](services/nexus-auth/README.md)** · **[B006 QA matrix](docs/B006_QA.md)** · **[Authentication CI](https://github.com/edworthy/nexus/actions/workflows/auth-ci.yml)** · **[Owner-login issue #5](https://github.com/edworthy/nexus/issues/5)**

The optional `nexus-auth_0.1.0-1_all.deb` is a **separate local HTTPS gateway** on **`https://127.0.0.1:8768`**. On the server's local console, the operator explicitly starts it and runs `sudo nexus-auth-setup`: a 15-minute, root-readable one-time setup token and certificate-verified interactive prompt create the first owner with **no default password**. It supports **owner/viewer roles**, salted PBKDF2 passwords, 8-hour HttpOnly/Secure/SameSite sessions, CSRF checks, password rotation, login throttling, viewer creation/revocation and a private account-event log. TLS uses a generated localhost **self-signed certificate**, not a public/automatically renewable identity.

**Local evidence:** **51 B006 tests pass** across live HTTPS requests, enrolment, roles, sessions, CSRF, TLS, private state and repeatable DEB packaging. The service is **disabled by default**, keeps its database and private key under systemd's StateDirectory and never opens a WAN listener. B004 Core remains read-only at `127.0.0.1:8767`; B005 root Helper remains **inaccessible from the browser or Core**. B006 has no graphical login page (B007) and no privileged-action broker. It is **implemented/unverified**, pending real Debian 13 GNOME/headless VM install, startup, certificate and browser checks.

## B005 — Secure Operations helper (implemented; VM QA pending)

**[Source and usage](services/nexus-helper/README.md)** · **[B005 security test checklist](docs/B005_QA.md)** · **[Helper CI](https://github.com/edworthy/nexus/actions/workflows/helper-ci.yml)** · **[Issue #18](https://github.com/edworthy/nexus/issues/18)**

The next modular Debian component, `nexus-helper_0.1.0-1_all.deb`, adds a **root-only, local Unix-domain socket** with peer UID authentication, a strictly allowlisted two-step dry-run/approval protocol, and a hash-chained **tamper-evident** audit trail. The *only permitted system change* in B005 is an explicitly approved `systemctl try-restart nexus-recovery.service`. No raw commands, disks, filesystem paths, mount/format/copy operations, DHCP changes or TCP listeners are accepted.

The package **does not enable or start its root service automatically**. B004 Core remains an unprivileged read-only HTTP service and **cannot access** the root-only socket; B006 now supplies a separate authenticated HTTPS gateway, but a separately reviewed authorization broker is still required before any web action may be privileged. The audit is application-append-only and detects tampering, **not root-immutable/WORM storage**. Local verification: **31 helper tests + 30 Core regressions passed**, package audit passed, and two helper DEB builds were byte-identical. A real Debian 13 systemd/permission/restart test is still required; B005 is **implemented/unverified**, not released as trusted production infrastructure.

## B004 — Nexus Core API and database (implemented; Debian VM QA pending)

**[Core service and build guide](services/nexus-core/README.md)** · **[B004 acceptance checklist](docs/B004_QA.md)** · **[Core CI](https://github.com/edworthy/nexus/actions/workflows/core-ci.yml)** · **[Core issue #2](https://github.com/edworthy/nexus/issues/2)**

The first modular **`nexus-core`** Debian service is now written in **Python 3 standard library** (ADR-005 accepted), avoiding a separate .NET runtime while reusing the existing Recovery and Guardian Python work. It includes **versioned, strictly localhost-only read-only API** `http://127.0.0.1:8767/api/v1/`, secure-by-default systemd packaging, **SQLite schema v1→v2 migrations** with checksum ledger/automatic local pre-upgrade backup, and truthful capability discovery for missing modules. Core does not manage disks, install UrBackup, authenticate clients, or publish remote services.

**Verification:** 30 local unit/integration/package tests passed, two rebuilds of `nexus-core_0.1.0-1_all.deb` were byte-identical, and a live service smoke test confirmed status/capabilities and denied HTTP writes. **Still required:** real Debian 13 systemd install/upgrade/reboot testing; B003 package and B001 image installation gates remain open. B005/B006 will add privileged helper and authentication before the Glass Console is connected.

## B003 — Safe Debian package lifecycle (implemented; VM QA pending)

**[B003 QA and upgrade checklist](installer/B003_QA.md)** · **[Package auditor](installer/qa/package_audit.py)** · **[Pinned release versions](installer/packaging/versions.env)** · **[Packaging issue #3](https://github.com/edworthy/nexus/issues/3)**

Nexus's three initial Debian packages now have a shared version manifest and pinned `SOURCE_DATE_EPOCH` for repeatable builds. The revised **nexus-recovery 0.1.0-3** package distinguishes initial installation from upgrades, uses Debian service helpers and avoids starting services inside the ISO build chroot. The GNOME welcome autostart file and headless login hint are explicit Debian conffiles; operator-created recovery images are never deleted by package scripts.

**Verified offline:** 56 installer/package tests and 7 Recovery tests pass locally, including independent reproducible DEB builds and read-only archive policy auditing. No host packages, disks or running services were changed by the tests. **Not yet verified:** real apt install → upgrade → removal/purge on a booted Debian 13 VM with edited configuration and operator data. Signed Nexus APT updates remain a separate later build.

## B002 — GNOME and headless installer profiles (source built; VM QA pending)

**[Build and QA guide](installer/B002_QA.md)** · **[Headless ISO workflow](https://github.com/edworthy/nexus/actions/workflows/installer-headless.yml)** · **[B002 issue #17](https://github.com/edworthy/nexus/issues/17)**

Nexus can now stage **two Debian 13.8 installation images from Ubuntu 26.04** using the same Debian 13 Docker builder. The default `gnome` profile retains the existing live desktop and Calamares; the new `headless` profile uses a minimal console-first image, embedded Debian Installer boot menu and an optional `nexus-headless` DEB containing the read-only `nexus-status` command. **Neither** installs an SSH server or opens a remote administrative port by default.

```bash
./installer/build-iso.sh --prepare --profile headless
sudo ./installer/build-iso.sh --build --profile headless
sudo ./installer/build-iso.sh --verify-iso --profile headless
```

Expected result **only after successful full build**: `out/nexus-installer/dist/nexus-13.8.0-headless-amd64-0.1.0-alpha1.iso` plus SHA-256 and structural verification JSON. The two profile staging trees are independent and the GNOME default remains unchanged. **42 installer/profile and 7 Recovery offline tests passed.** No headless ISO or completed installed-VM validation is being claimed; B001 is still the prerequisite gate.

## B001 — Debian ISO built; installed-VM acceptance pending

**[B001 ISO build and test guide](installer/B001_QA.md)** · **[Successful ISO build run](https://github.com/edworthy/nexus/actions/runs/46937072752)** · **[Ubuntu 26.04 full ISO workflow](https://github.com/edworthy/nexus/actions/workflows/installer-iso.yml)** · **[Build status and dependencies](planning/builds.json)**

The B001 installer now includes fail-closed **ISO structural verification**: BIOS and UEFI El Torito boot records, Debian live squashfs/kernel/initrd, an actual generated ISO and SHA-256 evidence. The Ubuntu 26.04 workflow can build and upload the ISO and captures disposable QEMU firmware screenshots. **GitHub's B001 workflow has now succeeded**: ISO, checksum, structure checks and BIOS/UEFI firmware boot-screen smoke tests passed, with a downloadable Actions artifact. **No complete Calamares disk installation/reboot has yet passed.** A boot-screen screenshot is only preliminary, not an installed-system result.

To run the full workflow, select **Actions → Nexus B001 full Debian 13 ISO build → Run workflow (main)** in GitHub; or build locally with `sudo ./installer/build-iso.sh --build` on Ubuntu 26.04 after installing Docker. On success, the ISO, `.sha256` and `.qa.json` live under `out/nexus-installer/dist/`. Use blank VM disks for the mandatory UEFI and BIOS installation tests.

## Debian 13.8 GNOME installer — initial builder (0.1.0-alpha1)

**[Installer source and instructions](installer/README.md)** · **[ISO builder script](installer/build-iso.sh)** · **[Installer unit tests](installer/tests/test_installer.py)** · **[CI](.github/workflows/installer-ci.yml)**

The new `installer/` project is a buildable **Debian 13.8 (Trixie) GNOME live ISO pipeline**, using upstream Debian **live-build** and **Calamares** for interactive disk selection, user creation and OS setup. It stages the existing `nexus-recovery` DEB plus the new `nexus-welcome` first-login GNOME package. Nexus remains modular and continues using Debian APT packages.

```bash
./installer/build-iso.sh --prepare         # Works offline: builds DEBs and stages ISO inputs
python3 -m unittest discover -s installer/tests -v
sudo ./installer/build-iso.sh --build      # Needs connected Debian 13 + live-build
```

**Current evidence:** 15 installer and 7 recovery checks passed locally, and both DEB packages were built. **No bootable ISO was produced** in the current environment because Debian mirror/DNS access and `live-build` are unavailable. UEFI/BIOS/Calamares installation is **not yet verified**. The finished ISO is expected only after `--build` completes successfully on a connected Debian 13 builder. Avoid installing on any disk holding irreplaceable data.


## Ubuntu 26.04 ISO builder

Nexus can now be built **on Ubuntu 26.04 (Resolute)** while producing a **Debian 13.8 / Trixie GNOME + Calamares installation ISO**. The existing `installer/build-iso.sh --build` detects Ubuntu and invokes a disposable Debian 13 Docker builder to avoid Ubuntu's older live-build toolchain.

```bash
sudo apt update
sudo apt install git docker.io ca-certificates python3
sudo systemctl enable --now docker
git clone https://github.com/edworthy/nexus.git
cd nexus
./installer/build-iso.sh --doctor
sudo ./installer/build-iso.sh --build
```

Output after a **successful** ISO build: `out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso` plus `.sha256`. The Docker builder uses privileged mounts (root-equivalent host access); use only on a trusted development machine. This path has been **unit/mock tested**, but the full ISO and installed-VM validation are still outstanding. See [Ubuntu build guide](installer/README.md).

## First runnable build — Nexus Recovery 0.1.0 (pre-alpha)

**[Source code](services/nexus-recovery/)** · **[Installation and build instructions](services/nexus-recovery/BUILDING.md)** · **[Automated tests](services/nexus-recovery/tests/test_recovery.py)** · **[CI workflow](.github/workflows/recovery-ci.yml)**

The first component is a **buildable Debian `.deb`**, not yet the complete home-server platform. It installs an unprivileged local `systemd` service and a polished read-only Recovery dashboard at **http://127.0.0.1:8765/**, with actual Linux uptime, memory and per-interface traffic counters. A separate safe iPXE menu is served at **http://127.0.0.1:8766/boot.ipxe**.

To build the package on Debian 13:

```bash
cd services/nexus-recovery
python3 -m unittest discover -s tests -v
./packaging/build-deb.sh
sudo apt install ./dist/nexus-recovery_0.1.0-3_all.deb
```

**Security and limits:** Both HTTP listeners bind to loopback by default. The admin interface has no login yet and must remain localhost-only (use an SSH tunnel for remote viewing). The boot port can be deliberately bound to a LAN IP, but **Nexus does not install TFTP, alter DHCP, download recovery images or write to disks**. Recovery files are published only when locally approved and SHA-256 verified; no Windows or Linux bare-metal restore is claimed. See the full [build status and instructions](services/nexus-recovery/BUILDING.md).

This component implements the first stage of [network recovery issue #12](https://github.com/edworthy/nexus/issues/12) and supports the future [blank-disk ReaR recovery test #7](https://github.com/edworthy/nexus/issues/7). The rich standalone [Classic Glass prototype](docs/prototype/index.html) remains a **separate** interface demo until the main Nexus Core is implemented.



## Classic Glass — interactive console prototype

[![Illustrated preview of the Classic Glass console](docs/prototype/preview.svg)](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html)

**[Open the interactive prototype](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html)** · **[Recovery Centre](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#recovery)** · **[Browse or download the standalone HTML](docs/prototype/index.html)**

The prototype is a **self-contained, interactive design demo**: navigate the tabs, switch light/dark themes, explore the account dialogs and test sample application controls. The updated backup console can be opened directly with the `#backups` link below. All device information, server metrics and actions are **simulated**; it does **not** manage a real server. The SVG above is an illustrated preview of the layout rather than a captured screenshot.

> **Historical prototype:** The original artwork and some legacy sample wording still reflect the earlier **HomeServer NX** concept. The interactive console is being migrated to **Project: Nexus** branding and a **Debian 13** host, native Docker, and KVM/libvirt. Its example data does not imply that those integrations are complete.

### Nexus Guardian — per-folder protection and Survival Lab (0.7)

**[Open the interactive Guardian preview](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#storage)** · **[Read the Guardian architecture](docs/GUARDIAN_PROTECTION.md)** · **[Tested Python planner](services/nexus-storage/README.md)**

The **Storage** and **Shared Folders** sections now let you choose 1x, 2x or 3x desired copies for individual ordinary shares. The new **Survival Lab** provides selectable disk-loss scenarios, sample new disks from 2–20 TB, and a report estimating which folders need additional independent physical replicas.

A read-only Python planning component accepts an example inventory, prioritises critical folders, checks independent physical disk IDs, reserves potential copy space and reports **unmet policies**. Run it on Debian 13 or Ubuntu 26.04:

```bash
python3 -m unittest discover -s services/nexus-storage/tests -v
python3 services/nexus-storage/policy_engine.py services/nexus-storage/sample-inventory.json --fail-drive drive-4tb
python3 services/nexus-storage/policy_engine.py services/nexus-storage/sample-inventory.json --add-gib 8192
```

**Safety:** Both the CLI and Glass Console are dry-run only. None of the requested copies has been created or verified by Nexus. Future Guardian smart recommendations will combine actual replica checks, disk-health signals, and independent/offsite backup status. The real replication worker, SMART integration, self-healing and disk migration remain unimplemented.

See [Guardian issue #15](https://github.com/edworthy/nexus/issues/15). The initial Debian 13.8 installer does not yet include a working storage pool or replication service.

### Drive Extender — expandable mixed-size disks and balancing

**[Open the interactive Drive Extender demo](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#storage)** · **[Architecture & test plan](docs/DRIVE_EXTENDER.md)** · **[Implementation issue #14](https://github.com/edworthy/nexus/issues/14)**

A new **Storage → Nexus Drive Extender** section previews the WHS-style single storage pool (4 + 8 + 12 TB of different-sized drives), a clickable **+8 TB expansion preview**, a **balancing-plan dialog**, and **folder protection options**.

**Technical plan:** initial pool backend is `mergerfs`, which allocates *new files* using a configurable placement policy. A separate, guarded `mergerfs.balance` job redistributes *existing files*. Optional SnapRAID scheduled parity is for relatively static content, not active VM disks or live backup repositories. Greyhole and a verified file-duplication worker remain candidate approaches for true **1x/2x/3x per-share copies**—these are **not** native mergerfs features.

**Design demo only:** the buttons never mount or modify disks, the copy counts are **not active**, and the 8 TB expansion is illustrative. The initial Debian 13.8 ISO currently includes **no** storage-pooling service; this is the planned Storage 0.4 deliverable.

### Bare-metal network recovery — Classic Glass v0.5

**[Launch the interactive Nexus Recovery Centre](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#recovery)** · **[Read the network recovery architecture](docs/NETWORK_RECOVERY.md)**

The prototype now features a **netboot.xyz + iPXE Recovery** navigation tab and shortcut from **Computers & Backup**. Its selectable boot menu previews Debian/Ubuntu ReaR rescue, Windows UrBackup restore, Arch/Fedora profiles and netboot.xyz utilities. A non-destructive setup dialog previews DHCP integration choices (existing router, USB iPXE bootstrap and opt-in lab proxyDHCP) and BIOS/UEFI boot filenames.

**All recovery and network setup controls are simulated.** The prototype does **not** start a PXE service, change DHCP settings, create recovery images, boot an operating system or restore disks. Windows PXE boot remains experimental until the current UrBackup Restore Stick is tested. macOS uses native Apple recovery and optional Time Machine rather than generic PC PXE.

See [Recovery milestone issue #7](https://github.com/edworthy/nexus/issues/7), [netboot.xyz/iPXE service issue #12](https://github.com/edworthy/nexus/issues/12), and the [example custom iPXE menu](docs/recovery/nexus-menu.example.ipxe) (non-production template).

### Network monitoring — Classic Glass v0.4

[![Illustrated preview of Nexus network overview](docs/prototype/network-preview.svg)](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#overview)

**[Open the live and historic network dashboard](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#overview)** · **[Network Health details](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#health)**

The interactive Server Overview now includes **simulated live inbound/outbound Mbps** (updates roughly every three seconds), an **SVG network-history chart** with 24-hour and 7-day selectors, and an **Internet/web traffic breakdown** with clickable client sources and remote destinations. The original storage, backup, application and health panels remain visible.

> **Demo only:** values and domain/client attribution are **invented sample data**, not readings from a Debian host or gateway. Real host NIC counters come first; whole-LAN source/destination attribution will require an explicitly configured router/flow collector. Normal HTTPS flow data does not reveal full URLs or website content.

See [Network monitoring architecture and testing](docs/NETWORK_MONITORING.md) and [network implementation issue #11](https://github.com/edworthy/nexus/issues/11). The SVG is an **illustrated preview**, not a browser screenshot.

### Cross-platform backup console — v0.3

**[Launch the Computers & Backup demo](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#backups)**

The interactive **Computers & Backup** module now has a sample multi-platform fleet, dedicated OS icons and working filters for **Windows, macOS (Intel and Apple Silicon), Ubuntu, Debian, Arch Linux and Fedora**.

- Per-device backup freshness, backup method, file/image recovery capability, restore-verification status and client update status.
- A deliberately overdue Fedora workstation to demonstrate warnings, plus client-side platform and health filters.
- Client details with **simulated** backup/update actions and a working sample client-enrolment dialog.
- Official UrBackup installer links, Linux portable-client update policy controls and a **separate** macOS Time Machine share setting.
- Explicit guidance that file backup does **not** imply a verified bare-metal restore.

**Demo only:** all readings, backups, updates and share controls are simulated. No clients, files, disks or external services are modified. For production support requirements see [Backup client compatibility](docs/BACKUP_CLIENTS.md) and [UrBackup integration](docs/URBACKUP_INTEGRATION.md).

The interactive preview link is served through **RawGitHack**, a third-party static HTML viewer. If you prefer not to use it, download the [HTML file](docs/prototype/index.html) and open it locally in a browser. No external assets or server are required.

## Product direction

- **Host OS:** Debian 13 (Trixie), with GNOME supported for desktop installations; headless Debian installations should also work.
- **Distribution:** modular Debian `.deb` packages with an **optional Debian 13.8 GNOME/Calamares installation ISO** built using Debian live-build; not a forked distribution. Signed APT distribution is a future release goal.
- **Experience:** the classic blue, glass-inspired HomeServer console reimagined as an accessible responsive web UI.
- **Backup:** integrate UrBackup for Windows, macOS, Debian/Ubuntu, Arch Linux and Fedora clients, plus optional macOS Time Machine shares and ReaR for verified Linux recovery.
- **Networking:** live host bandwidth and history, with opt-in whole-network source/destination flow insights through compatible routers and collectors.
- **Recovery:** optional self-hosted netboot.xyz/iPXE network-boot menu for tested ReaR Linux rescue and a future verified Windows UrBackup restore environment; USB rescue remains available. See [network recovery design](docs/NETWORK_RECOVERY.md).
- **Drive Extender:** WHS-style single expandable mixed-size storage pool using mergerfs, guarded balancing and safe disk addition/removal; separately tested per-share duplication, optional SnapRAID parity, and alternative ZFS protection. See [Drive Extender design](docs/DRIVE_EXTENDER.md).
- **Applications:** native Docker Engine and Compose, installed as an optional module.
- **Virtualisation:** optional KVM/QEMU + libvirt management, including supported Windows guests.
- **Local first:** work without a cloud account; remote access is opt-in and secured.

## Roadmap at a glance

| Phase | Target | Deliverable |
|---|---|---|
| 0 | Foundation | Architecture, packaging decisions, threat model, CI and development conventions |
| 0.1 | **Genesis** | Debian installer package, running NX/Nexus core service, authenticated Glass Console, real read-only server metrics |
| 0.2 | **Protection** | UrBackup client management for Windows, macOS, Arch, Fedora and Debian/Ubuntu; Time Machine option, schedules and restores |
| 0.3 | **Recovery** | netboot.xyz/iPXE recovery menu, verified ReaR Linux PXE restore, Windows UrBackup evaluation and USB fallback |
| 0.4 | **Drive Extender** | Mixed-drive mergerfs pooling, add/remove, rebalance, optional parity and validated per-folder copy policies |
| 0.5 | **Applications** | Docker/Compose management and curated app templates |
| 0.6 | **Virtualisation** | KVM/libvirt VM lifecycle, storage and backup/restore workflows |
| 0.7 | **Connected** | Off-site copies, notifications, secure remote access and update UX |
| 1.0 | **Stable** | Installer/update/rollback reliability, recovery test matrix, security review and documentation |

See [the full project plan](docs/PROJECT_PLAN.md), [technical architecture](docs/ARCHITECTURE.md), [delivery roadmap](docs/ROADMAP.md), [network monitoring design](docs/NETWORK_MONITORING.md), [network/PXE recovery plan](docs/NETWORK_RECOVERY.md), [UrBackup integration and updates](docs/URBACKUP_INTEGRATION.md), [backup client compatibility](docs/BACKUP_CLIENTS.md) and [architecture decisions](docs/DECISIONS.md).

## Initial technical design (proposed)

```text
Browser / GNOME launcher
       |
       v
Nexus Glass Console (React + TypeScript)
       |
   HTTPS/API
       |
Nexus Core (ASP.NET Core service, unprivileged)
       |
   authorised service adapters / privileged helper
       +-- Debian health / disk inventory
       +-- UrBackup, ReaR
       +-- Samba / storage workflows
       +-- Docker Engine / Compose
       +-- libvirt / QEMU / KVM
```

Nexus is **not** intended to reimplement a backup engine, filesystem or hypervisor. Integration layers are the product; upstream tools retain their own security, license and support constraints.

## Target installation flow

On a supported Debian 13 machine, after `.deb` packages have been built and published:

```bash
sudo apt install ./homeserver-nexus_0.1.0_amd64.deb
```

That command is **illustrative only**: no release package exists yet. Dependencies will be declared in Debian control metadata and optional features offered separately. Installation must not silently repartition disks, change firewall/network access, expose management ports to the internet, or install heavyweight optional runtimes without consent.

## Safety and support goals

- First-run wizard with explicit consent for state-changing operations.
- Local HTTPS, authentication, role checks and CSRF/session protection.
- Web service runs unprivileged; privilege escalation is narrowly scoped and audited.
- No default public internet exposure; remote access via deliberate VPN configuration.
- Backup **restore testing** is mandatory before claims of production readiness.
- Package upgrades must preserve configuration and backup repositories.
- Graceful operation when GNOME, Docker or KVM is absent.

## Contributing / current priorities

Start with [the roadmap](docs/ROADMAP.md). First tasks: source structure and CI, `.deb` packaging, a service skeleton, authenticated setup, and read-only system monitoring. GitHub issues will track implementation separately from strategic documentation.

### Reference projects

[Debian](https://www.debian.org/) · [UrBackup](https://www.urbackup.org/) · [Relax-and-Recover](https://relax-and-recover.org/) · [Docker](https://docs.docker.com/engine/) · [libvirt](https://libvirt.org/) · [Samba](https://www.samba.org/)

**Licensing:** Nexus's own license is **not yet selected**; audit and honor each third-party component's license before distributing integrated or modified binaries. The Windows Home Server heritage is an inspiration, not an affiliation with Microsoft.
