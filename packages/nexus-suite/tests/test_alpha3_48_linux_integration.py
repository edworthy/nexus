"""Alpha3-48 Linux file-backup wiring and permissions source preflight.

This verifies that Linux onboarding is coupled to the same explicit,
owner-only, CSRF-protected UrBackup full-file start as Windows; it does not
touch the backup service, install Linux clients or attest a real recovery.
"""
from __future__ import annotations

import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def manifest() -> dict[str, str]:
    fields = {}
    for line in read("installer/packaging/versions.env").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            fields[key.strip()] = value.strip()
    return fields


class Alpha348LinuxBackupIntegration(unittest.TestCase):
    def test_versions_and_web_auth_dependency_match(self):
        values = manifest()
        self.assertRegex(values["NEXUS_SUITE_VERSION"], r"^0\.1\.0~alpha3-(4[89]|[5-9]\d|\d{3,})$")
        for key, minimum in (("NEXUS_AUTH_VERSION", 25),
                             ("NEXUS_WEB_VERSION", 35)):
            match = re.fullmatch(r"0\.1\.0-(\d+)", values[key])
            self.assertIsNotNone(match)
            self.assertGreaterEqual(int(match.group(1)), minimum)
        dependency = f"Depends: nexus-auth (>= {values['NEXUS_AUTH_VERSION']})"
        self.assertIn(dependency, read("web/nexus-web/packaging/build-deb.sh"))

    def test_linux_and_windows_exact_backend_confirmations(self):
        adapter = read("services/nexus-auth/src/nexus_urbackup_clients.py")
        auth = read("services/nexus-auth/src/nexus_auth.py")
        ast.parse(adapter)
        ast.parse(auth)
        self.assertIn("ALLOWED_START_CONFIRMATIONS = frozenset((", adapter)
        for phrase in ("START LINUX FILE BACKUP", "START WINDOWS FILE BACKUP"):
            self.assertIn(f'"{phrase}"', adapter)
        self.assertIn("confirmation not in ALLOWED_START_CONFIRMATIONS", adapter)
        self.assertIn("payload['confirmation'] not in _ub_clients.ALLOWED_START_CONFIRMATIONS", auth)
        self.assertEqual(auth.count("if path == '/api/v1/private/backup/urbackup/start-file':"), 1)
        self.assertIn("if user['role'] != 'owner':", auth)
        self.assertIn("hmac.compare_digest(supplied, user['csrf'])", auth)
        self.assertIn("urbackup_start_cooldown", auth)
        self.assertIn('"start_type": "full_file"', adapter)
        self.assertIn('HOST = "127.0.0.1"', adapter)
        self.assertNotIn('"start_type": "image"', adapter)

    def test_linux_operator_selection_required_before_request(self):
        app = read("web/nexus-web/src/App.tsx")
        ui = read("web/nexus-web/src/WindowsFirstBackup.tsx")
        guide = read("web/nexus-web/src/LinuxClientSetup.tsx")
        self.assertIn("setClientPlatform('linux')", app)
        self.assertIn("setSelectedClientId('')", app)
        # Both platform-dependent workflows must reset when the OS changes,
        # but sibling React keys must be distinct to preserve reconciliation.
        self.assertIn("<BackupPolicyWizard key={`backup-policy-${clientPlatform}`}", app)
        self.assertIn("<WindowsFirstBackup key={`first-backup-${clientPlatform}`} platform={clientPlatform}", app)
        self.assertIn("platform = 'windows'", ui)
        self.assertIn("START LINUX FILE BACKUP", ui)
        self.assertIn("linuxMachineConfirmed", ui)
        self.assertIn("isLinux ? linuxMachineConfirmed : confirmation === startConfirmation", ui)
        self.assertIn("setLinuxMachineConfirmed(false)", ui)
        self.assertIn("onSelectClient(event.target.value)", ui)
        self.assertIn("api.urbackupStartFile(", ui)
        self.assertIn("LinuxEasyBackup", ui)
        quick = read("web/nexus-web/src/LinuxEasyBackup.tsx")
        helper = read("web/nexus-web/src/linuxEasyBackup.ts")
        self.assertIn("Copy one-time setup command", quick)
        self.assertIn("servers: []", quick)
        self.assertIn("sudo urbackupclientctl add-backupdir", helper)
        self.assertIn("server-managed", quick.lower())
        self.assertNotIn("child_process", quick)
        self.assertNotIn("fetch(", quick)
        self.assertIn("urbackupclientctl add-backupdir --help", guide)
        self.assertIn("urbackupclientctl status", guide)
        self.assertIn("https://www.urbackup.org/download.html", guide)
        # No browser command execution or remote automatic Linux install.
        for prohibited in ("child_process", "exec(", "eval(", "fetch("):
            self.assertNotIn(prohibited, guide)

    def test_progress_and_recovery_are_shared_without_os_proof(self):
        shared = read("web/nexus-web/src/BackupProgressAndRestore.tsx")
        self.assertIn("platform = 'windows'", shared)
        self.assertIn("platform={platform}", shared)
        self.assertIn("compareRestoredFiles(original,restored)", shared)
        self.assertIn("No restore-verification status is stored or reported", shared)
        guide = read("web/nexus-web/src/LinuxClientSetup.tsx")
        self.assertIn("filtered status response does not attest", guide)
        self.assertIn("not Linux disk imaging or bare-metal recovery", guide)

    def test_linux_safety_regressions_are_selected_in_fast_build(self):
        script = read("build-next-deb.sh")
        self.assertIn("tests/linuxFirstBackup.test.ts", script)
        self.assertIn("tests/App.test.tsx", script)
        self.assertIn("test_alpha3_48_linux_integration.py", script)
        self.assertIn("python3 -m unittest discover -s services/nexus-auth/tests -q", script)
        tests = read("services/nexus-auth/tests/test_b012_urbackup_clients.py")
        self.assertIn("test_linux_client_requires_its_exact_confirmation", tests)
        tests_auth = read("services/nexus-auth/tests/test_auth.py")
        self.assertIn("test_linux_full_file_start_requires_owner_csrf", tests_auth)
        browser = read("web/nexus-web/tests/App.test.tsx")
        self.assertIn("describe('B015 Linux UrBackup first file backup'", browser)
        self.assertIn("START LINUX FILE BACKUP", browser)


if __name__ == "__main__":
    unittest.main()
