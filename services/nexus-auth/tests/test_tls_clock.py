"""Use throwaway OpenSSL certificates, never real Nexus identity or system time."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("nexus_test_lan_clock", Path(__file__).resolve().parents[1] / "src/nexus_lan.py")
lan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lan)


class CertificateClockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.cert = Path(cls.directory.name) / "cert.pem"
        key = Path(cls.directory.name) / "key.pem"
        subprocess.run(["/usr/bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-days", "365", "-subj", "/CN=nexus", "-addext",
                        "subjectAltName=IP:192.168.100.161,DNS:nexus,DNS:nexus.local",
                        "-keyout", str(key), "-out", str(cls.cert)], check=True, capture_output=True)
        cls.now = int(time.time()) + 1
        cls.original = cls.cert.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def report(self, **kwargs):
        return lan.certificate_report(self.cert, kwargs.pop("address", "192.168.100.161"),
                                      now=kwargs.pop("now", self.now), **kwargs)

    def test_valid_ip_and_hostname(self):
        result = self.report(names=("nexus", "nexus.local"))
        self.assertEqual(result["state"], "valid")
        self.assertGreater(result["days_remaining"], 360)
        self.assertEqual(len(result["fingerprint"]), 95)

    def test_clock_reset_and_correction_preserves_identity(self):
        before = self.report()["not_before"]
        self.assertEqual(self.report(now=before - 200*86400)["state"], "not_yet_valid")
        self.assertEqual(self.report()["state"], "valid")
        self.assertEqual(self.cert.read_bytes(), self.original)

    def test_expired(self):
        self.assertEqual(self.report(now=self.report()["not_after"] + 1)["state"], "expired")

    def test_wrong_ip_and_name(self):
        self.assertEqual(self.report(address="192.168.100.162")["state"], "ip_or_chain_invalid")
        self.assertEqual(self.report(names=("other.local",))["state"], "hostname_or_chain_invalid")

    def test_missing_and_malformed(self):
        self.assertEqual(lan.certificate_report(self.cert.parent / "missing.pem", "192.168.100.161")["state"], "missing")
        bad = self.cert.parent / "bad.pem"
        bad.write_text("not a certificate")
        self.assertEqual(lan.certificate_report(bad, "192.168.100.161")["state"], "unreadable")

    def test_release_clock_floor(self):
        self.assertFalse(lan.clock_plausible(lan.BUILD_CLOCK_FLOOR - 1))
        self.assertTrue(lan.clock_plausible(lan.BUILD_CLOCK_FLOOR))

    def test_noninteractive_ambiguous_lan_does_not_prompt(self):
        rows = [{"address": "192.168.100.161", "network": "192.168.100.0/24", "interface": "wlan0"},
                {"address": "10.1.0.20", "network": "10.1.0.0/24", "interface": "eth0"}]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(lan, "POLICY", Path(tmp) / "lan.json"), \
             patch.object(lan.os, "geteuid", return_value=0), \
             patch.object(lan, "candidates", return_value=rows), \
             patch.object(lan.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "[]", "")), \
             patch.object(lan, "write_policy") as write, \
             patch("builtins.input", side_effect=AssertionError("must not prompt")), \
             patch("sys.argv", ["nexus_lan.py", "--auto-default"]):
            self.assertEqual(lan.main(), 0)
            write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
