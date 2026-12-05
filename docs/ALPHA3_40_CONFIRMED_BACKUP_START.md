# Alpha3-40 — explicitly confirmed Windows full-file backup start

**B013 basic-first increment: source implementation, NOT verified operational release.**

The Nexus owner can initiate **one full-file backup** for a selected,
currently online UrBackup client from the **Windows first file backup** guide.
No image backup, stop, deletion, restore or scheduler action is exposed.

## Operator workflow

1. Use a disposable Windows computer and independently approved UrBackup
   repository. In the regular **Read backup client status** form, supply a
   limited UrBackup `status` account and select the test computer.
2. In the new **Request one full file backup** form, supply a *separate* UrBackup
   account with `status` plus `start_backup` rights. UrBackup documents
   `start_backup` as a server-wide/all-or-none right; treat that account as
   sensitive and use it only on a trusted host.
3. Enter the exact confirmation text `START WINDOWS FILE BACKUP`.
4. Click **Request full file backup**. Nexus re-authenticates locally using
   the supplied one-time password, obtains a **new** UrBackup client status
   response, requires the selected numeric ID to match the exact client name,
   and requires it to be online.
5. Nexus POSTs **only** `/x?a=start_backup` to fixed `127.0.0.1:55414`
   with `start_client=<selected-id>`, `start_type=full_file` and the
   authenticated UrBackup session. No user-controlled host, URL, command,
   service, disk path or backup mode.
6. A provider `start_ok=true` reply is surfaced as
   `accepted_unverified`. An explicit denial is `rejected`. A timeout,
   network failure or malformed reply is `outcome_unknown`, **not** a
   completed or failed backup claim.
7. Re-read client status and check the UrBackup logs. Independently restore a
   disposable file to a different folder, compare its content, and then
   record the acceptance evidence outside Nexus.

## Permissions and boundaries

- Owner session + existing CSRF check are mandatory; viewers and anonymous
  users are blocked.
- Exact confirmation is checked by both browser and Auth service.
- Server-side confirmation that UrBackup is installed, one recognised unit
  is active and local port 55414 was observed.
- In-memory lock serialises start attempts, with a 60-second cooldown from
  an attempted action, including an unknown outcome.
- Credentials are used for this one request and never saved; the browser
  password input is cleared on submission.
- Client ID/name are matched using the *backup-start account's own* fresh
  provider status response to prevent stale/wrong-target starts.
- No backup payload, client access key or session token is returned to
  the browser or persisted. No restore-verification claim is generated.
- UrBackup's HTTP interface is used only across **IPv4 loopback on the
  Nexus server**. This is not an unauthenticated public API.

## New status

- `POST /api/v1/private/backup/urbackup/start-file`
- Requires JSON keys `username`, `password`, `client_id`,
  `client_name`, and `confirmation` (no extra fields).
- Returns 202 for provider-accepted or uncertain request only; 409 for
  explicit rejection; 429 for a recent request or in-progress attempt; 403
  for owner/provider login denial; 503 for unavailable prerequisites.
- The response includes `backup_completed: false`,
  `restore_verified: false`, and `credentials_stored: false`.

## Versioned components

- Core `0.1.0-26` — unchanged
- Auth `0.1.0-21`
- Web `0.1.0-29` — requires Auth >= `0.1.0-21`
- Suite `0.1.0~alpha3-40`

## Acceptance gates (not yet passed)

- Run `bash ./build-next-deb.sh --fast` in checkout, then full suite
  `bash ./build-next-deb.sh --full` and independent package reproducibility.
- Test on disposable Debian 13 with a real UrBackup instance and Windows
  client. Confirm server-wide start permission and that a limited account
  cannot browse backups or change settings.
- Try unavailable Core, no UrBackup, offline client, altered client ID/name,
  viewer account, missing CSRF, wrong confirmation, multiple rapid requests,
  provider denial and simulated HTTP timeout. Verify no incorrect start.
- Verify `start_ok=true` only means *provider accepted*, not completed.
- Restore a disposable Windows file to a separate location and compare
  content before claiming any backup/recovery success.
- B011 SMB/disk identity checks and the real Windows backup/restore sign-off
  are still outstanding.

Reference: https://www.urbackup.org/administration_manual.html
and https://python-urbackup.readthedocs.io/en/latest/api_reference/
