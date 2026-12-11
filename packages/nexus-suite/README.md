# Nexus Suite — Debian package (v0.1.0-alpha3)

This single Debian package combines the current Nexus Core, Recovery, HTTPS Auth, Secure Helper, compiled Classic Glass Console and Welcome into a genuine dpkg-owned `.deb`, without installing nested packages or preconfigured credentials.

**Current source revision:** Suite `0.1.0~alpha3-76`, Web `0.1.0-59`, Auth `0.1.0-45`, Core `0.1.0-28`; Linux Client `0.1.0-11` is rebuilt and bundled with each Suite release. Alpha3-76 adds a compact owner storage wizard for selecting unmounted disks, ext4/XFS, and separate volumes or a later mergerfs pool. Formatting requires two owner reauthentications, a fresh read-only disk plan, a second typed identity phrase, and a five-minute one-use authorization. It creates GPT plus one filesystem partition but does not mount disks. ZFS and automated mount management are not included; disposable-disk/VM acceptance remains open. See [the Alpha3-76 storage note](../../docs/ALPHA3_76_STORAGE_SETUP.md). Alpha3-75 adds an owner-facing Virtual Machines page: read-only QEMU/libvirt/KVM status, clean Debian 13 amd64 host setup, system guest inventory, and owner-confirmed guest start or graceful shutdown. It refuses automatic installation over existing or partial virtualization setups. Guest creation, resource tuning, browser consoles, VM backup/restore, and real guest lifecycle acceptance remain open; see [the Alpha3-75 VM note](../../docs/ALPHA3_75_VIRTUAL_MACHINES.md). Components does not yet check package update candidates or upgrade host packages; see [the Alpha3-74 component status note](../../docs/ALPHA3_74_COMPONENT_STATUS.md).

The client Companion page can fetch updates from the server after a one-time trust step and local administrator approval. It pins the exact HTTPS certificate, verifies the DEB checksum and package identity, and installs only a newer client package. New clients save this trust source during enrollment; existing clients need one manual client install before in-app updates are available. The download page shows the server address and certificate fingerprint for this setup. Direct private HTTPS is required; Cloudflare Access is not supported for update pinning. The client also guides installation of the official UrBackup client and can redeem a one-use, ten-minute Nexus setup code for VPN or routed-subnet pairing. The owner confirms client creation in the console; the target computer checks the Nexus TLS certificate pin and asks its local administrator before changing UrBackup settings. Same-subnet discovery remains key-free. Actual Linux desktop, VPN, update and restore acceptance remain open. Applications adds optional owner-mediated Docker/Compose and OwnTone service management. OwnTone indexes one explicitly selected mounted music folder, reports provider-observed counts and scan state, and supports an owner-opt-in DAAP/Bonjour share bound to one selected private IPv4 address with separate generated DAAP and web-admin passwords. Sharing remains off by default; Nexus makes no firewall changes. The listener uses unencrypted HTTP, so only use a trusted LAN. The Shared Folders page can start or stop a locally provisioned SMB service after owner-password reauthentication; Samba installation, account creation, ACL grants and share configuration remain explicit local steps. SMB client access is not verified. Nexus browsing/playback and Spotify setup are not included. Spotify downloads and DRM removal are not supported. The selected music source must already be readable by `owntone`; Nexus mounts it read-only and does not alter permissions. Storage prepares local ext4/XFS formatting and layout commands; B023 can record independent mounted volumes or configure an optional mergerfs file-level pool from persistent ext4/XFS mounts. It never imports or formats disks during pool setup. Storage disposable-disk, mergerfs failure/reboot, OwnTone install/index/discovery/client playback, and VM acceptance remain open; this is not a production-ready storage, music or backup system.

## Build one DEB locally

On Ubuntu 26.04 or Debian 13 with Node.js 22, npm, Python 3 and `dpkg-deb` available:

```bash
git clone https://github.com/edworthy/nexus.git
cd nexus
(cd web/nexus-web && npm ci && npm run build)
bash packages/nexus-suite/build-deb.sh out/nexus-suite-alpha3-76
```

This builds the production Web assets, Linux Client package and consolidated Suite archive, then checks package identity, SHA-256 and archive policy. It does not run automated feature tests, install the DEB, change host disks or start Nexus services.

Output after successful local testing:

```text
out/nexus-suite-alpha3-76/nexus-suite_0.1.0~alpha3-76_all.deb
out/nexus-suite-alpha3-76/nexus-suite_0.1.0~alpha3-76_all.deb.sha256
out/nexus-suite-alpha3-76/nexus-suite_0.1.0~alpha3-76_all.deb.qa.json
```

The GitHub Suite CI workflow can be started **manually** if Actions is enabled on the repository. If Actions is disabled, no remote artifact is produced; build locally using the above command.

## Install on clean test Debian 13

From the folder containing the built DEB, after separately backing up any existing Nexus state:

```bash
sudo apt update
sudo apt -s install ./nexus-suite_0.1.0~alpha3-76_all.deb
```

Read the simulated APT transaction. The Suite `Conflicts/Replaces` existing modular `nexus-core`, `nexus-auth`, `nexus-web` and other split Nexus DEBs, so APT may propose removing them. **Stop if it would remove unrelated packages.** On an isolated clean test machine, proceed:

```bash
sudo apt install ./nexus-suite_0.1.0~alpha3-76_all.deb
sudo nexus-suite-setup
# Open the printed HTTPS URL in your browser, or click Nexus Setup on the desktop.
```

Only Core and Recovery (local loopback) start on a clean installation; Auth enrolment requires explicit local operator setup; guided browser enrolment uses a root-authorised one-time setup code. The portable Console launcher opens Firefox ESR (Debian), Firefox (Ubuntu), or the default browser at `https://127.0.0.1:8768/console/`; Firefox is **recommended but not a mandatory package dependency**. The generated TLS certificate is self-signed; verify its fingerprint before trusting it.

## Read-only local backup-target inspection

On the Debian host, run the new B011 preflight command without sudo:

```bash
nexus-backup-targets
nexus-backup-targets --json
nexus-backup-targets --target /srv/backup-disk --minimum-free-gib 100 --json
```

The exact-target review checks whether an already-mounted path has at least the specified free space, but **never grants approval** or creates anything. This observes *existing* Linux mounts and warns about read-only paths, OS-root ambiguity, bind mounts, Btrfs subvolumes, nested mounts and unknown capacity. It performs no disk I/O other than metadata reads, never creates a repository and never approves a device for backup.

## Glass target review (B011)

The authenticated **Storage** page includes an existing-mount selector and a numeric minimum-free-space setting. The **Shared Folders** page also uses current Core mount observations to generate a read-only `nexus-smb-plan` command. Both pages use actual Core mount observations and show advisory warnings for insufficient capacity, unknown data and unsupported mounts. The selectors never contain unobserved user-supplied paths; planning and target review do not change the host. Even when no warnings are found the result is "Manual review required — never approved". The CLI remains authoritative for its independent validation and never grants write access.

## Shared Folders planning, staged-preview status and cleanup (alpha3-33)

The Shared Folders page displays the reported Samba service state, current mounted targets and safe names of staged inactive previews. Choose an observed mount, enter a proposed share name and dedicated user, then generate a read-only planner command. After reviewing the planner output on the server, the page can display a separate command for staging an inactive preview. When a preview is present, it can also prepare a copy-only local command to discard that preview. Core can list the preview filenames through a dedicated system group; preview files remain root-only and their contents are not read by the API. The browser never executes shell commands, provisions accounts, changes ACLs, edits share definitions or modifies target data. An owner may start or stop an already provisioned share after password reauthentication and typed confirmation; the fixed broker reruns the CLI's live safety checks. Firewall and Windows/Linux access remain unverified.

## B011 read-only backup target preflight

The Glass Storage screen now lists observed, already-mounted paths under `/mnt`, `/media` and `/srv` with free space and warnings. Use it for planning only: **all targets remain unverified and no repository is configured**. No SMB share is enabled, no disk is formatted, and no backup client or job is started. See [B011 QA and remaining acceptance gates](../../docs/B011_QA.md).

## SMB share planning (B011 — preview only)

This release introduces `nexus-smb-plan`, a **local, non-privileged and read-only** companion to `nexus-backup-targets`. On an already mounted filesystem:

```bash
nexus-smb-plan --target /srv/backup-drive --share PrivateBackups --user backupuser --minimum-free-gib 100 --json
```

The command uses the live host mount preflight and produces a **proposed** named-user SMB share policy with these hard limits: **read-only access, guest access disabled, not browsable and no symlink following**. It rejects unsafe names, system accounts, unobserved/dangerous mounts and insufficient capacity. A proposal with no warnings is still only `manual_review_required` and cannot ever be approved automatically. A blocked proposal returns exit status `2` but prints the JSON diagnostics.

It **does not** install/configure Samba, create the share or a user, modify permissions, change firewall rules, publish a network service or create a backup repository. The plan intentionally does not generate a deployable `smb.conf` or promise a working share; authenticated opt-in provisioning, LAN/ACL checks and real Windows/Linux read/write-denied validation remain future B011 work. No `sudo` is required.

## Inactive SMB configuration staging (alpha3-8)

The new `nexus-smb-stage` command offers a safe, **operator-initiated offline** step after `nexus-smb-plan`:

```bash
# Normal user: display an informational Samba snippet, never write
nexus-smb-stage preview --target /srv/backup-drive --share PrivateBackups --user backupuser --minimum-free-gib 100

# Root only: explicitly confirm writing a NON-ACTIVE preview to private state
sudo nexus-smb-stage stage --target /srv/backup-drive --share PrivateBackups --user backupuser --minimum-free-gib 100 --confirm 'STAGE PrivateBackups OFFLINE'

# Discard that inactive preview; no Samba service is touched
sudo nexus-smb-stage discard --share PrivateBackups --confirm 'DISCARD PrivateBackups PREVIEW'
```

The stage command rechecks real mounted-target observations and refuses insufficient/unsafe capacity and invalid user/share names. It writes **one root-owned `0600` JSON preview** in `/var/lib/nexus-smb-stage`, a root-owned `0750` directory whose `nexus-smb-status` group can list filenames only. Core never reads preview contents; they remain root-only and are not included by Samba. Existing previews cannot silently be overwritten. Root ownership, symlink and hardlink checks protect staging and discarding. Only very conservative ASCII mount paths are eligible; unusual paths need manual handling.

**Critical:** This command is NOT a share installer. It does not install Samba, write `/etc/samba/smb.conf`, create an account, change ACLs, open ports, start/reload `smbd`, or modify backup data. It does not establish that the drive is physically independent. A later opt-in activation implementation requires separate testing with real Windows/Linux clients and Samba configuration validation. Nexus installation itself never stages anything.

## B011 cumulative SMB management candidate (alpha3-13)

**Experimental:** The optional `nexus-smbctl`, `nexus-smbaccess`, and `nexus-smbrepo` tools implement local, explicitly confirmed preparation and testing of an isolated SMB3 file server, private users and ACLs, offline rollback, and an empty backup repository. Shared Folders shows owner-only configuration status and can start or stop an already provisioned service after password reauthentication, typed confirmation and CLI safety checks. It cannot install Samba, create accounts, grant ACLs or edit share definitions. The optional `nexus-smb.service` and safety polling timer are **never auto-started** by package installation. Samba, ACL tools and iproute2 are **suggested only**, not installed as dependencies.

A proposed configuration is validated by Samba `testparm` before any activation. Starting the service requires a root-only confirmation; only an assigned RFC1918 LAN IPv4 is supported. The mount is checked against the OS physical disk. The 5-second guard detects stale configurations or missing mounts, but is not a guarantee against every unplug race or filesystem fallback.

See [experimental B011 operations and safety guide](../../docs/B011_SMB_MANAGEMENT.md) and [real Windows/Linux acceptance scripts](../../qa/smb/README.md). **Never test with production backup disks.** Client access, disk-removal recovery, backup restore and production-ready Samba remain unverified.

## Updates and safety

Further `nexus-suite` releases are installed through a reviewed local `sudo apt install ./nexus-suite_...deb` transaction, with Debian conffiles and application StateDirectory data retained. A proper independent backup remains essential before upgrades, and there is **no signed Nexus APT update repository** yet.

Package audit, disposable Debian 13/Ubuntu dependency checks, real systemd service behaviour, actual backup disks and full SMB Windows/Linux access must be considered separately. No source-only or archive test proves production readiness.

### Alpha3-14: startup and guard hardening

The experimental SMB service now checks the dedicated Samba account flags and mounted-root effective ACL before startup and during guard passes. The guard also checks the TCP/445 listener. Failed shutdown operations are reported explicitly; no package installation enables SMB. This source checkpoint is not an independently tested or published binary.

## Guided setup and optional Remote Desktop (alpha3-16)

See [first-run and RDP guide](../../docs/GUIDED_SETUP_RDP.md). Click **Nexus Setup** on a desktop (sudo authorisation in a terminal); the browser runs as the normal user. On a headless Debian system run sudo nexus-suite-setup in a trusted interactive console or SSH session, verify the printed TLS fingerprint, and use the printed SSH tunnel command from your client. Create the owner using the short-lived code, then continue to optional RDP guidance and Glass. Terminal-only setup remains available with sudo nexus-suite-setup --terminal. Existing owners are not reset.

RDP packages are **Suggests**, not Depends/Recommends: the explicit nexus-rdp install profile installs xrdp, xorgxrdp, XFCE and session dependencies with both services masked. Do not manually install all suggested packages just to set up Nexus. The profile does not automatically start RDP, install SSH, change the firewall, or enable SMB. Direct LAN RDP and browser root service toggles are not supported in this revision. Test on spare Debian 13 only.

## alpha3-17 default internal LAN setup

Run Nexus Setup once after installation. It automatically selects an unambiguous private IPv4 LAN and prints the verified HTTPS URL on default TCP/8768. Open https://SERVER-IP:8768/ from the same subnet. Glass Server setup provides hostname, network review, optional services, RDP controls and storage review. When explicitly enabled, managed RDP supports direct internal TCP/3389 without SSH. Keep the local recovery console and avoid router port forwarding. See [alpha3-17 LAN setup](../../docs/ALPHA3_17_LAN_SETUP.md); this supersedes alpha3-16 loopback-only instructions. Source candidate, live Debian acceptance pending.

## alpha3-18 LAN navigation and TLS trust

After setup, http://SERVER-IP/ redirects to the selected LAN HTTPS Glass address at port 8768. Only GET/HEAD navigation is served on port 80, with no login, proxy or API. Existing LAN policy and TLS identity are preserved; a port 80 conflict does not stop HTTPS. The package normalises staging directory modes and audits /etc/nexus-auth as root:root 0755. The launcher also repairs this one package-owned directory, refuses symlinks, and prints the underlying LAN policy error.

The browser must trust the local HTTPS certificate; see [LAN redirect, certificate and GNOME RDP](../../docs/ALPHA3_18_ACCESS.md). GNOME Remote Desktop is a separate optional package and must not run on port 3389 concurrently with managed xrdp. Native GNOME integration is not managed by Glass yet.

## alpha3-19 hostname and GNOME Remote Login

After setup, use http://HOSTNAME/ or http://HOSTNAME.local/ on the selected private LAN. The bare name requires local DNS; .local uses mDNS (avahi-daemon recommended). IP recovery remains available. A separate exact-SAN hostname certificate is selected through SNI; verify and trust it independently. Glass detects GNOME/GDM and offers a separate opt-in native Remote Login provider with observed status, preparation and service controls. Native credentials/TLS remain in GNOME; a scoped nftables guard requires explicit approval. See [alpha3-19 hostname and GNOME guide](../../docs/ALPHA3_19_HOSTNAMES_GNOME.md). This is an unvalidated source candidate.

## alpha3-20 reliability

Fresh Suite installs on a running systemd host now default to private-LAN HTTPS when an eligible interface can be selected unambiguously; owner enrollment still requires a local one-time code. Existing policies and enabled states are preserved on upgrade. The package requires an NTP provider and RTC tools, classifies certificate validity errors and adds bounded recovery of enabled LAN services, `sudo nexus-doctor` and a read-only System health tab in Glass. No automatic RDP provider switch or certificate rotation. See [alpha3-20 reliability and acceptance](../../docs/ALPHA3_20_RELIABILITY.md).
