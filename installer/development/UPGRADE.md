# Nexus Development ISO — setup and incremental upgrades

**Pre-alpha — disposable Debian 13.8 test system only.** This is a runnable Debian base with the Nexus packages that currently exist, not a completed backup NAS. Never install on the only copy of important data or assume Guardian protection.

## After the first installation (local console)

Debian Calamares (GNOME) or Debian Installer (headless) handles all storage partitioning and creates your local Linux account. Nexus does **not** create credentials or enable external management on installation. Make sure the ISO has been removed after installation and reboot into the installed OS.

Check what was installed, and which services actually run:

```sh
cat /etc/nexus-release
dpkg-query -W 'nexus-*'
systemctl status nexus-core nexus-recovery --no-pager
nexus-core-status
curl -fsS http://127.0.0.1:8767/api/v1/capabilities
```

The Core and Recovery HTTP APIs are **localhost only** and, in this pre-alpha, Core HTTP is not authenticated. They must **never** be bound or forwarded to a LAN/WAN address.

For the **optional Classic Glass HTTPS console**, use the **machine's own local terminal**:

```sh
sudo systemctl enable --now nexus-auth.service
sudo nexus-auth-setup
```

Choose a new owner username and a strong password (minimum 14 characters). This account is separate from the Debian user. Complete the setup promptly: the one-time bootstrap token expires after 15 minutes; restart the Auth service locally if it expires and retry. The locally generated TLS certificate is self-signed. Verify it before trusting in the local browser.

The minimal GNOME image includes **Firefox ESR** as its only graphical web browser. Firefox's start page is `https://127.0.0.1:8768/console/`; first-run and upgrade tabs are suppressed. In a **Live session**, before opening Firefox use `sudo systemctl start nexus-auth` and `sudo nexus-auth-setup` in Terminal to create a temporary owner. In an installed system, use `sudo systemctl enable --now nexus-auth` followed by `sudo nexus-auth-setup`. The generated HTTPS certificate is self-signed: independently check its certificate fingerprint before allowing an exception. Without Auth setup, Firefox may display a connection error; this is not an unlocked or anonymous Console.

In GNOME, open `https://127.0.0.1:8768/console/` **on that same machine**. On headless installations, the web interface is included but no remote browser, SSH or VPN is enabled by default. Follow a separately reviewed VPN/SSH tunnel procedure before attempting remote access; do not expose 8767/8768 on the LAN or Internet.

The opt-in `nexus-helper` service is root-only and disconnected from the web console; it is not needed for day-to-day read-only operation. The opt-in `nexus-disk-probe.timer` executes bounded SMART queries as root, and also starts disabled. See `/usr/share/doc/nexus-development/UPGRADE.md` and `docs/B010_QA.md` in the source checkout before enabling.

## Develop from this installed system

The Live ISO deliberately contains **no office suite, IDE or Node/npm development toolchain**. For developing on an installed Debian system, install Git and `dpkg-dev` separately (`sudo apt install git dpkg-dev`). To compile Classic Glass, install a compatible Node.js 22/npm toolchain from a trusted source. Then clone the repository on your installed disk; the tested integrated baseline is now on `main`.

```sh
git clone https://github.com/edworthy/nexus.git
cd nexus
git fetch origin
git switch main
python3 -m unittest discover -s services/nexus-core/tests -v
python3 -m unittest discover -s services/nexus-auth/tests -v
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run build)
```

Develop new versions on a separate Git branch, review and test source, then build local Debian archives using the package scripts. The installed Nexus Web needs **no Node runtime**; Node is for developers only.

## Update without reinstalling the OS

Debian OS security and normal package updates work through its official APT repositories:

```sh
sudo apt update
sudo apt upgrade
```

**This does not update Nexus packages:** there is no automatic signed Nexus APT feed yet. To update Nexus, produce or obtain a **trusted** package bundle from the desired reviewed revision; compare its hashes against a trusted, independently supplied digest, then unpack into a new folder containing only one version of each expected package.

Example (run after testing the same update in a disposable VM and backing up important Nexus state):

```sh
# From a directory containing the reviewed, matching versions:
sudo apt install ./nexus-recovery_*_all.deb ./nexus-core_*_all.deb \
  ./nexus-helper_*_all.deb ./nexus-auth_*_all.deb ./nexus-web_*_all.deb
dpkg-query -W 'nexus-*'
systemctl status nexus-core nexus-recovery --no-pager
```

Add `nexus-welcome` or `nexus-headless` only when those profile-specific DEBs have changed. Do not use the wildcard command above when a directory contains multiple versions of the same package. Read the exact `apt` transaction and confirm it does not unexpectedly remove software; do not use unattended `-y` upgrades. Keep the existing Debian installation and user data in place.

Config conffiles in `/etc/nexus-*` are managed by dpkg. Owner keys and accounts, Core SQLite, Recovery images, network history and audit logs are intended to survive package *upgrades* and removals; **this is not a substitute for making and testing separate backups**. Do not wipe `/var/lib/nexus-*` or automatically replace operator-edited configs.

After an update, check the service versions/status and reopen the local HTTPS console. Existing root Helper and SMART opt-ins must not be silently enabled by a package update.

## Build a new ISO from installed Debian 13 (optional)

Run tests before creating the new image. The minimal ISO is unchanged; the development bundle is explicit:

```sh
sudo apt install live-build debootstrap xorriso squashfs-tools \
  syslinux-common syslinux-utils isolinux grub-pc-bin grub-efi-amd64-bin \
  mtools dosfstools dpkg-dev
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run build)
./installer/build-iso.sh --prepare --profile gnome --bundle development
sudo ./installer/build-iso.sh --build --profile gnome --bundle development
sudo ./installer/build-iso.sh --verify-iso --profile gnome --bundle development
```

This makes **a new installation ISO**, not an in-place update. It requires network access to Debian mirrors and substantial space. Always verify a clean-install/reboot in a disposable BIOS/UEFI VM before using new hardware.

## Not yet integrated

UrBackup backup jobs and restores, secure SMB shares, Drive Extender/mergerfs pools, Guardian verified replication, KVM management, full network recovery, remote login and self-updating signed Nexus packages are planned. Current screens must not label these as working or protected.

**Acceptance status:** Automated package/source tests can be green while full ISO install/reboot and real SMART/backup/storage validation remain open. See the dedicated development ISO QA guide in the repository.
