# Alpha3-18: direct LAN access, certificate trust and GNOME Remote Desktop

Source candidate. No automatic production service activation.

## LAN navigation

After the existing one-time Nexus Setup launcher has selected a private IPv4
address, HTTP GET/HEAD navigation at http://SERVER-IP/ redirects to
https://SERVER-IP:8768/console/. The HTTP service serves no credentials, cookies,
application assets or API. Host and peer checks restrict the redirect to the
selected interface/subnet; the fixed HTTPS target is never supplied by the
client. Query strings on root and console navigation are discarded. HTTPS API
and static asset routes continue to reject query strings. A port 80 conflict
does not prevent the separate HTTPS service from operating. Inspect
systemctl status nexus-http-redirect and ss -lntp locally. No firewall changes.

## HTTPS certificate trust

Nexus generates a local self-signed certificate with the selected LAN IPv4
address in its subject alternative name. Browsers will warn until that specific
certificate is trusted. Verify the SHA-256 fingerprint from a trusted local
server console before trusting it on a client. For example, on the server:

    sudo openssl x509 -in /var/lib/nexus-auth/lan-192.168.100.161/https.crt -noout -fingerprint -sha256 -ext subjectAltName
    sudo cat /var/lib/nexus-auth/lan-192.168.100.161/https.crt > ~/nexus-lan.crt

Substitute the actual IP address. Transfer only the public .crt over a trusted
channel. Never transfer https.key or the Auth state directory. On a Linux
Chromium client, use the browser certificate manager or NSS certutil with
peer-only trust P,, after verifying the transferred certificate fingerprint.
Recent Chromium uses ~/.local/share/pki/nssdb unless an existing ~/.pki/nssdb
is retained. A self-signed server certificate should not be installed as a
general certificate authority. Restart the browser and revisit the HTTPS URL.
Certificate expiry, IP changes or identity changes require re-verification.
No client trust store is modified by Nexus.

## GNOME hosts

On Debian 13 with GNOME/Wayland, GNOME Remote Desktop is the appropriate
native provider. It can share the existing desktop or offer GDM remote login.
The managed xrdp profile instead starts a separate Xorg/XFCE session. A local
GNOME login and an xrdp session for the same user can conflict through the
user's shared D-Bus and display environment. Do not disable Wayland globally.
Do not edit the managed session script, as the xrdp policy verifies its hash.

To switch manually from a trusted local console, disconnect RDP and run:

    sudo nexus-rdp disable --confirm 'DISABLE NEXUS RDP'
    sudo apt install gnome-remote-desktop

In GNOME Settings > System > Remote Desktop, choose Desktop Sharing for the
existing session or Remote Login for login without a local desktop session.
Review its credentials, port and TLS fingerprint; the two GNOME modes may
use different ports. Verify the listener and restrict access to the trusted
LAN with the existing host firewall. Native GNOME remote desktop is not
restricted by the Nexus xrdp relay, and is not yet controlled by Glass.
Do not run both providers on TCP/3389. Nexus does not enable GNOME RDP or
change its credentials automatically.

## Release acceptance still required

- Build under restrictive and permissive umasks; audit archive directory modes.
- Test HTTP redirect, HTTPS login and API query rejection on real Debian LAN.
- Test unavailable port 80, off-subnet peers and changed LAN policy.
- Check previous enabled Auth state is restored on upgrade.
- Verify public certificate trust on client, including expiry and IP mismatch.
- Test native GNOME Remote Login and a separate xrdp session without conflict.
- No production SMB activation or changes to existing managed RDP session hashes.
