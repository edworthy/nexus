# Alpha3-55 — Back Up Now & observed job monitoring

**Status: source implemented; full checkout build and live UrBackup acceptance pending.**

## Goal

Make **Back Up Now** an obvious first-class action in Nexus Computers &
Backup after selecting an observed, online Windows or Linux computer. No new
scheduler, client service, network port or unrestricted backup engine.

## Implemented

- Prominent **Back Up Now** shortcut next to **Add computer** on the console.
  Opens the existing one-client, explicitly confirmed full-file backup form.
- Reuses the previous restricted `start-file` Auth endpoint, with Nexus
  owner + CSRF checks, one selected fresh online UrBackup client, one
  typed Linux or Windows confirmation, a fail-closed server-side cooldown
  and a one-time password field. Does not start Windows image backups or
  set server repository/retention settings.
- Optional user-approved **Watch live progress for three minutes**.
  A short-lived in-memory UrBackup credential reference lets the console
  read `progress` every 15 seconds and, when no job is seen, periodically
  inspect `lastacts` through existing read-only endpoints.
  The reference expires after 180 seconds, is cleared when the selected
  client/platform changes, on navigation/unmount and on **Stop watching**.
  No browser storage and no server credential storage.
- Distinguishes accepted/unverified request, provider active action,
  no action reported, provider recent backup record, reported problem,
  unavailable progress and independently verified restore (always false).
  **100% progress is never shown as completed.** A newer provider-reported
  backup record cannot independently prove that the specific request
  completed, and cannot prove data integrity or restorable files.
- Linux tray gains **Back Up Now… (confirm in console)**. It only opens
  the user-configured HTTPS Nexus console in a normal browser. It does
  not start a backup itself or silently obtain an owner credential.
- Pure reducer tests, web-app interaction test and source safety gate.
  Standalone client version increments to 0.1.0-5 for the tray shortcut.

## Important security and usability limits

UrBackup `start_backup` permissions may be server-scoped; do not give these
to an unnecessarily broad user account. Monitoring additionally requires
`progress` and optional `lastacts` rights. If the start account lacks
these, the backup start may still have been accepted; monitoring is shown
as **unavailable**, not **failed**.

For monitoring the optional one-time credential is retained *only in tab
memory for up to three minutes*. The user is warned and must explicitly
enable this option. UrBackup may run backups for hours; after the brief
monitoring window, use an explicitly authenticated manual progress check
or the UrBackup UI. This is not an unattended background agent.

**Stop watching** stops read-only polling, not a running backup. Direct
stop/cancel is held back pending UrBackup action ID/client ownership
binding, `stop_backup` permission review and explicit owner
confirmation. No arbitrary stop action has been exposed.

A reported success is not a verified backup repository, source folder
scope, independently checked file content or a successful restore.
Alpha3-56 will focus on an explicit, protected restore workflow.

## QA before merge

1. `bash ./build-next-deb.sh --preflight` (no install)
2. `bash ./build-next-deb.sh --fast` (unit / React tests / DEBs)
3. `bash ./build-next-deb.sh --full` (complete suite / reproducibility)
4. Test with disposable UrBackup client on Debian 13 / Ubuntu and a
   dedicated account allowing status/start_backup/progress/lastacts.
5. Check accepted, denied, timed-out and uncertain start responses; verify
   never retries, honours 60-second server cooldown and never claims
   completion on 100% progress, disappearing jobs or missing history.
6. Check monitoring expires, fails closed, clears password on selecting
   another client and Stop watching leaves UrBackup job running.
7. Independently restore a disposable file elsewhere and compare SHA-256
   before considering a machine protected.

## Versions

Nexus Suite 0.1.0~alpha3-55; Web 0.1.0-40;
standalone Linux Client 0.1.0-5; Auth remains 0.1.0-27.

UrBackup references:
https://www.urbackup.org/administration_manual.html
https://www.urbackup.org/ServerAdminGuide-v2.4.x.pdf
