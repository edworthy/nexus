"""No-GTK tests: client status must be observational, never "protected"."""
from pathlib import Path
import sys
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from client_core import ClientSnapshot
from client_presentation import connection_presentation


def snapshot(installed=True, readable=True, servers=1, connected=True,
             internet_status="connected"):
    return ClientSnapshot(installed, readable, servers, connected, False,
                          (), internet_status)


class ConnectionBadgeTests(unittest.TestCase):
    def test_connected_is_reported_not_backup_verified(self):
        result = connection_presentation(snapshot())
        self.assertEqual(result.style, "reported")
        self.assertEqual(result.text, "Server connection reported")
        self.assertNotIn("protected", result.text.lower())
        self.assertNotIn("verified", result.text.lower())

    def test_no_client_and_unreadable_status(self):
        self.assertEqual(connection_presentation(snapshot(installed=False)).style,
                         "warning")
        self.assertEqual(connection_presentation(snapshot(readable=False)).style,
                         "unknown")

    def test_empty_server_list_never_claims_connection(self):
        for connected in (False, True):
            with self.subTest(connected=connected):
                result = connection_presentation(snapshot(servers=0, connected=connected))
                self.assertNotEqual(result.style, "reported")

    def test_server_observed_without_confirmed_transport(self):
        for value in ("connecting_failed", "wait_local", None):
            with self.subTest(status=value):
                result = connection_presentation(snapshot(internet_status=value))
                self.assertEqual(result.style, "unknown")


if __name__ == "__main__":
    unittest.main()
