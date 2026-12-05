# Alpha3-43 — Local recovery-test evidence review

**Basic-first slice: implemented in frontend source. Not an independent restore certification.**

Alpha3-43 adds a **Recovery test evidence** panel to the existing
**Computer Backups → Windows first file backup** workflow. This deliberately
reuses the existing read-only UrBackup history and browser SHA-256 file
comparison, and introduces **no new privileged service or provider endpoint**.

## User flow

1. Select the test Windows client from the latest one-time UrBackup status.
2. With a restricted UrBackup account, read its recent file-backup history
   (`status` plus `lastacts` permissions). A history entry is a *provider
   observation*, not independent backup verification.
3. Restore a disposable file using UrBackup's own restore interface into a
   **different folder** on the test computer.
4. Select the original file and separately restored copy in Nexus and press
   **Compare SHA-256**. Files (up to 16 MiB each) remain in the browser;
   Nexus does not receive, upload or store either file.
5. In **Recovery test evidence**, select the actual recent file-backup
   record used, then check two manual attestations: the restore was from
   that selected UrBackup backup, and the restored file was placed in a
   separate folder as an independent copy.
6. If provider status is reported OK, the history snapshot is no older
   than 30 minutes, no provider warnings remain, a recent file record is
   selected, the local SHA-256 checksums match, and both confirmations are
   checked, the panel says **manual review ready**.
7. Optionally select **Copy local evidence summary (JSON)**. Clipboard
   access requires the secure Nexus HTTPS page. The JSON contains
   client ID/name, history observation time, selected record ID/type,
   reported status/warnings, local file digests, manual confirmations
   and the review state. No password, provider session, backup contents,
   client keys or file paths are included.

## States and safety

The local decision helper reports:
- `choose_client` / `history_missing` / `history_stale`
- `provider_warning` / `record_missing`
- `comparison_missing` / `bytes_differ`
- `operator_confirmation_missing` / `manual_review_ready`

The summary **always** states:
```json
{
  "credentials_included": false,
  "backup_integrity_verified": false,
  "restore_verified": false
}
```

Even `manual_review_ready` is an operator-supplied observation and is
**not** proof that a copied file came from a particular UrBackup backup.
The checks are intentionally fail-closed on stale/mismatched provider
data, provider warnings, missing backup records and failed comparisons.
Client changes and fresh status snapshots remount the recovery panels so
an earlier client's observations and attestations are not carried over.

Nothing is saved to Nexus, transmitted as a background event or written
to the backup server. Copying to the clipboard is an explicit user
action and the operator controls where the JSON is pasted.

## Versioned source

- Nexus Core: `0.1.0-26` (unchanged)
- Nexus Auth: `0.1.0-23` (unchanged)
- Nexus Web: `0.1.0-32`
- Nexus Suite: `0.1.0~alpha3-43`

## Acceptance before release

1. Run `bash ./build-next-deb.sh --fast` and then `--full` from a
   checkout, including TypeScript/Vitest, Python regressions, package
   policy, checksums and independent reproducibility.
2. On an isolated Debian 13 host with an actual UrBackup server and
   Windows test client, perform a full file backup and restore a
   disposable file into a different destination.
3. Confirm the history record, reported status and browser hash equality
   are displayed correctly. Test changed bytes, provider warnings,
   stale history, wrong client and missing confirmations.
4. Copy a local JSON summary and confirm that its three fixed privacy
   and verification flags remain false, with no credential or file path
   leakage. Confirm no summary is saved without operator action.
5. Test client switching and one-time history failures so old evidence
   does not carry over into a different test.
6. B011 disk/SMB acceptance and actual independent recovery provenance
   remain **open gates**.

## Testing performed when source was committed

The pure TypeScript assessment module was compiled with TypeScript
5.8.3 in an isolated scratch directory using matching structural API
types. Ten state assertions passed. **Whole-repository frontend, Python
and DEB builds have not been run in this environment**, and neither
an installed Windows backup nor an independent restore has been verified.
