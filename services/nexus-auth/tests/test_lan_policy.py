"""Read-only policy fixtures; no actual listener or host configuration."""
import importlib.util
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("nexus_lan_test", Path(__file__).resolve().parents[1] / "src/nexus_lan.py")
lan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lan)
LAN = {"address": "192.168.100.8", "network": "192.168.100.0/24", "interface": "enp1s0"}
OTHER = {"address": "10.10.0.8", "network": "10.10.0.0/24", "interface": "enp2s0"}


class LanPolicyTests(unittest.TestCase):
    def test_single_default_and_ambiguous_interfaces(self):
        self.assertEqual(lan.default_candidate([LAN], []), LAN)
        self.assertEqual(lan.default_candidate([LAN, OTHER], [{"dev": "enp1s0"}]), LAN)
        self.assertIsNone(lan.default_candidate([LAN, OTHER], []))
        self.assertIsNone(lan.default_candidate([LAN, OTHER], [{"dev": "enp1s0"}, {"dev": "enp2s0"}]))

    def test_duplicates_and_unassigned_addresses_refused(self):
        for address, rows in ((LAN["address"], [LAN, LAN]), ("192.168.100.9", [LAN])):
            with self.assertRaises(ValueError):
                lan.select(address, rows)

    def test_peer_restriction(self):
        self.assertTrue(lan.peer_allowed(LAN, "192.168.100.12"))
        for peer in ("192.168.101.1", "203.0.113.2", "127.0.0.1", "192.168.100.0",
                     "192.168.100.255", "::1", "invalid"):
            with self.subTest(peer=peer):
                self.assertFalse(lan.peer_allowed(LAN, peer))
        self.assertFalse(lan.peer_allowed({"network": "0.0.0.0/0"}, "192.168.100.2"))
        self.assertFalse(lan.peer_allowed({"network": "203.0.113.0/24"}, "203.0.113.2"))

    def test_discovery_rejects_public_large_and_host_only_prefixes(self):
        def addr(ip, prefix):
            return {"local": ip, "prefixlen": prefix, "scope": "global", "family": "inet"}
        rows = [{"ifname": "enp1s0", "addr_info": [addr("192.168.100.8", 24),
                 addr("203.0.113.10", 24), addr("10.0.0.1", 8), addr("10.1.1.1", 32)]}]
        with patch.object(lan.subprocess, "run") as run:
            run.return_value.stdout = json.dumps(rows)
            self.assertEqual(lan.candidates(), [LAN])


if __name__ == "__main__":
    unittest.main()
