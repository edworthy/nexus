# B011 real SMB interoperability and recovery acceptance

**No simulated unit test proves a Samba share works.** Run these checks from
*separate* Windows 11 and Linux machines against a disposable Debian 13 host.
Use a spare independently verified disk and dedicated RFC1918 interface.
Nexus does not install Samba or change firewall rules automatically.

## Linux

Install smbclient on the client and run these commands (replace the example
server address with your isolated Nexus LAN address):

    bash qa/smb/linux-smoke.sh 192.168.100.25 PrivateBackups backupuser ro
    bash qa/smb/linux-smoke.sh 192.168.100.25 PrivateBackups backupuser rw

Use the rw invocation only for an explicitly writable share. The script
prompts for the SMB password, tests an authenticated SMB3 listing, checks
guest denial, and performs disposable write/deny or write/readback/delete.

## Windows 11

Run PowerShell with a new client session so Windows does not reuse cached
credentials:

    .\qa\smb\windows-smoke.ps1 -Server 192.168.100.25 -Share PrivateBackups -User backupuser -Mode ReadOnly

It prompts with Get-Credential, verifies browse and denied-write or actual
write/read/delete. Test anonymous access in a fresh *uncached* session: Windows
credential reuse can mask guest-access problems.

## Acceptance checklist (do not mark B011 complete otherwise)

- [ ] Installed Samba version and testparm validated on Debian 13
- [ ] Nexus SMB service disabled on package installation
- [ ] No conflicting system smbd service listening on port 445
- [ ] Only the intended RFC1918 interface is reachable on TCP 445
- [ ] No public firewall rule, DHCP/UPnP change or router exposure
- [ ] Dedicated login-disabled Unix/Samba user, password rotation and revocation
- [ ] Guest connection and anonymous browsing denied
- [ ] RO share denies writes; RW share restricts writes to named user
- [ ] Parent traversal, nested files and ACLs verified for both modes
- [ ] Disk is physically separate from OS disk; stable identity after reboot
- [ ] Disk removal cannot expose underlying OS directory at mountpoint
- [ ] Service restart and reboot preserve access restrictions
- [ ] Unplug/stale mount, invalid config, full disk and permission failures tested
- [ ] Rollback disables the listener without removing existing files/accounts
- [ ] Repository setup uses no destructive formatting or overwriting
- [ ] Real backup and metadata-preserving restore independently verified

B011 remains **in progress** until these are executed and evidenced. UrBackup
integration is B012, not a claim of this build.
