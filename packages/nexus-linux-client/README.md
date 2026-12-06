# Nexus Linux Client (Glass UI polish)

Standalone GTK4 desktop endpoint package for Debian 13 / Ubuntu; it is **not**
installed on the headless Nexus server. The official UrBackup Linux client
must already be installed and running. Nexus does not install UrBackup.

## Use the GUI

1. Install the updated client package on the computer to protect:
       sudo apt install ./nexus-linux-client_0.1.0-7_all.deb
2. Start **Nexus Linux Client** from the applications menu.
3. In the **UrBackup web administration** console on the Nexus server, choose
   Status > Add new client > Internet client. Copy the exact client name
   and generated authentication key. Use the Nexus server hostname or IPv4
   and UrBackup's Internet-client TCP port **55415** (or a custom configured
   Internet-client port). **55414 is the web interface port**, not pairing.
4. Enter those fields in Nexus Linux Client. Confirm that you checked them,
   then click **Connect this computer**. A local PolicyKit administrator
   prompt authorises the single UrBackup setting change. The key is cleared
   from the GUI input immediately.
5. Click **Refresh** and inspect UrBackup's reported connection status.
   A submitted configuration is not a confirmed connection, backup or restore.
6. Choose a non-hidden subfolder of your home and approve its addition.
   The GUI reads the local UrBackup folder list without claiming a backup.

An already connected or configured server is **never silently replaced**.
An empty server list with internet_connected=true is not enough to claim the
client has no connection. Failures and unknown outcomes are not automatically
retried.

## Security and limitations

The GUI runs without root. Pairing uses a separate fixed PolicyKit helper
which only accepts an allowlisted server, port, client name and auth key from
standard input, not from the pkexec command line. It verifies the client state
before invoking the local official UrBackup CLI with these settings:
internet_mode_enabled, internet_server, internet_server_port, computername,
internet_authkey. No arbitrary shell, remote command, service restart,
default config file edit or remote client installation.

The helper never logs or echoes the auth key. The **upstream UrBackup CLI**
temporarily includes it in its own set-settings process arguments, and the
UrBackup client may persist it to maintain the connection. This is an
upstream-interface limitation. Treat the generated key as a credential and
do not use a Nexus login password. A future hardened interface should avoid
exposure in child argv entirely.

UrBackup Internet mode has its own authenticated encrypted transport. A
client-reported Internet connection is still not independent verification
of server identity, backup repository, effective policies, completed jobs or
restored files. Review the server hostname and key in the genuine UrBackup
administration console. Do not expose the Internet port beyond a trusted
network without appropriate protection.

System paths, entire-home and hidden folders, symlinks and replacement of an
existing paired server are excluded from this first release. Filesystem
races, desktop accessibility and different client versions require testing.

## Development

From the Nexus repository root:

    python3 -m unittest discover -s packages/nexus-linux-client/tests -v
    bash packages/nexus-linux-client/build-deb.sh out/nexus-client
    python3 packages/nexus-linux-client/qa/verify_client.py out/nexus-client/nexus-linux-client_0.1.0-7_all.deb

Headless tests require no root, UrBackup or GTK installation.
Disposable Debian/Ubuntu desktop and actual connection tests remain required.

References:
- https://www.urbackup.org/administration_manual.html
- https://www.urbackup.org/faq.html

## Alpha3-53: share a local folder readback (no routine terminal)

The **Current client backup folders** section now includes an exact server
client-name field and a **Copy local folder report** button. Refresh the
UrBackup client first. The button becomes available only when the client
returns a parsed, nonempty local backup-directory list. Enter the exact
name shown in **Computers & Backup** and copy the report, then paste it in
Nexus Console > **Manage schedules, exclusions and retention** >
**Check effective client backup folders**.

This is a read-only local report. It includes folder paths and timestamp,
not credentials. Verify that the listed paths are the intended sources.
Because the report is pasted manually, it is **operator supplied, not
cryptographically authenticated to the client or the Nexus server**. It is
not proof of a successful backup, a verified destination or a restore.

## Alpha3-54: optional tray companion

The main GTK4 window now offers an explicit **Nexus console HTTPS URL**
field and **Save console shortcut**. The only locally saved information is
that approved HTTPS origin; no passwords, keys or session tokens are stored.
Select **Start backup tray indicator** to launch a separate GTK3/Ayatana
user-session process with read-only UrBackup status and shortcuts for backup
setup and authenticated web-based backup/restore access. Tick **Start backup
indicator when I sign in** to opt into a personal XDG autostart entry.

The tray package dependencies are optional. On Debian/Ubuntu, ensure
`gir1.2-gtk-3.0`, `gir1.2-ayatanaappindicator3-0.1` and a compatible
AppIndicator/KStatusNotifierItem desktop extension are installed. Without
them, the main GTK4 Linux Client remains usable from the applications menu.
The tray is not an UrBackup daemon, does not itself start jobs or restore
files and cannot authorize a different server automatically.

The Nexus server console also has a prominent **Add computer** journey and
explicit 65-second native UrBackup LAN discovery. Clients on another subnet
may still require UrBackup's authenticated IP/hostname hint or Internet
client pairing. Native discoverability is not mutual cryptographic trust.

Further details: docs/ALPHA3_54_ADD_COMPUTER_TRAY.md

## Alpha3-55: Back Up Now tray shortcut

The optional Linux indicator adds **Back Up Now… (confirm in console)**,
which opens the previously approved HTTPS Nexus console using the normal
browser. Select the observed computer and authorise the full-file start
there. The indicator never starts or cancels a UrBackup job itself and
never stores a backup-start password. Nexus Console has an optional
three-minute read-only progress watch; it does not claim a backup or
restore is verified simply because a provider returns 100% progress.

See docs/ALPHA3_55_BACKUP_NOW.md.

## Alpha3-56: Safe file recovery (no overwrite)

In **Computers & Backup**, select a computer and use **Restore files** to
open the authenticated UrBackup restore browser at the HTTPS address you
have explicitly checked. UrBackup supplies the file backup versions and
file downloads; Nexus does not fetch your backup contents or cache credentials.

In the Linux Client, scroll to **Safe file recovery**. Choose one file
downloaded from UrBackup, then choose a **different existing home subfolder**
(e.g. `~/NexusRestores`). Approve the one-time, unprivileged copy.
It refuses symlinks, hidden/system paths, original-file replacement,
existing destination filenames and files larger than 512 MiB.
It copies ZIP files without extracting them.

The GUI reports the local SHA-256 after copying, but it cannot verify
that the file was downloaded from the intended UrBackup backup version,
or that a backup or restore was independently verified.

There is **no direct server-triggered restore** and no root permissions
are needed to copy a downloaded file. See
`docs/ALPHA3_56_SAFE_FILE_RESTORE.md` for restrictions and tests.


## Glass UI preview (development)

The GTK4 companion now follows Nexus Glass: blue header, grouped pairing and folder
setup, adaptive workflow cards and local status freshness. The interface only
labels a client as **UrBackup reports connected** when the CLI reports an
Internet connection with a non-empty server list. A listed folder is still
**not** a completed backup; a backup remains unverified until server job and
independent restore evidence are available. The existing PolicyKit confirmation,
rootless GUI, safe file copy, companion tray and no-overwrite constraints remain.

The dark stylesheet is installed alongside `client_gui.py` in the standalone
client package. It does not affect the headless Nexus server or web console.
