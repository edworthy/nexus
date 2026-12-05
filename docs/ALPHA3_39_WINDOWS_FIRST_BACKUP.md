# Alpha3-39 — B013 first Windows file-backup workflow (read-only guidance)

**Implementation scope:** a usable, single-client first-run workflow in
**Computers & Backup** using UrBackup's existing authenticated, one-time
client-status read. The backup job and restore still run in UrBackup, not Nexus.

This is **source implemented, not an installed-system backup acceptance**.

## Basic workflow in Glass

1. On a disposable Debian 13 host, configure an appropriate dedicated
   UrBackup repository through UrBackup's own administrative interface.
   Ensure the administrator login is secured; Nexus does not approve the disk.
2. Install the official UrBackup Windows client on a test PC on the same
   trusted private LAN. Select a disposable test folder and test file.
3. Allow client discovery; schedule or start the initial **file** backup
   through the official UrBackup interface.
4. In Nexus **Computers & Backup**, sign in with a separate UrBackup
   account with only the `status` permission and click
   **Read backup client status**. Nexus does not store this password.
5. Select the actual Windows test computer in the new **Windows first file
   backup** guide. Nexus cannot infer Windows OS from its filtered status,
   so the operator explicitly chooses it.
6. Read the observed state, last file backup timestamp and next action.
   A recent green UrBackup report is *not independent proof* that files
   are recoverable.
7. In UrBackup's restore interface, restore the disposable file into a
   **different** folder and compare it with the source. Record independent
   evidence outside Nexus; Nexus does not assert or persist restore success.

Official instructions: https://www.urbackup.org/administration_manual.html

## Observed states

- **Not selected:** choose a client from the just-retrieved status.
- **Snapshot old / unavailable:** force a new one-time lookup after 30 min,
  or when the timestamp is invalid; do not claim current status.
- **Offline / connectivity unknown:** inspect Windows client and network.
- **No backup:** no last-file-backup timestamp. Online does not imply backup.
- **Warning / unknown:** UrBackup provider reports error or lacks a verified
  file backup status; do not claim completion.
- **Old backup:** reported OK but older than 7 days relative to the sample;
  a new test is needed.
- **Recent reported file backup:** UrBackup says `file_ok`, timestamp is
  recent, client is reported online. Nexus shows the next manual step:
  independent restoration to a different destination.

Only the selected client and a one-time snapshot affect the guide.
The restore verification flag remains hard-coded **false**.

## Scope and safe defaults

- No new Core, Auth, storage or backup mutation routes.
- No new credentials or persistence; client list is already owner-only.
- No remote link to localhost:55414 that might accidentally open the
  *browser user's* machine instead of the Nexus server.
- No operating-system claim derived from client name.
- No assumption that a visible Samba share is the UrBackup repository.
- Existing owner login, CSRF, fixed-loopback UrBackup status integration
  remains unchanged.

## Source versions and QA

- Core: `0.1.0-26` (unchanged)
- Auth: `0.1.0-20` (unchanged)
- Web: `0.1.0-28`
- Suite: `0.1.0~alpha3-39`

The pure TypeScript assessment was compiled and 13 isolated assertions were
executed in a separate local scratch environment. Repo Vitest and full Suite
test and reproducibility builds remain **not executed in this environment**.

Run:
```bash
bash ./build-next-deb.sh --fast
bash ./build-next-deb.sh --full
```

Fast mode additionally runs the targeted `windowsFirstBackup.test.ts` suite.
Full mode exercises all browser tests, package policy, and an independent
rebuild as before.

### Open acceptance gates

- Disposable Debian 13 package install and browser smoke test.
- Actual Windows client discovery and first file backup against an observed
  *independent* repository, not just one status flag.
- Independent restore of a disposable file from the backup, comparing content.
- B011 SMB permissions, disk identity and real-client acceptance remain
  incomplete; they cannot be treated as passed by this build.
- A separate permission-reviewed, owner-confirmed UrBackup start-backup
  control is a later optional increment; no `start_backup` call is present.
