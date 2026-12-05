"""Setup controller tests: fake paths/commands, never mutate the host."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("setup_broker_test", Path(__file__).resolve().parents[1] / "assets/nexus_setup_broker.py")
broker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(broker)


def request(action, args, confirm=None):
    return {"action": action, "arguments": args, "confirm": action.upper() if confirm is None else confirm}


class SetupBrokerTests(unittest.TestCase):
    def test_allowlist_and_explicit_confirmation(self):
        self.assertEqual(broker.validate_request(request("hostname", {"name": "nexus"})), ("hostname", {"name": "nexus"}))
        for value in (request("shell", {"command": "id"}), request("rdp-enable", {"user": "root", "extra": True}),
                      request("hostname", {"name": "--help"}), request("hostname", {"name": "a;id"}),
                      request("hostname", {"name": "nexus"}, "YES"), request("rdp-enable", {"user": "-o"}),
                      request("backup-review", {"mount": "/srv/../etc", "minimum_gib": 10}),
                      request("backup-review", {"mount": "/srv/data", "minimum_gib": True})):
            with self.subTest(value=value), self.assertRaises(broker.Refused):
                broker.validate_request(value)

    def test_network_preference_does_not_execute_mutation(self):
        with patch.object(broker, "observe_network", return_value={"available": True, "interfaces": [{"name": "eth0"}]}), patch.object(broker, "mutate") as mutate:
            result = broker.perform("network-review", {"interface": "eth0", "mode": "static_review"})
            self.assertFalse(result["network_review"]["applied"])
            mutate.assert_not_called()

    def test_review_never_approves_storage(self):
        import json
        result = {"selected_mountpoint": "/srv/data", "changes_performed": False,
                  "independent_physical_disk_verified": False, "eligible_for_automated_backup": False}
        with patch.object(broker, "command", return_value=json.dumps(result)), patch.object(broker, "mutate") as mutate:
            review = broker.perform("backup-review", {"mount": "/srv/data", "minimum_gib": 100})
            self.assertFalse(review["backup_review"]["eligible_for_automated_backup"])
            mutate.assert_not_called()
        with patch.object(broker, "command", return_value=json.dumps({**result, "eligible_for_automated_backup": True})):
            with self.assertRaises(broker.Refused):
                broker.perform("backup-review", {"mount": "/srv/data", "minimum_gib": 100})

    def test_journal_written_before_job_and_parallel_action_refused(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "progress.json"
            controller = broker.Controller(path)
            with patch.object(broker.threading, "Thread") as thread:
                reply = controller.submit("finish", {})
                self.assertTrue(reply["ok"])
                self.assertEqual(json.loads(path.read_text())["job"]["state"], "running")
                self.assertFalse(controller.submit("hostname", {"name": "nexus"})["ok"])
                thread.return_value.start.assert_called_once()
            controller.work("finish", {})
            progress = json.loads(path.read_text())
            self.assertTrue(progress["finished"])
            self.assertEqual(progress["job"]["state"], "completed")


if __name__ == "__main__":
    unittest.main()
