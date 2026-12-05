# Alpha3-19: hostnames and native GNOME Remote Login (source candidate)

## Connect by name

After the Nexus setup launcher has selected the private IPv4 LAN, the HTTP
redirect and HTTPS gateway recognise the actual short hostname and its .local
alias. For a server named nexus:

- http://nexus/ -> https://nexus:8768/console/
- http://nexus.local/ -> https://nexus.local:8768/console/
- https://SERVER-IP:8768/console/ remains the recovery URL.
- RDP clients can use nexus.local:3389 if name resolution works and a provider
  has been enabled.

The Suite recommends avahi-daemon for mDNS advertisement; installations using
--no-install-recommends may need to install it explicitly. A compatible client
resolver and same local link are required for .local. The bare hostname
requires local DNS/search-domain or other client-side resolution. Nexus does
not change the router, DHCP or DNS configuration. If the name is in use or
Avahi renames an advertisement, resolve the naming conflict instead of
allowlisting arbitrary names. The LAN listeners remain IPv4-only and restricted
to the approved private subnet. IPv6-only or routed mDNS clients are not
guaranteed to work. Check from the client:

    getent ahostsv4 nexus
    getent ahostsv4 nexus.local

If necessary, install avahi-daemon on the Debian host, and check that its
service is active. For short-name DNS, reserve the server IP and hostname in
the router/local DNS server. Never point a public DNS name at this management
listener.

## TLS identity

The existing IP certificate is not replaced. The HTTPS gateway selects a
separate self-signed certificate via SNI for the two exact hostname aliases;
its SAN contains both names and the selected IPv4 address. The setup command
verifies a live hostname handshake against the generated certificate and prints
its separate fingerprint. Verify and trust the public hostname certificate
on the client (not the private key). Example for the test server:

    sudo openssl x509 -in /var/lib/nexus-auth/lan-192.168.100.161-nexus/https.crt -noout -fingerprint -sha256 -ext subjectAltName
    sudo cat /var/lib/nexus-auth/lan-192.168.100.161-nexus/https.crt > ~/nexus-name.crt

This does not grant browser trust automatically. The IP and hostname
certificates are distinct; trust the one actually presented, after verifying
its fingerprint through a trusted local channel. The hostname certificate
does not change the RDP certificate. A hostname change via Glass briefly
restarts Auth/redirect to rebuild the allowlist and may require reconnecting
through the IP and trusting the new hostname certificate.

## GNOME on Debian 13

Glass detects an existing GNOME/GDM host and recommends native GNOME Remote
Login for Wayland rather than installing XFCE as its default. The alternative
xrdp/Xorg profile remains available. No desktop environment is automatically
changed, no global Wayland setting is modified and no active external RDP
service is adopted. Retain local access during provider changes.

In Server setup -> Optional services:

1. Disconnect the existing remote session and disable managed xrdp if active.
2. Install GNOME Remote Desktop if it is absent. Installation masks the
   system service first and uses APT with --no-remove.
3. With native Remote Login and Desktop Sharing disabled, choose Prepare
   native LAN access. This requires an existing nftables installation and
   explicit owner confirmation. It creates only the Nexus-owned
   inet/nexus_gnome_rdp table for TCP/UDP 3389 and a systemd startup guard.
   The table permits TCP/3389 from the selected IPv4 LAN/interface and
   loopback, drops other incoming TCP/3389 and all UDP/3389; other firewall
   tables and policies are not rewritten. It does not override an existing
   firewall that blocks LAN traffic.
4. Configure gateway credentials and TLS identity in native GNOME settings
   locally. Native GNOME owns these credentials; Nexus never collects or
   stores them. If the installed Settings version requires activation to
   configure credentials, use its native setup after preparation and review
   the guard status. Do not enable Desktop Sharing. The native TLS identity
   and gateway credentials must already exist for Glass's Enable control.
   Fully browser-based credential creation is deferred pending actual
   Debian 13 verification of the native credential interface.
5. Enable managed Remote Login when the observed port is 3389 and the
   credentials, TLS identity and guard are verified. Connect from a client
   using the GNOME gateway credentials, then the Debian user login at GDM.
   Verify the RDP TLS fingerprint independently. The service is not a
   guarantee of a working client login.
6. Disable through Glass when no longer required. This stops the managed
   GNOME system service, retaining credentials and the scoped guard for
   later re-enable. The guard is checked periodically, not a guarantee
   against all concurrent firewall or network changes. The native profile
   cannot be automatically switched back to xrdp; local review and cleanup
   of the dedicated guard/drop-in are required. Removing the Suite stops
   managed Remote Login and its timer but preserves the policy and firewall
   state for review. A retained startup drop-in refuses startup if its
   Nexus helper is unavailable; local administration is required.

If GNOME Remote Login is already active externally, Glass reports it as
unmanaged. Disable it through native settings before preparing the profile.
Do not disable the only working remote connection without local access.
Use the IP fallback if the hostname or RDP certificate does not match.
The native provider does not depend on the xrdp relay and may use wildcard
sockets; the explicit scoped firewall and systemd restrictions are essential.
No router port forwarding is supported.

## Acceptance gates

- [ ] Full Python, TypeScript/Vitest and reproducible Suite DEB build.
- [ ] Fresh installation/upgrade on Debian 13 GNOME; verify mDNS with Linux
  and Windows clients, bare hostname via local DNS, collision behavior,
  and IP/name HTTP redirects.
- [ ] Verify actual HTTPS SNI certificate selection, SAN, browser trust,
  exact Host/Origin rejection, existing IP trust preservation and rename.
- [ ] Confirm native APT mask lifecycle, nft rule syntax/effect, startup
  ordering, firewall reload/reboot, existing rule compatibility, shutdown,
  and provider conflicts on a disposable host.
- [ ] Verify native GNOME credentials/TLS setup and real Wayland/GDM client
  login after reboot. Test off-subnet and IPv6 refusal, disabled state,
  failure/recovery, native settings interoperability and retained guard.
- [ ] Existing SMB hardware/restore acceptance remains open. No storage
  or production service activation is part of this build.

Executed source evidence: 7/7 isolated hostname/redirect tests passed on exact
Git blob matches. The native guard fixtures are committed but not executed.
The full checkout is unavailable in the local sandbox due to GitHub DNS.
