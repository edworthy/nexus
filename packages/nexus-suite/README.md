# Nexus Suite — single Debian 13.8 installer package

Nexus Suite pre-alpha3 consolidates the **six implemented Nexus modules** into one real Debian .deb: Recovery, Core (including CPU/RAM/network/disk telemetry), Auth, Secure Helper, compiled Classic Glass, and Welcome. This is an experimental developer release, **not** functioning UrBackup, Drive Extender, Guardian or verified backups.

## Install on CLEAN Debian 13.8 GNOME

Download `nexus-suite_0.1.0~alpha3-1_all.deb` from the successful [GitHub Suite workflow](../../.github/workflows/suite-ci.yml). Check its checksum against a trusted value, then use:

```bash
sudo apt update
sudo apt install ./nexus-suite_0.1.0~alpha3-1_all.deb
sudo nexus-suite-setup
```

The first command installs the suite and official Debian dependencies. Core and Recovery start locally; Auth remains disabled until the explicit second setup command creates an owner (password at least 14 characters). No default login or TLS private key is shipped.

Firefox ESR is the **only browser dependency** of the suite. Firefox's editable default homepage is `https://127.0.0.1:8768/console/`; this points to the local Glass Console, not a publicly reachable service. Expect a locally generated self-signed TLS certificate, whose fingerprint you must verify before trusting it. The package does not uninstall browsers or office apps already installed on the host, or install a GNOME desktop if you chose a headless Debian installation.

On fresh installation:
- Enabled: `nexus-core.service`, `nexus-recovery.service` (loopback only).
- Opt-in: `nexus-auth.service` (owner setup), `nexus-helper.service`, `nexus-disk-probe.timer`.
- Disabled network exposure, disk formatting, real backup jobs, restore jobs, replication and remote administration.

## Update without reinstalling Debian

Build and install newer `nexus-suite` versions with `sudo apt install ./nexus-suite_<new-version>_all.deb`. Debian preserves administrator changes to its /etc conffiles; the package never deletes Core SQLite, TLS identities, account databases, history, rescue images or logs. Back up those data independently before upgrading. There is no signed automatic Nexus package repository yet.

This one-file suite **conflicts with the earlier separate Nexus component packages**. Use it on clean Debian. Upgrading existing modular Nexus installations is a distinct, unverified migration and must not happen without reviewing APT's removal transaction.

## Build from trusted source on Ubuntu 26.04 / Debian 13

```bash
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run typecheck && npm test && npm run build)
bash packages/nexus-suite/build-deb.sh
python3 packages/nexus-suite/qa/verify_suite.py out/nexus-suite/nexus-suite_0.1.0~alpha3-1_all.deb
```

The builder audits the six individual component payloads, merges their contents as real Debian-owned files, and publishes one `.deb`, checksum and JSON audit. It **never installs anything on the build host**. CI checks reproducible bytes and apt installation in a disposable Debian 13 container. Container acceptance does not prove live systemd or desktop behaviour; clean installed-VM and actual hardware QA remain outstanding.
