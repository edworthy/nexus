# Alpha3-37 — Basic local UrBackup web-port observation

The basic-first B012 follow-up checks whether a TCP listener is reachable at
`127.0.0.1:55414` **from Nexus Core on the server**. UrBackup documents port
55414 for its HTTP web interface. No HTTP request or UrBackup login is sent.
The connection is closed immediately. It is attempted only when the local
UrBackup package is installed and exactly one recognised service unit is
observed active; otherwise the result is `not_checked`.

Possible status values:
- `reachable_unverified`: TCP connect worked. Another process may own port.
- `not_reachable`: no TCP connection was established.
- `not_checked`: package/service prerequisite not observed.

The result is nested in `local_web_port` at
`GET /api/v1/backup/urbackup` and authenticated
`GET /api/v1/private/backup/urbackup`.
The Glass Computer Backups page displays it beside package and unit status.
Auth refuses any claim of verified service ownership or client data.

**No backup client status, backup operation, credentials, repository state or
restoration has been inspected or modified.** This is a local availability
signal, not an integrated UrBackup management workflow.

## Build versions
- Core `0.1.0-25`
- Auth `0.1.0-19`
- Web `0.1.0-26`, depends on Auth >= `0.1.0-19`
- Suite `0.1.0~alpha3-37`

## Verification
Unit fixtures cover reachable/closed port, no probe when inactive, and Auth
rejecting malformed or fictional success claims. Full source build, package
reproducibility, an installed Debian 13 VM, real UrBackup instance and browser
verification **remain outstanding**. The changes are implemented/unverified.

## Next basic slice
A read-only client list and backup age **must** use UrBackup's authenticated
status API with a restricted account, strict field filtering and secret-safe
local configuration. Do not scrape or expose its private database or assume an
open port proves backup access.

Upstream reference: https://www.urbackup.org/administration_manual.html
