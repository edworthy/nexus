# Alpha3-80 — Integration, reliability and native maintenance

Development candidate, not production acceptance. Base: merged alpha3-79 main.
Incorporates the previously prepared alpha3-80 reliability, APT protocol,
routed private-network and manifest-driven package verification changes.

## Owner workflow

- Applications and Components are distinct main-console navigation items.
- Components contains native Classic Glass maintenance, transaction review,
  job/reboot status, workload blockers and optional component installation.
  The former standalone URL redirects to the authenticated console section;
  the floating launcher is no longer injected in the main index.
- Check for updates and preview dependency repair, full upgrade or autoremove
  directly. No repeated password or typed phrase for those buttons.
- Apply only a current reviewed transaction, with a separate click and backup
  and workload confirmation. Reboot is a separate confirmation. Existing
  protected packages, expiring plans, workload rechecks, APT guards and job
  journal remain. A blocked workload is not automatically stopped or masked.
- Optional component install and normal application, VM and SMB controls use
  the existing owner session and a click confirmation. UrBackup still needs
  an empty mounted backup location and its separate administrator-account
  acknowledgement. Server setup uses the same explicit session action list.
- The backend checks owner role, non-expired session, same origin, CSRF,
  explicit action allowlist and broker schema/confirmation. Session approvals
  are audited; passwords are not stored or forwarded. The old password-bearing
  request shape remains compatible. The existing system has owner/viewer roles;
  no viewer is promoted to administrator.
- Disk formatting keeps both password/typed confirmations. Remote-access
  security changes, password changes and separate UrBackup provider credentials
  retain their existing requirements. The local root terminal helper remains
  unchanged. Confirmations cannot be bypassed by choosing a new arbitrary
  action, command, package or path.

## Build and acceptance

Suite 0.1.0~alpha3-80, Auth 0.1.0-48, Web 0.1.0-62,
Linux Client 0.1.0-13, Core unchanged at 0.1.0-28.

Run bash ./build-next-deb.sh --preflight, --fast, and --full as a normal
build user. The maintenance archive verifier now derives versions from the
manifest and compares standalone and embedded client bytes. The full build
recompiles the React bundle; do not substitute an older compiled bundle.
The tests include intercepted UI requests, authenticated HTTPS with mocked
broker, APT synthetic state and recovery/VPN regressions. Passing these
does not establish actual production package installation, backup, VM
shutdown, browser rendering or reboot recovery. Verify on disposable Debian
13 with separate test storage and guests; no automatic merge or deployment.
