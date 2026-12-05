"""B012 package/unit discovery is read-only and never reports successful backups."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "src/nexus_urbackup.py"
SPEC = importlib.util.spec_from_file_location("_nexus_urbackup_tests", PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def fixture(package="installed", units=None):
    units = units or {
        "urbackupsrv.service": ("loaded", "active", "generated"),
        "urbackup-server.service": ("not-found", "inactive", ""),
    }
    seen = []

    def run(argv):
        seen.append(argv)
        if argv[0].endswith("dpkg-query"):
            return (0, package) if package != "missing" else (1, "")
        unit = argv[-1]
        if unit not in units:
            return None
        load, active, enabled = units[unit]
        return 0, f"LoadState={load}\nActiveState={active}\nUnitFileState={enabled}\n"
    return run, seen


class DiscoveryTests(unittest.TestCase):
    def test_detects_sysv_derived_service_without_claiming_backup_success(self):
        run, seen = fixture()
        result = mod.sample(run, lambda: 'not_reachable')
        self.assertEqual(result["package_status"], "installed")
        self.assertEqual(result["service_status"], "active")
        self.assertEqual(result["service_unit"], "urbackupsrv.service")
        self.assertIs(result["service_active"], True)
        self.assertIsNone(result["service_enabled"])  # generated SysV unit
        self.assertFalse(result["backup_engine_integrated"])
        self.assertFalse(result["backup_repository_verified"])
        self.assertFalse(result["client_backups_verified"])
        self.assertFalse(result["restore_verified"])
        self.assertFalse(result["privileged_actions"])
        self.assertTrue(all(cmd[0] in ("/usr/bin/dpkg-query", "/usr/bin/systemctl") for cmd in seen))

    def test_absent_package_and_units_are_not_installed(self):
        run, _ = fixture("missing", {
            name: ("not-found", "inactive", "") for name in mod.UNITS
        })
        result = mod.sample(run, lambda: 'not_reachable')
        self.assertEqual(result["package_status"], "not_installed")
        self.assertEqual(result["service_status"], "not_found")
        self.assertIsNone(result["service_active"])
        self.assertIsNone(result["service_unit"])

    def test_two_loaded_units_are_ambiguous(self):
        run, _ = fixture("installed", {
            name: ("loaded", "active", "enabled") for name in mod.UNITS
        })
        result = mod.sample(run, lambda: 'not_reachable')
        self.assertEqual(result["service_status"], "ambiguous")
        self.assertIsNone(result["service_unit"])
        self.assertIsNone(result["service_active"])

    def test_failed_command_yields_unavailable_not_success(self):
        run, _ = fixture()
        def unavailable(argv):
            return None if argv[-1] == "urbackupsrv.service" else run(argv)
        result = mod.sample(unavailable, lambda: 'not_reachable')
        self.assertEqual(result["service_status"], "unavailable")
        self.assertIsNone(result["service_active"])

    def test_active_primary_and_unavailable_alias_cannot_claim_active(self):
        run, _ = fixture()
        def incomplete(argv):
            return None if argv[-1] == "urbackup-server.service" else run(argv)
        result = mod.sample(incomplete, lambda: 'not_reachable')
        self.assertEqual(result["service_status"], "unavailable")
        self.assertIsNone(result["service_unit"])
        self.assertIsNone(result["service_active"])

    def test_malformed_systemd_output_not_trusted(self):
        self.assertIsNone(mod._unit_status("urbackupsrv.service", lambda _: (0, "ActiveState=active\n")))
        self.assertIsNone(mod._unit_status("urbackupsrv.service", lambda _: (0, "LoadState=masked\nActiveState=active\n")))

    def test_default_http_port_probe_is_only_local_and_never_reads_http(self):
        class Socket:
            def __init__(self):
                self.closed = False
            def close(self):
                self.closed = True
        calls = []
        sock = Socket()
        def connect(address, timeout):
            calls.append((address, timeout))
            return sock
        self.assertEqual(mod.probe_local_web_port(connect), 'reachable_unverified')
        self.assertEqual(calls, [(('127.0.0.1', 55414), 0.4)])
        self.assertTrue(sock.closed)
        self.assertEqual(mod.probe_local_web_port(
            lambda address, timeout: (_ for _ in ()).throw(ConnectionRefusedError())), 'not_reachable')

    def test_inactive_service_never_attempts_web_probe(self):
        run, _ = fixture('installed', {
            'urbackupsrv.service': ('loaded', 'inactive', 'enabled'),
            'urbackup-server.service': ('not-found', 'inactive', ''),
        })
        def forbidden():
            raise AssertionError('Unexpected port connection')
        self.assertEqual(mod.sample(run, forbidden)['local_web_port']['status'], 'not_checked')
        self.assertEqual(mod.sample(run, forbidden)['service_status'], 'inactive')

    def test_no_shell_or_network_actions(self):
        class Output:
            returncode = 0
            stdout = "installed"
        with patch.object(mod.subprocess, "run", return_value=Output()) as execute:
            mod._package_status()
        argv = execute.call_args.args[0]
        self.assertEqual(argv[0], "/usr/bin/dpkg-query")
        self.assertEqual(execute.call_args.kwargs["check"], False)
        self.assertEqual(execute.call_args.kwargs["timeout"], 2)
        self.assertNotIn("shell", execute.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
