"""Alpha3-47: execute the real preflight without Node, NPM or dpkg-deb.

This verifies the *running command*, not only old literal strings in build
scripts. It never assembles a DEB, installs a package or modifies services.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "build-next-deb.sh"


class FastBuildPreflightTests(unittest.TestCase):
    def test_shell_parses_with_bash(self):
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)

    def test_default_mode_remains_full(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('MODE="${1:---full}"', source)
        self.assertIn('if [[ "$MODE" == "--preflight" ]]; then', source)
        self.assertIn("npm run typecheck", source)
        self.assertIn("npm run build:assets", source)
        self.assertIn("sha256sum -c", source)
        self.assertIn("cmp --", source)

    @unittest.skipIf(os.geteuid() == 0, "Build script deliberately rejects root")
    def test_preflight_runs_with_python_only_and_creates_no_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir()
            for name, target in (
                ("bash", shutil.which("bash")),
                ("python3", sys.executable),
                ("dirname", shutil.which("dirname")),
            ):
                self.assertTrue(target, name)
                (bindir / name).symlink_to(Path(target).resolve())
            # Node, NPM, dpkg-deb and sha256sum are intentionally NOT in PATH.
            environment = dict(os.environ)
            environment["PATH"] = str(bindir)
            result = subprocess.run(
                [str(bindir / "bash"), str(SCRIPT), "--preflight"],
                cwd=ROOT, env=environment,
                capture_output=True, text=True, timeout=45,
                check=False,
            )
            self.assertEqual(result.returncode, 0,
                             result.stdout + "\n" + result.stderr)
            self.assertIn("PREFLIGHT PASSED", result.stdout)
            self.assertIn("No Node modules were installed", result.stdout)
            self.assertNotIn("Built and verified:", result.stdout)
            self.assertNotIn("Building one audited Nexus Suite", result.stdout)


if __name__ == "__main__":
    unittest.main()
