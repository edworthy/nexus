"""Release-train checks: B012/B013 source slices must land together on main.

This is a source preflight, not a claim of a successful backup or restore.
It runs with Python's standard library before dependency installs/build work.
"""
from __future__ import annotations

import ast
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "installer/packaging/versions.env"
REQUIRED = (
    "services/nexus-core/src/nexus_urbackup.py",
    "services/nexus-auth/src/nexus_auth.py",
    "services/nexus-auth/src/nexus_urbackup_clients.py",
    "web/nexus-web/src/WindowsFirstBackup.tsx",
    "web/nexus-web/src/BackupProgressAndRestore.tsx",
    "web/nexus-web/src/BackupHistoryPanel.tsx",
    "web/nexus-web/src/BackupJobDiagnostics.tsx",
    "web/nexus-web/src/RecoveryEvidenceReview.tsx",
    "web/nexus-web/src/BackupFleetOverview.tsx",
    "web/nexus-web/src/backupFleetOverview.ts",
    "web/nexus-web/src/recoveryEvidence.ts",
    "web/nexus-web/src/restoreComparison.ts",
    "web/nexus-web/tests/backupFleetOverview.test.ts",
    "web/nexus-web/tests/BackupFleetOverview.test.tsx",
    "web/nexus-web/tests/BackupJobDiagnostics.test.tsx",
    "web/nexus-web/tests/recoveryEvidence.test.ts",
    "web/nexus-web/tests/RecoveryEvidenceReview.test.tsx",
    "docs/ALPHA3_45_BACKUP_FLEET_OVERVIEW.md",
)


def versions() -> dict[str, str]:
    result: dict[str, str] = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, val = line.split("=", 1)
        result[key.strip()] = val.strip().strip('"').strip("'")
    return result


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class Alpha346IntegrationGate(unittest.TestCase):
    def test_current_manifest_carries_complete_train(self):
        data = versions()
        for key, name, minimum in (
            ("NEXUS_SUITE_VERSION", r"^0\.1\.0~alpha3-(\d+)$", 46),
            ("NEXUS_WEB_VERSION", r"^0\.1\.0-(\d+)$", 34),
            ("NEXUS_AUTH_VERSION", r"^0\.1\.0-(\d+)$", 24),
            ("NEXUS_CORE_VERSION", r"^0\.1\.0-(\d+)$", 26),
        ):
            match = re.fullmatch(name, data[key])
            self.assertIsNotNone(match, key)
            self.assertGreaterEqual(int(match.group(1)), minimum, key)

        floor = f"Depends: nexus-auth (>= {data['NEXUS_AUTH_VERSION']})"
        self.assertIn(floor, read("web/nexus-web/packaging/build-deb.sh"))
        self.assertIn("NEXUS_SUITE_VERSION", read("packages/nexus-suite/build-deb.sh"))

    def test_all_approved_backup_slices_exist(self):
        for path in REQUIRED:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), f"Missing integrated slice: {path}")

    def test_auth_routes_and_fleet_are_not_mocked_or_duplicated(self):
        auth = read("services/nexus-auth/src/nexus_auth.py")
        tree = ast.parse(auth)
        self.assertEqual(sum(isinstance(item, ast.ClassDef) and item.name == "AuthError"
                             for item in tree.body), 1)
        for route in ("clients", "start-file", "progress", "history", "diagnostics"):
            expected = f"if path == '/api/v1/private/backup/urbackup/{route}':"
            self.assertEqual(auth.count(expected), 1, route)
        self.assertIn("urbackup_start_full_file = _ub_clients.request_full_file_backup", auth)
        self.assertIn("urbackup_log_diagnostics = _ub_clients.fetch_file_log_diagnostics", auth)
        # The dashboard only consumes observed, one-time client data.
        app = read("web/nexus-web/src/App.tsx")
        self.assertIn("api.urbackupClients(csrf,username,oneTimePassword)", app)
        self.assertIn("buildBackupFleetOverview(observed, Math.floor(Date.now()/1000))", app)
        self.assertEqual(app.count("<BackupFleetOverview report={clientStatus}"), 1)
        self.assertIn("selectedClientId={selectedClientId} onSelectClient={setSelectedClientId}", app)

    def test_urbackup_provider_uses_fixed_loopback_and_read_only_log_summary(self):
        api = read("services/nexus-auth/src/nexus_urbackup_clients.py")
        ast.parse(api)
        for needle in (
            'HOST = "127.0.0.1"',
            'PORT = 55414',
            'set(values) != {"ses", "ll"}',
            'values.get("ll") != "1"',
            'api("logs", {"ses": ses, "ll": "1"})',
            '"raw_messages_read": False',
            '"raw_paths_included": False',
            '"restore_verified": False',
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, api)
        self.assertNotIn('api("logs", {"ses": ses, "logid"', api)

    def test_full_debian_ci_follows_manifest_instead_of_an_old_release(self):
        ci = read(".github/workflows/suite-ci.yml")
        self.assertNotIn("alpha3-25", ci)
        self.assertNotIn("nexus-core_0.1.0-15_all.deb", ci)
        self.assertIn("source installer/packaging/versions.env", ci)
        self.assertIn("NEXUS_SUITE_VERSION", ci)
        self.assertIn("NEXUS_CORE_VERSION", ci)
        self.assertIn("--env NEXUS_SUITE_VERSION=", ci)
        self.assertIn("test -d /var/lib/nexus-smb-stage", ci)
        self.assertNotIn("test ! -e /var/lib/nexus-smb-stage", ci)

    def test_fast_build_gates_real_feature_tests_and_full_build_remains_default(self):
        script = read("build-next-deb.sh")
        # Run the actual Auth suite, rather than checking for an obsolete
        # file-specific test selector removed when Alpha3-46 expanded coverage.
        self.assertNotIn("test_b012_urbackup_clients.py", script)
        self.assertIn("python3 -m unittest discover -s services/nexus-auth/tests -v", script)
        for needle in (
            'MODE="${1:---full}"',
            'npm run typecheck',
            'tests/backupFleetOverview.test.ts',
            'tests/BackupFleetOverview.test.tsx',
            'tests/BackupJobDiagnostics.test.tsx',
            'python3 -m unittest discover -s services/nexus-auth/tests -q',
            'sha256sum -c',
            'cmp --',
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, script)


if __name__ == "__main__":
    unittest.main()
