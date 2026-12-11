## B007 integration update (source, installed-VM QA pending)

The B007 Glass Console is now a **separate compiled** `nexus-web` Debian package, served only from this gateway's HTTPS origin at `/console/`. B007-compatible `nexus-auth_0.1.0-2_all.deb` adds a strict whitelist for compiled `index.html` and `assets/*.js|css` only; it does **not** relax protected API session controls, expose the root Helper, or add a LAN listener. Account database, certificate and original first-owner console setup are unchanged. The UI is not bundled into Auth; missing `nexus-web` yields 404 without displaying files from the host. B007 source: [web/nexus-web](../../web/nexus-web/README.md). GitHub build and Debian VM validation remain required.

# Nexus Auth - B006 local-first HTTPS and owner login (pre-alpha)

**Scope:** installed, modular Debian 13.8 package for owner enrolment, local HTTPS, password sessions, CSRF protection and owner/viewer roles. **Not:** public remote administration, privileged filesystem changes, public LAN Glass Console frontend, permission broker for B005, production identity provider or full ISO-installed VM acceptance.

Nexus Auth is **a separate unprivileged HTTPS authentication gateway** on `https://127.0.0.1:8768`. This deliberately leaves the existing **B004 Core** read-only on `127.0.0.1:8767`, and **B005 Helper** root-only on its private AF_UNIX socket. B006 never contacts the privileged helper and will not launch, mount, format, change DHCP, or modify backup files. B007 will connect the actual Glass interface to this gateway. The package does not automatically start or enable the service.

## Build on Ubuntu 26.04 / Debian 13

From the Nexus checkout:

```bash
python3 -m unittest discover -s services/nexus-auth/tests -v
mkdir -p out/nexus-auth
./services/nexus-auth/packaging/build-deb.sh out/nexus-auth
python3 installer/qa/package_audit.py out/nexus-auth/nexus-auth_0.1.0-1_all.deb
```

Install the DEB on a **disposable Debian 13 VM**, not a production NAS:

```bash
sudo apt install ./nexus-auth_0.1.0-1_all.deb
sudo systemctl enable --now nexus-auth
sudo systemctl status nexus-auth --no-pager
sudo nexus-auth-setup
```

The root-only `nexus-auth-setup` program reads the short-lived bootstrap token from systemd's private state directory, verifies TLS using the locally generated certificate, and prompts for a unique **owner username and password (minimum 14 characters)** without echoing the password. There is **no permanent default password** and no username is created automatically.

The bootstrap token expires **15 minutes** after generation. If it expires before the first owner is created, restart `nexus-auth` from the **local server console** to generate a new token, then rerun `sudo nexus-auth-setup`. Tokens are private state, never embedded in the DEB or returned by the public API. The token file is removed after successful enrolment.

The service generates a **self-signed, localhost-only TLS certificate** (`localhost`, `127.0.0.1`, 365-day initial lifetime) on first startup, stores its private key mode 0600, and fails if the identity files are partially missing or unsafe. This is *not* a publicly trusted or automatically renewed certificate. Check the fingerprint locally before trusting it in a browser:

```bash
sudo openssl x509 -in /var/lib/nexus-auth/https.crt -noout -fingerprint -sha256
```

For browser access on a separate computer, prefer an **SSH tunnel** instead of changing the listen address:

```bash
ssh -L 8768:127.0.0.1:8768 user@nexus-server
```

Then browse `https://localhost:8768/api/v1/auth/status`. This endpoint returns JSON, **not a login page**: the Glass login screen is B007. A self-signed certificate requires explicitly verifying the fingerprint or installing a trusted local certificate. Do not use `curl -k` with a password or bootstrap secret; prefer `--cacert` and the current local certificate. There are no WAN listeners or UPnP rules.

## API routes

| Route | Access | Meaning |
|---|---|---|
| `GET /healthz`, `/readyz` | Local HTTPS | Service readiness; no owner secrets |
| `GET /api/v1/auth/status` | Local HTTPS | Setup-required flag only; never returns bootstrap token |
| `POST /api/v1/auth/enroll` | One-time root-readable bootstrap token | Create first owner and secure session; cannot be repeated |
| `POST /api/v1/auth/login` | Username/password | Returns host-only Secure, HttpOnly, SameSite=Strict session cookie |
| `GET /api/v1/auth/me` | Session cookie | Username/role, CSRF token and session expiration |
| `POST /api/v1/auth/logout` | Session + CSRF header | Revoke cookie immediately |
| `POST /api/v1/auth/password` | Session + CSRF header + old password | Change password and revoke all sessions |
| `GET /api/v1/private/capabilities` | Owner or viewer session | Fixed loopback read-only Core capability data; 503 if unavailable |
| `GET /api/v1/admin/users` | Owner only | Usernames and role labels only |
| `POST /api/v1/admin/users` | Owner + CSRF | Create a **viewer** (not another owner) |
| `POST /api/v1/admin/users/NAME/revoke` | Owner + CSRF | Delete viewer and revoke its sessions |
| `GET /api/v1/admin/audit` | Owner only | Recent local auth/account events; **not immutable** |

All JSON POSTs require `Content-Type: application/json` and strict body/key validation. Session cookies are stored by SHA-256 digest in SQLite; passwords use per-user random salts and PBKDF2-HMAC-SHA256 with 600,000 rounds. Failed logins are rate-limited per username/peer and sessions expire after **8 hours**. Writes require an explicit CSRF header matching the session's token. Cross-origin requests and non-local Host headers are rejected; CORS is not enabled. No arbitrary methods, remote URLs or system commands exist in the gateway.

The built-in roles are **owner** (view capabilities, manage viewer accounts and local account history) and **viewer** (own session and read-only capability data). No general-purpose operators, multiple owners or privileged user actions are exposed. Password recovery and multi-factor login are not yet implemented. Authentication logs contain event types and usernames only, not passwords or tokens; they are an ordinary local SQLite log, not a tamper-proof/WORM audit. B005's root audit remains separate.

## Safety and known limitations

- B004 Core remains a **separate local read-only port**; B006 doesn't make that old public-loopback endpoint authenticated, and it must not be exposed to LAN or other users using a generic proxy.
- The **privileged Helper is not callable** from this HTTPS API, even by an owner. B005 permission broker is explicitly out of scope pending a separate threat review.
- Current B006 enrolment uses a **console CLI**, not an HTML form or desktop user experience; B007 will implement the connected browser UI.
- TLS trust is **local self-signed**; certificate renewal, configurable FQDN, LAN access and fully secured remote management remain pending future builds.
- SQLite accounts/sessions live in the private `StateDirectory=nexus-auth`; package removal or purge must not silently erase private credentials or settings.
- Initial unit/package/HTTPS tests do not validate actual Debian 13 GNOME/headless install/reboot, DynamicUser filesystem mapping, full package upgrade or browser behaviour. [B006 QA checklist](../../docs/B006_QA.md).

**Trust boundary:** locally authenticated and role-restricted API; **not** a remotely deployable production admin gateway. [Build plan](../../docs/BUILD_BY_BUILD.md) | [B006 issue #5](https://github.com/edworthy/nexus/issues/5).

## B008 authenticated telemetry and redacted support report (source built)

Auth 0.1.0-3 adds exact allowlisted upstream reads for Core `/api/v1/metrics` and `/api/v1/diagnostics`, available on HTTPS `/api/v1/private/metrics` (owner/viewer) and `/api/v1/private/diagnostics` (**owner-only**). The upstream is always `127.0.0.1:8767`, no client-selected target, and Core's response must declare real Linux samples and a safe redacted report contract. Unavailable Core returns HTTP 503. **Auth does not expose B005's root helper or any write routes.** Existing owner accounts and private certificates are preserved on package upgrade; installed Debian VM validation remains pending. See [B008 QA](../../docs/B008_QA.md).

## B009 protected network reads (pre-alpha)

`nexus-auth_0.1.0-4_all.deb` adds **read-only** GET routes `/api/v1/private/network/live`, `/api/v1/private/network/history/24h`, and `/api/v1/private/network/history/7d` for authenticated owner/viewer sessions. Each maps to one **fixed Core localhost URL**, with a strict kernel-counter/scope contract; unknown paths and query strings are refused. No HTTP writes, root Helper link, gateway capture or WAN listener. [B009 QA](../../docs/B009_QA.md).

## Alpha3-16 guided browser setup

The root-only interactive command sudo nexus-auth-setup --browser waits for certificate-verified HTTPS readiness, prints the local URL and SHA-256 fingerprint, and shows a private one-time setup code only if no owner exists. It does not put the code in a URL or return it via a public API. Enter the code and owner credentials in Glass over verified loopback HTTPS (local browser or a trusted SSH tunnel). An expired unclaimed code can be renewed by rerunning the command. Existing owners are not reset; terminal enrolment remains available. Auth bind address, session and CSRF policy, and privileged-operation boundary are unchanged.

## alpha3-17 private LAN management

The Suite first-run launcher defaults to the unambiguous assigned private IPv4 address, with a distinct certificate and Host / Origin checks on HTTPS TCP/8768. The listener binds to that one address. Requests are accepted from its selected subnet and trusted private routed/VPN IPv4 sources (RFC1918 plus 100.64.0.0/10); public source addresses remain blocked. HTTP `/` redirects to an HTTPS landing page for the bundled Linux Client, with a separate link to `/console/`; the client package and checksum are downloadable to approved private-network peers without a console session. VPN routing and firewall rules must still permit the connection. The loopback recovery listener remains. Owner-only setup actions additionally require CSRF, explicit confirmation and password reauthentication for host changes; the fixed Unix-socket broker is opt-in and package-owned. No passwords are forwarded to it. See ../../docs/ALPHA3_17_LAN_SETUP.md. Live security and client acceptance pending.
