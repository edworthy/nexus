# Alpha3-50 — Console backup setup + dark by default

**Milestone:** B016 initial console-controlled UrBackup per-client schedule write
and a dark-default Glass interface. **Status:** Source implemented. No
installed-system backup, restored Windows image or Linux rescue is certified.

## Product direction

The intended setup is **install a trusted client once → find it in Nexus
→ select file, supported image or both → choose what to protect → set
automatic schedule → review and enable → monitor protection**.

The server console should own policy and backups; users should not
repeatedly configure client paths with CLI commands or press "Start"
manually. A small, optional local GUI/helper handles client-only
permissions and explicit user approval, while Nexus manages the
server policy and health view.

## What Alpha3-50 actually implements

1. New **Set up automatic backups** form on the owner-only
   **Computers & Backup** screen. It uses a *real*, selected UrBackup
   client from a recent, authenticated status snapshot.
2. Platform-safe backup modes: **Files and folders** on Linux or Windows;
   **Windows C: volume image** and **Files + Windows C: image** only
   when the owner selects Windows. The client OS remains an operator
   selection; the filtered UrBackup status cannot attest it.
3. Three reviewed automatic scheduling profiles. Only intervals and
   Windows C: image scope are written, with UrBackup's native server
   scheduler handling subsequent jobs when the client/repository is
   configured:
   - Standard: file incremental 5h, full file 30 days, image incremental
     7 days, full image 60 days
   - Daily: file incremental 24h, full 14 days, image incremental
     7 days, full image 30 days
   - Frequent: file incremental 1h, full weekly, image incremental
     daily, full image 30 days
4. Separate, one-time UrBackup credentials need **status**, **settings** and
   **client_settings** rights restricted to the intended client. Do not grant
   **general_settings** or global administrator rights for this task.
   A Nexus **owner + CSRF** and a separate confirmation checkbox
   are required for every explicit save. The browser supplies the
   exact platform-scoped internal confirmation.
5. Auth reads a **fresh** client ID and name, requires online status,
   reads per-client settings before writing, sends only bounded
   `clientsettings_save` keys through fixed
   `127.0.0.1:55414`, then reads back those settings. No raw
   settings response is passed to the browser. All other
   `settings` action variants and general/server settings are
   blocked, including repository destination, permissions, users and
   authentication keys.
6. A 60-second write cooldown is set *before* contacting UrBackup,
   because lost acknowledgements cannot prove the save did not happen.
   The UI never repeats a failed/unknown write automatically.
7. A successful settings readback means **only that the server saved
   and echoed the selected schedule**, not that the configured client
   folders, global image enablement, filesystem snapshots or real
   automatic backup jobs have been observed.
8. Glass opens in **dark mode**, including login and first-owner setup
   screens. The existing button still switches the logged-in console
   to light. No persistent account-wide preference is written.

## Limits and the next build

**Linux image backups are not supported by the official UrBackup Linux
client.** A Linux bootable system recovery must use a distinct,
independently tested stack (such as ReaR and an appropriate backup
repository) and tested rescue media/blank-disk restores. A Windows
C: volume image is not automatically a complete UEFI/GPT disk or
proven restorable machine.

**This increment saves schedules but does not yet configure every
client's effective file paths from the server**. UrBackup's own
server-side default directories may be ignored after a client has
customised its paths. That situation already exists for the Ubuntu
test client where `sudo urbackupclientctl add-backupdir` worked
but the client reported `servers: []`. A fully one-click workflow
requires an audited **Nexus Linux Client** local GUI/helper
that verifies the user's folder selections, runs only approved
privileged client commands with local consent, enrols the
server securely and reports the effective scope. This is the
next B015/B016 delivery gate.

Avoid adding an untrusted remote shell or granting server-side
root control over clients. Keep reusable credentials out of localStorage,
browser logs and routine support bundles.

## Version

- Suite: `0.1.0~alpha3-50`
- Web: `0.1.0-37`
- Auth: `0.1.0-26`
- Core: `0.1.0-26` unchanged

## Verification / acceptance

- `bash ./build-next-deb.sh --preflight`: Python source integrity,
  compiled Auth schedule module inclusion, correct dark default and
  bounded API settings keys.
- `bash ./build-next-deb.sh --fast`: full Auth unit suite,
  UI integration tests, TypeScript and Suite package audit.
- `bash ./build-next-deb.sh --full`: all tests, byte-for-byte DEB
  reproduction and metadata checks.
- Install on disposable Debian 13; ensure the policy helper really
  ships in the Auth DEB and starts under the normal service sandbox.
- With a restricted `client_settings` account, save one Linux
  files-only policy and read back intervals; verify an image-mode
  request is rejected before contacting the provider. Save a separate
  Windows C: image policy and check the actual Windows client's
  support and global server image settings.
- Test denied credentials, offline client, changed client identity,
  lost provider acknowledgement, duplicate submission/cooldown and
  malformed readback. Do not automatically retry unknown outcomes.
- On real Linux and Windows clients, confirm correct source folders,
  actual automatic scheduled jobs, retention, destination capacity,
  and independent different-folder file restore with matching hashes.
  Test a disposable Windows image recovery on a blank disk separately.
- Keep B011 disk/SMB and B013/B015 real backup/restore gates open
  until evidence passes; a 200 policy save is **not** a protected machine.

## References

- UrBackup server administration manual:
  https://www.urbackup.org/administration_manual.html
- Official UrBackup Linux client downloads:
  https://www.urbackup.org/download.html
