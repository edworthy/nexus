"""Alpha3-57: selected-client-only, metadata-only UrBackup file version reads."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1]/"src"
spec = importlib.util.spec_from_file_location(
    "_nexus_urbackup_versions_test", SRC/"nexus_urbackup_clients.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
NOW = 1796560800


def version(backup_id=101, **overrides):
    return {"id": backup_id, "clientid":31, "backuptime":NOW-600,
            "incremental":0, "size_bytes":100000,
            "archived":0, **overrides}


class Fake:
    def __init__(self, rows=None, selected=31):
        self.calls=[]
        self.rows = rows if rows is not None else [version()]
        self.selected=selected

    def __call__(self, action, values, method="GET"):
        self.calls.append((action,dict(values),method))
        if action=="status":
            return {"status":[
                {"id":31,"name":"DebianLab","online":False},
                {"id":32,"name":"Other","online":True},
            ]}
        if action=="backups":
            return {"clientid":self.selected,"clientname":"DebianLab",
                    "backups":self.rows,
                    "backup_images":[{"id":999,"clientid":31,
                         "letter":"C","path":"/private/IMAGE.vhd"}],
                    "server_token":"NEVER_INCLUDE"}
        raise AssertionError("Unexpected provider action: "+action)


class Alpha357FileVersionsTests(unittest.TestCase):
    def read(self,provider,client_id=31,name="DebianLab"):
        with patch.object(adapter,"_login_session",return_value="temporary"):
            return adapter.fetch_file_backup_versions(
                "reader","ephemeral-secret",client_id,name,
                api=provider,clock=lambda:NOW)

    def test_selected_offline_client_read_is_metadata_only(self):
        f=Fake(rows=[version(101),version(102,backuptime=NOW-120,incremental=1,
                                           archived=1,delete_pending=True)])
        result=self.read(f)
        self.assertEqual([call[0] for call in f.calls],["status","backups"])
        self.assertEqual(f.calls[-1],("backups",
            {"ses":"temporary","sa":"backups","clientid":"31"},"GET"))
        self.assertEqual([r["backup_id"] for r in result["file_versions"]],[102,101])
        self.assertEqual(result["file_versions"][0]["kind"],"incremental_file")
        self.assertTrue(result["file_versions"][0]["archived"])
        self.assertTrue(result["file_versions"][0]["delete_pending"])
        self.assertFalse(result["backup_integrity_verified"])
        self.assertFalse(result["restore_verified"])
        self.assertFalse(result["file_contents_included"])
        self.assertFalse(result["privileged_actions"])
        self.assertFalse(result["credentials_stored"])
        serialized=json.dumps(result)
        for marker in ("ephemeral-secret","temporary","server_token",
                       "IMAGE.vhd","/private"):
            self.assertNotIn(marker,serialized)

    def test_empty_provider_list_is_distinct_from_unavailable(self):
        output=self.read(Fake(rows=[]))
        self.assertEqual(output["file_versions"],[])
        self.assertEqual(output["provider_record_count"],0)
        self.assertEqual(output["returned_count"],0)
        self.assertFalse(output["limited_to_recent_50"])

    def test_strict_client_visibility_blocks_wrong_client_before_backup_read(self):
        for cid,name in ((32,"DebianLab"),(31,"Other"),(33,"Nobody")):
            f=Fake()
            with self.subTest(cid=cid,name=name),self.assertRaises(adapter.ClientStatusError):
                self.read(f,cid,name)
            self.assertNotIn("backups",[c[0] for c in f.calls])

    def test_provider_identity_and_malformed_metadata_fail_closed(self):
        invalid_rows=[
            [version(clientid=32)],
            [version(id=True)],
            [version(backuptime=NOW+100000)],
            [version(size_bytes=-1)],
            [version(incremental=2)],
            [version(archived="0")],
            [version(delete_pending="true")],
            [version(),version()],
            ["malformed-row"],
        ]
        for rows in invalid_rows:
            with self.subTest(rows=rows),self.assertRaises(adapter.ClientStatusError):
                self.read(Fake(rows=rows))
        with self.assertRaises(adapter.ClientStatusError):
            self.read(Fake(selected=32))

    def test_bounded_recent_50_sorted_and_not_misrepresented_as_complete(self):
        rows=[version(1000+i,backuptime=NOW-60-i*10) for i in range(60)]
        result=self.read(Fake(rows=list(reversed(rows))))
        self.assertEqual(result["returned_count"],50)
        self.assertEqual(result["provider_record_count"],60)
        self.assertTrue(result["limited_to_recent_50"])
        self.assertEqual(result["file_versions"][0]["backup_id"],1000)
        self.assertEqual(result["file_versions"][-1]["backup_id"],1049)
        with self.assertRaises(adapter.ClientStatusError):
            self.read(Fake(rows=rows*10))

    def test_only_fixed_read_only_api_shape_is_allowed(self):
        base={"ses":"temporary","sa":"backups","clientid":"31"}
        invalid=[
            ({**base,"archive":"101"},"GET"),
            ({**base,"delete":"101"},"GET"),
            ({**base,"backupid":"101"},"GET"),
            ({**base,"path":"/etc"},"GET"),
            ({**base,"sa":"files"},"GET"),
            ({**base,"sa":"filesdl"},"GET"),
            ({**base,"mount":"1"},"GET"),
            ({**base,"clientid":"-1"},"GET"),
            ({**base,"clientid":"31&archive=101"},"GET"),
            (base,"POST"),
        ]
        for args,method in invalid:
            with self.subTest(args=args,method=method),self.assertRaises(adapter.ClientStatusError):
                adapter._api("backups",args,method=method)
        for action in ("files","filesdl","zipdl","restore","restore_backup"):
            with self.subTest(action=action),self.assertRaises(adapter.ClientStatusError):
                adapter._api(action,base)

    def test_no_backup_lookup_when_login_fails(self):
        f=Fake()
        with patch.object(adapter,"_login_session",
                          side_effect=adapter.ClientAuthenticationError("denied")):
            with self.assertRaises(adapter.ClientAuthenticationError):
                adapter.fetch_file_backup_versions("user","wrong",31,"DebianLab",
                                                    api=f,clock=lambda:NOW)
        self.assertEqual(f.calls,[])


if __name__=="__main__":
    unittest.main()
