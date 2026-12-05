# Alpha3-45 — consolidated Computer Backups overview (basic first)

**Status:** Frontend source implemented, full repository build and real Windows/
UrBackup acceptance still outstanding.

The Computer Backups page now reuses the existing owner-authorised, one-time
UrBackup `status` response to provide a compact view of all returned clients.
The separate duplicate client list is removed. No new Core, Auth, permissions,
provider requests or background polling are introduced.

## Overview behaviour

The owner selects **Read backup client status** using the existing one-time
UrBackup `status` account. The page displays a **Computer backup overview**:

- Client count and last observed timestamp from this particular provider
  response. Before a lookup, counts are **not available**, not invented zero.
- **Recent file backup (provider-reported):** online=true, file_ok reported,
  last file backup within 7 days, and no inconsistent/future timestamp.
  This is explicitly **not** independent backup integrity or restore proof.
- **Needs attention:** client reported offline, file-backup error, missing
  backup timestamp or last file backup more than 7 days old.
- **Unverified:** status/online unknown, inconsistent future backup time,
  or a snapshot older than 30 minutes. When the whole snapshot is too old,
  *every* client becomes unverified and "Inspect" is disabled until a new
  authenticated lookup. History and diagnostic logs are **not read** by
  this basic snapshot, so they can reveal issues even when UrBackup itself
  reports a recent file backup.
- A client row includes the provider online status, file/image result,
  last reported file/image times, a short explanation and **Inspect**.
  Inspect selects the same client in the existing Windows first-backup
  flow, without starting a job, changing credentials or performing
  privileged actions. The detailed selector also updates the overview.
- New lookups clear prior client selection; switching clients clears
  any pending full-file backup-start password and confirmation and
  remounts the later progress/history/log/recovery panels for the new
  selection.

## Deliberate limits

- This is a one-time **status-only** fleet overview. It does not combine
  possibly stale privileged `logs`, `lastacts` and `progress` reads
  into fabricated fleet-wide health metrics.
- `backupIntegrityVerified=false` and `restoreVerified=false` in the
  pure status decision model, irrespective of reported green status.
- Reject count mismatch, duplicate client IDs, malformed names,
  invalid flags, invalid times and simulated or unauthorised sources.
  No counters/rows are displayed if the source cannot be trusted.
- Returning zero clients from a **valid** provider response displays an
  observed zero client count; failures never display a fake empty list.
- No new network API, scheduled polling, file uploads, persistent
  credentials or backup-server modifications.

## Versions

- Core: `0.1.0-26` unchanged
- Auth: `0.1.0-24` unchanged
- Web: `0.1.0-34`
- Suite: `0.1.0~alpha3-45`

## Acceptance gate (NOT complete)

1. From a real checkout, run `bash ./build-next-deb.sh --fast` and
   `bash ./build-next-deb.sh --full`. Run all Python and browser tests,
   package audits, reproducible build and installed service smoke tests.
2. Test no provider credentials, an observed zero-client response,
   missing/expired snapshots, an offline client, unknown file result,
   backup older than 7 days, a recent provider report, malformed client
   ID, duplicate ID, invalid timestamp and a changed client selection.
3. Confirm clicking **Inspect** changes only the selected client,
   and cannot bypass the one-time start-backup confirmation or the
   owner+CSRF restrictions in the existing Auth service.
4. Verify status-only accounts can use the overview; no logs/history/
   progress permissions are silently added.
5. On disposable Debian 13 + a Windows UrBackup client, verify the
   summary matches one-time provider observations. Independently test
   a disposable Windows file restore as separate acceptance evidence.
6. Resolve and verify upstream Alpha3-40 to Alpha3-44 stacked PRs before
   merging this development branch into main. B011 disk/SMB acceptance
   and B013 independent Windows backup/restore verification remain open.

## Tests added

- Pure TypeScript classification: provider recent/attention/unverified,
  no snapshot, stale snapshot, image-only status, malformed input and
  simulated-success rejection.
- Browser component: no fake counts, client overview/drilldown and
  stale/invalid snapshots.
- Connected App: selected client shared between overview and detailed
  workflow; status refresh clears prior selection.

**Build note:** The environment used to submit this PR cannot resolve
github.com from the local container, so it cannot run a full clone,
NPM install or DEB build. Source and package-level acceptance are
not claimed. The fast build command and QA remain operator/CI tasks.
