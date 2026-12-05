# Nexus Classic Glass — B007 connected console (pre-alpha)

The first real React 19 + TypeScript version of the WHS-inspired Nexus Glass Console. It **does not import the standalone prototype's sample data**. All capability statuses come from the B006 Auth gateway's authenticated `/api/v1/private/capabilities` route, which in turn calls the fixed local Core B004 endpoint. This is an **opt-in, localhost-only** UI, not a remotely accessible home server yet.

## What's working

- Interactive responsive Classic Glass layout with narrow/mobile navigation, light/dark theme, keyboard focus and skip-to-content link.
- HTTPS login over the same origin as the B006 Auth service; no JavaScript access to its HttpOnly session cookie, and login failure/throttle states.
- Guided three-step first-run browser wizard using the existing HTTPS enrollment API and a private, root-issued, short-lived code. No token in URL, local storage or public API; owner account password and confirmation; optional RDP guide; no browser root actions.
- Shows actual module capability reports: Core ready-local-API, Recovery *detected but unverified*, backup/storage/apps/VM/flow adapters *not integrated* (unless a real backend says otherwise).
- Owner-only viewer account creation, revocation with confirmation, locally recorded account activity and password changes with CSRF tokens. Viewers can inspect status, but cannot manage other accounts.
- 30-second revalidation, explicit unknown/unavailable fallback, data age and safe sign-out.
- The storage/Guardian, backup, recovery, networking, app and VM pages describe the roadmap; they do **not** claim real backup history, verified file copies, disk actions or LAN traffic sources.

## Builds on Ubuntu 26.04 / Debian 13

Node.js **22**, npm and Python 3 are needed for building. The frontend is compiled by Vite; the installed server does not need Node.js, React tooling or an outbound network connection.

```bash
cd web/nexus-web
npm ci --no-audit --no-fund
npm run typecheck
npm test
npm run build
cd ../..

python3 -m unittest discover -s services/nexus-auth/tests -v
python3 -m unittest discover -s web/nexus-web/tests -p 'test_*.py' -v
mkdir -p out/nexus-web
services/nexus-auth/packaging/build-deb.sh out/nexus-web
web/nexus-web/packaging/build-deb.sh out/nexus-web
python3 installer/qa/package_audit.py out/nexus-web/*.deb
```

**Package ordering:** install or upgrade the B007-compatible `nexus-auth_0.1.0-2_all.deb`, then install `nexus-web_0.1.0-1_all.deb`. Auth serves the compiled assets from `/usr/share/nexus-web` with a strict allowlist, CSP, no source maps and no external scripts. The web DEB has **no daemon, root helper access, maintainer scripts or client secrets**. The updated Auth DEB remains disabled until an operator explicitly starts it.

On a *disposable Debian 13 VM*:

```bash
sudo apt install ./nexus-auth_0.1.0-2_all.deb ./nexus-web_0.1.0-1_all.deb
sudo systemctl enable --now nexus-auth
sudo nexus-auth-setup   # once; console-only owner creation
```

Open `https://localhost:8768/console/` **on the server itself**, or use an SSH local tunnel to the server. The certificate is self-signed and issued only for `localhost`/`127.0.0.1`, so do not bypass browser certificate errors casually: verify/trust its fingerprint locally first. No LAN/WAN service or DNS name has been configured by this build.

For UI development only, Vite serves at `http://127.0.0.1:5173/console/`; its dev proxy targets the server's local HTTPS API with certificate validation disabled **only within the development proxy**. The installed production UI never uses this proxy.

## Verification limits

- The Auth/HTTP route security tests run locally. GitHub Actions builds and tests React/TypeScript + DEBs and uploads the artifacts.
- Complete packaged Debian GNOME/headless VM install/reboot/browser checks are **not** yet proven. The B001–B006 acceptance gates remain open.
- The **full transitive `package-lock.json` from the passing CI build is committed**; `npm ci` installs the exact locked dependency graph. A formal dependency SBOM, vulnerability and third-party license audit remain release gates.
- No CORS, unprotected Core proxy, unauthenticated module data, root-helper broker, disk management, or simulated live performance metrics.

[QA checklist](../../docs/B007_QA.md) · [Build plan](../../docs/BUILD_BY_BUILD.md) · [UI issue #4](https://github.com/edworthy/nexus/issues/4) · [B006 Auth](../../services/nexus-auth/README.md)

## B008 host telemetry dashboard (source built; browser QA pending)

The Overview page now fetches `private/metrics` in the same authenticated HTTPS session as module status. It displays actual CPU delta percentage (initial sample displays **Sampling…**), `/proc` RAM and uptime, root-filesystem usage, OS/kernel, Nexus service states, and temperature sensors when Linux exposes them. An unavailable metric never becomes `0` or a healthy badge. The network traffic visualization and Guardian protections remain **planned** and separate.

Owners can download a redacted JSON support report from the fixed `private/diagnostics` route; viewers cannot. No passwords, user names, IP/MAC, serials, logs or sensor identifiers are included in the report. App assets still have no root backend, remote listener, third-party tracker or privileged API. See [B008 QA](../../docs/B008_QA.md). Run `npm ci`, `npm run typecheck`, `npm test`, `npm run build` before building the updated Debian `nexus-web_0.1.0-2_all.deb`.

## B009 physical host network traffic and history

`nexus-web_0.1.0-3_all.deb` adds actual host RX/TX rates to the server overview and a `Network insights` page with 24h/7d history charts and per-interface physical/bridge/VLAN/virtual rates. It uses only authenticated same-origin `nexus-auth` GET routes, and never loads fabricated traffic fixtures in production.

Physical totals count only physical/wireless NICs; virtual overlay interfaces remain independently shown. Graphs reflect observed bytes; an unobserved interval is blank and an unavailable Core API does not show zero Mb/s. **Web traffic, per-client sources/destinations and URL analysis are not supported by host counters**; B036 will consider an opt-in, privacy-aware router flow exporter. [QA](../../docs/B009_QA.md).


Alpha3-16: run sudo nexus-suite-setup on the server or click Nexus Setup on the desktop. Verify the printed TLS fingerprint, open the local HTTPS console (SSH tunnel for headless), create the owner using the setup code, and finish into Glass. Remote Desktop guidance is optional and also available to owners in My account. RDP installation and enablement require explicit local root commands; no browser service-control endpoint exists.
