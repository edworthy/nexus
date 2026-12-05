# Alpha3-42 — recent UrBackup file activity and warning summary

**Status:** Implemented in source; the full Debian package and real UrBackup/Windows
integration are **not yet acceptance-tested**.

## Basic feature

In **Computer Backups → Windows first file backup**, select a client from the
one-time UrBackup status list, then open **Recent file-backup records and warnings**.

1. Provide a one-time UrBackup account with permission to read both
   `status` and `lastacts`. `browse_backups` is **not** required and is not
   requested. UrBackup versions can differ in how client-scoped `lastacts`
   rights are implemented; an access-denied result must remain an error rather
   than being turned into a fictitious empty history.
2. Nexus authenticates to the *fixed loopback* UrBackup API as before, checks
   that the selected numeric ID and name are still visible, and calls only
   `GET /x?a=lastacts&ses=...` without optional parameters.
3. The adapter discards other clients, image backups, backup deletions,
   restores, private paths, names and arbitrary provider fields. It only
   emits selected-client file-backup record IDs, full/incremental type,
   reported size and duration when known. Raw records never reach Glass.
4. The response also supplies the selected client's UrBackup-reported
   `file_ok` status, last file-backup timestamp and issue count, if exposed.
   It emits explicit warning codes for offline, no/old backups, unknown or
   problem status, nonzero issue counts, and no selected-client activity in
   the limited provider window.
5. The browser displays provider observations only. Every activity record
   explicitly says **file integrity and recovery remain unverified**.
   A recent action entry is not proof that the restored file is usable.

The upstream `lastacts` view is a **limited recent list** (currently limited
to 20 activities by the server code). A selected client may have older backups
that are not included. A missing record **cannot** establish there has never
been a backup. The provider's human-formatted activity time is deliberately
not misrepresented as a Unix epoch.

This initial slice **does not read individual backup logs**. Detailed failure
reasons must be investigated in UrBackup by an operator with separate
`logs` rights. It does not browse, download, delete, stop, retry or restore
backup data.

## API

`POST /api/v1/private/backup/urbackup/history`

JSON request keys: `username`, `password`, `client_id`,
`client_name` (exactly). The caller must already be logged in as a
Nexus owner, supply the existing CSRF token and pass the existing local
UrBackup package/service/loopback availability checks.

The response contains:
- selected client ID and name
- observed epoch, client online state, last file-backup epoch/result,
  and optional provider issue count
- bounded `recent_file_records` and `warning_codes`
- fixed flags `backup_integrity_verified: false`,
  `restore_verified: false`, `credentials_stored: false`

No sensitive token, password, full provider response, private file path,
client IP, or other-client metadata is returned.

## Versions

- Core: `0.1.0-26` (unchanged)
- Auth: `0.1.0-23`
- Web: `0.1.0-31`, requires Auth >= `0.1.0-23`
- Suite: `0.1.0~alpha3-42`

## Required QA (not yet complete)

1. Run `bash ./build-next-deb.sh --fast`, then `--full`. Confirm Python
   Auth, TypeScript, Vitest, package audit, checksum and byte-for-byte DEB
   reproducibility checks pass.
2. On a disposable Debian 13 host, test a real status+lastacts account,
   access-denied lastacts, an offline client and no file-backup timestamp.
3. Test a real Windows full and incremental file backup, and inspect the
   recent activities list. Confirm backup size/duration, missing-data and
   status-warning states. Avoid treating provider activity as a restore.
4. Verify changing client selection clears old results and passwords, and
   that viewers, unauthenticated callers and CSRF failures cannot access
   `history`.
5. Confirm no other clients' names, paths or activity metadata appear
   in browser responses, debug logs, exports or stored state.
6. Independently restore a disposable file to a different location and
   compare its SHA-256 (Alpha3-41). That remains distinct from the history
   panel and must be proven on the actual Windows client.
7. B011 disk/repository selection, SMB installed-client validation and
   end-to-end Windows recovery remain open acceptance gates.

## Sources

- UrBackup Server administration manual and scoped `lastacts` permissions:
  https://www.urbackup.org/ServerAdminGuide-v2.5.x.pdf
- UrBackup server `lastacts` implementation:
  https://github.com/uroni/urbackup_backend/blob/dev/urbackupserver/serverinterface/lastacts.cpp
