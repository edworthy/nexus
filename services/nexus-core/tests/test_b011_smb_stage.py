"""B011 inactive Samba preview staging; no live Samba side effects."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
from unittest.mock import patch
import unittest

HERE = Path(__file__).resolve().parents[1] / "src"
SPEC = importlib.util.spec_from_file_location("nexus_smb_stage_test", HERE / "nexus_smb_stage.py")
stage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stage)

GOOD_REPORT = {
    "api_version": "v1", "source": "linux_mountinfo_statvfs_read_only",
    "scope": "nexus_host_local_mounts", "status": "available",
    "data_simulated": False, "privileged_actions": False,
    "repository_status": "not_configured", "smb_status": "not_configured",
    "mounts": [{
        "mountpoint": "/srv/backup-disk", "filesystem": "ext4", "device": "8:5",
        "available_bytes": 256 * 1024 ** 3, "status": "candidate_unverified",
        "reasons": [], "eligible_for_automated_backup": False,
        "operator_must_verify_independent_disk": True,
    }],
}


def make_plan(report=None, target="/srv/backup-disk", share="PrivateBackups",
              user="backupuser", space=100):
    planner = stage._share_module()
    return planner.plan_share(GOOD_REPORT if report is None else report,
                              target=target, share_name=share,
                              username=user, minimum_free_gib=space)


class InactiveSambaStageTests(unittest.TestCase):
    def test_preview_is_strictly_guest_disabled_read_only_inactive(self):
        snippet = stage.preview_config(make_plan())
        self.assertIn("[PrivateBackups]", snippet)
        self.assertIn("path = /srv/backup-disk", snippet)
        self.assertIn("read only = yes", snippet)
        self.assertIn("guest ok = no", snippet)
        self.assertIn("browseable = no", snippet)
        self.assertIn("valid users = backupuser", snippet)
        self.assertIn("follow symlinks = no", snippet)
        self.assertIn("wide links = no", snippet)
        self.assertNotIn("read only = no", snippet)

    def test_unavailable_mount_never_produces_a_preview(self):
        blocked = make_plan(target="/srv/missing")
        self.assertEqual(blocked["status"], "blocked")
        with self.assertRaises(stage.StageError):
            stage.preview_config(blocked)

    def test_low_capacity_and_read_only_mount_never_stage(self):
        for changes in ({"available_bytes": 0},
                        {"status": "not_recommended", "reasons": ["read_only_mount"]}):
            report = {**GOOD_REPORT, "mounts": [{**GOOD_REPORT["mounts"][0], **changes}]}
            with self.subTest(changes=changes), self.assertRaises(stage.StageError):
                stage.preview_config(make_plan(report))

    def test_forged_policy_or_approval_is_refused(self):
        plan = make_plan()
        modifications = (
            ("changes_performed", True),
            ("automatic_configuration_approved", True),
            ("samba_config_modified", True),
            ("samba_service_enabled", True),
            ("user_created", True),
            ("backup_repository_created", True),
            ("independent_physical_disk_verified", True),
        )
        for name, value in modifications:
            with self.subTest(name=name), self.assertRaises(stage.StageError):
                stage.preview_config({**plan, name: value})
        unsafe = {**plan, "preview_policy": {**plan["preview_policy"], "guest_access": True}}
        with self.assertRaises(stage.StageError):
            stage.preview_config(unsafe)

    def test_config_injection_paths_refused_even_if_preflight_candidate(self):
        for mount in ("/srv/with;semicolon", "/srv/has#comment",
                      "/srv/with\nnewline", "/srv/unicode-café",
                      "/srv/../etc", "/srv/with\\escape", "/etc/shadow",
                      "/srv/[section]", "/srv/trailing.", "/srv/trailing "):
            # Bypass upstream validation deliberately: even a forged
            # "no-warning" plan must not inject unexpected Samba syntax.
            good = make_plan()
            forged = {**good, "target_mountpoint": mount,
                      "preview_policy": {**good["preview_policy"], "share_path": mount}}
            with self.subTest(mount=repr(mount)), self.assertRaises(stage.StageError):
                stage.preview_config(forged)

    def test_forged_reserved_share_or_system_user_never_stages(self):
        good = make_plan()
        for share in ("global", "homes", "printers", "admin$"):
            with self.subTest(share=share), self.assertRaises(stage.StageError):
                stage.preview_config({**good, "share_name": share})
        for user in ("root", "nobody", "guest", "www-data"):
            with self.subTest(user=user), self.assertRaises(stage.StageError):
                stage.preview_config({**good, "username": user})

    def test_stage_writes_only_one_private_json_file_and_no_samba_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "inactive"
            result = stage.stage_preview(make_plan(), directory=directory,
                                         owner_uid=os.geteuid())
            self.assertEqual(result["status"], "staged_inactive")
            self.assertFalse(result["active"])
            self.assertFalse(result["samba_service_enabled"])
            self.assertFalse(result["configuration_included"])
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            created = directory / "PrivateBackups.preview.json"
            self.assertEqual(stat.S_IMODE(created.stat().st_mode), 0o600)
            self.assertEqual([p.name for p in directory.iterdir()], [created.name])
            saved = json.loads(created.read_text())
            self.assertEqual(saved["kind"], "nexus_b011_inactive_smb_preview")
            self.assertFalse(saved["changes_to_backup_target"])
            self.assertIn("guest ok = no", saved["smb_conf_preview"])
            self.assertIn("read only = yes", saved["smb_conf_preview"])

    def test_exclusive_staging_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "inactive"
            stage.stage_preview(make_plan(), directory=directory,
                                owner_uid=os.geteuid())
            with self.assertRaises(stage.StageError):
                stage.stage_preview(make_plan(), directory=directory,
                                    owner_uid=os.geteuid())

    def test_discard_removes_only_staged_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "inactive"
            stage.stage_preview(make_plan(), directory=directory, owner_uid=os.geteuid())
            outcome = stage.discard_preview("PrivateBackups", directory=directory,
                                            owner_uid=os.geteuid())
            self.assertEqual(outcome["status"], "discarded_inactive_preview")
            self.assertFalse(outcome["active"])
            self.assertEqual(list(directory.iterdir()), [])

    def test_symlink_staging_directory_and_weak_mode_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            private = root / "private"
            private.mkdir(mode=0o700)
            link = root / "link"
            link.symlink_to(private, target_is_directory=True)
            with self.assertRaises(stage.StageError):
                stage.stage_preview(make_plan(), directory=link, owner_uid=os.geteuid())
            private.chmod(0o755)
            with self.assertRaises(stage.StageError):
                stage.stage_preview(make_plan(), directory=private, owner_uid=os.geteuid())

    def test_symlink_or_hardlink_preview_never_discarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "inactive"
            directory.mkdir(mode=0o700)
            outside = Path(tmp) / "outside.txt"
            outside.write_text("preserve")
            (directory / "PrivateBackups.preview.json").symlink_to(outside)
            with self.assertRaises(stage.StageError):
                stage.discard_preview("PrivateBackups", directory=directory,
                                      owner_uid=os.geteuid())
            (directory / "PrivateBackups.preview.json").unlink()
            os.link(outside, directory / "PrivateBackups.preview.json")
            with self.assertRaises(stage.StageError):
                stage.discard_preview("PrivateBackups", directory=directory,
                                      owner_uid=os.geteuid())
            self.assertEqual(outside.read_text(), "preserve")

    def test_wrong_owner_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "inactive"
            with self.assertRaises(stage.StageError):
                stage.stage_preview(make_plan(), directory=directory,
                                    owner_uid=os.geteuid() + 999)

    def test_wrong_confirmation_rejects_stage_without_writes(self):
        with patch.object(stage, "_validated_plan", return_value=make_plan()):
            with patch.object(stage, "stage_preview", side_effect=AssertionError("writes attempted")):
                with self.assertRaises(SystemExit) as err:
                    stage.main(["stage", "--target", "/srv/backup-disk", "--share",
                                "PrivateBackups", "--user", "backupuser",
                                "--confirm", "YES"])
                self.assertEqual(err.exception.code, 2)

    def test_nonroot_cannot_stage_even_with_correct_confirmation(self):
        with patch.object(stage, "_validated_plan", return_value=make_plan()):
            with patch.object(stage.os, "geteuid", return_value=1234):
                with self.assertRaises(SystemExit) as err:
                    stage.main(["stage", "--target", "/srv/backup-disk", "--share",
                                "PrivateBackups", "--user", "backupuser",
                                "--confirm", "STAGE PrivateBackups OFFLINE"])
                self.assertEqual(err.exception.code, 2)

    def test_nonroot_can_preview_without_filesystem_writes(self):
        from io import StringIO
        with patch.object(stage, "_validated_plan", return_value=make_plan()):
            with patch("sys.stdout", StringIO()) as output:
                result = stage.main(["preview", "--target", "/srv/backup-disk",
                                     "--share", "PrivateBackups", "--user", "backupuser"])
        self.assertEqual(result, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["status"], "preview_only")
        self.assertFalse(payload["active"])
        self.assertFalse(payload["configuration_included"])

    def test_discard_rejects_wrong_confirmation_before_touching_files(self):
        with patch.object(stage, "discard_preview", side_effect=AssertionError("writes attempted")):
            with self.assertRaises(SystemExit) as err:
                stage.main(["discard", "--share", "PrivateBackups", "--confirm", "YES"])
            self.assertEqual(err.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
