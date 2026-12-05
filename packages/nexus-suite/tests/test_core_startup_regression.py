"""Regression guards for the consolidated Suite Core startup."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]


class SuiteCoreStartupTests(unittest.TestCase):
    def test_suite_creates_smb_status_group_before_service_start(self):
        source = (ROOT / "packages/nexus-suite/packaging/assemble.py").read_text()
        group = "groupadd --system nexus-smb-status"
        self.assertIn(group, source)
        self.assertLess(source.index(group), source.index("deb-systemd-invoke start nexus-core.service"))

    def test_suite_configures_staged_preview_access_before_core_start(self):
        source = (ROOT / "packages/nexus-suite/packaging/assemble.py").read_text()
        status = "/usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_stage.py status-access"
        first_start = "deb-systemd-invoke start nexus-core.service nexus-recovery.service"
        self.assertIn(status, source)
        self.assertLess(source.index(status), source.index(first_start))
        self.assertIn("if ! " + status, source)
        self.assertIn("warn 'SMB staged-preview status unavailable", source)

    def test_core_requires_smb_status_group(self):
        source = (ROOT / "services/nexus-core/packaging/build-deb.sh").read_text()
        self.assertIn("SupplementaryGroups=nexus-smb-status", source)

    def test_fast_mode_keeps_full_verification(self):
        source = (ROOT / "build-next-deb.sh").read_text()
        self.assertIn('MODE="${1:---full}"', source)
        self.assertIn('if [[ "$MODE" == "--full" ]]; then', source)
        self.assertIn('npm run typecheck', source)
        self.assertIn('sha256sum -c', source)


if __name__ == "__main__":
    unittest.main()
