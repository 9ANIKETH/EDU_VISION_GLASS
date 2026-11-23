import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from edu_vision.config import load_config
from edu_vision.logging_setup import setup_logging
from edu_vision.power.battery import BatteryMonitor
from edu_vision.power.thermal import ThermalMonitor


class PowerTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(use_env=False)
        self.log = setup_logging(self.cfg, force_stdout=True)

    def test_thermal_warning_and_throttle(self):
        monitor = ThermalMonitor(self.cfg, self.log)
        with patch("edu_vision.power.thermal.read_temperature_c", return_value=(90.0, "test")):
            status = monitor.check()
        self.assertTrue(status.throttled)
        self.assertTrue(status.warning, "warning should fire on first crossing")
        with patch("edu_vision.power.thermal.read_temperature_c", return_value=(90.0, "test")):
            status2 = monitor.check()
        self.assertFalse(status2.warning, "warning should latch until cooldown")

    def test_thermal_recovers_after_hysteresis(self):
        monitor = ThermalMonitor(self.cfg, self.log)
        with patch("edu_vision.power.thermal.read_temperature_c", return_value=(90.0, "test")):
            monitor.check()
        with patch("edu_vision.power.thermal.read_temperature_c", return_value=(60.0, "test")):
            status = monitor.check()
        self.assertFalse(status.warning)
        self.assertFalse(status.throttled)
        with patch("edu_vision.power.thermal.read_temperature_c", return_value=(90.0, "test")):
            status = monitor.check()
        self.assertTrue(status.warning, "warning should re-arm after cooldown")

    def test_battery_unknown_without_gauge(self):
        monitor = BatteryMonitor(self.cfg, self.log)
        status = monitor.check()
        self.assertEqual(status.state, "unknown")
        self.assertIsNone(status.percent)
        self.assertEqual(status.source, "unavailable")
        self.assertIsNotNone(status.estimated_percent)
        self.assertIn("ESTIMATE ONLY", status.detail)

    def test_battery_readout_low_and_critical(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "battery"
            path.write_text("15\n", encoding="utf-8")
            self.cfg["safety"]["battery"]["readout_available"] = True
            self.cfg["safety"]["battery"]["readout_kind"] = "percent"
            self.cfg["safety"]["battery"]["readout_path"] = str(path)
            monitor = BatteryMonitor(self.cfg, self.log)
            self.assertEqual(monitor.check().state, "low")
            path.write_text("8\n", encoding="utf-8")
            self.assertEqual(monitor.check().state, "critical")
            path.write_text("60\n", encoding="utf-8")
            self.assertEqual(monitor.check().state, "ok")

    def test_battery_rejects_unconfigured_and_voltage_readouts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "battery"
            path.write_text("3.85\n", encoding="utf-8")
            self.cfg["safety"]["battery"]["readout_available"] = True
            self.cfg["safety"]["battery"]["readout_path"] = str(path)
            # No readout_kind: must be ignored rather than guessed.
            self.assertIsNone(BatteryMonitor(self.cfg, self.log).check().percent)
            # Voltage needs a discharge curve we don't have: still ignored.
            self.cfg["safety"]["battery"]["readout_kind"] = "voltage"
            status = BatteryMonitor(self.cfg, self.log).check()
            self.assertIsNone(status.percent)
            self.assertEqual(status.state, "unknown")


if __name__ == "__main__":
    unittest.main()
