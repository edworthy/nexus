"""Browser bootstrap tests; never start systemd or reveal real setup codes."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "src/nexus_auth_setup.py"
SPEC = importlib.util.spec_from_file_location("nexus_auth_setup_test", SOURCE)
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


class BrowserBootstrapTests(unittest.TestCase):
    def test_loopback_config_only(self):
        with tempfile.TemporaryDirectory() as d:
            config = Path(d) / "config.json"
            with patch.object(setup, "CONFIG", config):
                for host, port in (("0.0.0.0", 8768), ("127.0.0.1", 80),
                                   ("127.0.0.1", True), ("::1", 8768)):
                    config.write_text(json.dumps({"bind_host": host, "bind_port": port}))
                    with self.assertRaises(ValueError):
                        setup.endpoint()
                config.write_text(json.dumps({"bind_host": "127.0.0.1", "bind_port": 8768}))
                self.assertEqual(setup.endpoint(), 8768)

    def test_expired_code_refused(self):
        with tempfile.TemporaryDirectory() as d, patch.object(setup.time, "time", return_value=100):
            path = Path(d)
            for expiry, expected in ((99, None), (129, None), (200, "fixture-code")):
                (path / "bootstrap.token").write_text(json.dumps({"token": "fixture-code", "expires": expiry}))
                self.assertEqual(setup.read_code(path), expected)

    def test_noninteractive_or_unprivileged_never_read_setup_code(self):
        for uid, interactive in ((1000, True), (0, False)):
            with patch.object(setup.os, "geteuid", return_value=uid), \
                 patch.object(setup.sys.stdin, "isatty", return_value=interactive), \
                 patch.object(setup.sys.stdout, "isatty", return_value=interactive), \
                 patch.object(setup, "ready") as ready:
                self.assertEqual(setup.main(["--browser"]), 1)
                ready.assert_not_called()

    def test_existing_owner_never_reads_bootstrap(self):
        with patch.object(setup.os, "geteuid", return_value=0), \
             patch.object(setup.sys.stdin, "isatty", return_value=True), \
             patch.object(setup.sys.stdout, "isatty", return_value=True), \
             patch.object(setup, "endpoint", return_value=8768), \
             patch.object(setup, "ready", return_value=(Path("/fixture"), Path("/cert"), None, {"setup_required": False})), \
             patch.object(setup, "access_details"), patch.object(setup, "read_code") as code:
            self.assertEqual(setup.main(["--browser"]), 0)
            code.assert_not_called()


if __name__ == "__main__":
    unittest.main()
