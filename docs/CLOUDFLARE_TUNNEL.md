# Cloudflare Tunnel remote console

Nexus supports an optional browser-based remote console through a Cloudflare Tunnel. This is for users who do not want a VPN client on each remote device. Existing Nexus owner authentication stays enabled.

## Before enabling the Nexus origin

1. In Cloudflare Zero Trust, create a **Self-hosted** Access application for the hostname you plan to use. Add a restrictive allow policy for your own account and require MFA where available. Create this policy before publishing the public hostname.
2. Create a named Tunnel and install its connector on the Nexus server with the command Cloudflare provides. Keep the connector token in the service configuration on the server. Do not enter it in Nexus or share it in support requests.
3. Add the public hostname route to the Tunnel. Use service `http://127.0.0.1:8769` and set **HTTP Host Header** to `127.0.0.1:8769`. Enable Cloudflare Access JWT validation / **Protect with Access** for the route.
4. In Nexus Console → Setup → Remote access, enter the same public hostname, confirm the Access policy and save it. Nexus requires the hostname to be a lowercase DNS name without a scheme or path.
5. From an external network, open the hostname, complete Cloudflare Access sign-in, then sign in to Nexus.

## Security boundaries

- Nexus binds port `8769` to `127.0.0.1` only and starts that listener only when the owner has configured a hostname. It accepts the matching HTTPS browser Origin and the exact loopback Host Header expected from the Tunnel.
- The local tunnel-to-Nexus hop uses HTTP on loopback. Do not route the public hostname to this port from a LAN interface, host network, or another container without a separately reviewed design.
- Nexus cannot inspect or prove Cloudflare's Access application, policy, tunnel route, public DNS, connector token, or live tunnel connection. UI status is operator-confirmed, not verified.
- The local `cloudflared.service` observation does not prove that the public route is working. A connector may also be run by another service manager and then appear as unavailable here.
- Disabling the Nexus origin removes the local listener after the Auth service restarts. Remove the public hostname route in Cloudflare first. Nexus does not delete the Cloudflare Tunnel, Access application or connector.
- No inbound router port, UPnP rule, or VPN interface is configured by Nexus.
