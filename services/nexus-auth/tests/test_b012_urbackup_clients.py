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



class FullFileStartTests(unittest.TestCase):
    def fake(self, online=True, name="WindowsTest"):
        calls = []
        def api(action, values, method="GET"):
            calls.append((action, method))
            if action == "salt":
                return {"ses": "testses", "salt": "salt", "rnd": "rand"}
            if action == "login":
                return {"success": True}
            if action == "status":
                return {"status": [{"id": 17, "name": name,
                                    "online": online, "lastbackup": 0}]}
            self.fail("Unexpected UrBackup action")
        return api, calls

    def test_one_exact_confirmed_online_client_starts_full_file_only(self):
        api, calls = self.fake()
        starts = []
        def start(ses, client_id):
            starts.append((ses, client_id))
            return "accepted_unverified"
        reply = module.request_full_file_backup(
            "operator", "private-pass", 17, "WindowsTest",
            "START WINDOWS FILE BACKUP", api=api, start=start, clock=lambda: 1796500000)
        self.assertEqual(calls, [("salt", "GET"), ("login", "POST"),
                                 ("status", "GET")])
        self.assertEqual(starts, [("testses", 17)])
        self.assertEqual(reply["request_state"], "accepted_unverified")
        self.assertEqual(reply["requested_type"], "full_file")
        self.assertIs(reply["backup_completed"], False)
        self.assertIs(reply["restore_verified"], False)
        self.assertIs(reply["credentials_stored"], False)
        self.assertNotIn("private-pass", str(reply))
        self.assertNotIn("testses", str(reply))

    def test_linux_client_requires_its_exact_confirmation_and_never_claims_completion(self):
        api, calls = self.fake(name="DebianLab")
        starts = []
        def start(ses, cid):
            starts.append((ses, cid))
            return "accepted_unverified"
        result = module.request_full_file_backup(
            "backupoperator", "one-time-secret", 17, "DebianLab",
            "START LINUX FILE BACKUP", api=api, start=start,
            clock=lambda: 1796500000)
        self.assertEqual(calls, [("salt", "GET"), ("login", "POST"),
                                 ("status", "GET")])
        self.assertEqual(starts, [("testses", 17)])
        self.assertEqual(result["requested_type"], "full_file")
        self.assertEqual(result["request_state"], "accepted_unverified")
        self.assertIs(result["backup_completed"], False)
        self.assertIs(result["restore_verified"], False)
        self.assertNotIn("one-time-secret", str(result))
        self.assertNotIn("testses", str(result))

    def test_linux_image_or_ambiguous_confirmation_is_denied_before_network(self):
        self.assertEqual(module.ALLOWED_START_CONFIRMATIONS, frozenset((
            "START WINDOWS FILE BACKUP", "START LINUX FILE BACKUP")))
        for phrase in ("START LINUX IMAGE BACKUP", "START FILE BACKUP",
                       "start linux file backup", "START LINUX FILE BACKUP ",
                       "", None, True):
            with self.subTest(phrase=phrase), self.assertRaises(module.ClientStatusError):
                module.request_full_file_backup(
                    "operator", "secret", 17, "DebianLab", phrase,
                    api=lambda *_a, **_k: self.fail("Unexpected network request"))

    def test_bad_id_or_confirmation_has_no_network_side_effect(self):
        for cid, name, confirmation in [
            (False, "WindowsTest", "START WINDOWS FILE BACKUP"),
            (0, "WindowsTest", "START WINDOWS FILE BACKUP"),
            (17, "WindowsTest", "yes"),
            (17, "", "START WINDOWS FILE BACKUP"),
        ]:
            with self.subTest(cid=cid), self.assertRaises(module.ClientStatusError):
                module.request_full_file_backup(
                    "operator", "pass", cid, name, confirmation,
                    api=lambda *_args, **_kw: self.fail("Unexpected network"))

    def test_changed_identity_offline_or_hidden_client_cannot_start(self):
        for name, online in [("WrongComputer", True), ("WindowsTest", False),
                             ("WindowsTest", None)]:
            api, calls = self.fake(online=online)
            with self.subTest(name=name, online=online), self.assertRaises(module.ClientStatusError):
                module.request_full_file_backup(
                    "operator", "pass", 17, name, "START WINDOWS FILE BACKUP",
                    api=api, start=lambda *_: self.fail("Must not start"),
                    clock=lambda: 1796500000)
            self.assertEqual(calls[-1][0], "status")

    def test_provider_rejection_or_uncertain_result_never_claims_completion(self):
        for state in ("rejected", "outcome_unknown"):
            api, _ = self.fake()
            result = module.request_full_file_backup(
                "operator", "pass", 17, "WindowsTest",
                "START WINDOWS FILE BACKUP", api=api, start=lambda *_: state)
            self.assertEqual(result["request_state"], state)
            self.assertFalse(result["backup_completed"])
            self.assertFalse(result["restore_verified"])

    def test_http_start_posts_only_full_file_to_fixed_localhost(self):
        from urllib.parse import parse_qs
        calls = []
        class Response:
            status = 200
            def read(self, length):
                self_length = length
                assert self_length == 4097
                return b'{"result":[{"start_ok":true}]}'
        class Connection:
            def request(self, method, path, body=None, headers=None):
                calls.append((method, path, body, headers))
            def getresponse(self):
                return Response()
            def close(self):
                calls.append(("close",))
        def connection_factory(host, port, timeout):
            self.assertEqual((host, port, timeout), ("127.0.0.1", 55414, 5))
            return Connection()
        state = module._post_full_file_start("testses", 17,
                                            connection_factory=connection_factory)
        self.assertEqual(state, "accepted_unverified")
        method, path, body, headers = calls[0]
        self.assertEqual((method, path), ("POST", "/x?a=start_backup"))
        self.assertEqual(parse_qs(body.decode()), {
            "ses": ["testses"], "start_client": ["17"], "start_type": ["full_file"]})
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(calls[-1], ("close",))

    def test_transport_timeout_and_malformed_ack_are_unknown_not_success(self):
        class Connection:
            def request(self, *_args, **_kwargs):
                raise TimeoutError("Provider may have started backup")
            def close(self):
                pass
        self.assertEqual(module._post_full_file_start(
            "testses", 17, connection_factory=lambda *_args, **_kw: Connection()),
            "outcome_unknown")

        class Response:
            status = 200
            def __init__(self, body): self.body = body
            def read(self, size): return self.body[:size]
        class ReplyConnection:
            def __init__(self, data): self.data = data
            def request(self, *_args, **_kw): pass
            def getresponse(self): return Response(self.data)
            def close(self): pass
        for body, expected in [
            (b'{"result":[{"start_ok":false}]}', "rejected"),
            (b'{"result":[]}', "outcome_unknown"),
            (b'{"result":[{"start_ok":"yes"}]}', "outcome_unknown"),
            (b'{badjson}', "outcome_unknown"),
        ]:
            state = module._post_full_file_start(
                "testses", 17,
                connection_factory=lambda *_args, **_kw: ReplyConnection(body))
            self.assertEqual(state, expected)



class ProgressReadOnlyTests(unittest.TestCase):
    def fixture(self, actions=None):
        requests=[]
        def api(action, values, method="GET"):
            requests.append((action, dict(values), method))
            if action=="salt":
                return {"ses":"example_ses","salt":"salt","rnd":"rnd"}
            if action=="login":
                return {"success": True}
            if action=="status":
                return {"status":[{"id":7,"name":"WindowsQA","online":True},
                                  {"id":8,"name":"OtherPC","online":True}]}
            if action=="progress":
                return {"progress":actions if actions is not None else [
                    {"clientid":7,"id":11,"action":2,"pcdone":55},
                    {"clientid":8,"id":12,"action":1,"pcdone":95},
                    {"clientid":7,"id":14,"action":3,"pcdone":67},
                    {"clientid":7,"id":15,"action":1,"pcdone":-1}]}
            raise AssertionError("Unexpected provider action")
        return api,requests

    def test_filters_progress_to_selected_client_file_actions(self):
        api,requests=self.fixture()
        report=module.fetch_file_progress("reader","private-password",7,"WindowsQA",
                                          api=api,clock=lambda:1796500000)
        self.assertEqual([item["action_id"] for item in report["actions"]],[11,15])
        self.assertEqual(report["actions"][0]["percent"],55.0)
        self.assertIsNone(report["actions"][1]["percent"])
        self.assertEqual(report["actions"][0]["kind"],"full_file")
        self.assertEqual(report["progress_state"],"active_file_actions")
        self.assertFalse(report["backup_completed"])
        self.assertFalse(report["restore_verified"])
        self.assertFalse(report["credentials_stored"])
        self.assertNotIn("private-password",str(report))
        self.assertNotIn("example_ses",str(report))
        self.assertEqual([action for action,_,_ in requests],
                         ["salt","login","status","progress"])
        self.assertEqual(requests[-1][1],{"ses":"example_ses"})

    def test_no_progress_is_not_backup_completion(self):
        api,_=self.fixture([])
        report=module.fetch_file_progress("reader","pw",7,"WindowsQA",api=api)
        self.assertEqual(report["progress_state"],"none_reported")
        self.assertEqual(report["actions"],[])
        self.assertFalse(report["backup_completed"])

    def test_wrong_client_is_denied_before_progress_read(self):
        api,requests=self.fixture()
        with self.assertRaises(module.ClientStatusError):
            module.fetch_file_progress("reader","pw",7,"Different",api=api)
        self.assertNotIn("progress",[action for action,_,_ in requests])

    def test_malformed_progress_never_reports_success(self):
        bad_payloads=[
            {"status":[]}, {"progress":"none"},
            {"progress":[{"clientid":7,"id":1,"action":2,"pcdone":101}]},
            {"progress":[{"clientid":7,"id":1,"action":2,"pcdone":"99"}]},
            {"progress":[{"clientid":7,"id":1,"action":2,"pcdone":float("nan")}]},
            {"progress":[{"clientid":7,"id":1,"action":2,"pcdone":100},
                         {"clientid":7,"id":1,"action":2,"pcdone":30}]},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                api, _=self.fixture()
                def invalid(action,values,method="GET"):
                    return payload if action=="progress" else api(action,values,method)
                with self.assertRaises(module.ClientStatusError):
                    module.fetch_file_progress("reader","pw",7,"WindowsQA",api=invalid)

    def test_progress_action_rejects_stop_and_post_parameters(self):
        with self.assertRaises(module.ClientStatusError):
            module._api("progress",{"ses":"example","stop_clientid":"7"})
        with self.assertRaises(module.ClientStatusError):
            module._api("progress",{"ses":"example"},method="POST")




class RecentHistoryTests(unittest.TestCase):
    def fixture(self, *, lastbackup=1734000000, file_ok=True, issue_count=0,
                online=True, activities=None):
        calls=[]
        if activities is None:
            activities=[
                {"id":40,"clientid":7,"name":"WindowsQA","image":0,
                 "del":False,"restore":0,"incremental":0,
                 "size_bytes":1048576,"duration":120,
                 "details":"/very/private/backup/path","backuptime":20261205},
                {"id":41,"clientid":8,"name":"OtherPC","image":0,
                 "del":False,"restore":0,"incremental":1,
                 "size_bytes":200,"duration":30,
                 "details":"secret from another client"},
                {"id":42,"clientid":7,"name":"WindowsQA","image":1,
                 "del":False,"restore":0,"incremental":0,
                 "size_bytes":200,"duration":30,"details":"C:"},
                {"id":43,"clientid":7,"name":"WindowsQA","image":0,
                 "del":True,"restore":0,"incremental":0,
                 "size_bytes":200,"duration":30,"details":"deleted"},
                {"id":44,"clientid":7,"name":"WindowsQA","image":0,
                 "del":False,"restore":1,"incremental":0,
                 "size_bytes":200,"duration":30,"details":"private restore path"},
            ]
        def provider(action, values, method="GET"):
            calls.append((action,dict(values),method))
            if action == "salt":
                return {"ses":"recent_ses","salt":"salt","rnd":"rnd"}
            if action == "login":
                return {"success":True}
            if action == "status":
                return {"status":[{
                  "id":7,"name":"WindowsQA","online":online,
                  "lastbackup":lastbackup,"file_ok":file_ok,
                  "last_filebackup_issues":issue_count
                },{"id":8,"name":"OtherPC","online":True,
                   "lastbackup":0,"file_ok":False}]}
            if action == "lastacts":
                return {"lastacts":activities}
            self.fail("Unallowed provider action")
        return provider,calls

    def test_sanitizes_provider_history_and_other_client_data(self):
        api,calls=self.fixture()
        result=module.fetch_file_history(
            "reader","do-not-log-this",7,"WindowsQA",
            api=api,clock=lambda:1796500000)
        self.assertEqual([action for action,_,_ in calls],
                         ["salt","login","status","lastacts"])
        self.assertEqual(calls[-1][1],{"ses":"recent_ses"})
        self.assertEqual(result["client_id"],7)
        self.assertEqual(len(result["recent_file_records"]),1)
        row=result["recent_file_records"][0]
        self.assertEqual(row,{
            "record_id":40,"kind":"full_file","size_bytes":1048576,
            "duration_seconds":120,"result":"provider_recorded",
            "restore_verified":False})
        self.assertFalse(result["backup_integrity_verified"])
        self.assertFalse(result["restore_verified"])
        self.assertFalse(result["credentials_stored"])
        combined=json.dumps(result)
        for forbidden in ("do-not-log-this","recent_ses","very/private",
                          "secret from another", "private restore path",
                          "backuptime", "details", "OtherPC", "42", "43", "44"):
            self.assertNotIn(forbidden,combined)

    def test_no_activity_is_not_a_success_or_complete_history(self):
        api,_=self.fixture(activities=[])
        result=module.fetch_file_history("reader","pw",7,"WindowsQA",api=api,
                                         clock=lambda:1796500000)
        self.assertEqual(result["recent_file_records"],[])
        self.assertIn("no_recent_file_activity_in_window",result["warning_codes"])
        self.assertTrue(result["activity_window_limited"])
        self.assertFalse(result["backup_integrity_verified"])

    def test_warning_codes_cover_offline_stale_and_provider_issue(self):
        api,_=self.fixture(lastbackup=1700000000,file_ok=True,issue_count=3,online=False)
        result=module.fetch_file_history("reader","pw",7,"WindowsQA",api=api,
                                         clock=lambda:1796500000)
        for code in ("client_offline","last_file_backup_old",
                     "provider_file_warning","provider_issues_nonzero"):
            self.assertIn(code,result["warning_codes"])
        self.assertEqual(result["last_file_status"],"reported_not_ok")
        self.assertEqual(result["last_file_issue_count"],3)

    def test_missing_backup_unknown_and_no_issues_claim(self):
        api,_=self.fixture(lastbackup=0,file_ok=None,issue_count=None)
        result=module.fetch_file_history("reader","pw",7,"WindowsQA",api=api,
                                         clock=lambda:1796500000)
        self.assertIn("no_file_backup_reported",result["warning_codes"])
        self.assertIn("file_result_unknown",result["warning_codes"])
        self.assertIsNone(result["last_file_issue_count"])

    def test_wrong_client_blocks_history_request(self):
        api,calls=self.fixture()
        with self.assertRaises(module.ClientStatusError):
            module.fetch_file_history("reader","pw",8,"WindowsQA",api=api)
        self.assertNotIn("lastacts",[action for action,_,_ in calls])

    def test_permission_denied_or_missing_history_fails_closed(self):
        api,_=self.fixture()
        def denied(action, values, method="GET"):
            if action=="lastacts":
                return {"error":1}
            return api(action,values,method)
        with self.assertRaises(module.ClientStatusError):
            module.fetch_file_history("reader","pw",7,"WindowsQA",api=denied)
        for payload in ({"lastacts":None},{"lastacts":"not available"},
                        {"lastacts":[{"id":1,"clientid":7}]},
                        {"lastacts":[{"id":1,"clientid":7,"name":"Wrong",
                                      "image":0,"del":False,"restore":0,
                                      "incremental":0,"duration":3,"size_bytes":11}]}):
            with self.subTest(payload=payload):
                with self.assertRaises(module.ClientStatusError):
                    module._recent_file_history(payload,7,"WindowsQA")

    def test_unknown_size_and_duration_do_not_infer_values(self):
        activities=[{"id":10,"clientid":7,"name":"WindowsQA","image":0,
                     "del":False,"restore":0,"incremental":1,
                     "size_bytes":-1,"duration":-1}]
        result,_=module._recent_file_history({"lastacts":activities},7,"WindowsQA")
        self.assertIsNone(result[0]["size_bytes"])
        self.assertIsNone(result[0]["duration_seconds"])

    def test_capped_activity_and_duplicates_rejected(self):
        entry={"id":10,"clientid":7,"name":"WindowsQA","image":0,
               "del":False,"restore":0,"incremental":1,
               "size_bytes":10,"duration":10}
        for rows in ([entry,entry],[entry]*65):
            with self.subTest(size=len(rows)):
                with self.assertRaises(module.ClientStatusError):
                    module._recent_file_history({"lastacts":rows},7,"WindowsQA")

    def test_image_and_file_ids_may_overlap_across_provider_tables(self):
        file_row={"id":77,"clientid":7,"name":"WindowsQA","image":0,
                  "del":False,"restore":0,"incremental":0,
                  "size_bytes":1234,"duration":10}
        image_row={**file_row,"image":1}
        result,_=module._recent_file_history(
            {"lastacts":[image_row,file_row]},7,"WindowsQA")
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["record_id"],77)
        self.assertEqual(result[0]["kind"],"full_file")

    def test_history_action_never_accepts_mutation_parameters(self):
        with self.assertRaises(module.ClientStatusError):
            module._api("lastacts",{"ses":"token","clientid":"7"})
        with self.assertRaises(module.ClientStatusError):
            module._api("lastacts",{"ses":"token"},method="POST")
        with self.assertRaises(module.ClientStatusError):
            module._api("files",{"ses":"token"})



class JobLogDiagnosticsTests(unittest.TestCase):
    def fixture(self, logs=None, *, duplicate_names=False):
        calls=[]
        if logs is None:
            logs=[
                {"id":111,"name":"WindowsQA","errors":2,"warnings":1,
                 "image":0,"incremental":0,"restore":0,"resumed":0,
                 "time":20261205,"raw":"Private: C:/Users/TestSecret"},
                {"id":112,"name":"WindowsQA","errors":0,"warnings":3,
                 "image":0,"incremental":1,"restore":0,"resumed":0},
                {"id":113,"name":"OtherPC","errors":44,"warnings":99,
                 "image":0,"incremental":0,"restore":0,"resumed":0,
                 "raw":"another user's files"},
                {"id":114,"name":"WindowsQA","errors":100,"warnings":100,
                 "image":1,"incremental":0,"restore":0,"resumed":0},
                {"id":115,"name":"WindowsQA","errors":100,"warnings":100,
                 "image":0,"incremental":0,"restore":1,"resumed":0},
            ]
        def api(action,values,method="GET"):
            calls.append((action,dict(values),method))
            if action=="salt":
                return {"ses":"example-session","salt":"salt","rnd":"rnd"}
            if action=="login":
                return {"success":True}
            if action=="status":
                rows=[{"id":7,"name":"WindowsQA","online":True},
                      {"id":9,"name":"OtherPC","online":True}]
                if duplicate_names:
                    rows.append({"id":10,"name":"WindowsQA","online":True})
                return {"status":rows}
            if action=="logs":
                return {"logs":logs}
            self.fail("Unexpected operation")
        return api,calls

    def test_returns_counts_only_and_filters_other_clients_and_image_restore(self):
        api,calls=self.fixture()
        data=module.fetch_file_log_diagnostics(
            "reader","very-private-password",7,"WindowsQA",
            api=api,clock=lambda:1796500000)
        self.assertEqual([x["job_log_id"] for x in data["job_warnings"]],[111,112])
        self.assertEqual([x["severity"] for x in data["job_warnings"]],
                         ["errors_reported","warnings_reported"])
        self.assertEqual([x for x,_,_ in calls],["salt","login","status","logs"])
        self.assertEqual(calls[-1][1],{"ses":"example-session","ll":"1"})
        self.assertEqual(data["diagnostic_state"],"warnings_observed")
        self.assertFalse(data["raw_messages_read"])
        self.assertFalse(data["raw_paths_included"])
        self.assertFalse(data["backup_completed"])
        self.assertFalse(data["restore_verified"])
        serialized=json.dumps(data)
        for forbidden in ("very-private-password","example-session",
                          "TestSecret","other user's files","OtherPC",
                          '"raw"', '"time"', '"logdata"'):
            self.assertNotIn(forbidden,serialized)

    def test_no_logs_is_not_a_success_claim(self):
        api,_=self.fixture([])
        data=module.fetch_file_log_diagnostics(
            "reader","pass",7,"WindowsQA",api=api)
        self.assertEqual(data["job_warnings"],[])
        self.assertEqual(data["diagnostic_state"],"no_matching_warnings_in_window")
        self.assertFalse(data["backup_completed"])

    def test_wrong_or_duplicate_client_name_denies_before_logs(self):
        for duplicate,name in [(False,"WrongName"),(True,"WindowsQA")]:
            with self.subTest(duplicate=duplicate):
                api,calls=self.fixture(duplicate_names=duplicate)
                with self.assertRaises(module.ClientStatusError):
                    module.fetch_file_log_diagnostics(
                        "reader","pass",7,name,api=api)
                self.assertNotIn("logs",[x for x,_,_ in calls])

    def test_permission_denied_and_malformed_provider_data_fail_closed(self):
        for payload in ({"status":[]},{"logs":None},{"logs":"denied"},
                        {"logs":[{"name":"WindowsQA","errors":1}]},
                        {"logs":[{"name":"WindowsQA","id":2,
                                  "errors":"2","warnings":0,"image":0,
                                  "incremental":0,"restore":0,"resumed":0}]},
                        {"logs":[{"name":"WindowsQA","id":2,
                                  "errors":0,"warnings":-1,"image":0,
                                  "incremental":0,"restore":0,"resumed":0}]}):
            with self.subTest(payload=payload), self.assertRaises(module.ClientStatusError):
                module._summarize_file_job_logs(payload,"WindowsQA")

    def test_metadata_only_allowlist_blocks_logid_and_raw_log_access(self):
        for args,method in [
            ({"ses":"abc","logid":"111","ll":"1"},"GET"),
            ({"ses":"abc","ll":"0"},"GET"),
            ({"ses":"abc","ll":"1"},"POST"),
            ({"ses":"abc","ll":"1","report_mail":"x"},"GET"),
        ]:
            with self.subTest(args=args,method=method), self.assertRaises(module.ClientStatusError):
                module._api("logs",args,method=method)
        with self.assertRaises(module.ClientStatusError):
            module._api("download_log",{"ses":"abc"})

    def test_log_summary_is_bounded_and_rejects_duplicate_file_ids(self):
        one={"id":17,"name":"WindowsQA","errors":1,"warnings":0,
             "image":0,"incremental":0,"restore":0,"resumed":0}
        for logs in ([one,one],[one]*51):
            with self.subTest(size=len(logs)),self.assertRaises(module.ClientStatusError):
                module._summarize_file_job_logs({"logs":logs},"WindowsQA")


if __name__ == "__main__":
    unittest.main()
