import unittest
from unittest.mock import patch

from edu_vision.app import EduVisionApp
from edu_vision.config import load_config
from edu_vision.input.button import ButtonEvent
from edu_vision.logging_setup import setup_logging


class AppTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(use_env=False)
        self.cfg["board"]["force"] = "sim"
        self.cfg["language"]["tts_tiers"] = []
        self.log = setup_logging(self.cfg, force_stdout=True)

    def make_app(self):
        with patch("edu_vision.app.speak", return_value=True):
            return EduVisionApp(self.cfg, self.log)

    def test_mode_dispatch(self):
        app = self.make_app()
        try:
            calls = []
            app.run_object = lambda: calls.append("object") or {"mode": "object"}
            app.run_text = lambda: calls.append("text") or {"mode": "text"}
            app.cycle_language = lambda: calls.append("language") or {"mode": "language"}
            app.run_describe = lambda: calls.append("describe") or {"mode": "describe"}
            app.run_sos = lambda: calls.append("sos") or {"state": "disabled"}
            for event in ButtonEvent:
                app.handle_event(event)
            self.assertEqual(calls, ["object", "text", "language", "describe", "sos"])
        finally:
            app.close()

    def test_thermal_throttle_skips_detection(self):
        app = self.make_app()
        try:
            app._ai_throttled = True
            with patch.object(app.detector, "detect") as detect:
                result = app.run_object()
            self.assertIn("throttled", result.get("error", ""))
            detect.assert_not_called()
        finally:
            app.close()

    def test_sigterm_request_sets_stop_flag(self):
        app = self.make_app()
        try:
            app._running = True
            app._request_stop(15, None)
            self.assertFalse(app._running)
        finally:
            app.close()


if __name__ == "__main__":
    unittest.main()
