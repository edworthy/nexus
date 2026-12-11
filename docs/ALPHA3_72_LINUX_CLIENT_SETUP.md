# Alpha3-72 — Guided Linux client setup

Suite `0.1.0~alpha3-72` adds an owner-mediated enrollment flow for Linux
computers connecting over a VPN or another routed subnet. The standalone
Nexus Linux Client is `0.1.0-10`, rebuilt and embedded in the Suite download
page; Web is `0.1.0-55`, Auth is `0.1.0-42`, and Core remains `0.1.0-28`.

## Setup flow

1. Install the official UrBackup client from the link shown by Nexus Linux
   Client. Nexus does not download or execute the upstream installer.
2. On the Nexus owner console, enter an UrBackup account permitted to add
   clients, the new computer name, and the UrBackup Internet-client hostname or
   address reachable over the VPN. Reauthentication and the exact typed phrase
   are required to create one setup code.
3. Transfer the code to the target computer. It contains a random bearer token,
   the Nexus URL and TLS certificate fingerprint, and the reviewed UrBackup
   endpoint and client name. It expires after ten minutes and is redeemable
   once.
4. Nexus Linux Client previews those details. After the user confirms trust,
   PolicyKit requests local administrator approval. The helper refuses to
   replace an existing UrBackup connection, verifies the exact leaf
   certificate fingerprint over direct HTTPS, redeems the code and configures
   the local official UrBackup client.

The Nexus console never receives the generated UrBackup auth key. UrBackup
account credentials and the UrBackup session remain in Auth process memory;
the latter is discarded after redemption or service restart. Same-subnet
clients continue to use UrBackup LAN discovery without a key. The older manual
pairing form remains available under Advanced for existing server-generated
credentials.

The feature requires the direct private HTTPS Nexus address to be reachable
from the target (LAN or VPN). Cloudflare Access/proxied HTTP is not supported
for code creation or redemption. The UrBackup endpoint and firewall must also
be reachable from the client. The code is a short-lived bearer credential:
share it only with the intended computer. If it is lost, expires or is
consumed by a failed attempt, issue a new code.

The upstream `urbackupclientctl` set-settings interface temporarily includes
the client key in its child process arguments; this upstream limitation is
documented in the client README. Nexus does not log or print the key. A
client-reported connection does not establish backup completion, repository
health or restore capability.

## Build and package checks

- Web TypeScript/production build: passed. Client PolicyKit/package audit and
  Suite archive integrity/policy audit: passed. Python source compilation and
  both DEB SHA-256 checks: passed.
- Suite package SHA-256:
  `ac576ecd9d1ab99364d1d6e6388261df43a2853b8b5b71de16bc3af0224816ac`.
- Linux Client package SHA-256:
  `6a17386d0a1992fe12f6917f97f3236617ca7625ce4c5e379fc481b582131b22`.
- No feature tests are claimed by this note. No real VPN, disposable Linux desktop,
  UrBackup client, first backup or restore acceptance has been performed.
- No production or stable-release claim is made; B014 and backup/restore gates
  remain open.
