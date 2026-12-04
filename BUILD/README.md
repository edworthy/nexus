# Nexus build notes

This folder holds the **complete development history, build changes, QA outcomes and release evidence** so the [project README](../README.md) stays focused on what Nexus is.

## Version index

| Product version | Build notes | Status |
|---|---|---|
| **v0.1.0** | [v0.1.0.md](v0.1.0.md) | **Current — pre-alpha**; includes Genesis B001–B010, prototype iterations, all `0.1.0-alpha*` and `nexus-suite_0.1.0~alpha3-*` builds, plus subsequent changes while the product remains v0.1.0 |
| v0.1.1 | *Create `v0.1.1.md` when v0.1.1 actually begins* | Not started |

**Important:** A B-number, GitHub PR, CI rerun, ISO build, or Debian `-1`/`-2` package revision does **not** automatically create a new product-version file. For example, `0.1.0-alpha3-2` still belongs in `v0.1.0.md`.

## Append-only build log convention

1. **Keep working in the same version file** (currently `v0.1.0.md`) until the Nexus **product semantic version** moves to the next version. New commits append dated entries at the **bottom**; do not rewrite or discard older build history.
2. Record the **build/version label**, date, and what changed (features, packaging, UI, fixes, docs and behaviour) with links to relevant PRs and issues. Accumulate **all** changes in that file, including small follow-up fixes.
3. Record **verification** separately from implementation: unit tests, CI run, built artifacts, checksum, real hardware/VM checks and outstanding risks. Never mark a feature production-ready from passing source-only tests or a prototype preview.
4. When v0.1.1 begins, **create `v0.1.1.md`**, link back to `v0.1.0.md`, and update this index. Leave v0.1.0 intact except for clearly labelled corrections; document any correction as a new dated entry.
5. The detailed product roadmap and architecture remain in `docs/`; this folder records **what actually changed and what was validated**.

### Entry format (append beneath the last entry in the current version file)

```markdown
### YYYY-MM-DD — v0.1.0, B0XX / alphaX / package revision

**Changes**
- Added/changed ...
- Fixed ...

**Verification / limitations**
- Tests and CI: [run](https://github.com/edworthy/nexus/actions) ...
- Installation or hardware verification: passed / pending / failed ...
- Known limitations and next acceptance gate ...
```

Do not add a new version file just because a task is labelled “Build next.” The version file changes only when Nexus's actual product version changes.
