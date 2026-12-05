# Alpha3-46 — Integrated build and CI repair

**Purpose:** Integrate the B012/B013 basic-first UrBackup work from
Alpha3-41 through Alpha3-45 into `main` as one auditable, reproducible
source baseline. This increment does **not** add another backup feature.

## Why this build is necessary

The GitHub pull requests #66, #67, #68, #69 and #70 were each marked
**merged**, but their base was the **previous build branch**, not `main`.
Consequently, GitHub `main` remained at Suite **Alpha3-40**. This is
normal Git branch behaviour: merging a PR into another development branch
does **not** bring its commits into main.

The Alpha3-46 PR is therefore deliberately targeted **directly at main**,
using the fully integrated Alpha3-45 branch as its starting point.
It includes the cumulative Computer Backups features from 41–45 plus
the build-pipeline fixes below.

## Fast development build

Run from the checked-out source on a non-root Linux build machine:

```bash
bash ./build-next-deb.sh --fast
```

- Fail quickly if any Python source is malformed, Auth was duplicated,
  or an approved UrBackup/Glass slice is missing from the integrated
  checkout; this uses only Python's standard library.
- Run Core and **full Auth** unit tests in fast mode. The latter covers
  owner/CSRF route protection and backup-start, progress, history and
  diagnostics paths instead of testing only the provider parser.
- Reuse `node_modules` in fast mode, run TypeScript only once, execute
  targeted Vitest suites including the consolidated Computer Backups
  overview, then build Vite assets.
- Build a single Suite `.deb`, audit its archive contents and
  dependencies, and verify its SHA-256 checksum.
- Still **not** a release sign-off: fast mode skips the complete Glass,
  Recovery and Suite regression suites, independent reproducibility
  and actual installed-system tests.

The automatic `Nexus fast basic-build gate` now runs for PRs targeting
`main`, recording build logs even when the command fails. Only if the
fast build passes does it upload a short-lived, explicitly labelled
**FAST-UNVERIFIED** package to support debugging; do **not** treat that
artifact as accepted for installation.

## Full reproducibility and Debian package acceptance

```bash
bash ./build-next-deb.sh --full
```

Full mode includes all available Python, Glass and packaging regressions,
Suite archive policy checks, checksum and byte-for-byte independent DEB
rebuild. The separately maintained manual workflow
**Nexus Suite — one-file Debian 13 install package** can be dispatched
from the GitHub Actions tab against the integration PR head, then against
`main` after merge.

The manual workflow previously hard-coded `0.1.0~alpha3-25` and
`nexus-core_0.1.0-15`, causing it to look for obsolete packages.
It now reads `NEXUS_SUITE_VERSION` and `NEXUS_CORE_VERSION` from
`installer/packaging/versions.env` and passes these to the disposable
Debian 13 / Ubuntu 26.04 Docker tests. Artifacts are also selected by
the resolved manifest version.

The Suite's current `postinst` intentionally creates the root-owned,
`nexus-smb-status` group-readable **/var/lib/nexus-smb-stage**
directory for preview *filenames only*, with mode `0750`. The manual
workflow now checks this safe directory and its empty preview contents
instead of wrongly requiring that directory to be absent. No SMB share
or configured repository is created by this test.

**Current source versions**

- Suite: `0.1.0~alpha3-46`
- Web: `0.1.0-34` (unchanged)
- Auth: `0.1.0-24` (unchanged)
- Core: `0.1.0-26` (unchanged)

## Required acceptance gates (all independent of this PR's existence)

1. Automatic fast GitHub Actions run must report success for the direct-to-
   main integration PR. If Actions does not start, trigger or investigate
   through the repository's Actions settings; do not assume a green CI check.
2. A full `--full` build with byte-for-byte package reproducibility
   and no test failures must succeed on the same exact commit.
3. Run the manual Debian 13 Docker APT install and Ubuntu dependency
   simulation; confirm that versioned package paths work, bundled
   services and compiled Glass are installed and no privileged backup
   action is implicitly enabled.
4. On disposable Debian 13 + Windows, validate UrBackup account rights,
   client status, one confirmed full-file start, progress, history,
   warning/error diagnostics, live backup data, independent restore to
   a different folder and matching SHA-256.
5. Verify B011 disk identity, SMB and target repository setup separately.
   Nothing here constitutes data-loss-safe disk/SMB acceptance.
6. Only **after** these gates should Alpha3-46 be considered a tested
   installation candidate. No production-ready recovery claim exists.

The branch/PR work is **source implemented**, not installed-system
or backup/restore acceptance.
