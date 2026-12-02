# Project: Nexus — Delivery roadmap

These are **feature gates, not promised release dates**. All phases begin unimplemented unless an issue/PR says otherwise.

| Version | Codename | Objective | Acceptance gate |
|---|---|---|---|
| 0.0 | Foundation | Plan, CI, package design, API contract, threat model | Docs and architecture review complete |
| 0.1 | Genesis | Installable Debian core and real Glass Console metrics | Clean GNOME/headless Debian install, auth, reboot, upgrade |
| 0.2 | Protection | UrBackup managed clients: Windows, macOS, Debian/Ubuntu, Arch and Fedora; optional Time Machine | File restores tested per OS; Windows image test, macOS Time Machine validation |
| 0.3 | Recovery | Recovery USB/ISO workflow and ReaR Linux paths | Blank-disk restores boot on advertised profiles |
| 0.4 | Storage | SMART, shares and validated pool tools | Zero default disk writes; negative-test destructive flow |
| 0.5 | Applications | Optional Docker and Compose app catalogue | Create/update/stop/restore data test |
| 0.6 | Virtualisation | Optional KVM/libvirt and Windows guests | VM lifecycle and recovery test |
| 0.7 | Connected | Offsite backups, alerts, secure VPN access | Offsite recovery exercise and security review |
| 1.0 | Stable | Signed deliveries, docs, reliability and security | Test matrix, repeatable restoration and upgrades |

## Version 0.1 checklist

- [ ] Define API schema, privilege boundary and first-run auth flow.
- [ ] Create solution/source scaffold and CI.
- [ ] Build unprivileged `nexus-core` systemd service.
- [ ] Implement CPU, RAM, network, storage and uptime telemetry.
- [ ] Port Glass Console into version-controlled web source.
- [ ] Connect UI cards to real APIs; proper unavailable/error states.
- [ ] Package `nexus-core`, `nexus-web` and optional desktop launcher.
- [ ] Test install/upgrade/remove in clean Debian 13 headless and GNOME VMs.
- [ ] Document admin setup, safe access and logs.

## Version 0.2 checklist

- [ ] Evaluate UrBackup server/client versions and upstream integration interfaces.
- [ ] Define client enrolment and trust model.
- [ ] Show backed-up clients and age of last successful backup.
- [ ] Manage scheduled file backups and supported Windows images.
- [ ] Support official macOS UrBackup client enrolment on Intel and Apple Silicon with Full Disk Access guidance.
- [ ] Offer optional separate Samba Time Machine backup share with tested recovery instructions.
- [ ] Enrol Arch Linux portable client (record rolling-release snapshot and AUR differences).
- [ ] Enrol Fedora portable client (SELinux enforcing and Btrfs-default test fixture).
- [ ] Publish [client support matrix](BACKUP_CLIENTS.md) with distinct file, image and bare-metal recovery statuses.
- [ ] Browse/restore individual files in disposable test clients.
- [ ] Define disk space/retention and alert behavior.

## Version 0.3 checklist

- [ ] Validate Windows image recovery onto blank UEFI disk.
- [ ] Develop ReaR-assisted Linux restore flow with supported ext4/LVM/UEFI matrix.
- [ ] Store recovery material securely and document secrets.
- [ ] Publish verified OS/filesystem/boot mode compatibility chart.
- [ ] Simulate failed and interrupted restore; error handling.

## Version 0.4 checklist

- [ ] Read-only disk inventory + SMART health.
- [ ] Samba share create/edit/remove with rights controls.
- [ ] Explicit disk provisioning safety wizard.
- [ ] ZFS feasibility and tests.
- [ ] Mixed-drive mergerfs/SnapRAID feasibility and clear parity limitations.

## Later stages

- **0.5:** Docker Engine/Compose optional integration, vetted templates, persistent volumes and permissions.
- **0.6:** KVM/libvirt VM workflows, Windows guest setup, backup and console access security.
- **0.7:** notifications, offsite backups and secure opt-in access.
- **1.0:** hardening, signing, installer QA, restore test matrix, licensing and documentation.

## Order of operations

The critical path is **Debian packages → secure core → Glass Console/real status → client backup → verified recovery**. Storage provisioning, containers and VMs are parallel optional workstreams after the foundation is trustworthy.
