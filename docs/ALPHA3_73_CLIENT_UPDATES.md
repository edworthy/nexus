# Alpha3-73 — update the Linux Client from Nexus

This release adds an in-app update path for the standalone Nexus Linux Client.
The server package already includes and serves the current client DEB and its
SHA-256 checksum; this feature lets a compatible client check that server and
install a newer package.

## Update flow

1. The Nexus console's Linux Client download panel shows the private HTTPS
   origin and SHA-256 fingerprint of the certificate used by that listener.
2. In **3 · Companion**, an operator enters those values and confirms the
   fingerprint. The client asks PolicyKit for local administrator approval,
   checks the exact certificate pin and checksum endpoint, then stores the
   approved source in a root-owned configuration file.
3. **Check for updates** fetches the server checksum and compares its version
   with the installed Debian package version.
4. **Install update…** asks for administrator approval. The privileged helper
   rechecks the pinned certificate and checksum, inspects the package name,
   version and architecture, then installs the verified DEB. The helper rejects
   package maintainer scripts and accepts no caller-provided package path.
5. Close and reopen the client to run the newly installed version.

One-use client enrollment automatically saves the same trusted Nexus origin
after local administrator approval successfully applies the UrBackup settings.
This does not prove the client can reach the server by VPN or that any backup
has completed.

## First install and network requirements

An existing client cannot update itself until it has the new updater. Install
Linux Client `0.1.0-11` once using the regular DEB from the Nexus download
page, then trust that server in Companion. After that, client DEBs bundled in
later Suite releases can be installed from the client UI.

The updater needs direct HTTPS connectivity to the Nexus server address and
certificate pin. Cloudflare Access is not supported for this pinned request.
If the server's HTTPS certificate changes, the saved pin stops updates until
the operator reviews and trusts the new fingerprint. The update does not
install or upgrade the Nexus server Suite.

## Build outputs and acceptance boundary

The Suite build produces both `nexus-suite_0.1.0~alpha3-73_all.deb` and
`nexus-linux-client_0.1.0-11_all.deb`; the Suite passively bundles the latter
for its authenticated download metadata and public download route. Source and
package audits verify that the update helper, fixed PolicyKit actions, pin,
checksum check and bundled artifacts are present.

Live Linux desktop, certificate renewal, routed/VPN download, package upgrade,
and reopen behavior still need endpoint acceptance. Backup completion and
restore remain outside this feature.
