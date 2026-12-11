# Alpha3-74 — Component status

**Source implemented; installed-server acceptance pending.** The owner-facing
Components page brings the main server services into one refreshable view:
Nexus Suite, UrBackup, Docker/Compose, OwnTone, QEMU, libvirt/KVM and SMB.
Each card reports a live observed state and version or service detail where the
existing status adapter provides one. Actions link to the existing setup and
management sections.

The QEMU/libvirt/KVM observer is read-only. It checks Debian package records,
systemd unit state, the QEMU and `virsh` binaries, CPU architecture, Debian
release and `/dev/kvm`. It does not install packages, create guests, inspect
guest disks or claim that a virtual machine has booted. The page labels those
operations as planned.

Refreshing the page does not change the server. The existing Docker sample
image control can update the Nexus sample image; it does not update Docker
Engine or arbitrary containers. Other component-specific controls retain
their existing scope. This build does not query package update candidates or
run host package upgrades. Server packages still use a reviewed local APT
transaction.

## Recommended update experience

Add this in a separate, reviewed slice:

1. Check the package-index refresh time and show installed and repository
   candidate versions per component. Mark unsupported or externally managed
   packages clearly.
2. Before an update, show the exact package transaction, including dependency
   changes, removals, expected service restarts and possible downtime. Refuse
   removals or changes outside the selected component's allowlist.
3. Update one component at a time after owner password reauthentication and
   typed confirmation. Refresh service status afterward and report the result
   without claiming data integrity or restore success.
4. Keep “Update all” disabled until backups, rollback and service-restart
   windows are implemented and accepted.

This keeps the first status screen useful while preventing a package being
present from being mistaken for a healthy service or a tested backup.
