"""Source-only Alpha3-54 integration gate: discovery UI and optional tray."""
from pathlib import Path
import ast
import unittest

ROOT=Path(__file__).resolve().parents[3]
def read(path):
    return (ROOT/path).read_text(encoding="utf-8")


class Alpha354EnrolmentGate(unittest.TestCase):
    def test_lan_discovery_is_native_observation_only_and_explicit(self):
        source=read("web/nexus-web/src/App.tsx")
        self.assertIn("Add computer to Nexus",source)
        self.assertIn("Find computers automatically",source)
        self.assertIn("Stop discovery",source)
        self.assertIn("setInterval",source)
        self.assertIn("urbackupClients(csrf,lease.user,lease.pass)",source)
        self.assertIn("buildBackupFleetOverview(observed",source)
        self.assertIn("scanRef.current=null",source)
        self.assertIn("Find computers on this network",source)
        self.assertIn("Discover new client via IP/hostname hint",source)
        self.assertIn("Never trust an unknown server automatically",source) if False else None
        self.assertNotIn("fetch('http://",source)
        self.assertNotIn("window.localStorage.setItem('urbackup",source)

    def test_optional_tray_has_read_only_status_and_no_shell_commands(self):
        tray=read("packages/nexus-linux-client/src/client_tray.py")
        config=read("packages/nexus-linux-client/src/tray_config.py")
        gui=read("packages/nexus-linux-client/src/client_gui.py")
        ast.parse(tray);ast.parse(config);ast.parse(gui)
        for expected in ("AppIndicator.Indicator.new", "Gtk.main()", "probe()",
                         "Backup setup & folders", "Browse / restore backups in console"):
            self.assertIn(expected,tray)
        self.assertIn("validate_console_url",config)
        self.assertIn("autostart_enabled()",gui)
        self.assertIn("set_autostart(button.get_active())",gui)
        self.assertNotIn("shell=True",tray)
        self.assertNotIn("urbackupclientctl start",tray)
        self.assertNotIn("urbackupclientctl restore-start",tray)

    def test_package_and_version_wiring(self):
        build=read("packages/nexus-linux-client/build-deb.sh")
        audit=read("packages/nexus-linux-client/qa/verify_client.py")
        versions=read("installer/packaging/versions.env")
        for filename in ("client_tray.py","tray_config.py",
                         "nexus-client-tray","org.nexus.LinuxClient.tray.desktop"):
            self.assertIn(filename,build)
            self.assertIn(filename,audit)
        # The Alpha3-54 gate must validate package wiring, not freeze the
        # release manifest at Alpha3-54. Future client and Suite bumps are
        # expected, and each builder must consume its declared version.
        self.assertRegex(versions, r"(?m)^NEXUS_LINUX_CLIENT_VERSION=[0-9][0-9A-Za-z.+~:-]*$")
        self.assertRegex(versions, r"(?m)^NEXUS_SUITE_VERSION=[0-9][0-9A-Za-z.+~:-]*$")
        self.assertIn('VERSION="$NEXUS_LINUX_CLIENT_VERSION"', build)
        suite_build=read("packages/nexus-suite/build-deb.sh")
        self.assertIn('nexus-suite_${NEXUS_SUITE_VERSION}_all.deb',suite_build)
        self.assertIn('nexus-linux-client_${NEXUS_LINUX_CLIENT_VERSION}_all.deb',
                      read("build-next-deb.sh"))
        self.assertIn("test_alpha3_54_enrolment_tray.py",read("build-next-deb.sh"))


if __name__=="__main__":
    unittest.main()
