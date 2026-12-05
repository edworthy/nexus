# Alpha3-41 — live backup progress and local restore-content comparison

**Source implementation only; full build, VM and physical Windows restore acceptance pending.**

This follows Alpha3-40's owner-confirmed `full_file` backup-start path.

## One-time progress snapshot

- Once the owner has read a client list and selected the Windows test PC,
  choose **Read file-backup progress**.
- Supply a separate UrBackup user with `status` and `progress` rights
  for the selected client. Those are distinct permission domains; a
  `status`-only account is not automatically promoted.
- Nexus Auth enforces owner session + CSRF, local UrBackup package/service
  prerequisites and the existing bounded lookup concurrency limit.
- The adapter re-authenticates over `127.0.0.1:55414`, re-reads authorised
  client identity and calls only `/x?a=progress&ses=...` without any
  `stop_clientid` or `stop_id` parameters.
- Only `full_file` and `incremental_file` action IDs and `pcdone`
  percentages for the selected client are returned. Other clients, action
  types, raw JSON, usernames, IPs and tokens are excluded.
- Missing/malformed/forbidden `progress` produces a generic error, not a
  fake empty activity list. An *observed* empty activity list is described
  only as `none_reported`: it does not prove a backup was completed.
- An active action at 100% is still not proof of completion. Check later
  `status`, the provider history, and actual file recovery separately.
- No refresh/polling, no durable credentials, no stop/cancel operation,
  no disk or backup configuration change.

Endpoint: `POST /api/v1/private/backup/urbackup/progress`.
It requires `username`, `password`, `client_id`, and `client_name`
with no additional JSON fields.

## Restore a disposable file, then compare bytes locally

1. In UrBackup, identify the test file's backup, restore it to a **different
   folder** on the Windows PC, and do not overwrite the original.
2. In Nexus Computer Backups, select the matching Windows client and choose
   **Original disposable test file** and **Restored copy** in the new panel.
3. Press **Compare SHA-256**. The browser hashes both files locally using
   Web Crypto on the secure Nexus HTTPS page. Neither file is uploaded.
4. If the byte-level SHA-256 hashes match, Nexus shows **Local file bytes match**.
   If hashes or file sizes differ it shows **Files differ**.
5. The comparison is ephemeral. It does not persist the hash, create a
   verification record, assert original backup provenance or mark the
   backup/recovery module complete. It only proves equality of the two
   files selected in the browser. For reproducible acceptance, an operator
   must independently confirm the UrBackup restore origin, timestamp and
   Windows destination.

Bounded to **1 byte–16 MiB per test file**. Empty/oversized files, the same
File object and files that change while being read are rejected. No use of
server filesystem paths or network uploads.

## Versioned source

- Core: `0.1.0-26` unchanged
- Auth: `0.1.0-22`
- Web: `0.1.0-30` (requires Auth >= `0.1.0-22`)
- Suite: `0.1.0~alpha3-41`

## Acceptance gate

Before merging/releasing:

1. `bash ./build-next-deb.sh --fast`, then `--full` including reproducible
   package build and module import/syntax guards.
2. Test both permission levels: status-only user fails to read progress;
   status+progress user can read a real running Windows file backup.
3. Confirm non-file actions, other client identifiers, oversized/malformed
   payloads and stop-action parameters never appear or execute.
4. Confirm 0%, unknown and 100% progress never imply backup completed.
5. Restore a disposable file from a **real** Windows UrBackup backup and
   compare source/restored bytes. Repeat with deliberately altered content.
6. Test in current browsers using Nexus TLS: hash computation must stay
   entirely client-side.
7. B011 SMB, independent repository selection, Windows client deployment,
   full backup operation and real restore acceptance remain *unverified*
   until tested on a disposable Debian 13 + Windows environment.

Reference:
https://www.urbackup.org/administration_manual.html
https://python-urbackup.readthedocs.io/en/latest/api_reference/
