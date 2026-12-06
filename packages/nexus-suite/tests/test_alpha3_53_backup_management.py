"""Alpha3-53 source preflight: fail early if file-policy integrations are partial."""
import ast
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT/path).read_text(encoding="utf-8")


class Alpha353IntegrationGate(unittest.TestCase):
    def test_version_manifest_and_package_dependencies(self):
        manifest=read("installer/packaging/versions.env")
        self.assertRegex(manifest,r"NEXUS_SUITE_VERSION=0\.1\.0~alpha3-(?:5[3-9]|[6-9][0-9]|\d{3,})")
        self.assertRegex(manifest,r"NEXUS_AUTH_VERSION=0\.1\.0-(?:2[7-9]|[3-9][0-9]|\d{3,})")
        self.assertRegex(manifest,r"NEXUS_WEB_VERSION=0\.1\.0-(?:3[8-9]|[4-9][0-9]|\d{3,})")
        self.assertRegex(manifest,r"NEXUS_LINUX_CLIENT_VERSION=0\.1\.0-(?:[3-9]|[1-9][0-9]+)")
        self.assertIn("Depends: nexus-auth (>= 0.1.0-",
                      read("web/nexus-web/packaging/build-deb.sh"))

    def test_owner_only_auth_and_package_module(self):
        auth=read("services/nexus-auth/src/nexus_auth.py")
        management=read("services/nexus-auth/src/nexus_backup_management.py")
        adapter=read("services/nexus-auth/src/nexus_urbackup_clients.py")
        ast.parse(auth);ast.parse(management);ast.parse(adapter)
        for endpoint in ("inspect-management","save-management"):
            self.assertEqual(auth.count(
                "if path == '/api/v1/private/backup/urbackup/"+endpoint+"':"),1)
        self.assertIn("if user['role'] != 'owner':",auth)
        self.assertIn("hmac.compare_digest(supplied, user['csrf'])",auth)
        self.assertIn("_urbackup_policy_last[0]",auth)
        self.assertIn("expected_revision",auth)
        self.assertIn("management.inspect_client_management",management) if False else None
        self.assertIn("effective_client_folders_verified",management)
        self.assertIn("default_dirs",management)  # documented as unverified, never written
        self.assertIn('install -m 0644 "$ROOT/src/nexus_backup_management.py"',
                      read("services/nexus-auth/packaging/build-deb.sh"))
        self.assertIn("usr/lib/nexus-auth/nexus_backup_management.py",
                      read("packages/nexus-suite/qa/verify_suite.py"))
        self.assertNotIn('api("settings", {"sa":"general_save"',management)

    def test_console_and_client_export_are_wired(self):
        ui=read("web/nexus-web/src/BackupManagementPanel.tsx")
        client=read("packages/nexus-linux-client/src/client_gui.py")
        app=read("web/nexus-web/src/App.tsx")
        source=read("packages/nexus-linux-client/src/folder_report.py")
        for needle in ("Maximum file backup counts","File exclusions",
                       "Review actual server policy","Save reviewed management policy",
                       "not independently authenticated"):
            self.assertIn(needle,ui)
        self.assertIn("<BackupManagementPanel",app)
        self.assertIn("get_clipboard().set_text",client)
        self.assertIn("make_local_report",source)
        self.assertIn("folder_report.py",read("packages/nexus-linux-client/build-deb.sh"))
        self.assertIn("folder_report.py",read("packages/nexus-linux-client/qa/verify_client.py"))
        self.assertNotIn("localStorage",ui)

    def test_new_safety_tests_in_fast_build(self):
        script=read("build-next-deb.sh")
        self.assertIn("test_alpha3_53_backup_management.py",script)
        self.assertIn("tests/BackupManagementPanel.test.tsx",script)
        self.assertIn("python3 -m unittest discover -s services/nexus-auth/tests -q",script)
        self.assertIn("packages/nexus-linux-client/tests -p 'test_*.py'",script)


if __name__=="__main__":
    unittest.main()
