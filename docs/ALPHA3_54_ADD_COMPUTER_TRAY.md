# Alpha3-54 — Add Computer & Linux Tray Companion

**Status:** code pushed to an Alpha3-54 branch, pending full builds and
Debian/Ubuntu desktop acceptance. Stacked on Alpha3-53.

## Why this is ahead of advanced backup verification

The first-run user needs a visible way to add a backup computer. Alpha3-53
provided schedule and retention controls but required users to discover
UrBackup's separate status account and manual pairing workflow themselves.
This build adds a clear onboarding surface before advanced backup controls.

## Server: add a computer

- In **Computers & Backup**, owners now see **Add computer** and **Find
  computers automatically**, plus **Read backup client status**.
- UrBackup's **native server-to-client LAN discovery** runs independently.
  It broadcasts into locally reachable subnets (up to ~50 seconds between
  broadcasts); Nexus does **not** scan arbitrary network addresses.
- With explicit one-time restricted UrBackup status credentials, Nexus
  reads the server's observed client list immediately, then approximately
  every 12 seconds for a 65-second opt-in discovery window.
- The one-time credentials stay in the browser's transient memory during
  this user-initiated search only; **Stop discovery**, navigation away,
  failure or timeout ends polling. No credentials are persisted to disk.
- A discovered client is a *candidate*; the operator selects it and separately
  approves any schedule, backup-start or other change.
- For a different subnet, the guide points to UrBackup's authenticated
  **Discover via IP/hostname hint** functionality; for NAT/offsite it points
  to Alpha3-52's client-initiated Internet mode on TCP 55415 with a
  server-generated key. Neither mode accepts an unauthenticated remote command.
- Only clients UrBackup reports are displayed. If the native discovery
  cannot see a client, Nexus does not fabricate an online machine.

## Linux endpoint companion

The optional Linux Client indicator is a **separate GTK3/Ayatana AppIndicator
user-session process**, because the main Nexus Linux Client uses GTK4.
It supports Debian 13, Ubuntu 26.04 and desktops exposing
AppIndicator/KStatusNotifierItem. Users can launch it from the client GUI
or the applications menu and optionally enable **Start when I sign in**.
The package recommends the Ayatana bindings but does not require tray support
for its normal GTK4 functionality.

Tray actions:
- Read-only UrBackup connection indicator, periodically checked
- Open Nexus Linux Client and backup folder/settings GUI
- Open a user-approved **HTTPS** Nexus console in a normal browser
- Browse/restore **through the authenticated console/browser** (does not
  directly overwrite any local files)
- Manually refresh client status; quit only the indicator, not UrBackup

Only an explicitly configured HTTPS console URL is stored, in a private
per-user file. No UrBackup auth key, Nexus owner password or token is
saved. No command runs through a shell. GUI launches and browser links run
as the current user, not via PolicyKit.

## Critical discovery and trust limits

This build improves *native* same-subnet server-to-client discovery and
makes the client's *observed* server connection visible; it is **not yet a
new bi-directional Nexus mDNS/DNS-SD discovery protocol**. A future optional
feature may advertise a Nexus HTTPS endpoint via Avahi and let clients list
local candidates, but a discovery advertisement is untrusted and must never
constitute automatic enrolment or certificate trust. Across different VLANs
a reflector or explicit IP hint is needed.

UrBackup's LAN transport can be unencrypted. Prefer a trusted LAN or the
authenticated encrypted Internet mode when appropriate. Client discovery
also does not verify a backup destination, snapshot, job or restore.

## Planned subsequent improvements

- **Alpha3-55:** authenticated/confirmed **Back Up Now** with job progress,
  safe cancel and last real backup evidence.
- **Alpha3-56:** protected restore browser, explicit file selection and
  destination confirmation, dry-run/restore test; no unreviewed overwrite.
- **Alpha3-57:** optional two-way Nexus DNS-SD discovery and signed/approved
  pairing, including cross-VLAN guidance, with no new trust-on-first-sight.
- **Alpha3-58:** consolidated dashboard and alerts after verification gates.

## Acceptance before release

1. Run `bash ./build-next-deb.sh --preflight`, `--fast`, and `--full`.
2. On a single trusted LAN, install UrBackup client, wait ~50 seconds,
   run **Find computers automatically**, verify only observed clients
   appear and can be selected. Test Stop and expiry without credential reuse.
3. Confirm offline client, unknown server, malformed API, blocked UDP,
   different VLAN and lost credentials do not claim a connected backup.
4. Install standalone Linux Client `0.1.0-4` on disposable Debian 13 and
   Ubuntu 26.04 desktops. Open tray via GUI with GNOME AppIndicator support,
   refresh, quit, enable/disable per-user login autostart and verify GTK4
   app still operates when the optional tray dependency is absent.
5. Reject non-HTTPS console origins, embedded passwords, query strings,
   arbitrary browser paths and symlink config writes.
6. Independently verify backup and file restore before claiming protection.

Source references:
- https://www.urbackup.org/administration_manual.html
- https://www.urbackup.org/faq.html
- https://extensions.gnome.org/extension/615/appindicator-support/
