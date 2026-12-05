# Alpha3-47 — repair integration test and add a quick preflight

**Purpose:** Get Alpha3-46's fully merged Computer Backups source through
real build acceptance before adding another feature.

## Definite Alpha3-46 build blocker repaired

`packages/nexus-suite/tests/test_alpha3_46_release_train.py` asserted
that `build-next-deb.sh` must contain the old test-file selector
`test_b012_urbackup_clients.py`. Alpha3-46 deliberately replaced that
targeted command with the broader, safer **entire Auth unit-test suite**.
The stale source assertion therefore failed, even with the correct
implementation in place.

Alpha3-47 changes that check to require the **actual full Auth commands**
in both `--fast` and `--full`. Future changes can expand Auth tests
without failing because an obsolete filename is missing.

## Quick source preflight (new)

Run from an Alpha3-47 checkout as an unprivileged user:

```bash
bash ./build-next-deb.sh --preflight
```

This runs **without Node.js, NPM, dpkg-deb or sha256sum**:

1. Safely parse all Python source under services and Suite packaging,
   without writing `__pycache__`.
2. Run the integrated Alpha3-46 source/version/route guard.
3. Run the Auth module source-integrity check (which previously caught
   accidental duplicated source and an unterminated regex).
4. Print an explicit `PREFLIGHT PASSED` result and exit. No DEB is built,
   no services are installed or altered, and no backup/disk operation occurs.

A new regression test invokes the **real** `--preflight` script with a
minimal PATH containing only Bash, Python and dirname, to prove that
it does not silently require Node, NPM or packaging tools. It also checks
`bash -n`, that `--full` remains the default, and that full package
checksums and reproducibility were not removed.

## Existing build modes

```bash
# Source checks only: cheapest feedback
bash ./build-next-deb.sh --preflight

# Fast development: Core, complete Auth, targeted UI and package policy
bash ./build-next-deb.sh --fast

# Release gate: full Python/Glass, SHA-256, independent reproducibility
bash ./build-next-deb.sh --full
```

The automated fast PR workflow now runs the standalone `--preflight`
**before** Node setup, making source corruption an immediate separate
failure stage. The manual full Debian 13 workflow also runs the
preflight before installing frontend dependencies.

**Versions:** Suite `0.1.0~alpha3-47`; Web `0.1.0-34`,
Auth `0.1.0-24`, Core `0.1.0-26` unchanged.

## Outstanding acceptance

- The source-only GitHub connector does not run local NPM/Vitest or build
  a runnable Debian package. These remain unverified until the operator
  or GitHub Actions performs the tests on the exact commit.
- If GitHub Actions shows no recent workflow run, check the repository's
  Actions settings and trigger/inspect the `Nexus fast basic-build gate`.
  The fact that a workflow exists does not imply that it ran.
- Run `--fast` and `--full`, then test a disposable Debian 13 install
  and a real Windows UrBackup client backup and independent restore.
- B011 disk identity/SMB/repository acceptance is still pending.
  Do **not** infer restored data integrity from provider status or tests
  alone. This release-engineering increment adds no new backup operations.
