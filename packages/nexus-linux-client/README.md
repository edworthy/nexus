# Nexus Linux Client (Alpha3-51)

Standalone **desktop endpoint package**, not part of the headless Nexus
server. Requires Debian 13 or Ubuntu with GTK 4.10+, PyGObject and a
PolicyKit authentication agent. Does **not** install UrBackup itself.

## First use on the computer to protect

Install the supported UrBackup Linux client first and follow the official
snapshot-mechanism guidance. Install the Nexus Client DEB on the **client
computer** through the graphical software installer, or:

    sudo apt install ./nexus-linux-client_0.1.0-1_all.deb

Open **Nexus Linux Client** in the applications menu, click **Choose folder…**
and select a non-hidden home directory such as Documents. Review the path,
tick **I authorise…**, and click **Add folder to UrBackup**. Authenticate the
one action through the desktop PolicyKit dialog. No terminal is required
for routine folder additions.

The window detects a root-owned UrBackup CLI, reads local status and the
configured folder table. It explicitly reports when no server was found
(servers: []), the client is absent, or a folder readback was inconclusive.

## Important limits

This build does not install UrBackup, connect to a server, run a backup, or
verify server configuration, backup capacity, successful jobs, or restores.
Its file picker only allows a normal non-hidden subfolder of the user's
home. Removable media, entire-home and system paths are excluded for now.
A listed folder means **only** that the local client reported that folder.

## Building and testing

From the repository root:

    python3 -m unittest discover -s packages/nexus-linux-client/tests -v
    bash packages/nexus-linux-client/build-deb.sh out/nexus-client
    python3 packages/nexus-linux-client/qa/verify_client.py out/nexus-client/nexus-linux-client_0.1.0-1_all.deb

Unit tests do not require GTK4, UrBackup or root. GUI and true backup tests
must run on disposable Debian/Ubuntu desktops with a real UrBackup client.

## Security model

The GUI runs unprivileged. The only privileged operation is a fixed
root-owned helper invoked by pkexec after explicit local consent. PolicyKit
requires administrator authentication for every invocation. Helper accepts
only --path <absolute-directory>, checks the caller's home with PKEXEC_UID,
disallows hidden/symlinked paths, and invokes a known root-owned CLI without
a shell or network commands. Credentials are never stored by Nexus.

Path replacement/race hardening and multi-user/home-layout acceptance are
outstanding; this is not a general filesystem confinement sandbox.
