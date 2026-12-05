# Alpha3-36 — B012 basic UrBackup discovery

This build introduces a **read-only first slice** of the UrBackup integration.
Nexus checks the local Debian `urbackup-server` package and observes
`urbackupsrv.service` and `urbackup-server.service` when present.
It does not install UrBackup, enable services, read its private configuration,
enumerate backup clients, change destinations or claim backup/restore success.

## Operator checks on a disposable Debian 13 VM

```bash
nexus-urbackup-status --json
curl -fsS http://127.0.0.1:8767/api/v1/backup/urbackup
# Signed-in Glass: Computer backups -> UrBackup server detection
```

The authenticated local endpoint is
`GET /api/v1/private/backup/urbackup`; it requires an existing
owner/viewer session. Auth rejects fabricated successes, unsafe service
units and privileged-action claims.

Service states are `active`, `inactive`, `failed`, `activating`,
`deactivating`, `not_found`, `ambiguous` or `unavailable`.
A failed service-unit probe produces `unavailable` rather than inferring
one authoritative service.

## Build versions

- Core: `0.1.0-24`
- Auth: `0.1.0-18`
- Web: `0.1.0-25` (requires Auth >= 0.1.0-18)
- Suite: `0.1.0~alpha3-36`

## Outstanding verification

- Full `bash ./build-next-deb.sh --full` in an actual checkout.
- Debian 13 install/upgrade and Core DynamicUser read access to dpkg/systemd.
- Real UrBackup official package and systemd/service version validation.
- Absent package and failed service tests using an installed build.
- B011 backup destination/SMB acceptance remains incomplete and must not be
  represented as a configured backup repository.

**Implementation status: implemented/unverified.**
The next basic slice is server/client backup status; it will not imply
completed backups or restored files without provider evidence.
