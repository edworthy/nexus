"""Alpha3-53: safe per-client backup management with strict readback."""
import importlib.util
import json
from pathlib import Path
import unittest

SRC=Path(__file__).resolve().parents[1]/"src"


def load(name,filename):
    spec=importlib.util.spec_from_file_location(name,SRC/filename)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


management=load("nexus_management_tests","nexus_backup_management.py")
adapter=load("nexus_urbackup_client_management_tests","nexus_urbackup_clients.py")


class Fixture:
    ClientStatusError=adapter.ClientStatusError
    def __init__(self,*,name="DebianLab",online=True,ack=True,readback=True):
        self.name,self.online,self.ack,self.readback=name,online,ack,readback
        self.values={
            "update_freq_incr":"18000","update_freq_full":"2592000",
            "max_file_incr":"100","max_file_full":"10",
            "min_file_incr":"5","min_file_full":"2",
            "exclude_files":"*.log",
        }
        self.calls=[]
    def _login_session(self,user,password,api):
        if not user or not password:
            raise self.ClientStatusError("Credentials required")
        return "one-time-session"
    def _clients(self,payload,timestamp):
        return [{"id":31,"name":self.name,"online":self.online}]
    def api(self,action,payload,method="GET"):
        self.calls.append((action,dict(payload),method))
        if action=="status":
            return {"status":[]}
        if action!="settings":
            raise AssertionError("Unexpected provider operation")
        if method=="POST":
            if self.ack:
                self.values.update({k:v for k,v in payload.items()
                                    if k not in ("ses","sa","t_clientid")})
            return {"saved_ok":self.ack}
        values=self.values
        if not self.readback and len([x for x in self.calls if x[0]=="settings" and x[2]=="GET"])>1:
            values={**values,"update_freq_incr":"18000"}
        return {"sa":"clientsettings","settings":{
            "clientid":31,"clientname":self.name,
            **{key:{"value":value} for key,value in values.items()}}}


class ManagementTests(unittest.TestCase):
    def request(self,fixture):
        return management.inspect_client_management("operator","secret",31,"DebianLab",
            "linux",provider=fixture,api=fixture.api,clock=lambda:1796560800)

    def test_read_only_review_reports_values_without_source_path_claim(self):
        f=Fixture()
        result=self.request(f)
        self.assertEqual(result["retention_max_counts"],{"incremental":100,"full":10})
        self.assertEqual(result["excluded_patterns"],"*.log")
        self.assertEqual(len(result["revision"]),64)
        self.assertFalse(result["effective_client_folders_verified"])
        self.assertFalse(result["backup_completed"])
        self.assertFalse(result["restore_verified"])
        self.assertNotIn("secret",json.dumps(result))
        self.assertFalse(any(method=="POST" for _,_,method in f.calls))

    def test_management_save_one_selected_client_and_verify_readback(self):
        f=Fixture()
        revision=self.request(f)["revision"]
        result=management.save_client_management(
            "operator","secret",31,"DebianLab","linux","daily",
            "balanced","developer",revision,"MANAGE LINUX FILE BACKUPS",
            provider=f,api=f.api,clock=lambda:1796560800)
        posted=[call for call in f.calls if call[2]=="POST"]
        self.assertEqual(len(posted),1)
        self.assertEqual(posted[0][1],{
            "ses":"one-time-session","sa":"clientsettings_save","t_clientid":"31",
            "update_freq_incr":"86400","update_freq_full":"1209600",
            "max_file_incr":"30","max_file_full":"6",
            "exclude_files":"*/.cache/*;*/node_modules/*"})
        self.assertTrue(result["policy_readback_verified"])
        for key in ("effective_client_folders_verified","automatic_backups_active",
                    "backup_completed","restore_verified"):
            self.assertIs(result[key],False)
        self.assertNotIn("secret",json.dumps(result))
        self.assertNotIn("one-time-session",json.dumps(result))

    def test_keep_exclusions_and_retention_do_not_overwrite_existing_values(self):
        f=Fixture()
        revision=self.request(f)["revision"]
        result=management.save_client_management(
            "operator","secret",31,"DebianLab","linux","standard",
            "keep","keep",revision,"MANAGE LINUX FILE BACKUPS",
            provider=f,api=f.api)
        posted=[c[1] for c in f.calls if c[2]=="POST"][0]
        self.assertEqual(set(posted),{"ses","sa","t_clientid","update_freq_incr","update_freq_full"})
        self.assertEqual(f.values["exclude_files"],"*.log")
        self.assertFalse(result["exclusions_changed"])
        self.assertFalse(result["retention_changed"])

    def test_stale_revision_refused_before_post(self):
        f=Fixture()
        revision=self.request(f)["revision"]
        f.values["exclude_files"]="changed"
        with self.assertRaises(adapter.ClientStatusError):
            management.save_client_management("operator","secret",31,"DebianLab","linux",
                "daily","balanced","keep",revision,"MANAGE LINUX FILE BACKUPS",
                provider=f,api=f.api)
        self.assertFalse(any(m=="POST" for _,_,m in f.calls))

    def test_invalid_review_and_confirms_are_denied_without_network(self):
        f=Fixture()
        for confirm in ("", "MANAGE WINDOWS FILE BACKUPS", "MANAGE LINUX FILE BACKUPS "):
            with self.subTest(confirm=confirm),self.assertRaises(adapter.ClientStatusError):
                management.save_client_management("operator","secret",31,"DebianLab","linux",
                    "daily","balanced","keep","a"*64,confirm,provider=f,api=f.api)
        self.assertEqual(f.calls,[])

    def test_offline_and_client_identity_mismatch_fail_closed(self):
        for f in (Fixture(online=False),Fixture(name="Other")):
            with self.subTest(name=f.name,online=f.online),self.assertRaises(adapter.ClientStatusError):
                self.request(f)
            self.assertFalse(any(m=="POST" for _,_,m in f.calls))

    def test_retention_lower_than_existing_minimum_refused(self):
        f=Fixture()
        f.values["min_file_incr"]="40"
        revision=self.request(f)["revision"]
        with self.assertRaises(adapter.ClientStatusError):
            management.save_client_management("operator","secret",31,"DebianLab","linux",
                "daily","compact","keep",revision,"MANAGE LINUX FILE BACKUPS",
                provider=f,api=f.api)
        self.assertFalse(any(m=="POST" for _,_,m in f.calls))

    def test_acknowledgement_or_changed_readback_does_not_claim_success(self):
        for f in (Fixture(ack=False),Fixture(readback=False)):
            with self.subTest(ack=f.ack,readback=f.readback):
                revision=self.request(f)["revision"]
                with self.assertRaises(adapter.ClientStatusError):
                    management.save_client_management("operator","secret",31,"DebianLab",
                        "linux","daily","balanced","keep",revision,
                        "MANAGE LINUX FILE BACKUPS",provider=f,api=f.api)
                self.assertEqual(sum(method=="POST" for _,_,method in f.calls),1)

    def test_missing_or_unsafe_current_values_fail_closed(self):
        for key,value in (("max_file_incr",None),("exclude_files","bad\npattern"),
                          ("min_file_full","not-a-number")):
            f=Fixture()
            f.values[key]=value
            with self.subTest(key=key),self.assertRaises(adapter.ClientStatusError):
                self.request(f)

    def test_adapter_rejects_global_settings_arbitrary_patterns_and_min_mutations(self):
        forbidden=[
            {"ses":"x","sa":"general_save","t_clientid":"31","exclude_files":""},
            {"ses":"x","sa":"clientsettings_save","t_clientid":"31",
             "update_freq_incr":"18000","update_freq_full":"2592000",
             "exclude_files":"**/secrets/*"},
            {"ses":"x","sa":"clientsettings_save","t_clientid":"31",
             "update_freq_incr":"18000","update_freq_full":"2592000",
             "max_file_incr":"1","max_file_full":"1"},
            {"ses":"x","sa":"clientsettings_save","t_clientid":"31",
             "update_freq_incr":"18000","update_freq_full":"2592000",
             "min_file_incr":"0","max_file_incr":"30","max_file_full":"6"},
        ]
        for values in forbidden:
            with self.subTest(values=values),self.assertRaises(adapter.ClientStatusError):
                adapter._api("settings",values,method="POST")


if __name__=="__main__":
    unittest.main()
