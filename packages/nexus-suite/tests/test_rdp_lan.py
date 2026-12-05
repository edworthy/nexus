"""Relay admission tests without a real network connection."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location("rdp_lan_test", Path(__file__).resolve().parents[1] / "assets/nexus_rdp_lan.py")
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)
POLICY = {"address": "192.168.100.8", "network": "192.168.100.0/24", "interface": "eth0"}


class RdpLanTests(unittest.TestCase):
    def test_only_same_subnet_with_current_matching_policy(self):
        module = SimpleNamespace(peer_allowed=Mock(return_value=True), read_policy=Mock(return_value=POLICY))
        self.assertTrue(relay.permitted(module, POLICY, "192.168.100.2"))
        module.peer_allowed.return_value = False
        self.assertFalse(relay.permitted(module, POLICY, "192.168.101.2"))

    def test_changed_management_or_rdp_pin_is_refused(self):
        module = SimpleNamespace(peer_allowed=Mock(return_value=True), read_policy=Mock())
        for results in ([None], [POLICY, None], [POLICY, {**POLICY, "interface": "eth1"}]):
            module.read_policy.side_effect = results
            self.assertFalse(relay.permitted(module, POLICY, "192.168.100.2"))
        module.read_policy.side_effect = OSError("unavailable")
        self.assertFalse(relay.permitted(module, POLICY, "192.168.100.2"))


if __name__ == "__main__":
    unittest.main()
