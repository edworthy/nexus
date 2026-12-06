"""Alpha3-51 source gate that requires no GTK/runtime package installation."""
from pathlib import Path
import ast
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "packages/nexus-linux-client/src"


class ClientPackagingGate(unittest.TestCase):
    def test_source_parses_and_contains_no_shell_or_network_writer(self):
        for name in ("client_core.py", "client_presentation.py", "client_gui.py", "add_folder.py", "client_pair.py", "pair_server.py", "folder_report.py", "tray_config.py", "client_tray.py"):
            source = (SRC / name).read_text()
            ast.parse(source)
            self.assertNotIn("shell=True", source)
            self.assertNotIn("os.system(", source)
            self.assertNotIn("eval(", source)
        gui = (SRC / "client_gui.py").read_text()
        self.assertIn("Gtk.FileDialog", gui)
        self.assertIn("Gtk.CheckButton", gui)
        self.assertIn('PKEXEC, HELPER, "--path", selected', gui)
        self.assertNotIn("urbackupclientctl add-backupdir", gui)

    def test_policy_requires_admin_for_one_fixed_operation(self):
        policy = ET.parse(SRC / "org.nexus.linux-client.policy")
        action = policy.find("./action[@id='org.nexus.linux-client.add-folder']")
        self.assertIsNotNone(action)
        self.assertEqual(action.findtext("./defaults/allow_active"), "auth_admin")
        self.assertEqual(action.findtext("./defaults/allow_any"), "no")
        annotations = {el.attrib["key"]: el.text for el in action.findall("annotate")}
        self.assertEqual(annotations["org.freedesktop.policykit.exec.path"],
                         "/usr/lib/nexus-linux-client/add_folder.py")
        self.assertEqual(annotations["org.freedesktop.policykit.exec.argv1"], "--path")

    def test_version_and_build_wiring(self):
        manifest = (ROOT / "installer/packaging/versions.env").read_text()
        # The standalone client has a version independent of the server suite.
        # A historical source gate must not freeze the current release.
        # Validate manifest declarations and their use by real builders.
        self.assertRegex(
            manifest, r"(?m)^NEXUS_LINUX_CLIENT_VERSION=[0-9][0-9A-Za-z.+~:-]*$")
        self.assertRegex(
            manifest, r"(?m)^NEXUS_SUITE_VERSION=[0-9][0-9A-Za-z.+~:-]*$")
        client_build = (ROOT / "packages/nexus-linux-client/build-deb.sh").read_text()
        suite_build = (ROOT / "packages/nexus-suite/build-deb.sh").read_text()
        self.assertIn('VERSION="$NEXUS_LINUX_CLIENT_VERSION"', client_build)
        self.assertIn('nexus-linux-client_${VERSION}_all.deb', client_build)
        self.assertIn('nexus-suite_${NEXUS_SUITE_VERSION}_all.deb', suite_build)
        builder = (ROOT / "build-next-deb.sh").read_text()
        self.assertIn("packages/nexus-linux-client/tests", builder)
        self.assertIn("packages/nexus-linux-client/build-deb.sh", builder)
        self.assertIn("qa/verify_client.py", builder)


if __name__ == "__main__":
    unittest.main()
