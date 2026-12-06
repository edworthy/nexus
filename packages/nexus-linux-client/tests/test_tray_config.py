"""Optional Linux tray: HTTPS-only browser links and opt-in autostart."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

SRC=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
from tray_config import (ConfigError,autostart_enabled,read_console_url,
                         save_console_url,set_autostart,settings_path,
                         validate_console_url)


class TrayConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)

    def test_accept_https_origin_without_credentials(self):
        self.assertEqual(validate_console_url("https://nexus.home"),"https://nexus.home")
        self.assertEqual(validate_console_url("https://192.168.100.10:8767/"),"https://192.168.100.10:8767")
        self.assertEqual(validate_console_url("https://[2001:db8::5]:443"),"https://[2001:db8::5]:443")

    def test_reject_unsafe_or_ambiguous_console_links(self):
        invalid=("http://nexus.local","ftp://nexus.local",
                 "https://user:password@nexus.local",
                 "https://nexus.local/?token=123",
                 "https://nexus.local/restore",
                 "https://localhost","https://nexus.local:0",
                 "https://nexus.local/../etc","https://some host")
        for url in invalid:
            with self.subTest(url=url),self.assertRaises(ConfigError):
                validate_console_url(url)

    def test_save_and_reload_user_approved_origin(self):
        self.assertIsNone(read_console_url(self.home))
        result=save_console_url("https://nexus.home:8767/",self.home)
        self.assertEqual(result,"https://nexus.home:8767")
        self.assertEqual(read_console_url(self.home),result)
        file=settings_path(self.home)
        self.assertEqual(file.stat().st_mode & 0o777,0o600)
        self.assertNotIn("password",file.read_text())

    def test_reject_symlink_writes(self):
        filename=settings_path(self.home)
        filename.parent.mkdir(parents=True)
        outside=self.home/"outside.json"
        outside.write_text("untouched")
        filename.symlink_to(outside)
        self.assertIsNone(read_console_url(self.home))
        with self.assertRaises(ConfigError):
            save_console_url("https://nexus.home",self.home)
        self.assertEqual(outside.read_text(),"untouched")

    def test_autostart_is_opt_in_and_reversible(self):
        self.assertFalse(autostart_enabled(self.home))
        set_autostart(True,self.home)
        self.assertTrue(autostart_enabled(self.home))
        set_autostart(False,self.home)
        self.assertFalse(autostart_enabled(self.home))

    def test_autostart_has_no_shell_or_privileged_commands(self):
        set_autostart(True,self.home)
        startup=(self.home/".config/autostart/org.nexus.LinuxClient.tray.desktop").read_text()
        self.assertIn("Exec=/usr/bin/nexus-client-tray",startup)
        self.assertNotIn("sudo",startup)
        self.assertNotIn("pkexec",startup)
        self.assertNotIn("sh -c",startup)


if __name__=="__main__":
    unittest.main()
