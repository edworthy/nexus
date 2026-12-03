# Project: Nexus — Debian 13.8 GNOME + Headless Installer (pre-alpha)

**Release:** Nexus ISO 0.1.0-alpha1, based on **Debian 13.8 / Trixie**. Debian's official point release was published 2026-11-21.

This is the **B001 full-ISO builder**, not a validated installer release. The pre-alpha packages and builder have offline tests; full ISO generation and clean BIOS/UEFI Calamares installation require separate evidence. It composes a complete Debian GNOME live-installation image using the upstream **Debian live-build** pipeline and **Calamares** graphical installer, then installs two Nexus DEB packages into the live system and eventual installed system:

- `nexus-recovery`: initial non-destructive systemd service with localhost status and iPXE menu.
- `nexus-welcome`: GNOME launcher and first-login welcome page, displaying actual development status.

Nexus Core/UrBackup/ZFS/Docker/KVM are **planned optional components** and not present in this first image. Only the **official Debian installer** handles disk partitioning and user creation. Nexus scripts perform no unattended disk writes and no DHCP/network changes.

## Integrated development ISO (alpha2; installer QA pending)

For an installable **all-current-modules preview**, use `--bundle development` with either profile. The default `--bundle base` retains the original Recovery + Welcome/Headless ISO unchanged. The development image stages **six** packages: Recovery, Core, Auth, Helper, Web, and the profile-specific Welcome/Headless package. The GNOME Live filesystem is intentionally minimal: GNOME Shell, Settings, Terminal, Files, Calamares and **Firefox ESR as the only graphical browser**. No office suite, secondary browser or Node/npm development toolchain is installed. Firefox's system-wide, user-editable homepage opens the local Nexus Console; starting Auth and enrolling an owner are still required for access. The root Helper and SMART probe stay disabled until explicit opt-in; Auth requires an independently enrolled first owner. The HTTP services remain loopback-only.

```sh
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run build)
./installer/build-iso.sh --prepare --profile gnome --bundle development
sudo ./installer/build-iso.sh --build --profile gnome --bundle development
sudo ./installer/build-iso.sh --verify-iso --profile gnome --bundle development
```

Expected successful output: `out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha2-development.iso`. Use `--profile headless` for the console variant. See **[Development ISO and real-VM gates](DEV_ISO_QA.md)** and **[In-place upgrade steps](development/UPGRADE.md)**. The GitHub Actions job verifies Debian boot structure, staging archives and installed Nexus package versions **inside the live SquashFS**; it does **not** claim that Calamares/Debian Installer has installed or rebooted an OS. Headless package persistence particularly requires real Debian Installer validation.

Automatic signed Nexus APT repository updates are **not** implemented. After installing once, upgrade packages in place with reviewed local DEBs, preserving operator data and configuration through standard Debian package lifecycle rules. The GNOME Welcome guide reflects the integrated local HTTPS console and required owner setup without implying backup/restore services work yet.

### Firefox and minimal desktop (development GNOME)

`task-gnome-desktop`, `gnome-core` and office suites are excluded in favour of an explicit minimal GNOME package list. The development `nexus-welcome` DEB supplies a Firefox ESR policy at `/etc/firefox/policies/policies.json` and a **Nexus Glass Console** launcher. Firefox opens `https://127.0.0.1:8768/console/` as the default homepage without first-run/update tabs. The user may change the homepage later.

To **test the Console inside a Live USB/VM**, open Terminal and run `sudo systemctl start nexus-auth && sudo nexus-auth-setup`, then open Firefox. The owner is temporary and must be re-enrolled after a stateless Live reboot. A self-signed HTTPS certificate warning is expected; verify the local certificate before trusting it. No public network binding or bypass of authentication is enabled.

The full ISO CI now inspects the assembled SquashFS to assert Firefox and GNOME are present, office packages and alternative browsers are absent, and the Firefox policy points to the correct local URL. Live-boot and installed-system GUI acceptance remain separate checks.

## Installation profiles (B002)

The default is unchanged for compatibility with B001:

| Profile | Installation path | Installed Nexus packages | Remote access by default |
|---|---|---|---|
| `gnome` | GNOME live desktop, Calamares, Debian Installer on ISO | `nexus-recovery`, `nexus-welcome` | Local recovery HTTP on `127.0.0.1` only |
| `headless` | Text-console live environment and separate Debian Installer boot menu | `nexus-recovery`, `nexus-headless` | No SSH server, local recovery HTTP on `127.0.0.1` only |

Use `--profile headless` after any existing build action:

```bash
./installer/build-iso.sh --prepare --profile headless
sudo ./installer/build-iso.sh --build --profile headless
sudo ./installer/build-iso.sh --verify-iso --profile headless
```

Both ISO variants share `out/nexus-installer/dist/`, but use separate `live/` and `live-headless/` staging trees. The headless build does not contain Calamares or a graphical desktop; select the upstream Debian Installer menu entry at boot to create the user and choose the target disk. SSH is intentionally **not enabled**: manage initially using the local console and use `nexus-status` for diagnostics. See [B002 acceptance/QA guide](B002_QA.md). Neither profile has passed complete physical/VM installation acceptance yet.

## Builder machine — Ubuntu 26.04 or Debian 13

### Ubuntu 26.04 LTS (Resolute) — recommended development host

Run the Nexus builder on **Ubuntu 26.04**; it assembles a **Debian 13.8 / Trixie** ISO inside a temporary Debian build container. Ubuntu itself stays untouched apart from the normal Docker installation. This avoids Ubuntu's significantly older `live-build` package, which is not the same version shipped in Debian Trixie.

For a first build, allow 40 GiB of free disk space, 8 GiB RAM if possible, and a working connection to Debian package mirrors. Install the prerequisites once:

```bash
sudo apt update
sudo apt install git docker.io ca-certificates python3 xorriso
sudo systemctl enable --now docker
```

Clone Nexus and build:

```bash
git clone https://github.com/edworthy/nexus.git
cd nexus
./installer/build-iso.sh --doctor
sudo ./installer/build-iso.sh --build
```

The script automatically detects Ubuntu 26.04 and builds a **Debian 13 Trixie Docker builder** from [`installer/container/Dockerfile`](container/Dockerfile). Docker downloads and installs Debian's modern `live-build`/`debootstrap` and BIOS/UEFI image tools. A privileged **temporary build container** then runs the original Debian ISO assembly in a separate workspace. It is removed after building; all ISO and log outputs remain under `out/nexus-installer/`. There is no need to install Debian in a VM or install the Ubuntu `live-build` package.

You may omit `sudo` before `./installer/build-iso.sh --build` when your account already has Docker access. **Docker access is effectively root-level host access**; this builder uses `--privileged` for live-build mount operations. Only run this project on a trusted workstation, and inspect the Dockerfile and scripts before using it. Docker creates output files as root; to regain ownership of the generated output workspace, run `sudo chown -R "$USER:$USER" out/nexus-installer` *after* the build (only for this project workspace).

If you prefer an isolated development VM instead of a privileged container, build natively on Debian 13 as described below.

### Debian 13 (Trixie) — native alternative

```bash
sudo apt update
sudo apt install live-build debootstrap xorriso squashfs-tools \
  syslinux-common syslinux-utils isolinux grub-pc-bin grub-efi-amd64-bin \
  mtools dosfstools dpkg-dev ca-certificates
sudo ./installer/build-iso.sh --build
```

The exact tool dependencies may change with Debian live-build; inspect missing-tool output and install corresponding packages through Debian APT. For either host, **13.8** identifies the initial baseline, but the build uses the maintained `trixie` repositories, not a pinned snapshot.

## B001 complete-ISO QA workflow

**[B001 test and acceptance matrix](B001_QA.md)** · **[GitHub full ISO Actions workflow](../.github/workflows/installer-iso.yml)**

B001 has two independent evidence levels:

1. **ISO build / structure:** a genuine ISO is assembled, SHA-256-checked and inspected with `xorriso` for BIOS and UEFI boot records and Debian live kernel/initrd/squashfs. The builder now fails rather than falsely reporting a successful Docker command without an ISO. On Ubuntu, the temporary Debian Docker builder performs this verification internally.
2. **Installed system:** run Calamares and install to a blank disk in *both* BIOS and UEFI VMs; remove the ISO and boot the resulting Debian system. A boot-screen screenshot is *not* equivalent to this gate.

The heavy CI build is opt-in and uploads a short-lived ISO artifact and build diagnostics when GitHub runner resources permit. For local ISO reinspection from Ubuntu install `xorriso` and run `./installer/build-iso.sh --verify-iso` (root ownership may require `sudo`).

## Step 1: prepare and test offline

From the **root of the Nexus GitHub checkout**:

```sh
./installer/build-iso.sh --check
./installer/build-iso.sh --prepare
python3 -m unittest discover -s installer/tests -v
python3 -m unittest discover -s services/nexus-recovery/tests -v
```

Staging lives in `out/nexus-installer/` by default, including both testable `.deb` packages and generated files under `live/config/`. No ISO or disk installer is run by `--prepare`.

## Step 2: build the complete ISO (Ubuntu 26.04 or Debian 13)

```bash
# Ubuntu 26.04: automatic Debian 13 Docker builder
# Debian 13: native live-build
sudo ./installer/build-iso.sh --build
```

This performs `lb config` for **Debian Trixie amd64 GNOME, Calamares and Debian Installer in live mode** and uses APT to download the needed Debian packages. Expect a large multi-GiB ISO; disk requirements depend on package versions.

Expected output:

```text
out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso
out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.sha256
out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.qa.json
```

Check the ISO after a successful build:

```sh
cd out/nexus-installer/dist
sha256sum -c nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.sha256
cd ../../..
./installer/build-iso.sh --verify-iso
```

**Important reproducibility note:** Debian 13.8 is the baseline, but the builder targets the supported `trixie` APT repositories and may incorporate later security updates. The resulting ISO is **not byte-for-byte identical** to Debian's 13.8.0 point-release media and is not yet a pinned snapshot build.

## Step 3: test the installer in a virtual machine first

Use virt-manager or QEMU/KVM on a disposable virtual disk (at least 35 GiB recommended). Boot the new ISO twice if possible: once in UEFI firmware and once in legacy BIOS.

Required manual validation:

1. Live GNOME desktop starts, networking works and Debian Calamares installer launches.
2. Install on a **blank virtual disk**, explicitly confirm storage operations in Calamares.
3. Reboot into the installed system without the ISO; verify GNOME login and networking.
4. Open **Welcome to Nexus** from Activities; verify it links to the local service.
5. Check `systemctl status nexus-recovery --no-pager`, then browse `http://127.0.0.1:8765/`.
6. Validate `curl -fsS http://127.0.0.1:8766/boot.ipxe` shows a non-destructive menu with no published recovery images.
7. Confirm the management UI cannot be accessed from another LAN computer by default.
8. Test `sudo apt update && sudo apt upgrade` and basic GNOME settings.
9. Validate that disk selection is user-controlled, no recovery partition is erased without consent, and removing the Nexus DEBs leaves Debian functional.
10. For future production use: run a security review of Calamares configuration, Secure Boot behaviour, installer logging and upgrade paths.

This first alpha has **not** passed those VM/physical-boot tests. Do not install on a system containing your only copy of important data.

## Architecture and upgrade model

```text
Debian 13.8 / Trixie GNOME Live ISO
    +-- Debian live-build (ISO image production)
    +-- Debian Calamares (interactive disks, user, bootloader)
    +-- Debian Installer (alternative live installation route)
    +-- nexus-recovery_0.1.0-3_all.deb
    +-- nexus-welcome_0.1.0-1_all.deb
            |
            v
Installed Debian 13 system
    +-- APT / standard Debian security updates
    +-- separate, replaceable Nexus DEB modules
    +-- local recovery service at 127.0.0.1:8765
```

Calamares copies the installed live system into the target; a build-time hook enables the loopback-only Nexus Recovery service. Use Debian's installation UI to select all disk/partition operations. No custom repartitioning, proxyDHCP, remote root shell, or credential defaults are configured by Nexus.

Later versions can incorporate a signed Nexus APT repository for modular upgrades. **Installing two local DEBs does not, by itself, make those packages automatically update**; future signed package/repository integration is required.

## Troubleshooting the Ubuntu builder

- **`Missing build tool: docker`:** run `sudo apt install docker.io` on Ubuntu 26.04, then `sudo systemctl enable --now docker`.
- **Docker daemon permission error:** use `sudo ./installer/build-iso.sh --build` rather than granting broad Docker group access.
- **`apt-get update` fails inside Docker:** check DNS, proxy settings, Docker network access and Debian mirror reachability. No package mirror access means no full ISO build.
- **`No ISO produced` / `lb build failed`:** inspect `out/nexus-installer/lb-config.log` and `lb-build.log`. An ISO is not considered created until the final SHA-256 file exists.
- **Rebuilding after a failed live-build run:** a stale `out/nexus-installer/live/` build workspace can interfere with retries. Inspect logs, then clear *only the generated Nexus workspace* and restart (do not erase your source tree or any backup disks).
- **Root-owned `out/`:** optionally restore file ownership with `sudo chown -R "$USER:$USER" out/nexus-installer`.

## B003 Debian package lifecycle and repeatable builds

**[B003 acceptance checklist](B003_QA.md)** · [Package audit tool](qa/package_audit.py) · [Central release versions](packaging/versions.env)

B003 now uses one pinned version manifest and `SOURCE_DATE_EPOCH` for repeatable Recovery, Welcome and Headless DEBs. The Recovery service has updated Debian-policy-friendly install, upgrade, remove and purge hooks: helpers respect policy-rc.d and services will not start when a systemd runtime is absent (e.g. live-build staging). The upgrade path uses `try-restart` instead of forcibly starting an intentionally stopped service. GNOME autostart and headless login-hint customisations are explicit dpkg conffiles.

To audit generated archives without installing anything:

```bash
./installer/build-iso.sh --prepare --profile gnome
./installer/build-iso.sh --prepare --profile headless
python3 installer/qa/package_audit.py out/nexus-installer/dist/*.deb
python3 -m unittest discover -s installer/tests -v
```

The audit detects undeclared `/etc` configuration files, unexpected privileged/special files and insecure default HTTP bindings. B003 is still an **implemented/unverified** stage until real installed Debian 13 VM install/update/remove with deliberately modified configs and rescue data has been demonstrated. This is not a signed APT update repository.

## Support status

| Component | Stage |
|---|---|
| Debian 13.8 release baseline | Confirmed |
| ISO build scripts / package staging | Implemented and unit-testable offline |
| Ubuntu 26.04 host / Docker build route | Implemented with offline tests; full ISO workflow now available, actual ISO build pending |
| Nexus desktop welcome DEB | Implemented and package-testable |
| Recovery service DEB | Existing 0.1.0 alpha module |
| Live ISO built and booted | **Not yet verified**; ISO structure/boot checks are required by B001 |
| Calamares GNOME installation on target | **Not yet verified** |
| UrBackup/Linux/macOS backup orchestration | Planned |
| ReaR verified restore over netboot.xyz | Planned |
| Complete Nexus server platform | Planned |

## Upstream references

- [Debian 13.8 release](https://www.debian.org/News/2026/20261121)
- [Debian Live Manual](https://live-team.pages.debian.net/live-manual/html/live-manual/)
- [Debian Calamares settings package](https://packages.debian.org/trixie/calamares-settings-debian)
- [Recovery project specification](../docs/NETWORK_RECOVERY.md)

## B002 headless acceptance

The new console-first installation path has passed offline source/package staging tests, not an actual installed-system QA run. [Review all mandatory BIOS/UEFI checks](B002_QA.md) before considering the headless path supported.
