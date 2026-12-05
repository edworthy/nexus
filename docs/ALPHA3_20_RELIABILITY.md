# Alpha3-20 — Management access reliability

Source candidate; live installation/reboot acceptance is required.

## Incident reproduced

On Debian 13 with alpha3-19 the clock had reverted to 13 April 2026 and
the RTC to January 2020. No NTP provider was installed. Auth retained its
loopback listener but rejected LAN TLS, and the enabled xrdp relay failed
OpenSSL verification. Correcting time, installing systemd-timesyncd,
refreshing timedated/timesyncd, and restarting the services restored
TCP/80, 8768 and 3389 on the previously selected LAN. util-linux-extra
provided hwclock. This did not require rotating the existing certificates.

## Package and boot behaviour

- Suite Depends includes systemd-timesyncd | time-daemon, util-linux-extra
  and ca-certificates. Existing alternative time-daemon providers are
  supported; the installer does not replace or enable a deliberately
  disabled provider. Avahi and libnss-mdns are recommendations.
- Fresh Suite installs on a running systemd host initialise HTTPS and the
  owner setup socket. The noninteractive --auto-default selector preserves
  an existing LAN/local-only policy, and chooses an unambiguous eligible
  RFC1918 IPv4 interface (default route preferred). If no eligible
  unambiguous interface is present, or the policy changed, use loopback and
  explicitly select the interface later. Images/chroots do not select a
  LAN address at package configuration time. Owner enrollment still needs
  the one-time code printed in a trusted local terminal.
- Upgrades restore previously enabled Auth/setup services and the recovery
  timer; package failures emit warnings rather than silently disappear.
  No RDP provider is enabled, switched, or reconfigured automatically.
  No storage, SMB, backup or SMART activation is part of this release.
- Services order after time-set.target without blocking boot indefinitely
  on remote NTP. The timer and bounded retry intervals allow later recovery
  if time or networking was unavailable at boot. NTP synchronization is
  observed, not assumed. A clock older than the release epoch (2026-12-02 UTC)
  is too implausible to mint new identities. Existing certs undergo full
  date, IP/name and trust verification; not-yet-valid/expired/mismatched
  certificates are distinguished. No automatic trust bypass or renewal.
- Recovery only requests starts/restarts for previously enabled managed
  services with a matching saved LAN/RDP pin, valid existing certificates
  (or a completely absent Auth identity eligible for creation), observed
  missing listeners, and plausible time. Healthy RDP sessions are not
  restarted. Native GNOME retains its own existing systemd/guard lifecycle;
  the doctor does not switch to it or start an unmanaged native server.
  If needed, recovery may briefly restart loopback-only Auth. It never
  rewrites DHCP/network settings, firewall rules, credentials or keys.
  Keep the local console available.

## Diagnostic commands

    sudo nexus-doctor
    sudo nexus-doctor --dns
    sudo nexus-doctor recover --confirm 'RECOVER ENABLED NEXUS'

Status reports actual clock/RTC and NTP availability/sync, unit state,
selected LAN and optional server-side name resolution, TCP listeners, and
public certificate dates/fingerprints. It is read-only by default.
Recovery reports requested systemd actions, not a verified remote login.
The timer runs about once a minute after boot; disable it explicitly to
opt out (sudo systemctl disable --now nexus-lan-recovery.timer). A healthy
or disabled service is left alone. A service deliberately stopped but
still enabled may be recovered; disable it if you intend it to stay off.
Use systemctl/journalctl to inspect requested actions and actual readiness.
No RTC writes or manual clock changes are issued by the doctor or the
installer. If RTC repeatedly resets, investigate hardware/firmware.

Glass: Server setup > System health shows the observed data and local
recovery commands. Read-only observations may be unavailable if system
services are unresponsive. TCP listener and server-side DNS observation do
not independently establish client reachability, browser trust or login.

## Acceptance gates

- Full Python/TypeScript suites, reproducible DEB, and Debian 13 APT test.
- Fresh installation with working, absent, ambiguous, late and changed
  network; local-only and masked preferences must survive upgrades.
- Reboot with wrong RTC; test NTP unavailable, delayed and then restored.
  Verify the same certificate fingerprints and recovered listeners; test
  future-dated/expired/malformed identity refusal without rotation.
- Upgrade with configured owner and enabled xrdp relay; confirm no provider
  switch, no account/key replacement, no unnecessary xrdp restart, and
  successful remote client login before/after reboot.
- Test native GNOME separately, including firewall guard, TLS, actual GDM
  login; full installed native backend acceptance from alpha3-19 remains
  pending.
- Test existing chrony/alternative time-daemon, offline operation, service
  mask/disable, package removal, and container/chroot policy-rc.d.
- Verify System Health UI and listener/DNS observations, stale/failed probe
  handling and no secret material in diagnostics. B011 hardware acceptance
  still open; B012 not started.

Executed local source tests: 7 real disposable OpenSSL/clock and noninteractive
LAN tests, 10 pure recovery-planning tests, all passed. Source and fixtures
matched exact committed Git blobs:
- LAN 38f387699019a5da44b548d1a2a1ffdd90cf0366
- doctor 8042b13113ffbb1d4feea7b979e8b46f45b990cf
- TLS fixture b1fc04f8a87e1ec7f539cc0ae99156520d6f8ffd
- recovery fixture 04191a8330fd0988aef6c3daf0e39772d20f6e67

Local full checkout blocked by GitHub DNS. These tests did not execute
real systemd, alter the system clock, activate RDP or modify installed
Nexus, and do not constitute a built DEB or installed-system acceptance.
