# Alpha3-75 — Virtual Machines

## Implemented slice

The owner-only Virtual Machines page reads the local QEMU, libvirt and KVM host state and lists existing system libvirt guests. The observation is sourced from the Debian package database, systemd, local binaries, `/dev/kvm` and `virsh -c qemu:///system`; it is not sample data. The guest inventory is capped at 64 and reports partial/unavailable states when libvirt cannot return all details.

On a clean Debian 13 amd64 server, an owner can request installation of a fixed set of QEMU, libvirt and `virt-install` packages. The broker refuses to install over any detected or partial virtualization setup. It refreshes APT metadata, simulates the fixed transaction, then installs with package removals, package upgrades and recommended packages disabled. Nexus enables the first detected libvirt system socket and confirms its active state. The owner must reauthenticate and type the confirmation phrase.

When the host is ready, an owner can start an observed stopped/crashed guest or ask a running guest to shut down gracefully. Each action is reauthenticated, typed-confirmed and restricted to a UUID from the current inventory. Shutdown sends the libvirt ACPI shutdown request and waits for an observed stopped state. The broker does not use forced power-off.

## Not included or verified

- Creating a guest or selecting its OS, CPU, memory, disk, network or firmware.
- Browser VNC/SPICE console, snapshots, backup, restore or guest-aware protection.
- User-session libvirt guests; this slice checks only `qemu:///system`.
- Guest start/shutdown acceptance on a real Debian host, Windows guest or Linux guest.
- Host install acceptance on disposable Debian 13 or validation that every firmware exposes `/dev/kvm`.
- Package update candidates or general host package upgrades.

Existing, failed or partial host installations are shown for review; automatic package replacement is not offered. A present `/dev/kvm` device is an observation, not proof that a guest booted or uses hardware acceleration. A stopped guest may not have a current successful backup.

## Build

Build the consolidated package on Ubuntu 26.04 or Debian 13 with Node.js 22, npm, Python 3 and `dpkg-deb`:

```bash
(cd web/nexus-web && npm ci && npm run build)
bash packages/nexus-suite/build-deb.sh out/nexus-suite-alpha3-75
```

The release is Suite `0.1.0~alpha3-75`, Web `0.1.0-58`, Auth `0.1.0-44`, Core `0.1.0-28`, and the bundled Linux Client `0.1.0-11`. The build includes the archive and dependency-policy audit. It does not run automated feature tests or install packages on the build host.
