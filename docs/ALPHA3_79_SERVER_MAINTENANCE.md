# Alpha3-79 candidate — reviewed server maintenance

**Development source overlay; not production accepted.** Based on the verified
`nexus-suite_0.1.0~alpha3-78_all.deb`, SHA-256
`15214b0d993edb814f663195352ae3816853a2b4172618a76b2d1acef644de97`.
The available GitHub main was still alpha3-76 (`4469beb11432fd977317f642bb0a1c0682e18f58`).
The complete alpha3-78 checkout (including its build scripts, tests and React
sources) was not available. Unmodified packaged Python and public web sources
are the baseline for this overlay, not a reconstructed canonical release.

## Console workflow

Open **Components & maintenance** from the existing console launcher. Optional
installers (including the pinned UrBackup 2.5.38 Debian 13 installer) are unchanged
and separate from host package maintenance.

1. Check for updates: refresh APT indexes; a successful refresh has a timestamp.
2. Review **dependency repair**, **full upgrade**, or **autoremove** separately.
   The simulation lists package, action, installed/candidate versions and
   architecture, including configuration and removal actions. A new review
   invalidates the previous plan. A plan is one-use and expires in five minutes.
3. Establish an approved maintenance window and independent recovery access.
   Finish backup jobs, gracefully shut down guests, and stop and temporarily
   mask the observed backup and libvirt units/sockets. Review other running
   workloads (containers, SMB, music, SSH, remote access) and affected services.
   Owner acknowledgement does not prove backup or restore success.
4. Approve the displayed plan with the current owner password, the exact typed
   phrase and the independent-backup checkbox. The broker re-simulates before
   execution and the fixed APT pre-install protocol-3 hook validates the actual
   package actions before dpkg. There is no generic shell or package parameter.
5. Review journal state and dpkg/APT checks. Each transaction is independent;
   a changed plan is refused and must be reviewed again. Never assume that
   failed means no changes were made, or that completed proves service health.
6. Reboot is a separate owner action. Nexus holds existing dpkg locks while
   requesting a normal inhibitor-aware reboot. A durable boot identity prevents
   a broker restart or dropped connection being reported as a successful boot.
   Recovery requires a different boot identity, active Nexus Auth/Core/Recovery
   units and basic package-consistency checks. Check other services separately.

## Headless access

From a trusted interactive local terminal or SSH session, use these commands
**only after installing a reviewed, tested build**. They go through the same
owner-authenticated HTTPS API, pinned to the existing local Auth certificate;
no direct root socket bypass. Passwords are prompted without echo and are not
passed through command-line arguments, logs, or persistent files.

```sh
sudo nexus-maintenance status
sudo nexus-maintenance check
sudo nexus-maintenance review repair
sudo nexus-maintenance review upgrade
sudo nexus-maintenance review autoremove
sudo nexus-maintenance apply PLAN_ID_FROM_STATUS
sudo nexus-maintenance reboot
```

Run only one review at a time, inspect `status`, and apply only that plan. The
submitting terminal returns **accepted, not completed**; status is persistent.
The corresponding fixed APT operations are `apt-get update`, `apt-get -f install`,
`apt-get dist-upgrade` and `apt-get autoremove`. The console does not concatenate
these commands, run arbitrary shell arguments or automatically reboot.

## Workload and package protection

- Quiescence is deliberately conservative: known backup and VM units must be
  absent or inactive and masked. A process scan checks for UrBackup and QEMU.
  Unknown state blocks execution. A running UrBackup server is not proof that
  backups are idle. No backup cancellation, force-stop, mask or restart is
  performed automatically. Check active jobs in the UrBackup UI and list guests
  with `virsh -c qemu:///system list` before shutting down guests gracefully.
  Inspect unit states locally; stop and runtime-mask only the appropriate units
  after draining. Preserve pre-existing masks, and restore only masks you added.
  Runtime masks are cleared by reboot; review the prior enablement policy and
  verify actual service and guest health after reboot. Root or independently
  managed workloads can still race; use a maintenance window and local access.
- The root journal is `/var/lib/nexus-setup/maintenance-v2.json` (0600 in the
  existing root-only state directory). It is independent of the legacy setup
  journal and survives broker restarts. Old combined plans are invalidated.
- APT uses fixed arguments, keeps existing conffiles, does not install recommends,
  disallows unauthenticated packages/downgrades/held-package changes, and refuses
  protected/essential/important removals and new known optional components.
  Nexus Suite changes use the separate release process, avoiding self-update
  while its broker is executing. Native/all architecture only; systems with
  foreign architectures, unrecognised/oversize simulations or hook protocol
  mismatches require local reviewed administration. This is not an exhaustive
  dependency or service availability policy.
- APT's documented pre-install hook protocol is described in
  https://manpages.debian.org/trixie/apt/apt.conf.5.en.html . The hook rechecks
  workload and package policy and compares the actual action set. Package scripts,
  other configured APT hooks, triggers and service restarts cannot be predicted
  exactly. APT may fail partially; no automatic rollback or force repair.
- A systemd inhibitor covers the package operation. APT/dpkg use their normal
  lock mechanism; there is no lock-file deletion or forced package kill. Do not
  restart the broker/systemd or stop the machine during a transaction.
- The reboot-required marker is advisory (its absence does not prove no reboot
  is required). No successful reboot is inferred from a network disconnect.

## Failure recovery

From the server console or an existing trusted SSH session, first inspect:

```sh
sudo nexus-maintenance status
sudo journalctl -u nexus-setup.service -b --no-pager
sudo systemctl status nexus-auth nexus-core nexus-recovery
sudo dpkg --audit
sudo apt-get check
```

If a previous job is interrupted, inspect actual APT/dpkg processes and locks;
never delete lock files, kill dpkg, repeatedly submit reboot, or automatically
replay the plan. If local recovery needs `dpkg --configure -a` or another repair,
review the actual package state and follow Debian recovery guidance first. Use
an independent backup/recovery environment if the system is not bootable.
Review and verify all workloads before resuming service.

## Release coordination and acceptance

| Package | Verified alpha3-78 | Proposed alpha3-79 |
| --- | --- | --- |
| Nexus Suite | 0.1.0~alpha3-78 | 0.1.0~alpha3-79 |
| Auth | 0.1.0-46 | 0.1.0-47 |
| Web | 0.1.0-60 | 0.1.0-61 |
| Core | 0.1.0-28 | unchanged |
| Linux Client | 0.1.0-11 | 0.1.0-12 (coordinated rebuild; no client feature change) |

The overlay's checkout helper verifies the four base versions and all recovered
source hashes before modifying files; it also raises the web Auth dependency
floor, wires the new tests into the existing build preflight/fast gate, and
updates the reproducible epoch. It creates no commits, builds no package and
runs no maintenance commands. Review changes with Git before building.

From the actual alpha3-78 checkout after applying and inspecting the overlay:

```sh
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_79_maintenance*.py' -v
node --check web/nexus-web/public/assets/nexus-components-setup.js
bash ./build-next-deb.sh --preflight
bash ./build-next-deb.sh --fast
bash ./build-next-deb.sh --full
python3 packages/nexus-suite/qa/verify_alpha3_79.py out/nexus-suite/nexus-suite_0.1.0~alpha3-79_all.deb
```

Build without sudo. Do not deploy the candidate automatically. Optional browser
regression: `python3 web/nexus-web/qa/maintenance_browser.py` with Playwright and
Chromium installed; HTTP is intercepted, no actual server or privileged calls.

**Still required:** full canonical source/test/audit integration (replace any
obsolete alpha3-78 assertions that require the combined apply-and-reboot action);
real Debian 13 disposable-VM APT hook validation (install/configure/removal and
actual protocol-3 output, lock contention, no-op and changed plan); browser QA;
independent backup/restore and VM workload acceptance; actual reboot and network
recovery; full Suite and Linux Client build, checksum, reproducibility and
installation acceptance. Linux Client publishing/signature validation remains
separate. No release or production sign-off is implied by these source tests.

## Development branch reconstruction

This branch reconstructs the packaged alpha3-77/78 changes on the last available
canonical GitHub commit (alpha3-76), then adds the exact alpha3-79 overlay.
The recovered public assets and Python files match the reviewed local overlay.
Packaging changes are newly integrated from the older canonical scripts. The
alpha3-78 prerm exception for a combined maintenance/self-upgrade is not carried
forward: alpha3-79 refuses Nexus package transactions, and manual Suite upgrades
retain ordinary service shutdown. Unknown unshipped alpha3-77/78 source changes
cannot be reconstructed from the binary. This branch is a development candidate,
not the original alpha3-78 checkout or proof of Debian 13 runtime acceptance.
No automatic merge, installation, reboot, or deployment is authorized.

## Follow-up

Alpha3-80 supersedes the separate page and repeated password prompts. See [native console integration](ALPHA3_80_CONSOLE_INTEGRATION.md). Historical alpha3-79 instructions above apply only to that version.
