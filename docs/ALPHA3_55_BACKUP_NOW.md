# Alpha3-55 — Back Up Now: first working slice

**State:** Development specification and release gate; implementation not yet accepted.
**Baseline:** Alpha3-54 on `main` (Suite 0.1.0~alpha3-54).

## Goal

Make the existing **Computers & Backup** screen offer one obvious, genuinely useful
**Back Up Now** workflow for one selected, currently online Linux or Windows
UrBackup file-backup client. Keep richer history, image backups, cancellation,
bulk actions and automation for subsequent slices.

## Basic first (55A)

1. Select an observed client from a fresh, authenticated status snapshot.
   Show its provider-reported name, numeric ID, connection state and
   last reported file-backup activity. Unverified/unknown data stays unknown.
2. Show one **Back Up Now** action for a *full file backup*. Require an explicit
   owner confirmation and the exact client identity in the review.
3. Reuse existing server-side owner session, CSRF, one-time restricted UrBackup
   credentials, identity revalidation, online check and start-request cooldown.
   Never store provider credentials in browser storage or logs.
4. Submit at most once per confirmation, with a disabled button while pending.
   A transport timeout/unknown acknowledgement must never retry automatically.
5. Display three distinct outcomes: **Request declined**, **Request accepted
   by UrBackup**, and **Outcome unknown**. Request accepted is not a completed,
   verified or restorable backup.
6. Offer an explicit **Refresh progress** control, using existing restricted,
   client-scoped progress/status endpoints. Never infer backup completion
   solely from disappearance of an activity entry.

## Expand in detail (55B, after 55A tests)

- Selected-client progress and latest job history; bounded manual refresh,
  clear offline/failed/unknown states and privacy-filtered diagnostics.
- Safe cancellation only after verifying provider support, client ownership,
  current job identity and exact operator confirmation; no speculative cancel.
- Proof panel distinguishing actual provider-reported completion from
  independently tested file restore. A machine is never labelled **Protected**
  without a verified backup and restore test.
- Linux file backups only; Windows image backup requires a separate,
  independently tested workflow and separate consent.

## Non-goals

No new daemon, no raw remote shell, no automatic retries, no free-form
UrBackup action forwarding, no unattended writes to backup destinations,
no remote browsing or restore, no mandatory account/cloud sign-in.
No claim that discovery or accepted start means protection.

## Build sequence / acceptance

1. **Source integration:** verify currently merged backend start API, Auth
   permission/confirmation contracts and Glass selected-client state.
   Eliminate duplicate **Back Up Now** surfaces before adding a new one.
2. **Unit/contract tests:** owner+CSRF failures, client changed/offline,
   restricted credentials, malformed status, race during request, cooldown,
   duplicate clicks, timeout, safe redaction and cross-client isolation.
3. **UI tests:** exactly one primary action for selected eligible client;
   disabled while running; honest accepted/unknown/error states; manual
   progress refresh; clear recovery instructions.
4. **Build gates:** `bash ./build-next-deb.sh --preflight`,
   `bash ./build-next-deb.sh --fast`, then
   `bash ./build-next-deb.sh --full` with byte-identical DEB rebuild.
5. **Disposable Debian 13 acceptance:** install test Suite, connect an
   appropriately permissioned UrBackup test server and one real client;
   start one file job, observe its actual success/failure, independently
   restore a disposable file to a different location and compare SHA-256.
   Repeat denied-auth, offline and timeout cases.

## Release decision

Alpha3-55 is **not complete** until its code, automated tests, build
verification and real-client acceptance have passed. Documentation/planning
alone must not trigger a Suite version bump.

## Follow-on order

Alpha3-56: protected file restore UI and reviewed destination;
Alpha3-57: optional opt-in DNS-SD discovery with pinned identity;
Alpha3-58: consolidated dashboard and truthful alerts.
