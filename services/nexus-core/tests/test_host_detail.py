"""Disposable files only; no live hardware writes."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nexus_host_detail as detail


class DetailTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 10
        self.reader = detail.ThreadSampler(self.root, self.root, lambda: self.now)
        self.stat = self.root / "stat"

    def write(self, text, advance=5):
        self.now += advance
        self.stat.write_text(text)
        return self.reader.sample()

    def test_thread_deltas_and_real_zero(self):
        self.write("cpu0 10 0 10 80 0 0 0 0 99 99\ncpu2 0 0 0 100 0 0 0 0\n")
        rows = self.write("cpu0 20 0 10 90 0 0 0 0 999 999\ncpu2 0 0 0 120 0 0 0 0\n")["threads"]
        self.assertEqual([(x["cpu"], x["usage_percent"]) for x in rows], [(0, 50), (2, 0)])

    def test_hotplug_reset_and_long_gap(self):
        self.write("cpu0 10 0 10 80 0 0 0 0\n")
        rows = self.write("cpu0 1 0 10 90 0 0 0 0\ncpu1 1 0 1 80 0 0 0 0\n")["threads"]
        self.assertTrue(all(x["usage_percent"] is None for x in rows))
        self.assertIsNone(self.write("cpu0 2 0 10 100 0 0 0 0\n", 31)["threads"][0]["usage_percent"])

    def test_missing_duplicate_and_malformed(self):
        self.assertEqual(self.reader.sample()["status"], "unavailable")
        rows = self.write("cpu0 0 0 0 1 0 0 0 0\ncpu0 0 0 0 2 0 0 0 0\ncpu1 x 0 0 1 0 0 0 0\n")["threads"]
        self.assertEqual(rows, [])

    def test_short_poll_reuses_sample(self):
        first = self.write("cpu0 0 0 0 1 0 0 0 0\n")
        self.assertIs(self.write("cpu0 1 0 0 1 0 0 0 0\n", 0.1), first)

    def test_frequency_and_bound(self):
        cpu = self.root / "devices/system/cpu/cpu0/cpufreq"
        cpu.mkdir(parents=True)
        (cpu / "scaling_cur_freq").write_text("3000000\n")
        (cpu / "scaling_governor").write_text("schedutil\n")
        report = self.write("".join(f"cpu{i} 1 0 1 9 0 0 0 0\n" for i in range(140)))
        self.assertEqual(len(report["threads"]), 128)
        self.assertTrue(report["truncated"])
        self.assertEqual(report["threads"][0]["scaling_khz"], 3000000)
        self.assertEqual(report["threads"][0]["governor"], "schedutil")
        self.assertIsNone(report["threads"][1]["scaling_khz"])

    def test_amdgpu_units_and_other_driver(self):
        hw = self.root / "hwmon/hwmon0"
        hw.mkdir(parents=True)
        for name, value in {"name": "amdgpu", "freq1_input": "1500000000",
                            "temp1_input": "42125", "power1_average": "7500000",
                            "fan1_input": "0", "freq2_input": "bad"}.items():
            (hw / name).write_text(value)
        (self.root / "mem_busy_percent").write_text("12")
        result = detail.gpu_sensors(self.root, "amdgpu")
        self.assertEqual(result["gfx_clock_mhz"], 1500)
        self.assertEqual(result["gpu_temperature_celsius"], 42.1)
        self.assertEqual(result["reported_soc_power_w"], 7.5)
        self.assertEqual(result["fan_rpm"], 0)
        self.assertEqual(result["memory_busy_percent"], 12)
        self.assertIsNone(result["memory_clock_mhz"])
        self.assertTrue(all(x is None for x in detail.gpu_sensors(self.root, "i915").values()))

    def test_ambiguous_hwmon_and_invalid_values(self):
        for index in range(2):
            hw = self.root / f"hwmon/hwmon{index}"
            hw.mkdir(parents=True)
            (hw / "name").write_text("amdgpu")
            (hw / "freq1_input").write_text("1500000000")
        self.assertIsNone(detail.gpu_sensors(self.root, "amdgpu")["gfx_clock_mhz"])
        (self.root / "mem_busy_percent").write_text("101")
        self.assertIsNone(detail.gpu_sensors(self.root, "amdgpu")["memory_busy_percent"])


if __name__ == "__main__":
    unittest.main()
