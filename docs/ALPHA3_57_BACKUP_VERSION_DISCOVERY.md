# Alpha3-57 — Authenticated Backup Version Discovery

**Status:** source implemented, integrated test cases committed, awaiting a
complete Auth/Web/Suite build and live UrBackup acceptance.

## Goal

From **Computers & Backup → Restore files → Find backup versions in Nexus**,
select a known client and see authentic UrBackup **file-backup version
metadata** before downloading anything. This removes the need to manually
discover backup IDs, dates and sizes in another interface.

Actual file selection and download still happen in the authenticated UrBackup
web browser. Alpha3-56's download-first, no-overwrite restore remains intact.

## Provider API contract

The installed UrBackup server's web API supports:

- `GET http://127.0.0.1:55414/x?a=backups&sa=backups&clientid=<id>&ses=<session>`
- A `backups` array containing file backup IDs, timestamps, incremental
  flags and byte sizes; an optional `backup_images` list is excluded from
  the Nexus response.
- UrBackup `browse_backups` permission on the selected client, plus the
  `status` permission UrBackup requires to log in and verify that the
  selected client ID/name is visible to the restricted account.

Only local **127.0.0.1:55414** is contacted by the Nexus Auth service.
The connection is same-host HTTP, not a new externally exposed listener.
Nexus owner authentication, CSRF and a bounded lookup semaphore are
required before a fresh UrBackup login. Credentials are one-time and are
not written to local storage, logs, Core, disk or API response.

### Exact API allowlist

The newly enabled `backups` action is **GET-only**, with exactly three
fields: `ses`, `sa=backups` and a decimal selected `clientid`. Request
parameters `archive`, `delete`, `backupid`, `path`, `mount`,
`files`, `filesdl` and `zipdl` are prohibited. Direct restore actions
are not present in the transport allowlist.

Only one matching client ID/name is returned. The response is strict:
`clientid`, `clientname`, `backups[]`, and for each file backup:
positive ID, matching client ID, bounded Unix timestamp, full/incremental
flag, size (if present), archived and deletion-pending states. Unsupported
structures, cross-client IDs, duplicate version IDs or malformed values
are errors, **not an empty or successful backup inventory**.

The read is limited to **512 provider records** and returns **50 newest
versions** sorted by timestamp and ID. If the provider contains more than
50, the console explicitly labels the list as limited; it does not
silently imply complete backup history.

## Console experience

- The user selects an observed client and provides a separate, restricted
  UrBackup version-reader login, pressing **Read backup versions**.
- The one-time password is immediately cleared from the input and never
  stored in browser persistent state or returned by Nexus.
- A validated response shows **backup ID, creation date, full/incremental
  type, reported size, archived flag and pending-deletion flag**.
- Clicking **Select version** populates Alpha3-56's safe recovery plan
  with the **real provider-reported ID**. Items marked pending deletion
  cannot be selected. The filename and confirmation are cleared on
  choosing a different version.
- The recovery plan still requires a separately confirmed HTTPS UrBackup
  web address and a downloaded individual file. Backup bytes and paths
  are never fetched through Nexus. Files are never directly restored by
  this endpoint.
- The selected backup version and list are transient UI state. Switching
  clients clears the list and credentials. A stale, simulated, mismatched
  or malformed reply is rejected without inventing backup success.
- When the provider is unavailable, the previous *operator-entered*
  version note remains available as an explicitly unverified fallback.

## Evidence levels

- **Provider-reported:** version ID, timestamp, type, approximate bytes
  and flags for one selected client
- **Not verified:** whether those bytes are available to download, whether
  a backup is correct, whether the file name exists in that version,
  whether a successful restore is possible, or whether the restored
  contents match a known-good source

This is metadata-only inventory, **not** independent version
authentication, end-to-end backup integrity or restore verification.

## Required acceptance gates

1. `bash ./build-next-deb.sh --preflight` — Python source, exact
   transport allowlist and all selected-client source gates.
2. `bash ./build-next-deb.sh --fast` — existing Auth suite, new API
   parser regression tests, TypeScript typecheck and selected Vitest,
   package audit and reproducible DEB.
3. `bash ./build-next-deb.sh --full` — all Auth, Web and Debian tests.
4. On disposable Debian 13 server with UrBackup installed, test an
   account with client-scoped `status` and `browse_backups`, an
   offline backed-up client and a client without any file backups.
5. Verify denial for no rights, wrong client name/ID, missing CSRF,
   down server, malformed upstream data, oversized response, selected
   client switch, and GET backup-list mutations.
6. Select a version in Nexus, locate that exact ID in authenticated
   UrBackup, download an individual test file, and recover into a
   separate folder using Alpha3-56's exclusive local copy flow.
7. Compare trusted expected file SHA-256 externally. Do not mark the
   machine protected or restore-verified based on listing alone.

## Release versions

- Suite `0.1.0~alpha3-57`
- Auth `0.1.0-28`
- Web Console `0.1.0-42`
- Standalone Linux Client remains `0.1.0-6` (no endpoint code change)

## Next

Alpha3-58 — Guided file browsing and download provenance. This must
retain client-scoped permission checks, authenticated UrBackup origin and
manual overwrite protection; no server-triggered destructive restore.

Primary provider references:
- UrBackup server API implementation:
  https://github.com/uroni/urbackup_backend/blob/dev/urbackupserver/www2/src/api/urbackupserver.ts
- UrBackup administration manual:
  https://www.urbackup.org/administration_manual.html
