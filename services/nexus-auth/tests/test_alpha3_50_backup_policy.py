"""B016 restricted UrBackup schedule configuration safety regression."""
import importlib.util
import json
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, SRC / path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

adapter = load("nexus_urbackup_schedule_adapter", "nexus_urbackup_clients.py")
policy = load("nexus_backup_policy_tests", "nexus_backup_policy.py")


class ProviderFixture:
    ClientStatusError = adapter.ClientStatusError
    def __init__(self, client_name="DebianTest", online=True):
        self.name = client_name
        self.online = online
    def _login_session(self, username, password, api):
        if not username or not password:
            raise self.ClientStatusError("No login")
        return "secret-ses"
    def _clients(self, payload, timestamp):
        return [{"id": 31, "name": self.name, "online": self.online}]


class ScheduleSaveTests(unittest.TestCase):
    def fake(self, *, name="DebianTest", acknowledged=True, readback=True):
        fixture = ProviderFixture(client_name=name)
        calls = []
        updated = {}
        def api(action, values, method="GET"):
            calls.append((action, dict(values), method))
            if action == "status":
                return {"status": []}
            if action == "settings":
                if method == "POST":
                    updated.update({k: v for k, v in values.items()
                                    if k not in ("ses", "sa", "t_clientid")})
                    return {"saved_ok": True} if acknowledged else {"error": 1}
                props = {k: {"value": v if readback else "0"}
                         for k, v in updated.items()}
                return {"sa": "clientsettings",
                        "settings": {"clientid": 31, "clientname": name,
                                     **props}}
            self.fail("Unexpected action " + action)
        return fixture, api, calls

    def test_linux_file_schedule_is_client_scoped_and_read_back(self):
        fixture, api, calls = self.fake()
        result = policy.save_client_schedule(
            "sched", "hidden-secret", 31, "DebianTest",
            "linux", "files", "standard", "CONFIGURE LINUX FILE BACKUPS",
            provider=fixture, api=api, clock=lambda: 1796500000)
        self.assertEqual([r[0] for r in calls],
                         ["status", "settings", "settings", "settings"])
        operation = calls[2]
        self.assertEqual(operation[2], "POST")
        self.assertEqual(operation[1], {
            "ses": "secret-ses", "sa": "clientsettings_save",
            "t_clientid": "31", "update_freq_incr": "18000",
            "update_freq_full": "2592000"})
        self.assertTrue(result["policy_readback_verified"])
        for key in ("automatic_backups_active", "restore_verified",
                    "backup_completed", "client_backup_folders_verified",
                    "global_image_enabled_verified"):
            self.assertIs(result[key], False)
        self.assertNotIn("hidden-secret", json.dumps(result))
        self.assertNotIn("secret-ses", json.dumps(result))

    def test_windows_image_only_is_not_claimed_as_whole_machine_restore(self):
        fixture, api, calls = self.fake(name="WindowsPC")
        result = policy.save_client_schedule(
            "sched", "once", 31, "WindowsPC", "windows",
            "windows_image", "daily", "CONFIGURE WINDOWS BACKUPS",
            provider=fixture, api=api)
        self.assertEqual(calls[2][1]["image_letters"], "C")
        self.assertEqual(calls[2][1]["update_freq_image_incr"], "604800")
        self.assertNotIn("update_freq_incr", calls[2][1])
        self.assertIs(result["global_image_enabled_verified"], False)
        self.assertIs(result["restore_verified"], False)

    def test_windows_files_plus_image_has_only_six_approved_fields(self):
        fixture, api, calls = self.fake(name="WindowsPC")
        policy.save_client_schedule("sched","once",31,"WindowsPC",
            "windows","both","frequent","CONFIGURE WINDOWS BACKUPS",
            provider=fixture,api=api)
        self.assertEqual(set(calls[2][1]), {
            "ses","sa","t_clientid","update_freq_incr","update_freq_full",
            "update_freq_image_incr","update_freq_image_full","image_letters"})

    def test_linux_image_or_wrong_confirmation_is_denied_before_login(self):
        fixture, api, calls = self.fake()
        for os, mode, phrase in [
            ("linux","windows_image","CONFIGURE LINUX FILE BACKUPS"),
            ("linux","both","CONFIGURE LINUX FILE BACKUPS"),
            ("linux","files","CONFIGURE WINDOWS BACKUPS"),
            ("windows","files","CONFIGURE LINUX FILE BACKUPS"),
            ("linux","files","CONFIGURE LINUX FILE BACKUPS "),
            ("unknown","files","CONFIGURE WINDOWS BACKUPS"),
            ("linux","files",""),
        ]:
            with self.subTest(os=os,mode=mode,phrase=phrase), self.assertRaises(ValueError):
                policy.save_client_schedule(
                    "sched","once",31,"DebianTest",os,mode,"daily",phrase,
                    provider=fixture,api=api)
        self.assertEqual(calls, [])

    def test_offline_or_wrong_identity_does_not_write(self):
        for online,name in ((False,"DebianTest"),(True,"Other")):
            fixture, api, calls = self.fake(name=name)
            fixture.online = online
            with self.subTest(name=name,online=online), self.assertRaises(ValueError):
                policy.save_client_schedule(
                    "sched","once",31,"DebianTest",
                    "linux","files","daily","CONFIGURE LINUX FILE BACKUPS",
                    provider=fixture,api=api)
            self.assertFalse(any(method=="POST" for _,_,method in calls))

    def test_missing_saved_ack_or_readback_fails_closed(self):
        for ack, read in ((False,True),(True,False)):
            fixture, api, calls = self.fake(acknowledged=ack,readback=read)
            with self.subTest(ack=ack,read=read), self.assertRaises(ValueError):
                policy.save_client_schedule(
                    "sched","once",31,"DebianTest",
                    "linux","files","daily","CONFIGURE LINUX FILE BACKUPS",
                    provider=fixture,api=api)
            self.assertEqual(sum(method=="POST" for _,_,method in calls), 1)

    def test_adapter_blocks_general_settings_and_arbitrary_keys_before_network(self):
        invalid = [
            ("GET", {"ses":"abc", "sa":"general", "t_clientid":"31"}),
            ("POST", {"ses":"abc", "sa":"general_save", "t_clientid":"31",
                      "backupfolder":"/srv/unsafe"}),
            ("POST", {"ses":"abc", "sa":"clientsettings_save", "t_clientid":"31",
                      "update_freq_incr":"18000", "update_freq_full":"2592000",
                      "default_dirs":"/etc"}),
            ("POST", {"ses":"abc", "sa":"clientsettings_save", "t_clientid":"31",
                      "update_freq_image_incr":"604800",
                      "update_freq_image_full":"2592000","image_letters":"ALL"}),
            ("POST", {"ses":"abc", "sa":"clientsettings_save", "t_clientid":"0",
                      "update_freq_incr":"18000", "update_freq_full":"2592000"}),
            ("POST", {"ses":"abc", "sa":"clientsettings_save", "t_clientid":"31",
                      "update_freq_incr":"0", "update_freq_full":"2592000"})
        ]
        for method, payload in invalid:
            with self.subTest(method=method,payload=payload), self.assertRaises(adapter.ClientStatusError):
                adapter._api("settings",payload,method=method)


if __name__=="__main__":
    unittest.main()
