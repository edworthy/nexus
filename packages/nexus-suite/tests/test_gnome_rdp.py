"""Native provider policy tests; never touch systemd, APT or nftables."""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / "assets/nexus-gnome-rdp"
loader = importlib.machinery.SourceFileLoader("nexus_gnome_rdp_test", str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
rdp = importlib.util.module_from_spec(spec)
loader.exec_module(rdp)
POLICY = {"address": "192.168.100.161", "network": "192.168.100.0/24", "interface": "wlp3s0"}


class NativePolicyTests(unittest.TestCase):
    def test_guard_scoped_to_rdp(self):
        rule = rdp.rules(POLICY)
        self.assertIn('iifname "wlp3s0" ip saddr 192.168.100.0/24 ip daddr 192.168.100.161 tcp dport 3389 accept', rule)
        self.assertIn("tcp dport 3389 drop", rule)
        self.assertIn("udp dport 3389 drop", rule)
        self.assertNotIn("flush", rule)
        self.assertNotIn("8768", rule)

    def test_untrusted_interfaces_and_networks_refused(self):
        for value in ({**POLICY, "interface": 'eth0" drop'},
                      {**POLICY, "network": "0.0.0.0/0"},
                      {**POLICY, "network": "192.168.101.0/24"},
                      {**POLICY, "network": "203.0.113.0/24", "address": "203.0.113.1"}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rdp.rules(value)

    def test_status_only_parses_nonsecret_fields(self):
        fp = ":".join(["AB"]*32)
        data = rdp.parse_native_status(f"RDP:\n Port: 3389\n TLS fingerprint: {fp}\n Username: (hidden)\n Password: (hidden)\n TLS key: /private/key\n")
        self.assertEqual(data, {"certificate_fingerprint": fp, "port": 3389, "credentials_configured": True})
        self.assertFalse(rdp.parse_native_status("Port: 3389\nUsername: (empty)\nPassword: (empty)")["credentials_configured"])

    def test_xrdp_conflict_stops_native_prepare(self):
        with patch.object(rdp, "idle", side_effect=lambda unit: unit != "xrdp.service"):
            with self.assertRaises(rdp.Refused):
                rdp.require_no_xrdp()

    def test_guard_failure_stops_native_only(self):
        with patch.object(rdp, "unit", return_value={"ActiveState": "active"}), \
             patch.object(rdp, "marker", side_effect=rdp.Refused("changed")), \
             patch.object(rdp, "system") as system:
            with self.assertRaises(rdp.Refused):
                rdp.guard_check()
            system.assert_called_once_with("stop", rdp.GRD)


if __name__ == "__main__":
    unittest.main()
