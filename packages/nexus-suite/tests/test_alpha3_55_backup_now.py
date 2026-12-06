"""Alpha3-55 preflight: Back Up Now uses existing restricted APIs, never unconfirmed cancellation."""
import re
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[3]

def read(name):
    return (ROOT/name).read_text(encoding="utf-8")


class BackupNowIntegrationTests(unittest.TestCase):
    def test_versions_and_regression_tests(self):
        manifest=read("installer/packaging/versions.env")
        self.assertRegex(manifest,r"NEXUS_SUITE_VERSION=0\.1\.0~alpha3-(?:5[5-9]|[6-9][0-9]|\d{3,})")
        self.assertRegex(manifest,r"NEXUS_WEB_VERSION=0\.1\.0-(?:4[0-9]|[5-9][0-9]|\d{3,})")
        self.assertRegex(manifest,r"NEXUS_LINUX_CLIENT_VERSION=0\.1\.0-(?:[5-9]|[1-9][0-9]+)")
        test_source=read("web/nexus-web/tests/backupNow.test.ts")
        self.assertIn("never claims completion for 100%",test_source)
        self.assertIn("provider_problem",test_source)
        ui_test=read("web/nexus-web/tests/App.test.tsx")
        self.assertIn("offers an opt-in Back Up Now watch",ui_test)

    def test_monitor_is_opt_in_bounded_and_stops_on_navigation(self):
        app=read("web/nexus-web/src/App.tsx")
        component=read("web/nexus-web/src/WindowsFirstBackup.tsx")
        helper=read("web/nexus-web/src/backupNow.ts")
        self.assertIn("Back Up Now",app)
        self.assertIn('aria-label="Backup now"',component)
        self.assertIn("setWatchConsent",component)
        self.assertIn("watchConsent",component)
        self.assertIn("Date.now()+180000",component)
        self.assertIn("window.setInterval",component)
        self.assertIn("window.clearInterval",component)
        self.assertIn("window.clearTimeout",component)
        self.assertIn("visibilitychange",component)
        self.assertIn("watchVersion.current++",component)
        self.assertIn("watcher.current=null",component)
        self.assertIn("stopWatching()",component)
        self.assertIn("Stop watching (backup continues)",component)
        self.assertIn("urbackupFileProgress",component)
        self.assertIn("urbackupFileHistory",component)
        self.assertIn("independentlyVerified:false",helper)
        self.assertIn("restoreVerified:false",helper)
        self.assertIn("Even 100% progress is not completion proof.",helper)
        self.assertNotIn("localStorage",component)
        self.assertNotIn("sessionStorage",component)
        self.assertNotIn("stop_backup",component)
        self.assertNotIn("fetch('http://",component)

    def test_server_routes_are_existing_owner_scoped_actions(self):
        auth=read("services/nexus-auth/src/nexus_auth.py")
        adapter=read("services/nexus-auth/src/nexus_urbackup_clients.py")
        for endpoint in ("start-file","progress","history"):
            self.assertEqual(auth.count(
                "if path == '/api/v1/private/backup/urbackup/"+endpoint+"':"),1)
        self.assertIn("if user['role'] != 'owner':",auth)
        self.assertIn("hmac.compare_digest(supplied, user['csrf'])",auth)
        self.assertIn("_urbackup_start_last[0]",auth)
        self.assertIn("Only read-only progress queries are permitted",adapter)
        self.assertIn("ALLOWED_START_CONFIRMATIONS",adapter)
        self.assertNotIn('"stop_backup"',re.search(
            r"ALLOWED_ACTIONS\s*=\s*\{.*?\}",adapter,re.DOTALL).group(0))

    def test_tray_is_only_a_shortcut_to_authenticated_interface(self):
        tray=read("packages/nexus-linux-client/src/client_tray.py")
        self.assertIn("Back Up Now… (confirm in console)",tray)
        self.assertIn("self.open_console",tray)
        self.assertNotIn("subprocess.run([CLI",tray)
        self.assertNotIn('urbackupclientctl start',tray)
        self.assertIn("urbackupFileProgress",read("web/nexus-web/src/api.ts"))


if __name__ == "__main__":
    unittest.main()
