# Nexus 0.1.0-alpha2 — Integrated Development ISO

**State:** Pre-alpha source integration. Do not claim a complete installation until GitHub produces a real ISO, the live filesystem's DEB inventory is verified, and clean Debian 13.8 BIOS+UEFI installations/reboots pass.

## Target and available profiles

- **Build host:** Ubuntu 26.04 using the privileged Debian 13 Trixie Docker live-build toolchain, or Debian 13 native. Docker is root-equivalent and must run on a trusted development host.
- **GNOME:** Debian GNOME, Calamares, first-run development Welcome, local browser to owner-enrolled Classic Glass.
- **Headless:** Debian Installer/local console, Core and included Web assets but **no browser, SSH server or remote access enabled by default**. Do not claim all DEBs are present in the installed headless system until the actual d-i route passes.
- **Bundle:** opt-in `--bundle development`; the legacy `--bundle base` (default) remains available with the original ISO/DEB names. Separate staging trees and ISO filenames prevent mixups.

## Included components

| Debian package | Source revision | Default behaviour |
|---|---|---|
| nexus-recovery | 0.1.0-3 | Loopback read-only recovery status (not working restores) |
| nexus-welcome (GNOME development) | 0.1.0-3 | First-login overview and explicit account setup |
| nexus-headless (headless only) | 0.1.0-1 | Local CLI and login hint |
| nexus-core | 0.1.0-4 | Loopback Core API, SQLite, actual host telemetry, network history and disk observations |
| nexus-helper | 0.1.0-1 | Root-only control socket, remains **disabled** |
| nexus-auth | 0.1.0-5 | Loopback HTTPS, no default owner, remains **disabled** until local setup |
| nexus-web | 0.1.0-4 | Compiled Classic Glass UI assets, no extra server process |

The B010 SMART root service is shipped as part of Core but its timer remains disabled. UrBackup, protected shares, live Drive Extender/Guardian and KVM are not present as functioning services.

## Build development ISO

Run all source/test checks before ISO assembly. For Ubuntu 26.04 install Docker, `python3`, `git`, `nodejs`/npm and xorriso; source dependencies are pinned with the committed lockfile.

```sh
git clone https://github.com/edworthy/nexus.git
cd nexus
git fetch origin
git checkout build/nexus-development-iso
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run build)
./installer/build-iso.sh --check --profile gnome --bundle development
./installer/build-iso.sh --prepare --profile gnome --bundle development
sudo ./installer/build-iso.sh --build --profile gnome --bundle development
sudo ./installer/build-iso.sh --verify-iso --profile gnome --bundle development
```

Expected file is `out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha2-development.iso` with `.sha256` and `.qa.json`. For headless, replace `gnome` with `headless`.

On a fresh GitHub Actions runner the `development-iso.yml` workflow builds both profiles, compiles Web, audits all six DEBs, checks xorriso boot records and inspects `var/lib/dpkg/status` **inside the live squashfs** to prove the expected versions actually exist. A boot screenshot or live-squashfs package check is not proof of an installed OS.

## Minimal Live GNOME and browser acceptance

- [ ] Inspect the ISO's SquashFS `/var/lib/dpkg/status`: `firefox-esr`, `gdm3`, `gnome-session`, `gnome-shell` and `calamares` are installed.
- [ ] No `task-gnome-desktop`, `gnome-core`, `libreoffice*`, other office suites, `chromium*`, `epiphany-browser*` or an installed development Node/npm toolchain.
- [ ] Firefox reads `/etc/firefox/policies/policies.json`, opens `https://127.0.0.1:8768/console/` as its homepage and does not show Firefox's welcome/update tab. Homepage stays user-changeable.
- [ ] Live boot: start `nexus-auth` and run `nexus-auth-setup` locally, verify the TLS certificate and authenticate via Firefox. Closing Firefox must not terminate Nexus services.
- [ ] GNOME settings, Terminal, Files, networking and Calamares remain usable with the reduced package list.
- [ ] Installed GNOME: Firefox homepage and Console shortcut survive first reboot and later `nexus-welcome` upgrades. Do not automatically expose remote access.

## Required installed-VM acceptance gates

- [ ] GNOME BIOS VM: live boot, Calamares install to blank qcow2, detach ISO, reboot, GNOME login and development Welcome appear; Core and Recovery local health endpoints respond.
- [ ] GNOME UEFI VM: identical test with OVMF, remove ISO and reboot; check boot loader, network and user account.
- [ ] Headless BIOS and UEFI VMs: **prove the Debian Installer actually installs all six Nexus packages from the ISO**. If it does not, the headless image must be marked unsuitable until installer integration is fixed.
- [ ] `dpkg-query -W 'nexus-*'` reports the expected six versions and `cat /etc/nexus-release` indicates `NEXUS_BUNDLE=development` on the installed OS.
- [ ] `nexus-core`, `nexus-recovery` bound to 127.0.0.1 only. Confirm no `0.0.0.0:8765/8766/8767/8768`, no default SSH listener, no automatic first-owner creation.
- [ ] `nexus-auth` initially stopped/disabled; from local console explicitly enable, run `sudo nexus-auth-setup` with strong owner password, open HTTPS `/console/`, verify login/session/CSRF, viewer/owner rights, and logout.
- [ ] `nexus-helper` and `nexus-disk-probe.timer` initially stopped/disabled; no root web authorization, no automatic SMART queries/disk-writes.
- [ ] Browser overview: real CPU/memory/network/disk observations, error/freshness states; unimplemented backups/Guardian/VM show not integrated (no fake protection).
- [ ] Clone VM/snapshot. Install revised Core/Auth/Web `.deb` files with `sudo apt install ./...`, reboot and verify owner database, TLS key, Core SQLite migration history, recovery data, network history and operator-edited conffiles remain intact.
- [ ] Negative upgrade: interrupted dpkg transaction/rollback/purge policies, mismatched version/dependencies, owner/session revocation and absence of unexpected package auto-enable.
- [ ] No ISO or Nexus code ever automatically formats, wipes, mounts, changes host DHCP or creates remote accounts. Only Debian's graphical/text installer selects and confirms the system target disk.
- [ ] Verify ISO SHA256 against a **trusted independent** source and inspect upstream Debian base packages; GitHub artifact checksum stored in the same artifact provides integrity only, not strong authenticity.
- [ ] Confirm B001/B002 **base** ISO staging and legacy `SHA256SUMS` outputs remain unchanged.

## Incremental development after installation

An installed Nexus system is the long-lived test machine. Debian official security updates continue through APT. Nexus component updates are separate, manually reviewed `.deb` installs until a signed package repository is delivered. Follow [UPGRADE.md](development/UPGRADE.md); do not present `apt upgrade` as a Nexus auto-update channel.

**Not a stable release.** ISO structural checks, live-image package inventory and installed-VM reboot/upgrade are distinct gates. Mark clearly which have passed.