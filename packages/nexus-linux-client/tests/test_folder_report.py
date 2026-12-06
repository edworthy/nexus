"""Alpha3-53 local UrBackup folder report: no network, no credentials."""
import json
from pathlib import Path
import sys
import unittest

SRC=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
from client_core import ClientError,ClientSnapshot
from folder_report import make_local_report


def snapshot(*,folders=("/home/demo/Documents",)):
    return ClientSnapshot(True,True,1,True,True,folders)


class LocalFolderReportTests(unittest.TestCase):
    def test_reports_exact_client_list_without_server_secret(self):
        doc=make_local_report(snapshot(), "DebianLab",2000,2010)
        data=json.loads(doc)
        self.assertEqual(data["client_name"],"DebianLab")
        self.assertEqual(data["folders"],["/home/demo/Documents"])
        self.assertEqual(data["observed_epoch"],2000)
        self.assertEqual(data["source"],"urbackupclientctl_list-backupdirs")
        self.assertNotIn("internet_authkey",doc)
        self.assertNotIn("protected",doc)

    def test_unavailable_stale_or_empty_folders_do_not_report_success(self):
        fixtures=[
            (ClientSnapshot(False,False,None,False,False,()),"DebianLab",2000,2010),
            (snapshot(folders=()),"DebianLab",2000,2010),
            (snapshot(),"DebianLab",2000,2350),
            (snapshot(),"",2000,2010),
            (snapshot(),"Bad Name",2000,2010),
        ]
        for snap,name,when,now in fixtures:
            with self.subTest(name=name),self.assertRaises(ClientError):
                make_local_report(snap,name,when,now)

    def test_unsafe_or_traversal_paths_are_rejected(self):
        for path in ("/home/demo/../secret", "/home/demo/\nanything", "relative"):
            with self.subTest(path=path),self.assertRaises(ClientError):
                make_local_report(snapshot(folders=(path,)),"DebianLab",2000,2010)


if __name__=="__main__":
    unittest.main()
