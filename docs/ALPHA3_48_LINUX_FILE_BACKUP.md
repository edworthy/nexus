# Alpha3-48 — First Linux file backup via UrBackup

**Milestone:** B015 basic-first Linux client workflow, source implemented.
**Acceptance:** No Linux client install, backup, file restore or filesystem
snapshot has yet been verified on an installed Nexus server.

Alpha3-48 extends the existing Computer Backups module from Windows-only to
**Windows / Linux** selection without adding a competing backup engine.

**Alpha3-49 update:** For day-to-day Linux onboarding, prefer the
[Easy Linux backup setup](ALPHA3_49_LINUX_EASY_SETUP.md), which includes
the one-time sudo requirement and no-server discovery guidance.

## What is usable in source

On an owner-authenticated Nexus Glass session:

1. Open **Computer Backups** and choose **Linux backups**. This displays
   platform-specific setup for the official UrBackup Linux CLI client.
2. On the **Linux client machine** (not the Nexus server), obtain the
   publisher's Linux binary for the correct architecture:
   https://www.urbackup.org/download.html
   Review and explicitly approve the official installer before running it;
   Nexus does not download or remotely execute third-party installer scripts.
3. During client setup, select a snapshot strategy appropriate for the
   filesystem if available (Btrfs / LVM). In the absence of a safe
   snapshot, changing application files and databases can produce
   inconsistent backups. First test only a disposable *static* directory.
4. Create a tiny disposable directory and file on the Linux client:
   ```sh
   mkdir -p "$HOME/NexusBackupTest"
   printf 'nexus linux backup test\n' > "$HOME/NexusBackupTest/backup-test.txt"
   sha256sum "$HOME/NexusBackupTest/backup-test.txt"
   urbackupclientctl status
   urbackupclientctl add-backupdir --help
   ```
   After reading the client-specific CLI help, add the disposable directory,
   replacing the path in the following example:
   ```sh
   sudo urbackupclientctl add-backupdir --path /home/YOUR_USER/NexusBackupTest
   urbackupclientctl list-backupdirs
   ```
   Command syntax and snapshot availability depend on the installed
   client and filesystem; confirm using its own help output.
5. On a trusted LAN the UrBackup server may discover the Linux client.
   For external clients, use UrBackup's documented enrolment flow
   instead of exposing localhost admin APIs or opening extra network ports.
6. In Nexus, read the real client list with a one-time UrBackup account
   with `status` permission. Explicitly select the **Linux** machine.
   The filtered UrBackup client list does **not** prove operating system
   identity, so Nexus requires a separate Linux-client confirmation.
7. To request a full **file** backup, use separate one-time UrBackup
   credentials with `status` + `start_backup` permissions. Enter the
   exact text `START LINUX FILE BACKUP`, check the operator OS confirmation,
   then select **Request full file backup**.
8. Review status, progress, recent history and warning/error counts through
   existing individually authorised read-only controls.
9. Restore the disposable file using UrBackup's official client/server
   recovery tools **to a different directory**, not over the original.
   Select original and restored copies in the browser-local SHA-256
   comparison and review the manual evidence checklist.

## Security and compatibility

- The existing owner + CSRF protected
  `POST /api/v1/private/backup/urbackup/start-file` API accepts exactly
  two phrases: `START WINDOWS FILE BACKUP` and
  `START LINUX FILE BACKUP`. **No new privileged route** is exposed.
- The backend re-authenticates to **fixed** `127.0.0.1:55414`,
  re-reads a fresh client ID and exact name, requires `online=true`,
  sends `start_type=full_file` only and keeps the same single-start guard
  and 60-second cooldown. A timeout's result remains unknown.
- Both platforms have the same one-time progress/history/log safety
  boundaries, metadata filtering and local SHA-256 comparison; switching
  platform clears prior client selection and credentials.
- UrBackup's `start_backup` permission is not restricted to the
  selected client. Use a dedicated carefully scoped account. Do not
  store provider credentials.
- The browser never runs Linux shell commands. There is no automatic
  client install, backup path modification, remote shell, image backup
  or operating-system assertion from an unverified client name.
- An accepted request, a green provider status, a 100% progress reading
  or a matching pair of file hashes does not independently prove
  completed backup or restore provenance.
- This build does not claim reliable live database backups, LUKS recovery,
  entire-disk image restore, EFI bootloader restore or Linux bare-metal
  recovery. Those require separately validated snapshot and rescue profiles.

## Components

- Core: `0.1.0-26` unchanged
- Auth: `0.1.0-25` (Linux exact confirmation support)
- Web: `0.1.0-35` (Linux setup and shared first-backup UI)
- Suite: `0.1.0~alpha3-48`

## QA gates before acceptance

- `bash ./build-next-deb.sh --preflight` verifies source wiring and both
  explicit phrases before installing dependencies.
- `bash ./build-next-deb.sh --fast` runs the complete Auth suite plus
  targeted Linux and existing Windows/backup UI tests.
- `bash ./build-next-deb.sh --full` runs all available Python,
  TypeScript/Vitest and DEB package/reproducibility tests.
- Disposable Debian 13 Linux test client, Ubuntu LTS client, and
  separate Windows client should each successfully complete a real
  file backup and independently restore a static test file.
- On Linux, validate `urbackupclientctl status`, selected paths,
  permissions, snapshot choice, server discovery, and file metadata
  consistency. Test offline clients and wrong OS selection.
- Ensure wrong, lowercase or image-backup confirmation is rejected;
  Linux start still requires owner/CSRF, online ID/name match,
  explicit OS confirmation and server cooldown.
- Verify client/platform switching does not carry status, passwords,
  confirmations or recovery attestations from the old selection.
- Record the restored-file origin using independent UrBackup history;
  compare SHA-256 locally. Verify that Nexus does **not** automatically
  set `restore_verified=true`.
- B011 SMB/disk identity/repository and B013/B015 real backup/restore
  acceptance are separate open gates.

## Official references

- https://www.urbackup.org/download.html — official Linux portable client
- https://www.urbackup.org/administration_manual.html — LAN / Internet
  enrolment, Linux snapshot selection, and `urbackupclientctl add-backupdir`
- https://python-urbackup.readthedocs.io/en/latest/cli_reference/ —
  Linux `urbackupclientctl` command reference
