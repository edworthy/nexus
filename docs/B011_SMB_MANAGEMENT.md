# Nexus B011 — SMB management (EXPERIMENTAL)

**Status: source implementation under review, not production certified.**
This branch provides an opt-in isolated Samba CLI workflow, offline SMB staging,
named-user authentication, read-only/read-write ACL grants, multiple share
definitions, rollback, a disk guard and an empty repository bootstrap.

It **does not** install Samba automatically. Installing a Nexus DEB **must not**
start or expose the SMB service. The Glass interface shows safe service state
and staged-preview names. An owner can start or stop an already prepared share
after password reauthentication and typed confirmation; the action is routed
through the fixed root setup broker and reruns the CLI's live checks. The web
console cannot create accounts, change ACLs, alter share definitions or read
staged preview contents.

## Prerequisites — disposable Debian 13 test host only

- A real spare mounted ext4/XFS disk **separate** from the OS physical disk.
- Root console and a private LAN interface with an actual assigned RFC1918 IP.
- No conflicting live system Samba daemon on TCP 445.
- Explicit manual installation of Samba dependencies:

    sudo apt install samba samba-common-bin acl iproute2 util-linux smbclient

WARNING: Installing Debian's Samba package may itself start Debian's system
smbd/nmbd services. On a **dedicated disposable test host**, check active units
and consciously disable the conflicting system service before using Nexus.
Do not disable an existing production Samba server just to test Nexus.

## 1. Inspect and plan

    nexus-backup-targets --json
    nexus-smb-plan --target /srv/backup-drive --share PrivateBackups --user backupuser --minimum-free-gib 100 --json

These are read-only. They do not prove independent physical-disk identity.

## 2. Stage offline (no share yet)

The Glass Shared Folders page can display and copy the staging command after the
operator has reviewed the planner output. The browser never runs the command.
Running it locally with sudo creates only the inactive root-owned preview
described below.

    sudo nexus-smb-stage stage \
      --target /srv/backup-drive --share PrivateBackups --user backupuser \
      --minimum-free-gib 100 --confirm 'STAGE PrivateBackups OFFLINE'

The inactive preview is a root-only JSON file under
/var/lib/nexus-smb-stage. It is NOT a Samba include. Missing, stale, or
unsuitable storage must be refused.

The directory is root-owned with mode `0750` and group `nexus-smb-status` so
Core can list safe preview filenames. Preview files remain root-owned `0600`;
Core and the web console cannot read their contents. The console reports names
only, not target paths or usernames. Package setup may create or migrate this
metadata directory but does not stage a share or activate Samba.

To remove an inactive preview without changing its target data or any Samba
configuration, use the local root-only discard command. The Shared Folders page
can prepare and copy this command for a name it has observed:

    sudo nexus-smb-stage discard --share PrivateBackups --confirm 'DISCARD PrivateBackups PREVIEW'

The browser does not run this command. It only removes the corresponding
inactive preview JSON file; it does not remove an active share or files on the
target disk.

## 3. Prepare standalone private-LAN configuration

Replace enp1s0 and 192.168.100.25 with the real assigned interface/IP:

    sudo nexus-smbctl prepare \
      --share PrivateBackups --interface enp1s0 --bind 192.168.100.25 \
      --access read-only --confirm 'PREPARE PrivateBackups RO'

For explicitly writable access, use --access read-write with the
confirmation 'PREPARE PrivateBackups RW'. RW MUST be tested separately.
The command checks disk separation, validates a private Samba config with
testparm, and writes a root-only manifest/config under /etc/nexus-smb.
**The service is still not started.** It never alters /etc/samba/smb.conf.

Multiple shares can be prepared (up to 16), after separate offline staging
for each. They must use the same private interface and IP. The service must
be stopped before changing share definitions.

## 4. Create dedicated account and grant scoped ACL

    sudo nexus-smbaccess account-add \
      --share PrivateBackups --create-unix-user \
      --confirm 'CREATE PRIVATE SMB USER backupuser'

The command prompts for the SMB password in the terminal, not in argv. It
creates a login-disabled local Unix account if explicitly authorised and a
separate private Samba password database.

    sudo nexus-smbaccess acl-grant \
      --share PrivateBackups \
      --confirm 'GRANT backupuser READ-ONLY ON PrivateBackups'

For RW use 'GRANT backupuser READ-WRITE ON PrivateBackups'. Nexus applies
an ACL **only to the mounted root directory**, never recursively. Existing
nested files, parent traversal, ACL masks and ownership require separate
manual verification. An ACL on the mount root does NOT grant access to every
file on the disk.

## 5. Activate only after independent security review

    sudo nexus-smbctl verify-installed
    sudo nexus-smbctl activate --confirm 'ENABLE NEXUS SMB ON PRIVATE LAN'
    sudo nexus-smbctl status

The owner may instead use **Enable SMB sharing** in Shared Folders after the
share has been prepared and verified locally. The console requires the current
owner password and the exact confirmation phrase. Each activation repeats
mounted-disk identity, dedicated account, ACL, Samba configuration, private
address and listener checks. Nexus still makes no firewall changes. The owner
can stop the service from the same page; disabling the service leaves its data,
configuration and account intact. This control does not prove Windows or Linux
client access.

This starts a separate nexus-smb.service using /etc/nexus-smb/smb.conf, and
an opt-in five-second mount/config guard timer. SMB3 encryption, required
signing, named-user restrictions and guest denial are specified. The
controller checks the intended TCP 445 listener after startup; it must
shut down if another/wildcard listener appears.

The guard stops Nexus SMB if revalidation fails, but it is **polling**,
not a zero-race guarantee. A disk unplugged between checks is a known
acceptance risk. DO NOT use production or critical backup data until
disconnection and fallback-path tests pass.

Nexus does not change UFW/nftables, UPnP or router configuration. Verify
LAN-only firewall rules manually before any client connection.

## 6. Real client acceptance and rollback

Run the scripts documented in qa/smb/README.md on a separate Linux and
Windows test client. Record Samba config validation, guest-denial,
read-only and writable access, reboot, disk unplug and recovery evidence.

To disable access immediately:

    sudo nexus-smbctl disable --confirm 'DISABLE NEXUS SMB'

To remove an inactive share **definition** without deleting files/accounts:

    sudo nexus-smbctl remove-share --share PrivateBackups \
      --confirm 'REMOVE OFFLINE SHARE PrivateBackups'

To restore an older saved configuration while the service is stopped:

    sudo nexus-smbctl rollback --confirm 'ROLL BACK NEXUS SMB CONFIG'

Account revocation:

    sudo nexus-smbaccess account-disable --share PrivateBackups \
      --confirm 'DISABLE SMB USER backupuser'
    sudo nexus-smbaccess acl-revoke --share PrivateBackups \
      --confirm 'REVOKE backupuser FROM PrivateBackups'

These do not erase existing data or delete Unix accounts.

## 7. Empty repository preparation (not a backup yet)

    sudo nexus-smbrepo prepare \
      --target /srv/backup-drive --name NexusRepository \
      --minimum-free-gib 100 \
      --confirm 'CREATE EMPTY REPOSITORY NexusRepository'

This creates an empty, private, root-owned directory and identity marker.
It does not format, overwrite, grant a backup daemon access, install UrBackup,
schedule a job, or prove any restore. A nonempty repository is never
automatically removed.

## Outstanding blockers

- Full successful Core/Auth/Glass/Suite DEB build and reproducibility
- testparm/real systemd service checks on installed Debian 13
- Existing system Samba coexistence and private interface/port testing
- Real Windows/Linux SMB read/write/denial/guest tests
- Reboot, unplug/replug, stale mount, disk-full and full rollback tests
- Permission/ACL inheritance, password rotation and simultaneous shares
- Independent end-to-end backup and metadata-preserving restore

Until these pass, **B011 stays in progress**. B012 UrBackup integration is
not authorised as complete merely because an empty repository exists.

## Alpha3-15 persistent storage identity

Only directly mounted ext4/XFS targets with unique hardware identifiers and filesystem UUIDs are supported. The physical disk WWN and available model/serial are recorded in a version 2 manifest, and the filesystem type and UUID are checked using a direct blkid probe. Linux names, major/minor numbers, /dev/disk/by-path, PARTUUID and filesystem UUID alone are not physical identities. Hardware IDs exposed through by-id links are useful for operator inspection but aliases are not independent evidence and are not accepted as a substitute for a unique WWN or model/serial. Missing or changed recorded identifiers, collisions and changed filesystems block startup and ACL operations. Inspect hardware and filesystem identifiers on a disposable host with lsblk -o NAME,TYPE,WWN,SERIAL,MODEL,UUID,FSTYPE and /dev/disk/by-id before preparation.

Version 1 manifests cannot be activated, extended or restored by rollback. Disable SMB explicitly, archive the private configuration securely, independently verify the intended disk and filesystem, remove all legacy share definitions using the existing offline remove-share command, then stage/re-prepare each intended share explicitly. This does not delete data or accounts. Never auto-enrol the disk currently at the old Linux name. Legacy empty-repository markers are also refused for inspection/deletion; manually review them offline rather than deleting or rewriting automatically. No migration or activation is performed at package installation. Identifiers can be spoofed and polling cannot prevent all unplug/replacement races.
