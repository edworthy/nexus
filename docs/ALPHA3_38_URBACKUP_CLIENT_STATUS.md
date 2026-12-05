# Alpha3-38 — One-time authenticated UrBackup client status

**B012/B013 first useful client-status slice. Implemented in source; not QA signed off.**

Nexus can now retrieve a filtered client list from UrBackup's documented
`http://127.0.0.1:55414/x` API. The operator supplies a **dedicated UrBackup
status-only account** at the Nexus owner console. Only the three upstream API
actions `salt`, `login`, and `status` are used.

## What works in source

- **Computer backups**: one-time `Read backup client status` form for Nexus owners.
  Other Nexus roles do not see the credential form.
- HTTPS Auth route: `POST /api/v1/private/backup/urbackup/clients` with
  `X-CSRF-Token`. Requires a valid Nexus owner session and the existing Core
  status endpoint reporting an installed local UrBackup package, one active
  service and reachable local port 55414.
- Each request re-authenticates to UrBackup on **fixed IPv4 localhost**.
  No user-selected URL, proxy, cloud endpoint, redirects, persistent credentials
  or browser-local storage; the password input is cleared on submit.
- Returns only client ID/name, online state, last reported file/image backup
  timestamps and provider `file_ok`/`image_ok` observations. Never returns
  UrBackup IPs, session IDs, install keys, client auth keys or raw responses.
- Default limit 128 clients and bounded API response; ambiguous, invalid,
  unauthorised or oversized responses fail closed.
- CLI alternative: `nexus-urbackup-clients --username statusreader --json`.
  It prompts interactively for a password and does not support supplying a
  password in process arguments.
- Included Core fix: Alpha3-37 unit-test injection now matches the actual
  `sample` function signature.

**No backup is started, files are read, configuration changed or restore attempted.**
An upstream `reported_ok` value is not independent backup verification.
A missing timestamp always displays `Unknown` rather than success.

## Set up test credentials

On a disposable Debian 13 server, install/configure UrBackup normally, create
an account with *only* the UrBackup `status` permission (for explicitly selected
clients or `all`), and deny browsing backups, settings changes, starting backups
and user administration. Do not use the UrBackup administrator password.
Use a supported UrBackup server instance reachable from the Nexus host at
`127.0.0.1:55414`. Avoid remote or container-published admin ports for
this first supported profile.

From a Nexus owner session, open **Computers & Backup**, enter the limited
UrBackup account and password, then click **Read backup client status**.
Nexus does not automatically refresh the result or retain the password.

## Versioned source

- Nexus Core: `0.1.0-26`
- Nexus Auth: `0.1.0-20`
- Nexus Web: `0.1.0-27` (requires Auth >= `0.1.0-20`)
- Nexus Suite: `0.1.0~alpha3-38`

## Acceptance still required

1. `bash ./build-next-deb.sh --full`: Python and web unit suites, TypeScript,
   package audits, checksum and independent reproducibility.
2. Disposable Debian 13 install/upgrade with Core/Auth/Glass and an actual
   status-only UrBackup account. Check app data does not reveal login material.
3. Test unavailable Core, UrBackup offline, failed login, insufficient status
   rights, malformed status, 128-client boundary, rejected viewer access and
   slow local HTTP endpoint.
4. Test a real Windows client reporting a file backup. Verify its restore as
   a separate **B013/B017** gate, not merely a green provider status.
5. B011 SMB/destination installed-system and real Windows/Linux acceptance
   remain incomplete.

There is **no verified binary release, production client enrolment, scheduling
or restore claim** from this source-only increment.

Upstream UrBackup reference:
https://www.urbackup.org/administration_manual.html

Upstream API field reference:
https://python-urbackup.readthedocs.io/en/latest/api_reference/
