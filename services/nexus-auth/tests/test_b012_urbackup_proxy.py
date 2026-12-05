"""B012 Auth proxy refuses claims of verified backups or unsafe Core payloads."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "src/nexus_auth.py"
SPEC = importlib.util.spec_from_file_location("_nexus_auth_urbackup_tests", SOURCE)
auth = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(auth)

PAYLOAD = {
    "api_version": "v1", "source": "local_dpkg_systemd_read_only",
    "scope": "nexus_host_only", "data_simulated": False, "package": "urbackup-server",
    "package_status": "installed", "service_unit": "urbackupsrv.service",
    "service_status": "active", "service_active": True, "service_enabled": None,
    "backup_engine_integrated": False, "backup_repository_verified": False,
    "client_backups_verified": False, "restore_verified": False,
    "privileged_actions": False, "note": "Local package and unit observations only.",
    "local_web_port": {"host":"127.0.0.1","port":55414,
       "status":"not_reachable","transport":"tcp_connect_only",
       "service_identity_verified":False,"client_status_read":False},
}


class Reply:
    status = 200
    def __init__(self, body):
        self.body = body
    def read(self, size):
        return self.body[:size]
    def getheader(self, key, default=""):
        return "application/json" if key == "Content-Type" else default


class Connection:
    def __init__(self, body):
        self.body = body
        self.closed = False
    def request(self, method, path, headers):
        assert method == "GET"
        assert path == "/api/v1/backup/urbackup"
        assert headers == {"Host": "127.0.0.1:8767"}
    def getresponse(self):
        return Reply(self.body)
    def close(self):
        self.closed = True


class ProxyTests(unittest.TestCase):
    def report(self, data):
        connections = []
        def connect(host, port, timeout=2.0):
            self.assertEqual((host, port), (auth.CORE_HOST, auth.CORE_PORT))
            conn = Connection(json.dumps(data).encode())
            connections.append(conn)
            return conn
        with patch.object(auth.http.client, "HTTPConnection", connect):
            report = auth.core_urbackup_status()
        self.assertEqual(len(connections), 1)
        self.assertTrue(connections[0].closed)
        return report

    def test_local_read_only_status_is_forwarded(self):
        self.assertEqual(self.report(PAYLOAD)["service_unit"], "urbackupsrv.service")

    def test_forged_success_claims_are_rejected(self):
        for changes in ({"restore_verified": True}, {"client_backups_verified": True},
                        {"privileged_actions": True}, {"source": "remote"},
                        {"service_status": "active", "service_active": False},
                        {"service_unit": "bad.service"}, {"unexpected": "value"}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.report({**PAYLOAD, **changes}))

    def test_forged_web_port_claims_rejected(self):
        for changes in ({'service_identity_verified': True},
                        {'client_status_read': True},
                        {'host': '0.0.0.0'},
                        {'port': 55415},
                        {'status': 'backup_verified'},
                        {'transport': 'http_get'}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.report({
                    **PAYLOAD, 'local_web_port': {**PAYLOAD['local_web_port'], **changes}}))

    def test_uncertain_state_must_not_have_unit_or_active_flag(self):
        self.assertIsNone(self.report({**PAYLOAD, "service_status": "ambiguous"}))
        uncertain = {**PAYLOAD, "service_status": "unavailable",
                     "service_unit": None, "service_active": None, "service_enabled": None,
                     "local_web_port": {**PAYLOAD["local_web_port"], "status": "not_checked"}}
        self.assertEqual(self.report(uncertain)["service_status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
