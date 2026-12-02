# Project: Nexus — Debian 13.8 GNOME Installer (initial build)

**Release:** Nexus ISO 0.1.0-alpha1, based on **Debian 13.8 / Trixie**. Debian's official point release was published 2026-11-21.

This is the **first buildable installer source**, not a tested or released ISO. It composes a complete Debian GNOME live-installation image using the upstream **Debian live-build** pipeline and **Calamares** graphical installer, then installs two Nexus DEB packages into the live system and eventual installed system:

- `nexus-recovery`: initial non-destructive systemd service with localhost status and iPXE menu.
- `nexus-welcome`: GNOME launcher and first-login welcome page, displaying actual development status.

Nexus Core/UrBackup/ZFS/Docker/KVM are **planned optional components** and not present in this first image. Only the **official Debian installer** handles disk partitioning and user creation. Nexus scripts perform no unattended disk writes and no DHCP/network changes.

## Builder machine

Use **Debian 13 (Trixie), amd64**, with adequate scratch space (at least 20 GiB recommended), RAM, and a working network connection to Debian APT mirrors.

```sh
sudo apt update
sudo apt install live-build debootstrap xorriso squashfs-tools \
  syslinux-common syslinux-utils isolinux grub-pc-bin grub-efi-amd64-bin \
  mtools dosfstools dpkg-dev ca-certificates
```

The exact tool dependencies may change with Debian live-build; inspect any missing tool error and install the corresponding package through Debian APT.

## Step 1: prepare and test offline

From the **root of the Nexus GitHub checkout**:

```sh
./installer/build-iso.sh --check
./installer/build-iso.sh --prepare
python3 -m unittest discover -s installer/tests -v
python3 -m unittest discover -s services/nexus-recovery/tests -v
```

Staging lives in `out/nexus-installer/` by default, including both testable `.deb` packages and generated files under `live/config/`. No ISO or disk installer is run by `--prepare`.

## Step 2: build the complete ISO (connected Debian 13 machine)

```sh
sudo ./installer/build-iso.sh --build
```

This performs `lb config` for **Debian Trixie amd64 GNOME, Calamares and Debian Installer in live mode** and uses APT to download the needed Debian packages. Expect a large multi-GiB ISO; disk requirements depend on package versions.

Expected output:

```text
out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso
out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.sha256
```

Check the ISO after a successful build:

```sh
cd out/nexus-installer/dist
sha256sum -c nexus-13.8.0-gnome-amd64-0.1.0-alpha1.iso.sha256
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
    +-- nexus-recovery_0.1.0-1_all.deb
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

## Support status

| Component | Stage |
|---|---|
| Debian 13.8 release baseline | Confirmed |
| ISO build scripts / package staging | Implemented and unit-testable offline |
| Nexus desktop welcome DEB | Implemented and package-testable |
| Recovery service DEB | Existing 0.1.0 alpha module |
| Live ISO built and booted | **Not yet verified** |
| Calamares GNOME installation on target | **Not yet verified** |
| UrBackup/Linux/macOS backup orchestration | Planned |
| ReaR verified restore over netboot.xyz | Planned |
| Complete Nexus server platform | Planned |

## Upstream references

- [Debian 13.8 release](https://www.debian.org/News/2026/20261121)
- [Debian Live Manual](https://live-team.pages.debian.net/live-manual/html/live-manual/)
- [Debian Calamares settings package](https://packages.debian.org/trixie/calamares-settings-debian)
- [Recovery project specification](../docs/NETWORK_RECOVERY.md)
