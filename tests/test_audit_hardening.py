"""Regression tests for the security and runtime audit fixes."""

import copy
import unittest
from unittest.mock import patch

from edu_vision.cli import _redact_sos_result
from edu_vision.config import load_config, validate_config
from edu_vision.sos.controller import SOSController
from edu_vision.sos.directory import Contact, normalize_phone, select_recipients, valid_phone
from edu_vision.sos.http_client import sanitize_url, safe_error, validate_endpoint
from edu_vision.sos.location import LocationFix
from edu_vision.sos.transport import CallTransport, mask_phone
from edu_vision.vision.detector import Detector, LazyDetector


class FakeTransport(CallTransport):
    name = "fake"
    configured = True

    def __init__(self, succeed=True, raise_error=False):
        self.succeed = succeed
        self.raise_error = raise_error
        self.calls = []

    def call(self, phone, message):
        self.calls.append((phone, message))
        if self.raise_error:
            raise RuntimeError("gateway exploded")
        return self.succeed, "fake result"


class FakeLocation:
    name = "fake"

    def get_location(self):
        return LocationFix(available=False, source="fake", detail="unknown")


class BrokenDetector(Detector):
    name = "broken"

    def __init__(self):
        self.loads = 0

    def load(self):
        self.loads += 1
        raise RuntimeError("model file missing")

    def detect(self, frame):
        return []

    def close(self):
        return None


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(use_env=False)

    def test_endpoint_guard(self):
        ok, _ = validate_endpoint("http://127.0.0.1:8000/notify")
        self.assertTrue(ok)
        for endpoint in (
            "http://8.8.8.8/notify",
            "https://192.168.1.1/notify",
            "https://user:pass@example.com/notify",
            "ftp://example.com/notify",
            "",
        ):
            ok, _ = validate_endpoint(endpoint)
            self.assertFalse(ok, endpoint)
        ok, _ = validate_endpoint("http://192.168.1.1/notify", allow_private=True, allow_insecure_http=True)
        self.assertTrue(ok)

    def test_log_sanitization(self):
        self.assertEqual(
            sanitize_url("https://user:secret@example.com/notify?token=abc#frag"),
            "https://example.com/notify",
        )
        self.assertNotIn("secret", safe_error(Exception("bad https://user:secret@example.com/x\r\nnext"),
                                              "https://user:secret@example.com/x"))

    def test_phone_validation(self):
        self.assertEqual(normalize_phone("+91 98765 43210"), "+919876543210")
        self.assertEqual(normalize_phone("112"), "")
        self.assertTrue(valid_phone("112", allow_short=True))
        self.assertFalse(valid_phone("not-a-number"))

    def test_recipient_caps_after_online_merge(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["sos"]["emergency_number"] = "+911234567890"
        cfg["sos"]["contacts"] = [
            {"name": "Family", "phone": "+919876543210", "kind": "family"},
            {"name": "Hosp A", "phone": "+911111111111", "kind": "hospital"},
        ]
        cfg["sos"]["max_recipients"] = 2
        cfg["sos"]["hospitals"]["max_nearest"] = 1
        online = [
            Contact("Online A", "+912222222222", "hospital", 28.6, 77.2, 1.0, "online"),
            Contact("Online B", "+913333333333", "hospital", 28.7, 77.3, 2.0, "online"),
        ]
        location = LocationFix(True, 28.5, 77.1, 10.0, "test")
        with patch("edu_vision.sos.directory.online_hospitals", return_value=(online, "")):
            recipients, _ = select_recipients([], location, cfg)
        self.assertEqual(len(recipients), 2)
        self.assertEqual(recipients[0].phone, "+911234567890")
        self.assertEqual(recipients[1].phone, "+912222222222")

    def test_sos_failure_is_reported_not_crashed(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["sos"]["enabled"] = True
        cfg["sos"]["contacts"] = [{"name": "Family", "phone": "+919876543210", "kind": "family"}]
        cfg["sos"]["call_mode"] = "auto"  # this test is about immediate call failure
        spoken = []
        controller = SOSController(
            cfg,
            say=lambda key, **kwargs: spoken.append(key),
            transport=FakeTransport(succeed=False),
            location_provider=FakeLocation(),
            sleep_fn=lambda _s: None,
        )
        result = controller.dispatch()
        self.assertEqual(result.state, "failed")
        self.assertEqual(result.delivered_count, 0)
        self.assertIn("sos_failed", spoken)

    def test_sos_transport_exception_is_contained(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["sos"]["enabled"] = True
        cfg["sos"]["contacts"] = [{"name": "Family", "phone": "+919876543210", "kind": "family"}]
        cfg["sos"]["call_mode"] = "auto"  # this test is about immediate call failure
        controller = SOSController(
            cfg,
            transport=FakeTransport(raise_error=True),
            location_provider=FakeLocation(),
            sleep_fn=lambda _s: None,
        )
        result = controller.dispatch()
        self.assertEqual(result.state, "failed")
        self.assertIn("transport error", result.attempts[0].detail)

    def test_cli_redacts_pii(self):
        data = {
            "recipients": [{"phone": "+919876543210"}],
            "attempts": [{"contact": {"phone": "+911234567890"}}],
            "message": "Location: 28.613900, 77.209000",
            "location": {"available": True, "source": "wifi", "detail": "secret"},
        }
        clean = _redact_sos_result(data)
        self.assertEqual(clean["recipients"][0]["phone"], mask_phone("+919876543210"))
        self.assertNotIn("28.6139", clean["message"])
        self.assertEqual(clean["location"]["detail"], "redacted")

    def test_config_safety_validation(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["safety"]["tof"]["warning_distance_cm"] = 20
        cfg["safety"]["tof"]["critical_distance_cm"] = 100
        cfg["sos"]["confirm_s"] = 0
        cfg["logging"]["file"] = "../outside.log"
        problems = validate_config(cfg)
        joined = " ".join(problems)
        self.assertIn("warning_distance_cm must be greater", joined)
        self.assertIn("confirm_s must be > 0", joined)
        self.assertIn("logging.file must be a plain filename", joined)

    def test_detector_failure_is_cached(self):
        inner = BrokenDetector()
        lazy = LazyDetector(inner, log=None)
        self.assertEqual(lazy.detect(None), [])
        self.assertEqual(lazy.detect(None), [])
        self.assertEqual(inner.loads, 1)
        self.assertIn("model file missing", lazy.unavailable_reason)

    def test_packaged_default_config_exists(self):
        from edu_vision.config import DEFAULT_CONFIG_PATH

        self.assertTrue(DEFAULT_CONFIG_PATH.is_file(), DEFAULT_CONFIG_PATH)


if __name__ == "__main__":
    unittest.main()
