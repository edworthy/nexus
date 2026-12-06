# Alpha3-52 — Easy UrBackup server pairing

**Status:** development source and standalone Linux Client 0.1.0-2 DEB
implemented. 27 headless unit tests, package policy audit, checksums and
two independent byte-identical local builds completed. A real UrBackup
server connection and GTK/PolicyKit desktop acceptance are still unverified.

## Purpose

Resolve observed UrBackup client cases reporting an empty server list.
Provide a simple client-side GTK4 setup with hostname/IP, TCP Internet-client
port, server-generated client name and authentication key, explicit local
consent, and separately authenticated PolicyKit approval.

UrBackup uses the Internet/active-client transport on TCP port 55415 by
default; the HTTP administration console runs on port 55414. The person
configuring the client must obtain a dedicated Internet-client name/key in
the authentic server administration interface. Nexus does not generate
or fetch the key on the user's behalf.

## Shipped functions

- GTK4 pairing section above the existing folder selector.
- Strict host, port, name, key length and character checks.
- Fixed root-owned UrBackup CLI and only five allowed set-settings keys,
  called once following fresh client status validation.
- A separate fixed PolicyKit helper that receives the secret on stdin,
  not on the pkexec command line. No arbitrary shell, remote root action,
  silent service restart or untrusted-network discovery write.
- Blocks replacing a reported existing server or Internet connection.
  Also blocks unknown/stale/initialising statuses.
- After a setting write, reads UrBackup status and reports an Internet
  connection only if the provider reports connected, internet_connected
  true and a matching Internet server entry; this is not independent
  cryptographic proof of server identity.
- Does not retry failed/unknown writes; credential text is cleared from
  the GUI entry and never returned in helper output.
- Better handling for empty servers with Internet connected, and revised
  column-position parser for some backup-directory table variants.
- Standalone client Debian package and PolicyKit audit. The headless Nexus
  server Suite still does not depend on GTK/PolicyKit.

## Security boundaries and remaining limits

UrBackup itself stores its active-client authentication key for ongoing
connections and its CLI currently receives the key in its child process
arguments during set-settings. The Nexus GUI does not put the key into its
pkexec command argv, and does not log or return it. Upstream integration
to eliminate the short-lived UrBackup argv exposure is a future gate.

Do not treat client-reported connection as independently authenticated server
identity, a verified backup repository, folder scope, completed backup or
restored file. The client only saves approved UrBackup settings; it neither
changes firewall configuration nor enables Internet-only mode.

Server-side Internet-client support and TCP port access must be configured
deliberately and kept limited to appropriate trusted networks. This first
build does not support replacing an existing paired server or recovering a
broken/misconfigured existing pairing.

## Desktop acceptance required

1. Build and audit client package and compare independent package builds.
2. On disposable Debian 13 GNOME and Ubuntu 26.04, launch the GTK4
   application normally, approve PolicyKit, and check cancellation.
3. On a real UrBackup server, create a dedicated Internet client/key,
   select a safe test host and verify observed client connect/no-connect
   states using the real UrBackup backend.
4. Test blocked existing server, malformed hostname/port, wrong key, bad
   network/firewall, lost write acknowledgement, no status readback and
   ambiguous servers: [] / Internet-connected results.
5. Verify a completed automatic backup and independent restored file hashes
   in a later gate before displaying a Protected indicator.

## Next build

Alpha3-53: effective client folder source and server policy verification,
schedule/retention review and explicit protection readiness requirements.

Sources:
- https://www.urbackup.org/administration_manual.html
- https://www.urbackup.org/faq.html
