"""Redirect navigation fixtures: no privileged listener or host mutation."""
import importlib.util
from pathlib import Path
import unittest

source = Path(__file__).resolve().parents[1] / "assets/nexus_http_redirect.py"
spec = importlib.util.spec_from_file_location("nexus_redirect_test", source)
redirect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(redirect)

POLICY = {"address": "192.168.100.161", "network": "192.168.100.0/24", "interface": "wlp3s0"}
TARGET = "https://192.168.100.161:8768/console/"
DOWNLOAD_TARGET = "https://192.168.100.161:8768/download/"


class RedirectTests(unittest.TestCase):
    def test_navigation_and_tracking_query(self):
        paths = {"/": DOWNLOAD_TARGET, "/?utm_source=chatgpt.com": DOWNLOAD_TARGET,
                 "/download": DOWNLOAD_TARGET, "/download/": DOWNLOAD_TARGET,
                 "/console": TARGET, "/console/": TARGET,
                 "/console/?return=https://example.com": TARGET}
        for path, expected in paths.items():
            for method in ("GET", "HEAD"):
                with self.subTest(path=path, method=method):
                    self.assertEqual(redirect.redirect_target(POLICY, 8768, POLICY["address"], path, method), expected)

    def test_wrong_host_is_never_reflected(self):
        for host in ("evil.example", "192.168.100.161:8768", "192.168.100.162", ""):
            self.assertIsNone(redirect.redirect_target(POLICY, 8768, host, "/", "GET"))
        self.assertEqual(redirect.redirect_target(POLICY, 8768, POLICY["address"] + ":80", "/", "GET"), DOWNLOAD_TARGET)

    def test_hostname_and_local_redirect(self):
        names = ("nexus", "nexus.local")
        for host in ("nexus", "NEXUS", "nexus.local:80"):
            name = host.lower().split(":")[0]
            self.assertEqual(redirect.redirect_target(POLICY, 8768, host, "/?utm_source=chatgpt.com", "GET", names),
                             f"https://{name}:8768/download/")
        for host in ("evil.local", "nexus.example.com", "nexus.local:8768"):
            self.assertIsNone(redirect.redirect_target(POLICY, 8768, host, "/", "GET", names))

    def test_no_http_api_or_writes(self):
        for path in ("/api/v1/auth/login", "/api/v1/auth/status", "/console/assets/app.js"):
            self.assertIsNone(redirect.redirect_target(POLICY, 8768, POLICY["address"], path, "GET"))
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
            self.assertIsNone(redirect.redirect_target(POLICY, 8768, POLICY["address"], "/", method))

    def test_invalid_target_and_port(self):
        for path in ("//evil.example/", "https://evil.example/", "/%2fconsole", "/#fragment"):
            self.assertIsNone(redirect.redirect_target(POLICY, 8768, POLICY["address"], path, "GET"))
        for port in (True, 80, 65536, "8768"):
            with self.assertRaises(ValueError):
                redirect.redirect_target(POLICY, port, POLICY["address"], "/", "GET")


if __name__ == "__main__":
    unittest.main()
