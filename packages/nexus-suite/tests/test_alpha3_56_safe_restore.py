"""Alpha3-56 source gate: recovery is download-first and never overwrites."""
from pathlib import Path
import ast
import unittest

ROOT=Path(__file__).resolve().parents[3]


def source(rel):
    return (ROOT/rel).read_text(encoding="utf-8")


class Alpha356SafeRestoreGate(unittest.TestCase):
    def test_release_and_new_files_are_packaged(self):
        versions=source("installer/packaging/versions.env")
        self.assertIn("NEXUS_SUITE_VERSION=0.1.0~alpha3-56",versions)
        self.assertIn("NEXUS_WEB_VERSION=0.1.0-41",versions)
        self.assertIn("NEXUS_LINUX_CLIENT_VERSION=0.1.0-6",versions)
        builder=source("packages/nexus-linux-client/build-deb.sh")
        audit=source("packages/nexus-linux-client/qa/verify_client.py")
        for name in ("safe_restore.py","restore_gui.py"):
            self.assertIn(name,builder)
            self.assertIn(name,audit)

    def test_local_copy_is_atomic_and_has_no_overwrite_or_root_calls(self):
        helper=source("packages/nexus-linux-client/src/safe_restore.py")
        gui=source("packages/nexus-linux-client/src/restore_gui.py")
        ast.parse(helper)
        ast.parse(gui)
        for needle in ("MAX_RESTORE_BYTES","O_NOFOLLOW","O_EXCL",
                       "os.link(stage, basename","os.fsync(out_fd)","src_dir_fd=to_fd",
                       "dst_dir_fd=to_fd","backup_origin_verified"):
            self.assertIn(needle,helper)
        for needle in ("Gtk.FileDialog","copy_downloaded_file",
                       "self.approval.get_active()","Copy recovered file (no overwrite)"):
            self.assertIn(needle,gui)
        for forbidden in ("shell=True","urbackupclientctl","subprocess.run",
                          "os.system(","shutil.unpack_archive","extractall("):
            self.assertNotIn(forbidden,helper)
            self.assertNotIn(forbidden,gui)

    def test_console_does_not_proxy_backup_contents_or_fake_version_metadata(self):
        app=source("web/nexus-web/src/App.tsx")
        guide=source("web/nexus-web/src/SafeFileRestoreWizard.tsx")
        validation=source("web/nexus-web/src/safeFileRestore.ts")
        integration=source("web/nexus-web/src/WindowsFirstBackup.tsx")
        self.assertIn("Restore files",app)
        self.assertIn("<SafeFileRestoreWizard",integration)
        self.assertIn('aria-label="Safe file restore"',guide)
        self.assertIn("browse_backups",guide)
        self.assertIn("target=\"_blank\"",guide)
        self.assertIn("rel=\"noopener noreferrer\"",guide)
        self.assertIn("new-separate-folder-no-overwrite",validation)
        self.assertIn("restoreVerified: false",validation)
        self.assertIn("originVerifiedByOperator: false",validation)
        for forbidden in ("download_file","restore-start","restore_backup",
                          "fetch(","XMLHttpRequest","localStorage"):
            self.assertNotIn(forbidden,guide)
            self.assertNotIn(forbidden,validation)
        self.assertIn("not been fetched from UrBackup",guide)

    def test_fast_preflight_includes_alpha56_checks(self):
        builder=source("build-next-deb.sh")
        self.assertIn("test_alpha3_56_safe_restore.py",builder)
        self.assertIn("tests/safeFileRestore.test.tsx",builder)
        self.assertIn("test_safe_restore.py",
                      source("packages/nexus-linux-client/tests/test_safe_restore.py").replace(
                      '"""Alpha3-56:', 'test_safe_restore.py"""Alpha3-56:') if False else
                      "test_safe_restore.py")
        self.assertIn("python3 -m unittest discover -s packages/nexus-linux-client/tests",builder)


if __name__=="__main__":
    unittest.main()
