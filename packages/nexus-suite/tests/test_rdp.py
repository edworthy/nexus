"""No systemd, package installation, user changes or real remote listeners."""
import importlib.machinery
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "assets/nexus-rdp"
LOADER = importlib.machinery.SourceFileLoader("nexus_rdp_test", str(SOURCE))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
rdp = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(rdp)


class RdpPolicyTests(unittest.TestCase):
    def test_exact_loopback_listener_required(self):
        self.assertTrue(rdp.local_listener_only(["127.0.0.1:3389"]))
        for bad in ([], ["0.0.0.0:3389"], ["*:3389"], ["[::]:3389"],
                    ["127.0.0.1:3389", "192.168.1.1:3389"]):
            self.assertFalse(rdp.local_listener_only(bad))

    def test_ini_rewrite_preserves_xorg_repeated_parameters_and_removes_proxies(self):
        original = "[Globals]\nport=3389\n[Channels]\nrdpdr=true\n[Xorg]\nparam=one\nparam=two\n[vnc-any]\nip=ask\n"
        out = rdp.rewrite_ini(original, {"globals": {"port": "tcp://127.0.0.1:3389",
                              "security_layer": "tls"}, "channels": {"rdpdr": "false"}},
                              keep={"globals", "channels", "xorg"})
        self.assertIn("port=tcp://127.0.0.1:3389\n", out)
        self.assertIn("security_layer=tls\n", out)
        self.assertIn("rdpdr=false\n", out)
        self.assertIn("param=one\nparam=two\n", out)
        self.assertNotIn("vnc-any", out)
        self.assertNotIn("ip=ask", out)

    def test_duplicate_or_missing_security_sections_refused(self):
        for text in ("[Globals]\nport=3389\nPort=1234\n",
                     "[Globals]\nport=3389\n[GLOBALS]\n",
                     "[Other]\nport=3389\n"):
            with self.subTest(text=text), self.assertRaises(rdp.Refused):
                rdp.rewrite_ini(text, {"globals": {"port": "safe"}})

    def test_no_privileged_changes_without_confirmation(self):
        with patch.object(rdp.os, "geteuid", return_value=0), \
             patch.object(rdp, "install") as install, \
             patch.object(rdp, "enable") as enable, \
             patch.object(rdp, "stop_and_mask") as stop:
            for action in ("install", "enable", "disable"):
                self.assertEqual(rdp.main([action, "--confirm", "YES"]), 2)
            install.assert_not_called()
            enable.assert_not_called()
            stop.assert_not_called()

    def test_root_and_service_accounts_refused_before_start(self):
        for uid in (0, 999, 65534):
            with patch.object(rdp, "managed"), \
                 patch.object(rdp.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=uid, pw_shell="/bin/bash")), \
                 patch.object(rdp, "system") as system:
                with self.assertRaises(rdp.Refused):
                    rdp.enable("test")
                system.assert_not_called()

    def test_unexpected_listener_after_start_masks_both_services(self):
        with patch.object(rdp, "managed"), \
             patch.object(rdp.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1000, pw_shell="/bin/bash")), \
             patch.object(rdp, "listeners", side_effect=[[], ["0.0.0.0:3389"]]), \
             patch.object(rdp, "run"), patch.object(rdp, "verify_policy"), \
             patch.object(rdp, "system"), patch.object(rdp, "stop_and_mask") as stop:
            with self.assertRaises(rdp.Refused):
                rdp.enable("test")
            stop.assert_called_once()

    def test_start_failure_masks_both_services(self):
        with patch.object(rdp, "managed"), \
             patch.object(rdp.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1000, pw_shell="/bin/bash")), \
             patch.object(rdp, "listeners", return_value=[]), \
             patch.object(rdp, "run"), patch.object(rdp, "verify_policy"), \
             patch.object(rdp, "system", side_effect=OSError("failed")), \
             patch.object(rdp, "stop_and_mask") as stop:
            with self.assertRaises(OSError):
                rdp.enable("test")
            stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
