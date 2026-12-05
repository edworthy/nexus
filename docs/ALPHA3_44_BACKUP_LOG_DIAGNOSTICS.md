# Alpha3-44 — UrBackup file job log diagnostics (counts only)

**Basic-first slice: committed source; installed-system backup/restore acceptance remains pending.**

## What Alpha3-44 adds

In **Computer Backups → Windows first file backup → File-backup warnings
and errors**, a Nexus owner can perform a single read-only diagnostic
request for the selected Windows test computer.

1. Enter a separate UrBackup account restricted to the `status` and
   `logs` permissions, not `browse_backups`, `download`, backup
   management or administrator permissions.
2. Nexus re-authenticates on fixed IPv4 loopback `127.0.0.1:55414`,
   re-reads visible client identities and refuses duplicate client names
   (UrBackup's logs-list response identifies clients by name, not ID).
3. Nexus calls **only** `GET /x?a=logs&ses=...&ll=1` for the provider's
   warning/error *list* mode. The handler prevents passing `logid`,
   report-email settings, POST parameters or other raw-log requests.
4. Only matching-client **file backup** job metadata is returned:
   numeric log ID, full/incremental kind and bounded warning/error counts.
   All raw log text, private file paths, log timestamps and records from
   other clients or image/restore actions are discarded.
5. The panel distinguishes `errors_reported`,
   `warnings_reported`, or an observed
   `no_matching_warnings_in_window`. Empty results are **not** proof of
   success. Investigate detailed errors in UrBackup's own Logs interface
   with a suitably authorised account.
6. Passwords remain in memory for a single request and the browser input
   is cleared on submission; no automatic polling, saved credentials or
   diagnostic log persistence are added.

**Security:** The API does not support a `logid` argument because
UrBackup's raw-log mode can contain private paths, filenames and backup
details. It never returns the provider's JSON unfiltered. The source
`logs` list has a maximum 50-row recent window and Nexus returns
at most 20 matching file warning/error rows. This is a
**privacy-filtered log summary**, not a full job log viewer.

## Auth endpoint

`POST /api/v1/private/backup/urbackup/diagnostics`

Requires the existing Nexus owner login, CSRF token, local Core service
prerequisite confirmation and an exact JSON body consisting of
`username`, `password`, `client_id`, `client_name`.

Response constants:
```json
{
  "raw_messages_read": false,
  "raw_paths_included": false,
  "credentials_stored": false,
  "backup_completed": false,
  "restore_verified": false
}
```

All unknown or unauthorised provider responses are errors, never
fabricated empty logs.

## Versions

- Core `0.1.0-26` unchanged
- Auth `0.1.0-24`
- Web `0.1.0-33` (requires Auth >= `0.1.0-24`)
- Suite `0.1.0~alpha3-44`

## Required validation

1. `bash ./build-next-deb.sh --fast` and `--full`: ensure Python,
   TypeScript, targeted/all Vitest, Suite package audits, checksums and
   reproducibility pass.
2. On disposable Debian 13 + actual UrBackup server, confirm the user
   with `status` and `logs` rights can read selected-client warning/error
   counts but **not** raw log text or another client's data.
3. Test denied logs, duplicate client names, malformed counters,
   invalid flags, oversized responses, no matching log entries and
   client selection changes.
4. Verify `GET a=logs` with `ll=1` works on the installed UrBackup
   version, and denied `logid` mode is never called.
5. Perform a real Windows file backup and disposable file restore, then
   corroborate warning/error counts with the UrBackup Logs page.
   This has **not** been independently completed in Nexus.
6. B011 SMB/disk identity/repository and B013 Windows backup/restore
   acceptance remain open until actual installed-system evidence is reviewed.

Upstream UrBackup implementation:
https://github.com/uroni/urbackup_backend/blob/dev/urbackupserver/serverinterface/logs.cpp
