"""Safety and deterministic planning checks for the read-only engine."""
import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from policy_engine import PlanError, plan

SAMPLE = json.loads((HERE / "sample-inventory.json").read_text())


class PolicyTests(unittest.TestCase):
    def test_non_mutating_dry_run(self):
        original = copy.deepcopy(SAMPLE)
        result = plan(SAMPLE)
        self.assertEqual(SAMPLE, original)
        self.assertEqual(result["mode"], "dry_run_only")
        self.assertFalse(result["recovery_tested"])
        self.assertGreater(result["total_proposed_gib"], 0)

    def test_three_copy_folder_uses_separate_disk(self):
        p = next(x for x in plan(SAMPLE)["folders"] if x["folder"] == "Family photos")
        self.assertEqual(p["reported_independent_copies"], 2)
        self.assertEqual(p["proposed_new_copies"][0]["drive"], "drive-12tb")
        self.assertFalse(p["integrity_verified"])

    def test_losing_drive_degrades_reported_health(self):
        p = next(x for x in plan(SAMPLE, lost_drive="drive-8tb")["folders"] if x["folder"] == "Family videos")
        self.assertEqual(p["reported_independent_copies"], 0)
        self.assertFalse(p["one_drive_loss_survival_reported"])

    def test_add_new_disk_capacity(self):
        result = plan(SAMPLE, add_gib=8192)
        self.assertIn("new-drive", result["available_after_reservations_gib"])
        self.assertEqual(result["added_drive_gib"], 8192)

    def test_no_overcommit(self):
        x = copy.deepcopy(SAMPLE)
        for d in x["drives"]:
            d["used_gib"] = d["capacity_gib"] - 1
        result = plan(x)
        self.assertFalse(result["policy_feasible"])
        self.assertEqual(result["total_proposed_gib"], 0)

    def test_two_partitions_are_not_independent(self):
        x = copy.deepcopy(SAMPLE)
        x["drives"][1]["physical_id"] = x["drives"][0]["physical_id"]
        p = next(v for v in plan(x)["folders"] if v["folder"] == "Family photos")
        self.assertEqual(p["reported_independent_copies"], 1)
        self.assertFalse(p["one_drive_loss_survival_reported"])

    def test_failed_disk_not_targeted(self):
        x = copy.deepcopy(SAMPLE)
        x["drives"][2]["healthy"] = False
        result = plan(x)
        for p in result["folders"]:
            self.assertFalse(any(v["drive"] == "drive-12tb" for v in p["proposed_new_copies"]))

    def test_disk_not_named_sdX(self):
        self.assertTrue(all(d["physical_id"].startswith("wwn-") for d in SAMPLE["drives"]))

    def test_loss_of_physical_drive_excludes_sibling_partition(self):
        x = copy.deepcopy(SAMPLE)
        x["drives"][1]["physical_id"] = x["drives"][0]["physical_id"]
        p = next(v for v in plan(x, lost_drive="drive-4tb")["folders"] if v["folder"] == "Family photos")
        self.assertEqual(p["reported_independent_copies"], 0)

    def test_nonstring_disk_or_replica_id_rejected(self):
        x = copy.deepcopy(SAMPLE)
        x["drives"][0]["id"] = []
        with self.assertRaises(PlanError): plan(x)
        x = copy.deepcopy(SAMPLE)
        x["folders"][0]["observed_on"] = [[]]
        with self.assertRaises(PlanError): plan(x)

    def test_unknown_failure_rejected(self):
        with self.assertRaises(PlanError): plan(SAMPLE, lost_drive="absent")

    def test_duplicate_id_rejected(self):
        x = copy.deepcopy(SAMPLE)
        x["drives"][1]["id"] = x["drives"][0]["id"]
        with self.assertRaises(PlanError): plan(x)

    def test_invalid_counts_rejected(self):
        for count in (0, 4, 2.4, True):
            x = copy.deepcopy(SAMPLE)
            x["folders"][0]["copies"] = count
            with self.assertRaises(PlanError): plan(x)

    def test_bad_capacity_rejected(self):
        x = copy.deepcopy(SAMPLE)
        x["drives"][0]["used_gib"] = 9000
        with self.assertRaises(PlanError): plan(x)

    def test_no_disks_can_support_two_copies(self):
        x = {"drives": [{"id":"a","physical_id":"a","capacity_gib":1024,"used_gib":100}], "folders":[{"name":"irreplaceable","size_gib":50,"copies":2,"observed_on":["a"]}]}
        p = plan(x)
        self.assertFalse(p["policy_feasible"])
        self.assertEqual(p["folders"][0]["missing_after_preview"], 1)


if __name__ == "__main__":
    unittest.main()
