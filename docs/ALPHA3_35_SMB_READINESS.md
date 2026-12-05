# Alpha3-35 — SMB prerequisite readiness (B011 basic slice)

A new **read-only local** `nexus-smbctl readiness` command reports
whether the expected SMB binaries are present, whether a Nexus-managed
configuration was observed, and whether the optional service is active.
It makes no filesystem changes, creates no accounts, and does not
start a share or alter Samba.

## Command

```bash
nexus-smbctl readiness
sudo nexus-smbctl verify-installed
```

The first command can be run without root to inspect prerequisites.
The second requires local root and checks Nexus's pre-existing configuration,
selected independent physical disk, dedicated account/ACL and Samba config.
It is not a substitute for real Windows/Linux client testing.

The readiness result always reports `ready_to_activate: false`,
`filesystem_access_verified: false`, `client_read_write_verified: false`
and `changes_performed: false`. Even when all executables are found,
the status is only `prerequisites_observed`.

## Version and scope

- Core: `0.1.0-23`
- Suite: `0.1.0~alpha3-35`
- Core runtime and standalone Suite share the existing CLI.
- Automated unit cases exercise missing and present prerequisites.
- No new HTTP write route, service enable, firewall change or backup claim.

## Outstanding QA

Run full Suite and browser tests; install on a disposable Debian 13 VM.
Stage an inactive preview against a disposable non-system mounted disk.
Complete independent physical identity, ACL, network exposure, real SMB3
Windows/Linux guest-denial/read/write/rollback tests before B011 sign-off.
This commit is **implemented/unverified**, not a B011 completion.
