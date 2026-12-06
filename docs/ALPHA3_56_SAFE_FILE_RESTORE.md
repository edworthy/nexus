# Alpha3-56 — Safe File Restore (download-first)

**Implementation:** Console restore guide, Linux Client GTK4 copy-only
recovery and no-overwrite helper. This is a development increment;
the complete Debian build and a real UrBackup restore test are pending.

## What a user can do now

1. In Nexus **Computers & Backup**, choose an observed computer and click
   **Restore files**.
2. Supply the actual **UrBackup HTTPS web interface URL** as configured
   on your own server. Nexus deliberately does not invent the address,
   forward session tokens, proxy backup contents or open the bare HTTP
   interface on port 55414 from another computer.
3. Confirm that you trust that exact URL, then open the authenticated
   **UrBackup restore browser**. Use a restricted account with
   `browse_backups` permission for the intended computer.
4. Choose the source computer, a **file backup version** and the wanted
   individual file directly in UrBackup. Click **Download**, **not**
   server-to-client Restore (which may modify original files).
   The version and filename shown in Nexus are *operator-entered notes*,
   not independently retrieved provider metadata.
5. For Linux, open **Nexus Linux Client > Safe file recovery**, select
   the downloaded regular file, choose a **different, existing home
   subfolder**, review the no-overwrite checkbox and copy. The original
   download and existing destination files are not modified.
   For Windows, use the browser Save As workflow and select a *different*
   new destination folder. There is no Windows filesystem writer in Nexus.
6. Compare the restored file with a known-good reference, when available,
   using the existing local-browser SHA-256 comparator. Matching bytes
   only attest the two selected files, not provenance from the claimed
   UrBackup backup version.

## Security boundaries

- **No write to UrBackup server, backup repository, or client source
  folder.** There is no invocation of `urbackupclientctl restore-start`,
  which can delete/replace files depending on its settings.
- The console uses a user-supplied, explicitly confirmed HTTPS URL for
  browser navigation only. No credentials, tokens, paths, filename, backup
  version or file contents are sent to a Nexus server recovery endpoint.
  No automatic server certificate pinning/identity attestation is claimed.
- Linux recovery is **unprivileged**, single-file and bound to normal,
  non-hidden home subfolders. A maximum **512 MiB** streamed file is
  supported in this first increment.
- A descriptor-anchored directory walk refuses symlink traversal, home
  escapes, hidden files and unsafe paths. The source is read O_NOFOLLOW.
  A unique private staging file is fsynced then published with a hard-link
  that **fails if the requested output basename already exists**. Existing
  files are not replaced, including when an attacker races to create
  the same destination name. Staging cleanup runs on errors.
- ZIP files are treated as regular downloaded files; **archives are not
  extracted** (avoids ZIP traversal and symlink injection).
- The file copy reports its SHA-256, byte count and destination, with
  `backup_origin_verified: false` and `restore_verified: false`.
  It does not infer the downloaded file came from a particular version.
- Direct Windows/Mac remote restore, directory restore with metadata
  preservation, server-authenticated version browsing in Nexus and a
  proven secure client-to-server recovery handshake remain out of scope.

## Compatibility and caveats

UrBackup documentation permits browsing backups in its authenticated web
interface and downloading an individual file or a folder as ZIP. Direct
web restore can request client approval and can alter files; on headless
Linux configurations the direct Restore option may be unavailable.
Using the **Download** option avoids enabling server-confirmed
direct restore.

Use a working HTTPS endpoint or an explicit trusted reverse proxy.
The default UrBackup web port **55414** is normally HTTP; it should not
be treated as HTTPS automatically. If no HTTPS UrBackup URL is configured,
use its existing local UI in a trusted context until a proxy is arranged.

Nexus does not automatically create the recovery folder or extract ZIP
archives. Choose an existing separate subfolder, such as
`~/NexusRestores`, created by the user with a normal file manager.
Recovered files use private 0600 permissions; metadata and original
ownership are intentionally not silently reproduced.

## Acceptance before merge

- Python `test_safe_restore.py`: success, exact SHA-256, private permissions,
  atomic EEXIST collision, existing symlink, source/destination symlink,
  traversal, hidden folders, size limits, ZIP untouched.
- Vitest `safeFileRestore.test.tsx`: no HTTP/credential/token URLs,
  server approval, source computer and operator-entered version, no
  restore/protection claim, cross-client state reset.
- Source gate `test_alpha3_56_safe_restore.py` in --preflight,
  plus all client tests and selected Vitest in --fast.
- Full `bash ./build-next-deb.sh --full` for package reproducibility.
- Disposable Debian 13 and Ubuntu 26.04 desktop: GTK4 file and folder
  selectors, copy success/collision, unreadable/unsafe paths, package
  installation and optional tray support.
- End-to-end: choose an actual backed-up disposable file/version via
  authenticated UrBackup; download it and copy to a separate folder.
  Manually compare expected bytes and verify no existing file changed.
- Windows: validate a user-managed Save As destination without Nexus
  claiming to control the browser's downloaded-file overwrite behaviour.

## Release train

Suite `0.1.0~alpha3-56`, Console `0.1.0-41`, standalone
Linux Client `0.1.0-6`; Auth remains `0.1.0-27`.

**Next planned:** Alpha3-57: authenticated backup-version inventory and
retrieval evidence with explicit client identity, without granting the
Nexus server arbitrary access to backup contents.

References:
- UrBackup restore manual: https://www.urbackup.org/administration_manual.html
- UrBackup client CLI documentation: https://python-urbackup.readthedocs.io/en/latest/cli_reference/
