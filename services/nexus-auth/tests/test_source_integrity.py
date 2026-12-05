"""Static Nexus Auth integrity checks: fail on corrupt or duplicated module."""
import ast
from pathlib import Path
import re
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "src" / "nexus_auth.py"


class AuthSourceIntegrityTests(unittest.TestCase):
    def test_auth_module_is_valid_python(self):
        source = SOURCE.read_text(encoding="utf-8")
        compile(source, str(SOURCE), "exec")

    def test_no_accidental_module_duplication(self):
        source = SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(SOURCE))
        self.assertEqual(sum(isinstance(node, ast.ClassDef) and node.name == "AuthError"
                             for node in tree.body), 1)
        self.assertEqual(sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                             and node.name == "main" for node in tree.body), 1)
        self.assertEqual(sum(isinstance(node, ast.If) and
                             isinstance(node.test, ast.Compare) and
                             isinstance(node.test.left, ast.Name) and
                             node.test.left.id == "__name__"
                             for node in tree.body), 1)

    def test_web_asset_regex_and_urbackup_adapter_are_single_definitions(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count("WEB_ASSET = re.compile("), 1)
        self.assertIn("WEB_ASSET = re.compile(r'^[A-Za-z0-9_-]+\\.(?:js|css)$')", source)
        self.assertEqual(source.count("urbackup_client_lookup = _ub_clients.fetch_clients"), 1)
        self.assertEqual(source.count("class AuthError(ValueError):"), 1)


if __name__ == "__main__":
    unittest.main()
