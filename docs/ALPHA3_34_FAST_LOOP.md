# Alpha3-34 — fast basic feature loop and Core startup repair

## Changes
- `bash ./build-next-deb.sh --fast` runs Core unit tests, TypeScript checking, frontend compilation, Suite package assembly, package policy verification and checksum verification. It reuses an existing `node_modules` directory when present.
- `bash ./build-next-deb.sh --full` remains the default and runs all Core/Auth/Recovery/Suite and browser tests, installs locked npm dependencies afresh, and independently rebuilds the Suite to check byte-for-byte reproducibility.
- The consolidated Suite post-install script creates the `nexus-smb-status` system group before starting or restarting the Core service. This repairs the missing-group startup failure seen in installed alpha3-33.
- Adds a regression check for the group and the continued availability of full verification.

## Safety and QA
Fast mode is **not** release sign-off: it skips a portion of regression tests and the independent reproducibility rebuild. Full mode is required for release acceptance. Neither command installs packages or makes privileged changes to the running server.

From the repository checkout root:

```bash
git pull --ff-only
bash ./build-next-deb.sh --fast
# Before release:
bash ./build-next-deb.sh --full
```

Expected candidate artifact: `out/nexus-suite/nexus-suite_0.1.0~alpha3-34_all.deb`.

The source changes were made in GitHub; local package and installed Debian verification have not yet been performed. Do not declare the build QA passed until those checks run.
