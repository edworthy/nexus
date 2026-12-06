"""B016 integration source gate: dark-first console and bounded per-client schedules."""
from pathlib import Path
import ast
import unittest

ROOT = Path(__file__).resolve().parents[3]
def text(path):
    return (ROOT/path).read_text(encoding="utf-8")

class Alpha350ConsoleBackupGate(unittest.TestCase):
    def test_auth_package_includes_policy_helper_and_owner_route(self):
        package=text("services/nexus-auth/packaging/build-deb.sh")
        auth=text("services/nexus-auth/src/nexus_auth.py")
        policy=text("services/nexus-auth/src/nexus_backup_policy.py")
        adapter=text("services/nexus-auth/src/nexus_urbackup_clients.py")
        ast.parse(auth)
        ast.parse(policy)
        ast.parse(adapter)
        self.assertIn('install -m 0644 "$ROOT/src/nexus_backup_policy.py"',package)
        self.assertEqual(auth.count("if path == '/api/v1/private/backup/urbackup/configure-schedule':"),1)
        self.assertIn("if user['role'] != 'owner':",auth)
        self.assertIn("hmac.compare_digest(supplied, user['csrf'])",auth)
        self.assertIn("backup_schedule_cooldown",auth)
        self.assertIn("policy_readback_verified",auth)
        self.assertIn("client_settings_readback",policy)
        self.assertIn("automatic_backups_active",policy)
        self.assertIn('"restore_verified": False',policy)
        self.assertIn('image_letters="C"',policy)
        self.assertIn('HOST = "127.0.0.1"',adapter)

    def test_transport_is_client_only_and_never_changes_global_storage(self):
        source=text("services/nexus-auth/src/nexus_urbackup_clients.py")
        self.assertIn('"settings"',source)
        self.assertIn('values.get("sa") != "clientsettings"',source)
        self.assertIn('values.get("sa") != "clientsettings_save"',source)
        self.assertIn('{"ses", "sa", "t_clientid"}',source)
        self.assertIn('values["image_letters"] != "C"',source)
        self.assertNotIn('api("settings", {"sa":"general_save"',source)

    def test_console_policy_ui_never_proves_backup_restored(self):
        ui=text("web/nexus-web/src/BackupPolicyWizard.tsx")
        self.assertIn("platform==='windows'&&<option value=\"windows_image\"",ui)
        self.assertIn("platform==='linux'&&<p",ui)
        self.assertIn("automatic_backups_active===false",ui)
        self.assertIn("backup_completed===false",ui)
        self.assertIn("restore_verified===false",ui)
        self.assertIn("UrBackup may have applied a change",ui)
        self.assertIn("Configuration password (one-time)",ui)
        self.assertNotIn("localStorage",ui)
        self.assertNotIn("navigator.clipboard",ui)

    def test_dark_is_default_and_light_toggle_survives(self):
        app=text("web/nexus-web/src/App.tsx")
        theme=text("web/nexus-web/src/visual-refresh.css")
        self.assertIn("const [dark,setDark]=useState(true)",app)
        self.assertIn("onClick={()=>setDark(x=>!x)}",app)
        self.assertIn("Switch to light theme",app)
        self.assertIn(".auth-screen{",theme.replace(" ",""))
        self.assertIn(".shell:not(.theme-dark){color-scheme:light}",theme)
        self.assertIn("BackupPolicyWizard",app)

    def test_manifest_and_safety_tests_selected(self):
        versions=text("installer/packaging/versions.env")
        web=text("web/nexus-web/packaging/build-deb.sh")
        build=text("build-next-deb.sh")
        # The Alpha3-50 feature remains required in later alpha builds.
        self.assertRegex(versions,r"NEXUS_SUITE_VERSION=0\.1\.0~alpha3-(?:5[0-9]|[6-9][0-9]|\d{3,})")
        self.assertRegex(versions,r"NEXUS_WEB_VERSION=0\.1\.0-(?:3[7-9]|[4-9][0-9]|\d{3,})")
        self.assertRegex(versions,r"NEXUS_AUTH_VERSION=0\.1\.0-(?:2[6-9]|[3-9][0-9]|\d{3,})")
        self.assertIn("Depends: nexus-auth (>= 0.1.0-",web)
        self.assertIn("test_alpha3_50_backup_console.py",build)
        self.assertIn("python3 -m unittest discover -s services/nexus-auth/tests -q",build)
        self.assertIn("tests/App.test.tsx",build)

if __name__=="__main__":
    unittest.main()
