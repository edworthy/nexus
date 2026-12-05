"""B012 one-shot authenticated client inventory safety and status conversion."""
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "src/nexus_urbackup_clients.py"
SPEC = importlib.util.spec_from_file_location("nexus_urbackup_clients_tests", PATH)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class ClientAdapterTests(unittest.TestCase):
    def api_fixture(self, rows, *, login=True, challenge=None):
        calls = []
        def api(action, values, method="GET"):
            calls.append((action, dict(values), method))
            if action == "salt":
                return challenge or {"ses": "fixed123", "salt": "someSalt",
                                     "rnd": "someRandom", "pbkdf2_rounds": 20}
            if action == "login":
                return {"success": login}
            if action == "status":
                return {"status": rows, "client_downloads": [
                    {"name": "PRIVATE", "authkey": "DO_NOT_LEAK"}]}
            raise AssertionError("Unexpected operation")
        return api, calls

    def test_realistic_client_rows_filtered_and_sorted(self):
        api, calls = self.api_fixture([
            {"id": 7, "name": "Zeta", "online": True, "lastbackup": 1734000000,
             "lastbackup_image": 0, "file_ok": True, "image_ok": False,
             "ip": "192.168.0.12", "authkey": "PRIVATE", "client_version_string": "2.5"},
            {"id": 4, "name": "alpha", "online": False, "lastbackup": 0,
             "lastbackup_image": 1733000000, "file_ok": False, "image_ok": True},
        ])
        result = module.fetch_clients("monitor", "secret-password", api=api,
                                      clock=lambda: 1796497200)
        self.assertEqual([row["name"] for row in result["clients"]], ["alpha", "Zeta"])
        self.assertEqual(result["client_count"], 2)
        self.assertIsNone(result["clients"][0]["last_file_backup_epoch"])
        self.assertEqual(result["clients"][0]["image_status"], "reported_ok")
        self.assertEqual(result["clients"][1]["file_status"], "reported_ok")
        self.assertEqual(result["clients"][1]["image_status"], "unknown")
        self.assertFalse(result["credentials_stored"])
        self.assertFalse(result["restore_verified"])
        serialized = json.dumps(result)
        for forbidden in ("secret-password", "PRIVATE", "192.168.0.12",
                          "client_downloads", "authkey", "ses"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual([action for action, _, _ in calls], ["salt", "login", "status"])
        self.assertEqual(calls[1][2], "POST")
        self.assertNotIn("secret-password", str(calls))

    def test_upstream_password_derivation_with_and_without_pbkdf2(self):
        basic = module._hash_password("pass", {"salt": "salt", "rnd": "rnd"})
        first = hashlib.md5(b"saltpass").digest()
        expected = hashlib.md5(("rnd" + first.hex()).encode()).hexdigest()
        self.assertEqual(basic, expected)
        derived = hashlib.pbkdf2_hmac("sha256", first, b"salt", 20).hex()
        self.assertEqual(module._hash_password("pass", {
            "salt": "salt", "rnd": "rnd", "pbkdf2_rounds": 20}),
            hashlib.md5(("rnd" + derived).encode()).hexdigest())

    def test_pbkdf_rounds_string_and_backup_issues_do_not_falsely_report_success(self):
        reference = module._hash_password("pass", {"salt": "salt", "rnd": "rnd",
                                                   "pbkdf2_rounds": 20})
        self.assertEqual(reference, module._hash_password("pass", {
            "salt": "salt", "rnd": "rnd", "pbkdf2_rounds": "20"}))
        api, _ = self.api_fixture([{
            "id": 8, "name": "WarningPC", "online": True, "lastbackup": 1734000000,
            "file_ok": True, "last_filebackup_issues": 3
        }])
        report = module.fetch_clients("monitor", "password", api=api,
                                      clock=lambda: 1796497200)
        self.assertEqual(report["clients"][0]["file_status"], "reported_not_ok")

    def test_denied_login_has_no_status_call(self):
        api, calls = self.api_fixture([], login=False)
        with self.assertRaises(module.ClientAuthenticationError):
            module.fetch_clients("monitor", "wrong", api=api)
        self.assertEqual([action for action, _, _ in calls], ["salt", "login"])

    def test_invalid_credentials_are_refused_without_network(self):
        for username, password in (("../bad", "pass"), ("monitor", ""),
                                   ("monitor", "x" * 1025), ("monitor", "x\x00y")):
            with self.subTest(username=username), self.assertRaises(module.ClientStatusError):
                module.fetch_clients(username, password,
                                     api=lambda *_args, **_kwargs: self.fail("network"))

    def test_missing_or_invalid_challenge_is_rejected(self):
        for challenge in ({"ses": "session"}, {"ses": "../session", "salt": "x", "rnd": "y"},
                          {"ses": "valid", "salt": "x", "rnd": "y",
                           "pbkdf2_rounds": 10000000}):
            with self.subTest(challenge=challenge):
                api, calls = self.api_fixture([], challenge=challenge)
                with self.assertRaises(module.ClientStatusError):
                    module.fetch_clients("monitor", "secret", api=api)
                self.assertEqual([action for action, _, _ in calls], ["salt"])

    def test_rejects_fabricated_or_unsafe_client_status(self):
        good = {"id": 1, "name": "Safe", "online": True, "lastbackup": 1734000000,
                "lastbackup_image": 0, "file_ok": True}
        for rows in ([{**good, "name": "Bad\nName"}], [{**good, "online": "yes"}],
                     [{**good, "lastbackup": 999999999999}], [{**good, "id": True}],
                     [good, good], [good] * (module.MAX_CLIENTS + 1), [None]):
            with self.subTest(rows=rows[:2]):
                api, _ = self.api_fixture(rows)
                with self.assertRaises(module.ClientStatusError):
                    module.fetch_clients("monitor", "secret", api=api,
                                         clock=lambda: 1796497200)

    def test_missing_timestamp_does_not_claim_success(self):
        row = {"id": 3, "name": "NoBackup", "online": True,
               "file_ok": True, "image_ok": True}
        api, _ = self.api_fixture([row])
        result = module.fetch_clients("monitor", "pass", api=api)
        self.assertEqual(result["clients"][0]["file_status"], "unknown")
        self.assertEqual(result["clients"][0]["image_status"], "unknown")

    def test_transport_pins_localhost_no_proxy_and_closes_socket(self):
        requests = []
        class Reply:
            status = 200
            def read(self, length):
                self_length = length
                assert self_length == module.MAX_REPLY + 1
                return b'{"ses":"valid123","salt":"x","rnd":"y"}'
        class Connection:
            def request(self, method, path, body=None, headers=None):
                requests.append((method, path, body, headers))
            def getresponse(self):
                return Reply()
            def close(self):
                requests.append(("close",))
        def factory(host, port, timeout):
            self.assertEqual((host, port), ("127.0.0.1", 55414))
            self.assertEqual(timeout, 3)
            return Connection()
        data = module._api("salt", {"username": "monitor"}, connection_factory=factory)
        self.assertEqual(data["ses"], "valid123")
        self.assertTrue(requests[0][1].startswith("/x?a=salt&username=monitor"))
        self.assertEqual(requests[-1], ("close",))
        with self.assertRaises(module.ClientStatusError):
            module._api("start_backup", {}, connection_factory=factory)

    def test_no_plaintext_password_in_login_url(self):
        requests = []
        class Reply:
            status = 200
            def read(self, size):
                return b'{"success":true}'
        class Connection:
            def request(self, method, path, body=None, headers=None):
                requests.append((method, path, body, headers))
            def getresponse(self):
                return Reply()
            def close(self):
                pass
        module._api("login", {"ses": "abcd", "username": "monitor",
                              "password": "hash-only"}, method="POST",
                    connection_factory=lambda *_args, **_kwargs: Connection())
        method, path, body, headers = requests[0]
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/x?a=login&ses=abcd")
        self.assertIn(b"password=hash-only", body)
        self.assertNotIn("password=", path)
        self.assertNotIn("monitor", path)


if __name__ == "__main__":
    unittest.main()
