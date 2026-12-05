> **Updated in alpha3-17:** See [default LAN access and browser setup](ALPHA3_17_LAN_SETUP.md). This page describes the older alpha3-16 behavior.

# Nexus alpha3-16 — guided first run and optional Debian 13 RDP

**Source candidate, not an installed or validated release.** No automatic RDP, SSH, SMB, disk or firewall changes are performed by normal Suite installation.

## Desktop setup

Install the audited Suite DEB on a disposable Debian 13 host. Click **Nexus Setup** in the applications menu as a normal desktop user with sudo rights. Approve the fixed local setup command; the browser opens as the normal user. Keep the private terminal open to read the one-time setup code and the TLS certificate fingerprint. Verify that fingerprint before accepting the locally generated self-signed HTTPS certificate.

The browser guides you through secure connection, owner username/password (minimum 14 characters, with confirmation), and optional RDP instructions before opening Glass. The short-lived code is not in the browser URL, local storage, public API or application logs; treat the root terminal as sensitive. Existing owners are never reset.

## Headless setup

From the server console or an existing trusted interactive SSH session:

    sudo nexus-suite-setup

If sudo is unavailable, a local root operator can run nexus-suite-setup directly. This explicitly starts the local Nexus Core, Recovery and Auth services and waits for certificate-verified HTTPS. It prints the setup code, certificate fingerprint, local URL and SSH tunnel instructions. From your own computer, with the existing trusted SSH account and server address substituted:

    ssh -N -L 127.0.0.1:8768:127.0.0.1:8768 user@server

Open https://127.0.0.1:8768/console/ locally on your client. Verify the fingerprint shown on the server before entering the setup code. If the code expires, rerun setup on the server. The original terminal enrolment remains available:

    sudo nexus-suite-setup --terminal

If SSH is not already securely configured, use the server's local console; Nexus does not install SSH or create a remote login. Custom Auth ports are printed by the command; the desktop launcher uses the default port.

## Optional Remote Desktop

Purely headless servers can skip RDP completely. The Suite package lists xrdp, xorgxrdp, xfce4, dbus-x11 and xfonts-base as optional Suggests. Do not install all suggested packages just to set up the Suite. Use the dedicated profile so that the service masks precede APT:

    sudo apt update
    sudo nexus-rdp install --confirm 'INSTALL NEXUS RDP'

Review the APT transaction. The controller refuses existing unmanaged xrdp, preexisting access groups and partial prior attempts; it does not silently adopt or overwrite unrelated RDP configuration. Masked services must remain inactive through the installation. A failure leaves the profile masked for manual review; the originals, where created, are kept in /var/lib/nexus-rdp.

Select an existing non-root, normal Debian account with a usable password. Nexus does not create its password or use the web owner credential for Linux login. Replace USER with that account:

    sudo nexus-rdp enable --user USER --confirm 'ENABLE NEXUS RDP'

The candidate restricts TCP/3389 to IPv4 loopback, sets TLS 1.2/1.3, denies root, uses a single explicitly authorised group member, offers a separate XFCE/Xorg session, disables clipboard/drive redirection, and checks the stored configuration digest and listener on service startup. A separate RDP certificate fingerprint is printed by enable. Verify the fingerprint in your client before signing in. From the client:

    ssh -N -L 127.0.0.1:3389:127.0.0.1:3389 user@server

Connect Windows Remote Desktop or a Linux/macOS RDP client to 127.0.0.1:3389, select Xorg, and use the authorised Debian account. Direct LAN/WAN RDP and direct LAN browser management are intentionally not implemented in this candidate. No browser endpoint runs privileged commands; the first-run wizard and owner account page show optional operator steps.

    sudo nexus-rdp status
    sudo nexus-rdp disable --confirm 'DISABLE NEXUS RDP'

Status is observation only, not a successful login guarantee. Disable stops/masks the managed services without deleting users, certificates or files. Suite removal attempts to disable the managed profile; routine Suite upgrades do not deliberately disconnect active RDP. If package configuration, the TLS material or the session script changes, review manually before starting again. Certificate renewal and recovery of interrupted installations need a later reviewed workflow.

## Acceptance gates (not completed by mocks)

- [ ] Full Python suites, Glass TypeScript/Vitest/build and reproducible single DEB.
- [ ] Fresh Debian 13 install and upgrade; no xrdp package/listener, new owner, SSH listener, SMB or RDP state created by normal installation.
- [ ] Desktop launcher opens browser as normal user, setup handles readiness/expiration/retry, correct code creates exactly one owner, invalid code/password/certificate refused.
- [ ] Existing owner setup leaves credentials/session state intact; headless SSH tunnel permits verified enrollment without LAN HTTPS listener.
- [ ] Disposable Debian 13 RDP profile APT installation: masks remain in force throughout, no TCP/3389 or display manager unexpectedly starts, existing xrdp and failed APT transactions handled.
- [ ] Successful XFCE/Xorg RDP sign-in using Windows and Linux clients, verify TLS fingerprint, separate credentials, root and nonmember denied, clipboard/drive restrictions.
- [ ] Reboot, listener conflicts, unit failure, config drift, package upgrade and explicit disable/removal fail closed; no public listener or firewall changes.
- [ ] Existing B011 disk/SMB hardware and backup/restore gates remain open; B012 not started.

Executed source evidence: 11 isolated Python bootstrap/RDP regression tests passed against byte-matched committed module and fixture files. Real package, frontend and client tests remain pending. No DEB has been built or published.
