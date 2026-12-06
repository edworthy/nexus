# Alpha3-53 — Automatic Backup Management

**Source implemented; real installed-service acceptance pending.**

## Purpose

The **Computers & Backup → Manage schedules, exclusions and retention**
panel lets a Nexus owner inspect actual, selected-client UrBackup settings
then approve a bounded file-backup policy update without routine terminal
commands. The UrBackup server remains responsible for scheduling and cleanup.

## Included

- Separate owner/CSRF-protected **inspect-management** and **save-management**
  endpoints. Every request uses one-time restricted UrBackup credentials,
  fresh client ID/name/online status and fixed localhost port 55414.
- Review existing file incremental/full intervals, maximum/minimum retained
  counts and current excluded-file patterns. A SHA-256 revision of these
  reviewed fields prevents overwriting an intervening change.
- File schedules: standard (5h incremental/30d full), daily (24h/14d),
  frequent (1h/7d). Existing Windows image settings are never touched.
- Maximum retention-count presets: compact (12 incremental / 3 full),
  balanced (30 / 6), extended (90 / 18), or **keep current** (default).
  Existing minimum backup counts may block lowering the maximum; no silent
  override of minimum settings.
- Exclusions: **keep current** (default), remove all, temporary folders,
  developer caches. The actual semicolon-separated glob is shown in the
  interface; updates deliberately replace the prior excluded-file list.
  These are fixed allowlisted values, not arbitrary patterns or file paths.
- Explicit authorisation checkbox, per-client cooldown shared with the
  existing schedule writer, no automatic retry following unknown writes,
  no credentials saved, and post-save selected-client settings readback.
- **On-device effective folder readback:** Nexus Linux Client 0.1.0-3
  reads the actual local UrBackup `list-backupdirs` result, then offers
  **Copy local folder report**. The owner chooses the computer in the
  Nexus console, pastes the report and compares the locally listed paths
  with the intended sources. Report must be fresh (up to five minutes),
  reference the same client name and contain a bounded nonempty path list.
  The report is user-provided and unauthenticated, not proof of client
  identity or backup/restore success.

## Crucial limits

UrBackup's `default_dirs` setting does not reliably describe *effective*
client folders after local changes. Alpha3-53 does **not** write
`default_dirs`, does not impersonate the Linux client, and never reports
`effective_client_folders_verified: true` through server API based on a
pasted report. An authenticated direct client-to-Nexus attestation protocol
remains required for trustworthy remote verification.

Maximum backup counts are not calendar-day retention guarantees. Reducing
a maximum may cause **older backup sets to be deleted** by UrBackup's
background cleanup. Exclusion changes can remove content from **future**
backup generations and should be reviewed with actual restored-file tests.
No write to backup storage locations, global settings, client install or
image-backup policy is performed by these endpoints.

No backup repository, real scheduled job, file content integrity, ransomware
resilience or blank-disk recovery is claimed. Keep the final **Protected**
state blocked until client identity, actual source scope and job and restore
evidence have been independently verified.

## QA gates before merge

1. `bash ./build-next-deb.sh --preflight` — Auth Python source,
   transport allowlist, policy and GUI source gates, Linux Client tests.
2. `bash ./build-next-deb.sh --fast` — whole Auth suite including
   Alpha3-53 read/save, selected Web tests, checked Debian artifacts.
3. `bash ./build-next-deb.sh --full` — complete suite, package audit,
   reproducibility and current Debian dependency metadata.
4. Disposable Debian 13 server with restricted UrBackup `status`,
   `settings` and selected `client_settings` credentials: read and
   change one client's schedule and retention; separately test exclusions.
   Verify no global setting or another client changes.
5. Denied user/CSRF, wrong client ID/name, offline, malformed provider
   reply, changing revision, minimum count above requested maximum,
   timed-out write, lost acknowledgement and cooldown must fail closed.
6. On disposable Linux desktop check fresh/failing local folder list,
   clipboard export, matching/unmatching console client, stale reports
   and no credentials in the report.
7. Independently confirm actual scheduled backup and hash-matched restore
   on a test client before any production protection claim.

## Build and files

- Server Suite: `0.1.0~alpha3-53`
- Auth: `0.1.0-27`
- Glass Console: `0.1.0-38`
- Standalone Linux Client: `0.1.0-3`

Sources:
- UrBackup manual: https://www.urbackup.org/administration_manual.html
- UrBackup excluded-file wildcard FAQ: https://www.urbackup.org/faq.html
