#!/usr/bin/env bash
# Build the current Nexus Suite from this checkout; never installs it.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$ROOT"

MODE="${1:---full}"
if [[ "$MODE" != "--full" && "$MODE" != "--fast" && "$MODE" != "--preflight" ]]; then
  printf 'Usage: %s [--preflight|--fast|--full]\n' "$0" >&2
  exit 2
fi

if (( EUID == 0 )); then
  printf 'Run as your normal user; do not use sudo to build the DEB.\n' >&2
  exit 2
fi
# Preflight requires only bash and Python. Do not gate quick source checks on
# NPM, Node.js or Debian packaging tooling.
for required in bash python3; do
  command -v "$required" >/dev/null 2>&1 || {
    printf 'Missing build dependency: %s\n' "$required" >&2
    exit 2
  }
done

. installer/packaging/versions.env
VERSION="$NEXUS_SUITE_VERSION"
if [[ ! "$VERSION" =~ ^[0-9A-Za-z.+~:-]+$ ]]; then
  printf 'Unsafe Debian version value in version manifest\n' >&2
  exit 2
fi
OUT="$ROOT/out/nexus-suite"
DEB="$OUT/nexus-suite_${VERSION}_all.deb"

# Catch corrupt Python source before expensive dependencies/tests or packaging.
# ast.parse is read-only and does not write __pycache__.
python3 - <<'PY'
import ast
from pathlib import Path
count = 0
for root in (Path("services"), Path("packages/nexus-suite/packaging")):
    for file in sorted(root.rglob("*.py")):
        ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        count += 1
print("Python syntax preflight: {} files OK".format(count))
PY

# This verifies that all B012/B013 backup modules were integrated into
# this checkout, rather than only merged into their predecessor branches.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_46_release_train.py' -q
# B015: fail before NPM/DEB work if Linux client mode or confirmation is missing.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_48_linux_integration.py' -q
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_50_backup_console.py' -q
# Alpha3-53: client-specific retention/exclusion/folder-scope gates.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_53_backup_management.py' -q
# Alpha3-54: user-visible Add computer and optional tray safety gates.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_54_enrolment_tray.py' -q
# Alpha3-55: opt-in observed backup actions, never fabricated success.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_55_backup_now.py' -q
# Alpha3-56: safe, no-overwrite recovery and conservative version guide.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_56_safe_restore.py' -q
# Alpha3-57: restricted read-only UrBackup backup-version metadata and API guards.
python3 -m unittest discover -s packages/nexus-suite/tests -p 'test_alpha3_57_versions.py' -q
python3 -m unittest discover -s services/nexus-auth/tests -p 'test_alpha3_57_file_versions.py' -q

# Alpha3-51: headless GTK4 client safety and packaging source checks.
python3 -m unittest discover -s packages/nexus-linux-client/tests -p 'test_*.py' -q

# Keep the duplicate-source and asset-regex guard in --fast mode too.
python3 -m unittest discover -s services/nexus-auth/tests -p 'test_source_integrity.py' -q

if [[ "$MODE" == "--preflight" ]]; then
  printf 'PREFLIGHT PASSED: Python source, integrated backup modules, and Auth source integrity.\n'
  printf 'No Node modules were installed, no DEB was created, and no services were changed.\n'
  printf 'Continue with: bash ./build-next-deb.sh --fast\n'
  exit 0
fi

# Build dependencies are required only after the cheap source gate passes.
for required in node npm dpkg-deb sha256sum; do
  command -v "$required" >/dev/null 2>&1 || {
    printf 'Missing build dependency: %s\n' "$required" >&2
    exit 2
  }
done

printf '[1/4] Running Nexus checks (%s)...\n' "$MODE"
python3 -m unittest discover -s services/nexus-core/tests -q
if [[ "$MODE" == "--full" ]]; then
  python3 -m unittest discover -s services/nexus-auth/tests -v
  python3 -m unittest discover -s services/nexus-recovery/tests -v
  python3 -m unittest discover -s packages/nexus-suite/tests -v
else
  # Critical backup-start safeguards also run in the fast loop.
  # The whole Auth suite is inexpensive and protects every owner/CSRF
  # route used by Computer Backups, not only the UrBackup parser.
  python3 -m unittest discover -s services/nexus-auth/tests -q
fi

printf '[2/4] Building and testing Classic Glass (locked npm dependencies)...\n'
(
  cd web/nexus-web
  if [[ "$MODE" == "--fast" && -d node_modules ]]; then
    printf 'Fast mode: reusing existing node_modules (run --full for locked clean install).\n'
  else
    npm ci --no-audit --no-fund
  fi
  npm run typecheck
  if [[ "$MODE" == "--full" ]]; then
    npm test
  else
    # Keep the fast loop quick but test the new B013 decision logic.
    npm test -- tests/windowsFirstBackup.test.ts tests/linuxFirstBackup.test.ts tests/linuxEasyBackup.test.ts tests/restoreComparison.test.ts tests/recoveryEvidence.test.ts tests/RecoveryEvidenceReview.test.tsx tests/BackupJobDiagnostics.test.tsx tests/backupFleetOverview.test.ts tests/BackupFleetOverview.test.tsx tests/BackupManagementPanel.test.tsx tests/backupNow.test.ts tests/safeFileRestore.test.tsx tests/backupVersions.test.ts tests/BackupVersionList.test.tsx tests/App.test.tsx
  fi
  # TypeScript was already checked above; avoid compiling it twice.
  npm run build:assets
)
# Also inspect the actual compiled Web DEB and its dependencies. These
# packaging tests read version numbers from versions.env.
if [[ "$MODE" == "--full" ]]; then
  python3 -m unittest discover -s web/nexus-web/tests -p 'test_*.py' -v
fi

printf '[3/4] Building one audited Nexus Suite Debian package...\n'
bash packages/nexus-suite/build-deb.sh "$OUT"

# Standalone Linux endpoint GUI: do not add GTK/PolicyKit dependencies to
# the headless Nexus server package. Only build, never install, this DEB.
printf 'Building standalone Nexus Linux Client DEB...\n'
bash packages/nexus-linux-client/build-deb.sh "$ROOT/out/nexus-client"
CLIENT_DEB="$ROOT/out/nexus-client/nexus-linux-client_${NEXUS_LINUX_CLIENT_VERSION}_all.deb"
python3 packages/nexus-linux-client/qa/verify_client.py "$CLIENT_DEB"
(
  cd "$ROOT/out/nexus-client"
  sha256sum -c "nexus-linux-client_${NEXUS_LINUX_CLIENT_VERSION}_all.deb.sha256"
)

printf '[4/4] Verifying archive policy and checksum...\n'
python3 packages/nexus-suite/qa/verify_suite.py "$DEB" >/dev/null
(
  cd "$OUT"
  sha256sum -c -- "nexus-suite_${VERSION}_all.deb.sha256"
)
if [[ "$MODE" == "--fast" ]]; then
  printf 'FAST development build: package policy/checksum checked, but full regressions and reproducibility NOT verified.\n'
  printf 'Before release or installation acceptance, run: bash ./build-next-deb.sh --full\n'
else
# Independently assemble a second copy from the same trusted source tree.
# Package reproducibility must not depend on build ordering or workdir.
VERIFY_DIR="$(mktemp -d)"
trap 'rm -rf "$VERIFY_DIR"' EXIT
bash packages/nexus-suite/build-deb.sh "$VERIFY_DIR"
cmp -- "$DEB" "$VERIFY_DIR/nexus-suite_${VERSION}_all.deb"
# Rebuild the standalone Linux endpoint package independently, too.
bash packages/nexus-linux-client/build-deb.sh "$VERIFY_DIR"
cmp -- "$CLIENT_DEB" "$VERIFY_DIR/nexus-linux-client_${NEXUS_LINUX_CLIENT_VERSION}_all.deb"
printf 'Independent DEB rebuild: identical bytes\n'
fi

printf '\nBuilt and verified: %s\n' "$DEB"
printf 'For installation on a TEST Debian 13 system, first preview the transaction:\n'
printf '  sudo apt -s install ./nexus-suite_%s_all.deb\n' "$VERSION"
printf 'Run the above command from the output folder; back up existing Nexus state first.\n'
printf 'This build script does not install anything or modify running services.\n'
