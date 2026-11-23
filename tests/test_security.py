"""Regression tests for the security hardening pass."""

import os
import stat
import tempfile
import unittest
from pathlib import Path

from edu_vision.config import load_config, validate_config
from edu_vision.logging_setup import setup_logging
from edu_vision.navigation import WaypointStore
from edu_vision.sos.http_client import request_json
from edu_vision.sos.transport import mask_phone


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = load_config(use_env=False)

    def test_only_http_https_endpoints_are_allowed(self):
        for endpoint in ("file:///etc/passwd", "ftp://example.com/x", "//example.com/x", "/etc/passwd"):
            with self.subTest(endpoint=endpoint):
                payload, error = request_json(endpoint)
                self.assertIsNone(payload)
                self.assertIn("unsupported endpoint scheme", error)

    def test_empty_endpoint_is_reported_without_network(self):
        payload, error = request_json("")
        self.assertIsNone(payload)
        self.assertIn("no endpoint configured", error)

    def test_phone_numbers_are_masked_in_logs(self):
        self.assertEqual(mask_phone("+919876543210"), "+9*********10")
        self.assertEqual(mask_phone("123"), "***")

    def test_enabled_sos_without_config_is_a_config_problem(self):
        cfg = load_config(use_env=False)
        cfg["sos"]["enabled"] = True
        problems = validate_config(cfg)
        self.assertTrue(any("no contacts" in p for p in problems))
        self.assertTrue(any("no transport endpoint" in p for p in problems))

    def test_private_files_get_restricted_permissions_on_posix(self):
        if os.name == "nt":
            self.skipTest("POSIX permission bits are not meaningful on Windows")
        log_dir = Path(self.tmp.name) / "logs"
        cfg = load_config(use_env=False)
        cfg["logging"]["dir"] = str(log_dir)
        logger = setup_logging(cfg)
        self.addCleanup(lambda: [h.close() for h in logger.handlers])
        logger.info("security test")
        log_file = log_dir / cfg["logging"]["file"]
        self.assertTrue(log_file.exists())
        self.assertEqual(stat.S_IMODE(log_file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(log_dir.stat().st_mode), 0o700)

        self.cfg["navigation"]["waypoints_file"] = str(Path(self.tmp.name) / "waypoints.json")
        store = WaypointStore(self.cfg)
        store.add("Home", 20.0, 77.0)
        self.assertEqual(stat.S_IMODE(Path(store.path).stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
