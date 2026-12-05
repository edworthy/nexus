# Alpha3-49 — Easy Linux backup setup, first-backup click and ongoing schedules

**Status:** Source implemented and QA added; full local tests, DEB build,
installed client onboarding and independent file restoration remain unverified.

## What prompted this build

On a real Ubuntu Linux client, the operator observed:

```json
{
  "servers": [],
  "last_backup_time": 0,
  "internet_connected": false,
  "internet_status": "no_server"
}
```

The first `urbackupclientctl add-backupdir --path ...` failed because the
client protects the change-password file
`/usr/local/var/urbackup/pw_change.txt`. Retrying with `sudo`
**succeeded**, and `list-backupdirs` showed the test folder.
Therefore **directory setup is complete but server discovery is not**.

Do not describe `internet_status: no_server` *alone* as a LAN failure:
Internet mode can be disabled on a perfectly healthy LAN client.
The empty `servers: []` and zero backup timestamp establish that this
client has not currently found any backup server and has not completed
a backup.

## One-time setup instead of repeated CLI work

The owner-only **Computer Backups → Linux backups** experience now:

1. Starts with **Easy Linux backup setup**, rather than a wall of CLI
   installation instructions. The official client must already be
   installed by the operator on the Linux computer.
2. Offers just three fixed folder presets:
   - Test folder `$HOME/NexusBackupTest` (default, recommended first)
   - `$HOME/Documents`
   - `$HOME/Pictures`
3. Provides a single **Copy one-time setup command** button. These
   reviewed commands use `sudo urbackupclientctl add-backupdir --path`
   because modifying the local client backup set may require elevated
   permissions. The local shell expands a quoted `$HOME`; Nexus
   never substitutes arbitrary path fragments or executes commands in
   the browser. A user whose folder is already listed simply skips it.
4. Shows concise one-time connection guidance. If the Linux client shows
   `servers: []`, confirm the **UrBackup server service is running**,
   use the same trusted LAN where possible, and check firewall routing
   to the client. When separate VLANs block broadcast discovery, use
   UrBackup server's own **Status → Add new client →
   Discover via IP/hostname hint** with the Linux client's LAN IP.
   Typical client ports are 35622/UDP (discovery), 35621/TCP (files),
   35623/TCP (commands). Do not forward these publicly.
5. Keeps exact owner+CSRF, fresh ID/name lookup, online requirement and
   60s cooldown for the first full-file request. Once a Linux machine
   is selected, the owner checks a single explicit approval:
   **"I confirm this is my Linux machine and authorise one full
   file-backup request."** Then the owner clicks **Start first Linux
   backup** with one-time provider credentials.
   The browser supplies the existing exact
   `START LINUX FILE BACKUP` phrase internally; the Auth route still
   requires it and does not accept vague/image requests.
6. Moves progress, history, warning/error counts, local SHA-256 restore
   comparison and manual recovery evidence into a collapsed
   **Advanced** section. The Windows workflow and its typed
   confirmation remain unchanged.

Once connected and configured, UrBackup's **server-managed schedule**
normally handles future file backups. The published upstream defaults
are 5 hours for incremental files and 30 days for full files, but
installed policies, backup windows, enabled flags and the actual
repository are **not yet inspected by Nexus**; the UI must not mark
scheduling as active or configured solely from an online client.
Nexus adds no competing cron job, periodic polling or persistent
provider credentials in this increment.

## What is NOT yet a literal one-click agent

Nexus cannot write a backup directory or install a Linux client on a
different PC through the web browser alone. A one-time local,
user-authorised installation/configuration step is required unless
Nexus later ships an independently reviewed and packaged Linux client
helper/agent with safe elevated permissions.

A future **true one-click enrolment** will require a local GUI/helper
for the Linux client, short-lived server pairing, the user's explicit
backup folder scope, an authenticated configuration review, and live
schedule/repository status before displaying **Automatic backups on**.
No silent root actions, unattended third-party shell downloads,
automatic disk snapshots or unverified data-protection claims.

## Versioned source

- Suite: `0.1.0~alpha3-49`
- Web: `0.1.0-36`
- Auth: `0.1.0-25` (unchanged)
- Core: `0.1.0-26` (unchanged)

## Validation checklist

1. `bash ./build-next-deb.sh --preflight`, `--fast`, then `--full`.
   These must pass on the **exact Alpha3-49 checkout** before merge.
2. Confirm the **Copy one-time setup command** button outputs only a
   supported, quoted local path, includes `sudo`, never starts a
   server-side backup and asks the user to review the command.
3. Test the Linux status stages: no server, no authenticated client
   list, no selected client, offline, online with no file backup,
   and provider-reported backup timestamp.
4. Check only one initial Linux approval checkbox is needed; a typed
   phrase is not required in the Linux UI but is **still required
   internally by the backend**. Windows typed confirmation unchanged.
5. Test changing Linux client or OS platform clears selected client,
   one-time password, approval and pending requests.
6. Install on a disposable Debian 13 server and Ubuntu 26.04 Linux
   client, connect across a trusted LAN (including VLAN/IP-hint case),
   observe a real full file backup and automatic follow-up incremental
   according to the *actual* UrBackup schedule.
7. Independently restore a disposable file to a different directory
   and compare its SHA-256. Verify that Nexus does not assert independent
   backup/restore certification from UrBackup's provider-reported
   status. Keep B011 repository/SMB and Windows/Linux acceptance open.

## References

- UrBackup administration manual:
  https://www.urbackup.org/administration_manual.html
- Official Linux client:
  https://www.urbackup.org/download.html
