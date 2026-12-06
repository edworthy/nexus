"""Alpha3-57: source gate for read-only selected-client backup version inventory."""
import ast
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT/path).read_text(encoding="utf-8")


class Alpha357VersionGate(unittest.TestCase):
    def test_release_train_and_runtime_dependencies(self):
        manifest=read("installer/packaging/versions.env")
        self.assertIn("NEXUS_SUITE_VERSION=0.1.0~alpha3-57",manifest)
        self.assertIn("NEXUS_WEB_VERSION=0.1.0-42",manifest)
        self.assertIn("NEXUS_AUTH_VERSION=0.1.0-28",manifest)
        self.assertIn("NEXUS_LINUX_CLIENT_VERSION=0.1.0-6",manifest)
        self.assertIn("Depends: nexus-auth (>= 0.1.0-28)",
                      read("web/nexus-web/packaging/build-deb.sh"))

    def test_only_one_client_get_versions_no_restore_mutation(self):
        adapter=read("services/nexus-auth/src/nexus_urbackup_clients.py")
        auth=read("services/nexus-auth/src/nexus_auth.py")
        ast.parse(adapter);ast.parse(auth)
        self.assertIn('"backups"',adapter)
        self.assertIn('if action == "backups":',adapter)
        self.assertIn('{"ses", "sa", "clientid"}',adapter)
        self.assertIn('values.get("sa") != "backups"',adapter)
        self.assertIn('method != "GET"',adapter)
        self.assertIn("def fetch_file_backup_versions(",adapter)
        self.assertIn("MAX_RETURNED_VERSIONS = 50",adapter)
        self.assertIn('"backup_integrity_verified": False',adapter)
        self.assertIn('"file_contents_included": False',adapter)
        self.assertIn('"restore_verified": False',adapter)
        self.assertIn('"privileged_actions": False',adapter)
        self.assertNotIn('"filesdl"',adapter.split("ALLOWED_ACTIONS =",1)[1].split("\n",1)[0])
        self.assertNotIn('"zipdl"',adapter.split("ALLOWED_ACTIONS =",1)[1].split("\n",1)[0])
        self.assertEqual(auth.count(
            "if path == '/api/v1/private/backup/urbackup/versions':"),1)
        self.assertIn("urbackup_file_versions = _ub_clients.fetch_file_backup_versions",auth)
        self.assertIn("_urbackup_lookup_slots.acquire(blocking=False)",auth)
        self.assertIn("if user['role'] != 'owner':",auth)
        self.assertIn("hmac.compare_digest(supplied, user['csrf'])",auth)

    def test_console_wires_one_time_metadata_only_browser(self):
        browser=read("web/nexus-web/src/BackupVersionList.tsx")
        validator=read("web/nexus-web/src/backupVersions.ts")
        wizard=read("web/nexus-web/src/SafeFileRestoreWizard.tsx")
        api=read("web/nexus-web/src/api.ts")
        for token in ("Read backup versions","Version-reader password (one-time)",
                      "Select version","delete_pending","file_versions",
                      "browse_backups","setPassword('')"):
            self.assertIn(token,browser)
        self.assertIn("parseSelectedFileVersions",validator)
        self.assertIn("restore_verified!==false",validator)
        self.assertIn("credentials_stored!==false",validator)
        self.assertIn("onSelectVersion",wizard)
        self.assertIn("<BackupVersionList",wizard)
        self.assertIn("urbackupFileVersions",api)
        for forbidden in ("localStorage","sessionStorage","filesdl","zipdl",
                          "restore-start","fetch(","XMLHttpRequest"):
            self.assertNotIn(forbidden,browser)
        self.assertNotIn("fetch(","web/nexus-web/src/BackupVersionList.tsx")

    def test_test_gate_runs_preflight_and_fast(self):
        script=read("build-next-deb.sh")
        for value in ("test_alpha3_57_versions.py",
                      "test_alpha3_57_file_versions.py",
                      "tests/backupVersions.test.ts",
                      "tests/BackupVersionList.test.tsx"):
            self.assertIn(value,script)
        self.assertIn("test_backup_version_listing_is_owner_scoped",
                      read("services/nexus-auth/tests/test_auth.py"))
        self.assertIn("test_only_fixed_read_only_api_shape_is_allowed",
                      read("services/nexus-auth/tests/test_alpha3_57_file_versions.py"))


if __name__=="__main__":
    unittest.main()
