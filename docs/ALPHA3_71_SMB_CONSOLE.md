# Alpha3-71 — SMB lifecycle controls in Shared Folders

Suite `0.1.0~alpha3-71` adds owner-confirmed start and stop controls for a
Nexus SMB share that has already been provisioned with the local administrator
workflow. The owner sees a path-free list of configured share names and the
observed service state. Viewers retain read-only Core service status.

Enabling requires an owner session, same-origin CSRF-protected request, current
owner-password reauthentication and the exact phrase **ENABLE NEXUS SMB ON
PRIVATE LAN**. The authenticated route allowlists only the fixed `smb-enable`
and `smb-disable` operations. The root setup broker invokes the existing
`nexus-smbctl` CLI with fixed arguments; it does not accept a command, path,
username or network address from the browser.

Before enabling, the CLI rechecks the prepared manifest, selected mounted
filesystem identity, dedicated login-disabled account, Samba account, scoped
ACL, `testparm` configuration, assigned private LAN address and listener. It
also refuses a conflicting Debian `smbd.service`; if startup or listener
verification fails, it stops and disables the Nexus service. The five-second
guard remains polling and cannot eliminate every unplug race. Disabling stops
and disables the Nexus service and guard timer while preserving files, account
and configuration. Nexus does not install Samba or change firewall rules.

Share staging, configuration, account creation and ACL grants remain local
administrator steps. SMB client access, guest denial, read/write boundaries,
reboot persistence, disk removal and backup restore still need tests on a
disposable Debian 13 host with real Windows/Linux clients. B011 remains in
progress; this is not evidence of a working or backup-safe SMB share.

## Build and verification

- Web `0.1.0-54`, Auth `0.1.0-41`, Core `0.1.0-28`, Suite
  `0.1.0~alpha3-71`; Linux Client `0.1.0-9` is rebuilt and bundled.
- Web production build and Suite archive/policy QA: passed.
- Suite package SHA-256: `ef59728dba9d579dc0a4f3a5e3486615cc59ece1e7796766c1c1d2e453483ed9`.
- Linux Client package SHA-256: `2d585bb2fa0af277b0cc4737fa904d48208b7d9beacfd9e65f0741d5a646d80c`.
- No Debian installation, Samba service activation, Windows/Linux client
  access, firewall, disk-removal or restore testing has been performed.
