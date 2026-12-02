# Nexus Secure Operations — B005 (pre-alpha)

**Implemented:** a narrowly scoped **root-only** Linux Unix socket helper, the manual `nexus-helperctl` operator client, a two-phase consent protocol, and a hash-chained append-only audit log. **Not implemented here:** any web-to-helper proxy, general privileged storage management, remote operation, or enterprise-grade immutable/WORM audit storage. B006 authentication exists as a separate local HTTPS gateway but is **not** connected to this root helper.

This package is deliberately **not installed or enabled automatically** by the Debian 13.8 ISO or by `nexus-core`. The Core HTTP API is still an unprivileged, unauthenticated **read-only localhost** service and cannot access this private root-only socket.

## Current security boundary

| Boundary | Current behaviour |
|---|---|
| Socket | `/run/nexus-helper/control.sock`; directory `0700` and socket `0600`, owned by root; `AF_UNIX` only, no TCP/HTTP |
| Authentication | Linux `SO_PEERCRED` identifies the peer's kernel UID; **UID 0 only** in installed daemon; no configurable extra users/groups |
| Requested operations | `status`, `audit_verify`, `plan`, `apply` with strict versioned JSON key schemas and 4 KiB request cap |
| Only allowed mutation | `systemctl try-restart nexus-recovery.service`, with a **fixed** executable, target and argv, `shell=False`; never accepts filesystem, disk IDs, arbitrary service names, URLs or commands |
| Consent | Plan returns random one-time token and plan ID; applying requires the precise `RESTART nexus-recovery.service` phrase and correct UID before a 60-second expiry |
| Logging | Root-owned, mode `0600` `/var/log/nexus-helper/audit.jsonl`, checksummed append-only JSONL entries; `fsync` on each entry; refuses corrupted/truncated logs at startup |
| Safeguards | No disk formatting, no privileged storage action, no DHCP changes, no public listening ports, no default credentials |

**Audit caveat:** The log is *application append-only and tamper-evident*, **not truly immutable**. A root compromise can alter the file and recompute hashes. Later release work must forward signed copies to an independent destination if strong audit integrity is required. Tokens and consent phrases are not logged.

## Build on Ubuntu 26.04 or Debian 13

From the Nexus repository root:

```bash
python3 -m unittest discover -s services/nexus-helper/tests -v
mkdir -p out/nexus-helper
./services/nexus-helper/packaging/build-deb.sh out/nexus-helper
python3 installer/qa/package_audit.py out/nexus-helper/nexus-helper_0.1.0-1_all.deb
```

The builder uses Debian package tools available on Ubuntu 26.04, with no downloaded runtime libraries. The resulting `Architecture: all` DEB targets Debian 13.8. It contains no systemd service override for `nexus-core` or `nexus-recovery`.

## Install for a disposable Debian 13 VM test

```bash
sudo apt install ./nexus-helper_0.1.0-1_all.deb
systemctl is-enabled nexus-helper.service  # should NOT be enabled automatically
sudo systemctl enable --now nexus-helper.service
sudo nexus-helperctl status
sudo nexus-helperctl audit-verify
```

On a VM running the existing Nexus Recovery service, test the narrowly scoped approval flow **only if restarting it is safe**:

```bash
sudo nexus-helperctl restart-recovery
```

The CLI shows the dry-run plan and requires the exact typed consent phrase. Approval consumes the token even if systemd fails; replays are refused. `try-restart` does not start a stopped service. Avoid running this during a rescue boot or active recovery. `nexus-helperctl` cannot reach a network server and accepts no shell commands.

Inspect after testing:

```bash
sudo nexus-helperctl audit-verify
sudo journalctl -u nexus-helper -n 100 --no-pager
sudo systemctl disable --now nexus-helper.service
```

The package intentionally **preserves the audit log** on remove or purge; no generated backup or disk data is removed. To test on a different Linux host, use a disposable VM. Never test helper privileges for the first time on your production server.

## Next security milestones

B006 has implemented independent owner accounts, sessions, CSRF and local TLS. A separate, **reviewed and audited broker** between authenticated owner actions and this root-only socket is still not implemented. The existing B005 helper never grants HTTP callers privileged access. B010/B022/B023 later add **separately reviewed** device inventory/provisioning plans with stable WWN/UUID and explicit user approval; adding a disk action to B005 before those tests is out of scope.

[QA checklist](../../docs/B005_QA.md) · [B005 plan](../../docs/BUILD_BY_BUILD.md) · [Core and security issue](https://github.com/edworthy/nexus/issues/2)
