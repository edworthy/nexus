"""Regression tests for Linux Client package selection and missing-file errors."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "qa/verify_client.py"
spec = importlib.util.spec_from_file_location("nexus_client_qa", SCRIPT)
qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qa)


class ClientPackageQaTests(unittest.TestCase):
    def test_default_path_matches_checkout_manifest(self):
        expected = qa.expected_deb()
        self.assertEqual(expected.parent.name, "nexus-client")
        manifest = SCRIPT.parents[3] / "installer/packaging/versions.env"
        version = next(
            line.split("=", 1)[1].strip()
            for line in manifest.read_text().splitlines()
            if line.startswith("NEXUS_LINUX_CLIENT_VERSION=")
        )
        self.assertEqual(expected.name, f"nexus-linux-client_{version}_all.deb")

    def test_absent_deb_fails_before_invoking_dpkg(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / "missing.deb"
            with patch.object(qa, "output") as output:
                with self.assertRaisesRegex(FileNotFoundError, "Build it first"):
                    qa.verify(missing)
                output.assert_not_called()


if __name__ == "__main__":
    unittest.main()
