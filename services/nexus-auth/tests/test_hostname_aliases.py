"""Hostname admission regression tests; no DNS, network or host mutation."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("nexus_lan_names", Path(__file__).resolve().parents[1] / "src/nexus_lan.py")
lan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lan)


class HostnameTests(unittest.TestCase):
    def test_exact_short_hostname_and_local(self):
        with patch.object(lan.socket, "gethostname", return_value="NEXUS"):
            self.assertEqual(lan.hostname_aliases(), ("nexus", "nexus.local"))
        self.assertEqual(lan.hostname_aliases("nas-2"), ("nas-2", "nas-2.local"))

    def test_invalid_or_nonlocal_names_not_admitted(self):
        for name in ("", "localhost", "1234", "192.168.1.2", "nexus.example.com",
                     "evil\n.example", "-nexus", "nexus-", "na_s", "a"*64):
            with self.subTest(name=name):
                self.assertEqual(lan.hostname_aliases(name), ())


if __name__ == "__main__":
    unittest.main()
