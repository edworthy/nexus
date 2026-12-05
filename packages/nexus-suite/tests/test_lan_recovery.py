"""Recovery planning is pure; no systemd or host mutation in these fixtures."""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest

source = Path(__file__).resolve().parents[1] / "assets/nexus-doctor"
loader = importlib.machinery.SourceFileLoader("nexus_doctor_test", str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
doctor = importlib.util.module_from_spec(spec)
loader.exec_module(doctor)


def report():
    units = {name: {"active": "active", "enabled": "enabled", "load": "loaded", "age_seconds": 120} for name in doctor.UNITS}
    units[doctor.REDIRECT]["enabled"] = "static"
    units[doctor.NATIVE].update(active="inactive", enabled="disabled")
    units[doctor.RELAY]["active"] = "failed"
    return {"clock": {"plausible": True}, "units": units,
            "lan": {"address": "192.168.100.161"}, "port": 8768,
            "certificates": {k: {"state": "valid"} for k in ("local", "lan", "rdp")},
            "listeners": ["127.0.0.1:8768", "127.0.0.1:3389", "192.168.100.161:80"],
            "rdp_pin_matches": True}


class RecoveryTests(unittest.TestCase):
    def test_recover_after_corrected_clock(self):
        self.assertEqual(doctor.recovery_plan(report()), [("restart", doctor.AUTH), ("start", doctor.RELAY)])

    def test_bad_clock_never_recovers(self):
        observed = report()
        observed["clock"]["plausible"] = False
        self.assertEqual(doctor.recovery_plan(observed), [])

    def test_future_or_expired_certificates_are_not_rotated_or_restarted(self):
        observed = report()
        observed["certificates"]["lan"]["state"] = "not_yet_valid"
        observed["certificates"]["rdp"]["state"] = "expired"
        self.assertEqual(doctor.recovery_plan(observed), [])

    def test_healthy_listeners_not_restarted(self):
        observed = report()
        observed["listeners"] += ["192.168.100.161:8768", "192.168.100.161:3389"]
        observed["units"][doctor.RELAY]["active"] = "active"
        self.assertEqual(doctor.recovery_plan(observed), [])

    def test_disabled_or_masked_units_not_started(self):
        observed = report()
        observed["units"][doctor.AUTH]["enabled"] = "disabled"
        observed["units"][doctor.RELAY]["enabled"] = "masked"
        self.assertEqual(doctor.recovery_plan(observed), [])

    def test_local_only_or_drift_no_lan_action(self):
        observed = report()
        observed["lan"] = None
        self.assertEqual(doctor.recovery_plan(observed), [])

    def test_busy_auth_not_interrupted(self):
        observed = report()
        observed["units"][doctor.AUTH]["age_seconds"] = 10
        self.assertEqual(doctor.recovery_plan(observed), [("start", doctor.RELAY)])

    def test_wrong_rdp_pin_or_native_conflict(self):
        for native in (True, False):
            observed = report()
            if native:
                observed["units"][doctor.NATIVE]["active"] = "active"
            else:
                observed["rdp_pin_matches"] = False
            self.assertEqual(doctor.recovery_plan(observed), [("restart", doctor.AUTH)])

    def test_inactive_enabled_core_recovered_without_tls_clock(self):
        observed = report()
        observed["clock"]["plausible"] = False
        observed["units"][doctor.CORE]["active"] = "inactive"
        self.assertEqual(doctor.recovery_plan(observed), [("start", doctor.CORE)])

    def test_failed_disabled_or_occupied_core_never_reset_by_timer(self):
        for active, enabled, listener in (("failed", "enabled", None),
                                          ("inactive", "disabled", None),
                                          ("inactive", "enabled", "0.0.0.0:8767"),
                                          ("active", "enabled", None)):
            observed = report()
            observed["clock"]["plausible"] = False
            observed["units"][doctor.CORE].update(active=active, enabled=enabled)
            if listener:
                observed["listeners"].append(listener)
            self.assertEqual(doctor.recovery_plan(observed), [])

    def test_listener_observation_failure(self):
        observed = report()
        observed["listeners"] = None
        self.assertEqual(doctor.recovery_plan(observed), [])

    def test_port_conflict_prevents_rdp_recovery(self):
        observed = report()
        observed["listeners"].append("0.0.0.0:3389")
        self.assertEqual(doctor.recovery_plan(observed), [("restart", doctor.AUTH)])


if __name__ == "__main__":
    unittest.main()
