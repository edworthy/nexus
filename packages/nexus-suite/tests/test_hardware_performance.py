"""Read-only hardware probes and performance policy tests; no real host mutation."""
import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / "assets/nexus-hardware"
loader = importlib.machinery.SourceFileLoader("nexus_hardware_test", str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
hardware = importlib.util.module_from_spec(spec)
loader.exec_module(hardware)

PLACEHOLDER = """* balanced:
    PlatformDriver: placeholder
  power-saver:
    PlatformDriver: placeholder
"""
NATIVE = """  performance:
    CpuDriver: amd_pstate
    PlatformDriver: platform_profile
    Degraded: yes (high-operating-temperature)
* balanced:
    CpuDriver: amd_pstate
    PlatformDriver: platform_profile
  power-saver:
    CpuDriver: amd_pstate
    PlatformDriver: platform_profile
"""


def services():
    result = {name: {"load": "not-found", "active": "inactive", "enabled": ""}
              for name in hardware.CONFLICT_UNITS}
    result[hardware.PROFILE_DAEMON] = {"load": "loaded", "active": "active", "enabled": "disabled"}
    return result


def row(name, driver="acpi-cpufreq", governor="schedutil", available=None):
    return {"policy": name, "driver": driver, "governor": governor,
            "available": available or ["performance", "schedutil", "powersave"]}


class HardwareTests(unittest.TestCase):
    def test_placeholder_profiles_dont_invent_performance(self):
        active, rows = hardware.parse_profiles(PLACEHOLDER)
        self.assertEqual(active, "balanced")
        self.assertEqual([r["name"] for r in rows], ["power-saver", "balanced"])
        self.assertEqual(rows[0]["drivers"], {"PlatformDriver": "placeholder"})

    def test_real_performance_and_degraded(self):
        active, rows = hardware.parse_profiles(NATIVE)
        self.assertEqual(active, "balanced")
        self.assertEqual(rows[-1]["name"], "performance")
        self.assertIn("high-operating-temperature", rows[-1]["degraded"])

    def test_bad_driver_and_duplicate_profiles_refused(self):
        for invalid in (PLACEHOLDER + "  balanced:\n",
                        PLACEHOLDER.replace("PlatformDriver: placeholder", "CpuDriver: unknown driver"),
                        PLACEHOLDER.replace("* balanced", "  balanced")):
            with self.subTest(invalid=invalid), self.assertRaises(hardware.Refused):
                hardware.parse_profiles(invalid)

    def test_legacy_driver_with_placeholder_supports_only_common_governors(self):
        rows = [row("policy0"), row("policy1", available=["performance", "ondemand"])]
        options, reason = hardware.governor_options(rows, False, {"placeholder_only": True}, services())
        self.assertEqual(options, ["performance"])
        self.assertIsNone(reason)

    def test_competing_manager_or_unobserved_service_blocks_direct_control(self):
        for state in ({"load": "loaded", "active": "active", "enabled": "enabled"}, None):
            observed = services()
            if state is None:
                del observed["tlp.service"]
            else:
                observed["tlp.service"] = state
            options, reason = hardware.governor_options([row("policy0")], False, {"placeholder_only": True}, observed)
            self.assertEqual(options, [])
            self.assertIn("tlp.service", reason)

    def test_native_cpu_driver_or_truncation_blocks_legacy_writes(self):
        for rows, truncated, placeholder in (([row("policy0", driver="amd-pstate-epp")], False, True),
                                             ([row("policy0")], True, True),
                                             ([row("policy0")], False, False)):
            options, reason = hardware.governor_options(rows, truncated, {"placeholder_only": placeholder}, services())
            self.assertEqual(options, [])
            self.assertIsNotNone(reason)

    def test_unadvertised_native_profile_never_written(self):
        with patch.object(hardware, "units", return_value=services()), \
             patch.object(hardware, "observe_profiles", return_value={"available": [{"name": "balanced"}]}), \
             patch.object(hardware, "command") as command:
            with self.assertRaises(hardware.Refused):
                hardware.set_profile("performance")
            command.assert_not_called()

    def test_native_profile_readback(self):
        with patch.object(hardware, "units", return_value=services()), \
             patch.object(hardware, "observe_profiles", return_value={"available": [{"name": "performance"}]}), \
             patch.object(hardware, "command", side_effect=["", "performance\n"]) as command:
            hardware.set_profile("performance")
            self.assertEqual(command.call_count, 2)

    def test_governor_apply_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hardware, "CPUFREQ", Path(tmp)):
            paths = []
            for name in ("policy0", "policy1"):
                path = Path(tmp) / name
                path.mkdir()
                (path / "scaling_driver").write_text("acpi-cpufreq\n")
                (path / "scaling_governor").write_text("schedutil\n")
                (path / "scaling_available_governors").write_text("schedutil performance\n")
                paths.append(path)
            observed = {"policies": [row(p.name) for p in paths], "governor_options": ["performance"],
                        "governor_blocked_reason": None}
            with patch.object(hardware, "performance_status", return_value=observed):
                original_write = hardware.write_governor
                def fail_second(path, governor):
                    if path == paths[1] and governor == "performance":
                        raise OSError("simulated write failure")
                    original_write(path, governor)
                with patch.object(hardware, "write_governor", side_effect=fail_second):
                    with self.assertRaisesRegex(hardware.Refused, "retained or restored"):
                        hardware.set_governor("performance")
                self.assertEqual([hardware.read(p / "scaling_governor") for p in paths], ["schedutil", "schedutil"])
                hardware.set_governor("performance")
                self.assertEqual([hardware.read(p / "scaling_governor") for p in paths], ["performance", "performance"])

    def test_write_path_and_argument_injection_refused(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hardware, "CPUFREQ", Path(tmp)):
            with self.assertRaises(hardware.Refused):
                hardware.write_governor(Path("/tmp/not-a-policy"), "performance")
            with self.assertRaises(hardware.Refused):
                hardware.write_governor(Path(tmp) / "policy0", "performance\npowersave")
            with self.assertRaises(hardware.Refused):
                hardware.set_governor("userspace")

    def test_missing_values_are_unknown_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing"
            self.assertIsNone(hardware.number(path))
            self.assertIsNone(hardware.bit(path))
            self.assertEqual(hardware.tokens(path), [])


if __name__ == "__main__":
    unittest.main()
