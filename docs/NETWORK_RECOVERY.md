# Project: Nexus — Bare-metal network recovery (netboot.xyz / iPXE)

**Status:** Architecture and interactive-demo requirement only; no PXE daemon, restore image or client recovery has been deployed by Nexus as of 2026-12-02.

## Goal

A customer with a failed or blank system disk can connect **wired Ethernet**, boot a supported computer from network firmware, select **Nexus Recovery**, discover their backed-up client, and restore to a replacement disk, all without creating a USB stick.

**Do not confuse the components:** [netboot.xyz](https://netboot.xyz/docs/quick-start/) provides an iPXE-based boot menu and delivery path, **not** the disk imaging or restoration engine. **UrBackup** handles supported Windows image recovery and **Relax-and-Recover (ReaR)** prepares Linux rescue environments and rebuilds supported system layouts. Both require separately validated restore tooling and backups.

## Target architecture

```text
Computer with wired PXE/iPXE firmware (or USB iPXE bootstrap)
    |
    | DHCP from existing router / PXE-proxy if explicitly configured
    v
TFTP bootstrap: matching BIOS / UEFI iPXE binary
    |
    | HTTP(S) chain (local Nexus-hosted resources)
    v
netboot.xyz self-hosted menu + custom "Nexus Recovery" entry
    |
    +-- Windows: version-tested UrBackup restore environment (initially EXPERIMENTAL)
    +-- Linux: per-client ReaR OUTPUT=PXE rescue image
    +-- Utilities / memory tests (optional upstream netboot.xyz)
    +-- Exit / boot local disk
    |
    v
Recovery OS discovers Nexus/UrBackup data on LAN
    |
    | Authorized client selection and explicit wipe/restore confirmation
    v
Partition table + system volumes + bootloader restored as supported
    |
    v
Boot and integrity checks, recovery event logged in Nexus
```

## Packaging / lifecycle

- `nexus-recovery` is an **optional Debian package** with non-destructive first-run wizard, iPXE menu generation, image manifest, status API, and network-boot logging.
- Use the netboot.xyz **self-hosted menus/custom menu feature**. Prefer pinned upstream bootloader/menu revisions or validated local builds with verified checksums, to avoid an unreviewed latest boot image and to permit offline/LAN-only boot.
- Option A (preferred, no Docker requirement): native Debian HTTP service + TFTP-only daemon; reuse/update local netboot.xyz assets and serve Nexus recovery content separately. Option B: official netboot.xyz Docker helper as optional integration *only when Docker exists*, without forcing Nexus to depend on Docker.
- Install scripts should **not** modify router DHCP, create a second DHCP server, enable proxyDHCP, change VLANs or firewall rules, or expose boot services on WAN without a separate, explicit approval workflow.
- Provide a per-image compatibility manifest, expiry, hash, architecture, kernel/initrd paths, required ramdisk memory, and last recovery boot verification.
- ReaR rescue image generation remains a supported separate adapter; do not assume the UrBackup restore stick can boot by treating an ISO as an iPXE kernel.

## First-run wizard in Glass Console

**Computers & Backup → Recovery → Network boot** (and optionally a dedicated Recovery tab):
1. Check whether network boot services are installed and whether the Nexus host uses static addressing.
2. Select **Existing DHCP** (router administrator adds next-server/boot filename), **ProxyDHCP (advanced, opt-in and collision checked)**, or **USB iPXE bootstrap** when network DHCP changes are unavailable.
3. Select NIC / VLAN / accessible IP; show accurate BIOS vs UEFI boot filenames from the pinned netboot.xyz release.
4. Generate local recovery menu and link client-specific, architecture-matched rescue entries. Offer disabled/unsupported indicators, not executable broken links.
5. Explain Secure Boot requirements, wired-Ethernet requirement, available memory and fallback USB restore option.
6. Apply only after administrator review. Confirm the actual DHCP options manually on the router.
7. Boot disposable test VMs by network and confirm menu, image fetching, network access, recovery authorization and successful restore.

## DHCP coexistence and security

Per [netboot.xyz DHCP configuration](https://netboot.xyz/docs/docker/dhcp/), clients normally require an existing DHCP server to announce **next-server/TFTP** and the appropriate **boot-file-name**. netboot.xyz lists both BIOS (`netboot.xyz.kpxe`) and x86_64 EFI (`netboot.xyz.efi`); variants exist for different NIC drivers and architectures. We must not start two competing DHCP servers. Provide guidance for existing router DHCP and, only after investigation and consent, proxyDHCP alternatives.

Requirements:
- Bind the boot services to approved LAN NICs/VLANs; no default public exposure.
- Treat iPXE menus, rescue kernels, initrds, and ISO/extracted-rootfs content as executable artifacts: integrity verify all downloads, limit updates to trusted channels, enforce pinned versions, and guard image repositories against tampering.
- TFTP and plain HTTP are **not authenticated or encrypted**. Prefer HTTP(S) where iPXE supports it; never embed static admin credentials, backup decryption keys, or sensitive tokens in boot menu URLs, kernel command line, or downloadable assets.
- If TLS/HTTPS support is not compiled into iPXE, clearly label this and provide a LAN-only isolated network design rather than assuming encryption is available.
- Network-boot compatibility with **UEFI Secure Boot** must be tested for selected bootloaders and rescue images; do **not** tell users to disable Secure Boot by default or claim signed support without proof.
- All recovery disks/partitions are potentially destroyed. Require a second explicit, on-target confirmation, disk serial/size and matching client identity before any restore. PXE menus themselves must never auto-start a destructive restoration.
- Never show "Recovery verified" just because an image is published or an agent has completed a backup.

## Recovery profiles and limitations

| Profile | Boot method | Restore engine | Status |
|---|---|---|---|
| Windows 10/11, x86_64 UEFI | UrBackup official Restore Stick as a *candidate* iPXE-compatible image (validate kernel/initrd and any squashfs loading; confirm blank-disk boot) | UrBackup image restore | Planned / experimental netboot, no general guarantee |
| Debian/Ubuntu x86_64 UEFI or BIOS | ReaR per-client rescue, `OUTPUT=PXE` | ReaR + tested backup backend | Priority target for proof of concept |
| Arch Linux and Fedora | ReaR or an alternative validated distro-specific rescue workflow; needs Btrfs, SELinux, kernel, LUKS assessment | Supported backup backend only after restore test | Research / not yet guaranteed |
| macOS Intel or Apple Silicon | **Not** advertised as generic iPXE bare-metal recovery | Time Machine / supported native macOS recovery | Separate macOS workflow; no netboot.xyz claim |

See [backup client matrix](BACKUP_CLIENTS.md). A Linux file backup or UrBackup client agent does not automatically produce a complete machine image. macOS Apple Silicon firmware does not follow generic PC PXE boot procedures.

## Phased delivery

**0.3 Recovery A — Menu, non-destructive:**
- Optional `nexus-recovery` packaging and service-capability API.
- Self-hosted netboot.xyz bootloader + a custom Nexus menu, disabled when unconfigured.
- Guided existing-DHCP setup; display boot filenames for BIOS/UEFI.
- Query image inventory and show prepared vs untested rescue images.

**0.3 Recovery B — Verified Linux path:**
- First: Debian 13 ext4/LVM UEFI in disposable KVM guest.
- Generate ReaR `OUTPUT=PXE` rescue files, publish versioned assets, boot from LAN.
- Restore a disk image/backup to a brand-new blank virtual disk and validate boot, partition table, data, bootloader and client identity.
- Expand tested Linux coverage only after repeatable evidence (Ubuntu, then Fedora/Arch by filesystem).

**0.3 Recovery C — Verified Windows path:**
- Examine currently published UrBackup restore-stick 2.6.x layout and licensing, develop/test iPXE boot path for supported BIOS/UEFI and drivers.
- Do not rely on old forum recipes without retesting with the current release.
- Restore Windows UEFI/GPT to a blank virtual disk; include TPM/BitLocker escrow and firmware/driver considerations in compatibility reports.

**USB fallback:** always offer verified bootable rescue USB/ISO instructions if LAN boot cannot be supported. Test with secure-boot, NAT/VLAN, and BIOS/UEFI profiles.

## Suggested console API contract (not implemented)

```text
GET  /api/recovery/pxe/status        # installed, configured, interfaces, DHCP mode, services
GET  /api/recovery/images            # compatible menu assets + checksum and tested status
GET  /api/recovery/clients           # recovery profiles and prerequisites, no secrets
POST /api/recovery/pxe/config/plan   # dry-run changes only, administrative auth
POST /api/recovery/pxe/config/apply  # privileged, explicit admin confirmation
POST /api/recovery/images/publish    # checksum-verified staged artifacts
GET  /api/recovery/events            # audited boot and restore events
```

Avoid untrusted arbitrary file URLs, uncontrolled TFTP roots, unauthenticated privileged operations, or exposed config secrets.

## Acceptance gates

- [ ] No unsolicited DHCP or proxyDHCP traffic; existing network keeps working unchanged after package installation.
- [ ] Wired x86_64 BIOS and UEFI iPXE clients load local Nexus custom menu in isolated lab.
- [ ] All custom menu URLs and image hashes are verified; disabled entries cannot initiate a restore.
- [ ] Menu entries correctly reflect BIOS/UEFI, RAM, NIC, Secure Boot, profile and client compatibility.
- [ ] Debian ext4/LVM UEFI ReaR rescue network boots, restores blank disk, and boots the recovered OS.
- [ ] Windows UrBackup network restore succeeds in a supported, version-specific lab profile before enabling it as a standard choice.
- [ ] Arch/Fedora and macOS show accurate support limitations and fallbacks.
- [ ] Wrong-disk restore attempts require local, explicit disk identity/wipe confirmation.
- [ ] Rescue media can access a recovery server on a separate subnet only where routed DHCP relay/flow is deliberately configured and tested.
- [ ] Graceful offline/missing-DHCP boot failure and documented USB fallback.

## Reference iPXE menu

The repository includes a conservative, **non-production** [Nexus custom iPXE menu example](recovery/nexus-menu.example.ipxe). It requires administrator configuration of the local recovery URL and an actual, verified ReaR rescue chain script before it can launch Linux recovery. Its Windows entry deliberately does not boot an image until current UrBackup media is validated.

## Official references

- [netboot.xyz Quick Start](https://netboot.xyz/docs/quick-start/)
- [netboot.xyz Self Hosting and custom menu generation](https://netboot.xyz/docs/selfhosting/)
- [netboot.xyz Docker custom menus](https://netboot.xyz/docs/docker/custom-menus/)
- [netboot.xyz DHCP config and boot filenames](https://netboot.xyz/docs/docker/dhcp/)
- [Relax-and-Recover `OUTPUT=PXE` documentation](https://relax-and-recover.org/rear-user-guide/basics/configuration.html)
- [UrBackup Restore Stick download](https://www.urbackup.org/download.html)
- [UrBackup community PXE discussions — not official support guarantee](https://forums.urbackup.org/t/restoring-image-from-pxe/205)
