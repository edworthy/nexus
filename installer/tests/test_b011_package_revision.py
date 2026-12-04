"""Protect all Core version gates from lexical string-ordering mistakes."""
import importlib.util
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / 'qa/package_audit.py'
SPEC = importlib.util.spec_from_file_location('nexus_package_audit_b011', SRC)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class DebianRevisionAuditTests(unittest.TestCase):
    def test_numeric_revision_10_is_newer_than_9(self):
        self.assertTrue(audit.debian_version_at_least('0.1.0-10', '0.1.0-9'))
        self.assertFalse(audit.debian_version_at_least('0.1.0-8', '0.1.0-9'))

    def test_pre_release_and_old_revisions_do_not_bypass_safety_gates(self):
        self.assertTrue(audit.debian_version_at_least('0.1.0-9', '0.1.0-9'))
        self.assertFalse(audit.debian_version_at_least('0.1.0-1', '0.1.0-9'))
        self.assertFalse(audit.debian_version_at_least('0.1.0~alpha3-8', '0.1.0-9'))

    def test_invalid_debian_revision_raises_instead_of_appearing_old(self):
        with self.assertRaises(ValueError):
            audit.debian_version_at_least('not a package version', '0.1.0-9')


if __name__ == '__main__':
    unittest.main()
