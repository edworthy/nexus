# Nexus Suite — single Debian 13.8 installer package

Nexus Suite pre-alpha3 revision 2 consolidates the **six implemented Nexus modules** into one real Debian .deb: Recovery, Core (including CPU/RAM/network/disk telemetry), Auth, Secure Helper, compiled Classic Glass, and Welcome. This is an experimental developer release, **not** functioning UrBackup, Drive Extender, Guardian or verified backups.

## Install on CLEAN Debian 13.8 GNOME

Download `nexus-suite_0.1.0~alpha3-2_all.deb` from the successful [GitHub Suite workflow](../../.github/workflows/suite-ci.yml). Check its checksum against a trusted value, then use:

```bash
sudo apt update
sudo apt install ./nexus-suite_0.1.0~alpha3-2_all.deb
sudo nexus-suite-setup
```

The first command installs the suite and official Debian dependencies. Core and Recovery start locally on clean installations; if replacing an older modular Core, its removal may leave Core disabled. The explicit second setup command re-enables the loopback-only Core and Recovery services, starts Auth and creates an owner (password at least 14 characters). No default login or TLS private key is shipped.

Firefox is a **recommended, optional** graphical dependency: Debian 13 can install `firefox-esr`, while Ubuntu 26.04 normally uses the `firefox` transitional package and Firefox Snap. The Nexus Core API does not depend on a browser. Firefox's editable default homepage is `https://127.0.0.1:8768/console/`; this points to the local Glass Console, not a publicly reachable service. Expect a locally generated self-signed TLS certificate, whose fingerprint you must verify before trusting it. The package does not uninstall browsers or office apps already installed on the host, or install a GNOME desktop if you chose a headless Debian installation. The **Nexus Glass Console** launcher chooses `firefox-esr` or `firefox` and opens only the local HTTPS URL. Browser enterprise policy support on the installed host must be confirmed under `about:policies`.

On fresh installation:
- Enabled: `nexus-core.service`, `nexus-recovery.service` (loopback only).
- Opt-in: `nexus-auth.service` (owner setup), `nexus-helper.service`, `nexus-disk-probe.timer`.
- Disabled network exposure, disk formatting, real backup jobs, restore jobs, replication and remote administration.

## Update without reinstalling Debian

Build and install newer `nexus-suite` versions with `sudo apt install ./nexus-suite_<new-version>_all.deb`. Debian preserves administrator changes to its /etc conffiles; the package never deletes Core SQLite, TLS identities, account databases, history, rescue images or logs. Back up those data independently before upgrading. There is no signed automatic Nexus package repository yet.

This one-file suite **conflicts with the earlier separate Nexus component packages** because the files and services overlap. It advertises compatible versioned module names to help APT resolve dependent packages, but **installing it can remove older separate Nexus DEBs**. Before moving an existing installation, save its configuration and private state and inspect the following simulated transaction (no changes):

```bash
sudo apt -s install ./nexus-suite_0.1.0~alpha3-2_all.deb
```

Do not proceed if APT proposes removing unrelated software or if you have not backed up existing Nexus state. The disposable CI migration test covers a basic Core package, **not** all real earlier releases or user databases. Debian 13 remains the primary installation target; Ubuntu 26.04 dependency resolution is tested separately but complete desktop acceptance remains pending.

## Browser choices

On Debian 13 GNOME, install Firefox ESR if it is not already present: `sudo apt install firefox-esr`. On Ubuntu 26.04, use the existing supported Firefox package/Snap installation (optional: `sudo apt install firefox`). Do **not** add Debian repositories to Ubuntu, force package dependencies, or assume Firefox's local TLS certificate is trusted. Start Auth using `sudo nexus-suite-setup` before launching the Console.

## Build from trusted source on Ubuntu 26.04 / Debian 13

```bash
(cd web/nexus-web && npm ci --no-audit --no-fund && npm run typecheck && npm test && npm run build)
bash packages/nexus-suite/build-deb.sh
python3 packages/nexus-suite/qa/verify_suite.py out/nexus-suite/nexus-suite_0.1.0~alpha3-2_all.deb
```

The builder audits the six individual component payloads, merges their contents as real Debian-owned files, and publishes one `.deb`, checksum and JSON audit. It **never installs anything on the build host**. CI checks reproducible bytes and apt installation in a disposable Debian 13 container. Container acceptance does not prove live systemd or desktop behaviour; clean installed-VM and actual hardware QA remain outstanding.
