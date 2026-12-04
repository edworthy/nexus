# Nexus minimal Suite Live ISO — Debian 13

**Stage: pre-alpha image build and QA, not an installed-system release.**

This GNOME Live ISO boots Debian 13 Trixie using the minimal desktop package list, with **Firefox ESR only**, Calamares, networking, and one **Nexus Suite 0.1.0~alpha3-2** package already installed in the live root filesystem. No office suites, browser alternatives or developer toolchain are deliberately installed. Existing `--bundle base` and `--bundle development` profiles remain unchanged.

Nexus Suite includes the six implemented components: Core and read-only CPU/RAM/network/disk observations, Recovery status, locally enrolled HTTPS Auth, secure helper, compiled Glass Console and Welcome. These are not yet proven backups or restores. UrBackup, SMB shares, Drive Extender, Guardian and full server management remain future work.

## Build from Ubuntu 26.04

The image is assembled by the [minimal-suite-iso workflow](../.github/workflows/minimal-suite-iso.yml) on an ephemeral GitHub Actions runner. After the workflow succeeds, obtain its artifact, ISO checksum and rootfs verification reports from the workflow's **Artifacts** section. Verify the checksum before using a Live USB. This is different from the small standalone DEB artifact.

To rebuild locally, the machine needs the Nexus repo, Node 22/npm (to compile Glass), Docker, and the installed Ubuntu 26.04 Docker runtime; it uses a privileged temporary Debian 13 live-build container. Privileged Docker is root-equivalent, so use only trusted source code and build hosts.

```bash
git clone https://github.com/edworthy/nexus.git
cd nexus
git fetch origin
git switch build/minimal-suite-iso-alpha3
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run build)
./installer/build-iso.sh --prepare --profile gnome --bundle suite
sudo ./installer/build-iso.sh --build --profile gnome --bundle suite
sudo ./installer/build-iso.sh --verify-iso --profile gnome --bundle suite
```

Expected successful artifact: `out/nexus-installer/dist/nexus-13.8.0-gnome-amd64-0.1.0-alpha3-suite.iso`. Build needs Debian mirror access and significant disk space.

## Test in the Live session

1. Boot the ISO from Ventoy, a dedicated USB device or a diskless VM. **Booting Live does not install or modify the host disk by itself.** Running Calamares later can erase selected disks, so avoid the installer on hardware with important data.
2. Open GNOME Terminal, run `sudo nexus-suite-setup`, and complete the local owner setup. It enables only loopback Core, Recovery and Auth; it does **not** start root SMART sampling or the privileged helper. The Live user's sudo policy must allow this; the first-run setup is not silent.
3. Open Firefox. Its editable homepage and the Nexus Glass Console shortcut point to `https://127.0.0.1:8768/console/`. Firefox can show a connection error until setup is completed; the self-signed certificate must be independently verified before trusting it.
4. Log in with the newly enrolled owner, check actual telemetry and the disk inventory. Avoid interpreting SMART data as healthy if the optional probe is disabled; unknown must stay unknown.
5. With a nonpersistent USB or VM, changes to first-run credentials, service states and other settings are lost on reboot. This is expected. An installed Debian 13 test system can be upgraded in place using newer audited `nexus-suite_*.deb` packages instead of rebuilding the ISO.

## Acceptance requirements

- [ ] CI builds ISO bytes; SHA256 and BIOS/UEFI El Torito structural checks pass.
- [ ] Inspect *actual Live SquashFS* Debian status: Suite alpha3-2, Firefox ESR, GDM/GNOME, Calamares installed; no modular Nexus packages, office suites, extra browsers or Node/npm.
- [ ] Inspect Suite component versions and actual runtime files in SquashFS; Firefox policy opens the loopback Console.
- [ ] BIOS and UEFI boots show a functioning GUI, network, Firefox and GNOME settings.
- [ ] Live first-run owner enrolment works through `nexus-suite-setup`; HTTPS login works without opening ports on LAN.
- [ ] Calamares UEFI/BIOS installation to an **empty disposable disk**, remove ISO and reboot, verify all six module payloads survive and data paths are preserved on in-place Suite package upgrades.
- [ ] Check root SMART/helper units are disabled by default, no automatic disk modification, no credentials baked into ISO.

Passing the first three items is **not** proof the system boots and installs. Do not report production readiness until host/VM acceptance passes.
