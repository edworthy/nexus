# Nexus Linux Client (Classic Glass guided UX)

Standalone GTK4 desktop endpoint package for Debian 13 / Ubuntu; it is **not**
installed on the headless Nexus server. The official UrBackup Linux client
must already be installed and running. Nexus does not install UrBackup.

## Linux Client 0.1.0-11 — server-backed updates

The Companion page can check the Nexus server for a newer Linux Client and
install it after local administrator approval. Update requests use a
root-owned server address and exact HTTPS certificate SHA-256 fingerprint;
the client checks that pin, verifies the server-provided SHA-256 checksum,
confirms the Debian package identity, and then installs the DEB. Fresh clients
save the update source after successful one-time enrollment. For an already
installed client, install this release once from the server's download page,
then trust the HTTPS address and fingerprint shown there in **3 · Companion**.
After an update, close and reopen the client to load its new version.

This does not update the server Suite itself or verify backup completion and
restore. The server must expose direct private HTTPS reachable from the client;
Cloudflare Access does not provide the certificate pin used by this updater.

Build and install the standalone endpoint package:

```bash
cd ~/Git/nexus
bash packages/nexus-linux-client/build-deb.sh "$PWD/out/nexus-client"
sudo apt install ./out/nexus-client/nexus-linux-client_0.1.0-11_all.deb
```

## Linux Client 0.1.0-10 — guided VPN enrollment

The Connect page now links to the official UrBackup download and explains the order of setup. On the same subnet, the UrBackup client is discovered without a key. For a VPN or routed subnet, an owner can create a one-use setup code from the Nexus console; the target client verifies the exact Nexus HTTPS certificate fingerprint, then obtains the generated UrBackup key and applies the settings only after a local administrator approves. Setup codes expire after ten minutes and are consumed once. Nexus keeps the UrBackup session in memory only until redemption and never returns the generated key to the console. The compact layout and viewport fixes remain.

Build and install the standalone endpoint package:

```bash
cd ~/Git/nexus
bash packages/nexus-linux-client/build-deb.sh "$PWD/out/nexus-client"
sudo apt install ./out/nexus-client/nexus-linux-client_0.1.0-10_all.deb
```

## Linux Client 0.1.0-7 — blank window layout regression fix

The 0.1.0-6 GTK4 Classic Glass GUI can show only the *Backup setup*
heading with an otherwise empty dark window. The scrolling content was not
marked to expand vertically inside the main GTK4 box. Version 0.1.0-7 makes
that viewport fill the available window height, and ensures long instructions,
connection status, and all three setup tabs can be scrolled and seen.

Static labels and headings are no longer mistakenly selectable; actual
reported folder paths remain selectable for copying. No backup or pairing
logic changes in this patch.

**Upgrade the desktop client** (not the headless Nexus Suite):

```bash
cd ~/Git/nexus
bash packages/nexus-linux-client/build-deb.sh "$PWD/out/nexus-client"
python3 packages/nexus-linux-client/qa/verify_client.py
sudo apt install ./out/nexus-client/nexus-linux-client_0.1.0-7_all.deb
nexus-linux-client
```

For a genuine GTK4 layout smoke test, run in a Linux GUI session:

```bash
/usr/bin/python3 packages/nexus-linux-client/qa/gtk_layout_smoke.py
```

The smoke test opens an unprivileged, non-interactive GTK4 window with the
UrBackup probe disabled; it checks the actual scroll viewport allocation
and cycles through all three pages. It does not pair with a server or start
a backup. If no display is available, run under `xvfb-run` on a test
machine. The ordinary headless source tests alone cannot catch GTK sizing
regressions.

## Use the GUI

1. Install the standalone Nexus Linux Client package from its DEB.
2. Install the official UrBackup client from the link shown in Nexus Linux Client, then return and click **Refresh**. Nexus does not install third-party software for you.
3. If both computers are on the same subnet, wait about a minute and click **Refresh**. No client authentication key is needed for this route.
4. For a VPN or another subnet, open the Nexus console directly over the private network. In **Computer backups**, create a one-time Linux setup code with an UrBackup account that can add clients. Enter the code in Nexus Linux Client, review the Nexus certificate, server address, port and client name, tick the approval box, then approve the local PolicyKit prompt.
5. Click **Refresh** and inspect UrBackup's reported connection status.
   A submitted configuration is not a confirmed connection, backup or restore.
6. Choose a non-hidden subfolder of your home and approve its addition.
   The GUI reads the local UrBackup folder list without claiming a backup.

An already connected or configured server is **never silently replaced**.
An empty server list with internet_connected=true is not enough to claim the
client has no connection. Failures and unknown outcomes are not automatically
retried.

## Security and limitations

The GUI runs without root. Both manual pairing and one-time enrollment use a
separate fixed PolicyKit helper with bounded input from standard input, not
the pkexec command line. Enrollment requires the typed setup code to match an
exact SHA-256 certificate pin before exchanging it with Nexus over HTTPS. The
helper checks that no UrBackup server is already configured before applying
settings through the official UrBackup CLI:
internet_mode_enabled, internet_server, internet_server_port, computername,
internet_authkey. No arbitrary shell, remote command, service restart,
default config file edit or remote client installation.

The helper never logs or echoes the auth key. The **upstream UrBackup CLI**
temporarily includes it in its own set-settings process arguments, and the
UrBackup client may persist it to maintain the connection. This is an
upstream-interface limitation. Do not use a Nexus login password as a client
key. If setup times out after code redemption, refresh status and create a
new code; the original is one-use.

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
    python3 packages/nexus-linux-client/qa/verify_client.py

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

## GTK4 Classic Glass visual refresh (client 0.1.0-5)

This is an actual change to the standalone **Linux desktop client's GTK4
window**, not the server web console. It adds the dark blue Nexus banner,
server-connection status tile, card-based pairing and folder setup,
backup-folder inventory, tray companion panel and visually consistent primary
actions. All existing local PolicyKit approval and UrBackup safety boundaries
remain unchanged. The stylesheet is installed in
`/usr/lib/nexus-linux-client/classic-glass.css` and verified in the DEB audit.

To see the new interface, install the standalone client package **on the Linux
computer being backed up**, not only the `nexus-suite` server package:

```bash
bash packages/nexus-linux-client/build-deb.sh "$PWD/out/nexus-client"
python3 packages/nexus-linux-client/qa/verify_client.py "$PWD/out/nexus-client/nexus-linux-client_0.1.0-6_all.deb"
sudo apt install ./out/nexus-client/nexus-linux-client_0.1.0-6_all.deb
nexus-linux-client
```

`nexus-linux-client` launches the GTK4 client; `nexus-client-tray` is
a separate optional indicator. Close and reopen the app after upgrading to
load the installed stylesheet. Do not install the endpoint package on a
headless Nexus server unless you deliberately want its desktop dependencies.

**Acceptance pending:** exercise Debian 13.8 and Ubuntu 26.04 graphical
sessions, small windows, GNOME dark/light settings, visible focus outlines,
screen readers and a real local UrBackup client. Unit and package checks
alone do not establish graphical acceptance or actual backup success.

## Linux Client 0.1.0-6 — Guided Classic Glass setup

The GTK4 application now has **three top-level pages**, instead of forcing
you to scroll through the entire setup workflow:

- **1 · Connect:** local status and explicit UrBackup server pairing
- **2 · Folders:** choose/approve a personal folder, inspect the reported
  folder inventory, and copy a read-only local report
- **3 · Companion:** user-approved HTTPS web-console shortcut and optional tray

The connection summary stays above these pages. Its badge distinguishes
a *server connection reported by the local client* from missing or unknown
status. It never claims a completed backup, verified restore or trustworthy
server identity. A failed probe resets the badge to **Unknown** rather than
retaining the previous connection reading.

The blue header displays the actually installed client version, read from a
`VERSION` file embedded in the DEB. The build QA checks that this text
matches Debian package metadata and that `client_presentation.py` and
`classic-glass.css` are present. Development runs from source can load the
same local stylesheet.

Upgrade the **client machine**, not only the Nexus server:

```bash
cd ~/Git/nexus
bash packages/nexus-linux-client/build-deb.sh "$PWD/out/nexus-client"
python3 packages/nexus-linux-client/qa/verify_client.py
sudo apt install ./out/nexus-client/nexus-linux-client_0.1.0-6_all.deb
dpkg-query -W nexus-linux-client
nexus-linux-client
```

Close the old GTK4 application before reopening it. The optional tray
`nexus-client-tray` is not the main GTK4 application.

**Acceptance is pending:** headless source tests, full reproducible package
build, and Debian/Ubuntu desktop checks for section switching, long labels,
keyboard focus, resize and accessibility. No backup operation or server
pairing is authorised by changing pages.
