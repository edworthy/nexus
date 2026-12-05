"""Power policy and WoL tests; no real sleep, hardware, NetworkManager or host changes."""
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

assets = Path(__file__).resolve().parents[1] / "assets"
loader = importlib.machinery.SourceFileLoader("nexus_power_test", str(assets / "nexus-power"))
spec = importlib.util.spec_from_loader(loader.name, loader)
power = importlib.util.module_from_spec(spec)
loader.exec_module(power)

UUID = "11111111-2222-3333-4444-555555555555"
OTHER = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
INTERFACE = "enp1s0"


class PowerTests(unittest.TestCase):
    def test_vendor_blocks_all_sleep_modes(self):
        self.assertEqual((assets / "40-nexus-server.conf").read_text(), power.BLOCK)
        self.assertEqual(power.parse_sleep_config(power.BLOCK), {key: False for key in power.OPTIONS})

    def test_admin_override_detected(self):
        result = power.parse_sleep_config(power.BLOCK + "\n[Sleep]\nAllowSuspend=yes\n")
        self.assertIs(result["AllowSuspend"], True)
        self.assertIs(result["AllowHibernation"], False)

    def test_comments_other_sections_and_unknown_value(self):
        result = power.parse_sleep_config("[Other]\nAllowSuspend=no\n[Sleep]\n#AllowSuspend=no\nAllowHibernation=unknown\n")
        self.assertTrue(all(value is None for value in result.values()))

    def test_existing_masks_reported_without_mutation(self):
        with patch.object(power, "requested_policy", return_value="os_policy"), \
             patch.object(power, "command", return_value="[Sleep]\n"), \
             patch.object(power, "observed_masks", return_value={key: True for key in power.TARGETS}):
            observed = power.sleep_status()
        self.assertTrue(observed["blocked"])
        self.assertEqual(observed["requested"], "os_policy")
        self.assertFalse(observed["actual_suspend_tested"])

    def test_sleep_choice_survives_vendor_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            vendor, local = base / "vendor.conf", base / "systemd/sleep.conf.d/40-nexus-server.conf"
            vendor.write_text(power.BLOCK)
            local.parent.parent.mkdir()
            with patch.object(power, "VENDOR", vendor), patch.object(power, "LOCAL", local), \
                 patch.object(power, "safe_directory"), patch.object(power, "local_content", side_effect=lambda: local.read_text() if local.exists() else None), \
                 patch.object(power, "sleep_status", side_effect=lambda: {"requested": power.requested_policy(), "blocked": True}):
                self.assertEqual(power.requested_policy(), "always_on")
                power.set_sleep("os_policy")
                self.assertEqual(local.read_text(), power.OS_POLICY)
                self.assertEqual(power.requested_policy(), "os_policy")
                self.assertEqual(vendor.read_text(), power.BLOCK)
                power.set_sleep("always_on")
                self.assertEqual(local.read_text(), power.BLOCK)

    def test_admin_config_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "systemd/sleep.conf.d/40-nexus-server.conf"
            local.parent.mkdir(parents=True)
            original = "[Sleep]\nAllowSuspend=yes\n"
            local.write_text(original)
            with patch.object(power, "LOCAL", local), patch.object(power, "safe_directory"), \
                 patch.object(power, "local_content", return_value=original):
                with self.assertRaises(power.Refused):
                    power.set_sleep("always_on")
            self.assertEqual(local.read_text(), original)

    def test_wifi_and_virtual_devices_never_configurable(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(power, "NET", Path(tmp)):
            wifi = Path(tmp) / "wlp3s0"
            (wifi / "phy80211").mkdir(parents=True)
            virtual = Path(tmp) / "veth0"
            virtual.mkdir()
            (virtual / "type").write_text("1")
            self.assertEqual(power.interface_kind("wlp3s0"), "wifi")
            self.assertEqual(power.interface_kind("veth0"), "unsupported")
            self.assertEqual(power.interface_kind("../etc"), "unsupported")
            with patch.object(power, "command") as command:
                with self.assertRaises(power.Refused):
                    power.set_wol("wlp3s0", True)
                command.assert_not_called()

    def test_profile_duplicates_and_nonethernet_excluded(self):
        text = f"{UUID}:802-3-ethernet:{INTERFACE}\n{OTHER}:802-11-wireless:wlp3s0\n"
        self.assertEqual(power.parse_profiles(text), {INTERFACE: UUID})
        self.assertEqual(power.parse_profiles(text + f"{OTHER}:802-3-ethernet:{INTERFACE}\n"), {})

    def test_magic_support_and_unknown_triggers(self):
        self.assertEqual(power.parse_wol("Supports Wake-on: pumbag\nWake-on: d\n"), {"magic_supported": True, "driver_mode": "d"})
        self.assertEqual(power.parse_wol("Supports Wake-on: d\nWake-on: d\n"), {"magic_supported": False, "driver_mode": "d"})
        self.assertEqual(power.parse_profile_mode("64 (magic)"), "magic")
        self.assertEqual(power.parse_profile_mode("0 (none)"), "disabled")
        self.assertEqual(power.parse_profile_mode("128 (secureon)"), "other_or_unknown")

    def test_magic_preference_only_updates_saved_profile(self):
        for enabled, expected in ((True, "64"), (False, "0")):
            with self.subTest(enabled=enabled), patch.object(power, "interface_kind", return_value="wired"), \
                 patch.object(power, "active_profiles", return_value={INTERFACE: UUID}), \
                 patch.object(power, "inspect_wired", return_value={"configurable": True}), \
                 patch.object(power, "profile_mode", return_value="magic" if enabled else "disabled"), \
                 patch.object(power, "command") as command:
                power.set_wol(INTERFACE, enabled)
                command.assert_called_once_with(power.NMCLI, "connection", "modify", "uuid", UUID, power.WOL_PROPERTY, expected, timeout=5)

    def test_changed_profile_or_unsupported_adapter_refused(self):
        with patch.object(power, "interface_kind", return_value="wired"), \
             patch.object(power, "active_profiles", side_effect=[{INTERFACE: UUID}, {INTERFACE: OTHER}]), \
             patch.object(power, "inspect_wired", return_value={"configurable": True}), \
             patch.object(power, "command") as command:
            with self.assertRaises(power.Refused):
                power.set_wol(INTERFACE, True)
            command.assert_not_called()
        with patch.object(power, "interface_kind", return_value="wired"), \
             patch.object(power, "active_profiles", return_value={INTERFACE: UUID}), \
             patch.object(power, "inspect_wired", return_value={"configurable": False}), \
             patch.object(power, "command") as command:
            with self.assertRaises(power.Refused):
                power.set_wol(INTERFACE, True)
            command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
