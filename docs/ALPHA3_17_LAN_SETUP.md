# Nexus alpha3-17 — first-run setup and direct LAN access

**Source candidate, not a validated Debian release.**

## First run

Install the Suite DEB and click **Nexus Setup** in the applications menu, or run
`sudo nexus-suite-setup` once on a headless Debian 13 host. This starts the local
Core/Recovery/Auth services and opts in to the setup controller. If a single
eligible private IPv4 address can be selected (prefer the default-route
interface), Nexus enables direct HTTPS management on that address, TCP/8768.
When multiple interfaces are ambiguous the local operator selects the IP.
No wildcard or public IP listener is configured. Normal package installation
alone does not start the LAN management listener or RDP.

Open `http://SERVER-IP/` from another device on the same subnet, or from a
trusted routed/VPN network that can reach the selected server address. It
redirects to a private HTTPS landing page with the Linux Client download and a
**Continue to the Nexus console** link. The HTTPS root URL opens the same page;
`/console/` opens the console directly:

    https://SERVER-IP:8768/
    https://SERVER-IP:8768/console/

Verify the printed LAN certificate SHA-256 fingerprint independently before
entering the private one-time setup code or password. The certificate is
self-signed with the chosen IP SAN; the local HTTPS certificate is separate.
The HTTPS peer filter accepts the selected subnet plus private IPv4 sources
(RFC1918 and the shared VPN range 100.64.0.0/10). The VPN must route to the
selected server address and the firewall must allow TCP/8768 from its source
range. This is not public Internet access. Do not forward TCP/8768 or TCP/3389
on a router; Nexus does not change firewall rules.
The local recovery console remains available at https://127.0.0.1:8768/console/.
SSH tunnelling is a fallback, not a requirement for normal private LAN access.

The launcher accepts `--local-only` to persist an opt-out, or `--lan IP` to
explicitly select another currently assigned eligible private IPv4 address.
The listener binds to one selected RFC1918 IPv4 address (/16 through /30), not
to a wildcard address. Routed clients are accepted only from RFC1918 or
100.64.0.0/10 source ranges; public source addresses, IPv6, ambiguous
interfaces and stale approvals remain blocked. Use a DHCP reservation to keep
the management address stable. An address change requires local reapproval
and a new IP-matching certificate; the local console remains available.

## Browser setup

After owner enrolment, **Server setup** in Glass provides:

- Server identity: apply a validated hostname using hostnamectl. Existing
  network IP and routes are not changed.
- Network review: show observed interfaces, addresses and default gateway.
  Save keep-current, DHCP-reservation or static-review preferences. Live
  DHCP/static IP, DNS and route changes are deferred until a reconnect and
  rollback mechanism has been validated.
- Optional services: install/enable/disable the managed Debian 13 RDP profile
  and install/enable/disable read-only Nexus SMART sampling. Optional desktop
  and SMART packages are Suggests, not mandatory dependencies.
- Storage review: choose a currently observed mount and minimum free space.
  Review the existing preflight warnings; no disks are formatted, mounted or
  approved for writes, and no SMB share or backup repository is created.
- Finish or resume: a root-owned journal stores completed reviews, the last
  job and the completion marker. Browser refresh/reconnect resumes the
  checklist. Interrupted jobs are marked interrupted, never automatically
  replayed. A failed package transaction can require manual recovery.

Host-changing requests require an authenticated owner, CSRF, same-origin POST,
explicit confirmation and re-entry of the owner password. The root controller
accepts only fixed actions through a Unix socket restricted to the running Auth
service process. It never receives the owner password, arbitrary shell commands,
URLs, package names or free-form service names. Package installation uses the
configured APT repositories, an explicit confirmation and --no-remove.

## Direct internal RDP

From Server setup -> Optional services, install Remote Desktop, then enable
it for an existing normal Debian login. Once enabled, connect directly to:

    SERVER-IP:3389

Use Windows Remote Desktop or another RDP client and choose Xorg. The user
logs in with their Debian password, not the Nexus owner password. Verify the
separately displayed RDP TLS fingerprint before signing in.

The managed xrdp service remains bound to loopback. An unprivileged, bounded
TCP relay binds only to the selected private IPv4 address on port 3389,
admits clients only from its selected subnet, checks the current management
policy and separate RDP enablement pin, and passes TLS through unchanged to
xrdp. On policy drift it closes its listener and sessions. The relay has no
user-selectable destination. xrdp retains TLS, restricted login group, root
login denial and disabled clipboard/drive redirection. The relay does not
replace a firewall, and xrdp sees relayed clients as loopback rather than
their original addresses. No WAN exposure is intended or supported.

RDP is disabled by default; install alone leaves xrdp masked. Existing
unmanaged xrdp is not adopted. An existing alpha3-16 loopback profile may
need to be disabled then enabled in Glass to opt in to the LAN relay and
generate the IP-matching certificate. In local-only mode RDP remains
loopback-only. Disable RDP in Glass to stop the relay and mask the managed
xrdp services. No users or files are deleted.

## Acceptance gates

- [ ] Full Python source tests, TypeScript/Vitest, reproducible DEB and APT
  install/upgrade on a disposable Debian 13 host.
- [ ] Initial setup launcher selects the actual private LAN, displays the
  verified TLS fingerprint and allows browser enrollment at the bare HTTPS
  port; no wildcard/IPv6/public listener; local-only and ambiguous fallback.
- [ ] Accept configured private/VPN routed sources; reject public sources and
  invalid Host/Origin access, missing session,
  viewer, wrong CSRF or incorrect owner reauthentication. Verify the actual
  systemd Unix socket peer credential boundary.
- [ ] Browser hostname change, network-review persistence, APT install
  interruption, journal recovery and reload/resume without replay.
- [ ] Actual xrdp/relay client login over LAN from Windows/Linux, TLS
  fingerprint, rejection from outside the subnet, nonmember/root denial,
  disable and reboot behavior, certificate rotation and address change.
- [ ] Storage/SMB hardware acceptance and restore gates remain outstanding.
  No production storage or RDP service has been activated by the build.
