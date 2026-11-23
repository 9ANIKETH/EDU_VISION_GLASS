import time
import unittest

from edu_vision.config import load_config
from edu_vision.hal.base import GPIO
from edu_vision.input.button import ButtonEvent, ButtonStateMachine
from edu_vision.logging_setup import setup_logging


class FakeGPIO(GPIO):
    name = "fake"
    pressed = False

    def button_pressed(self) -> bool:
        return self.pressed

    def set_vibration(self, on: bool) -> None:
        pass

    def close(self) -> None:
        pass


class ButtonTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(use_env=False)
        self.cfg["gpio"].update({
            "button_debounce_ms": 5,
            "button_long_press_ms": 100,
            "button_multi_click_window_ms": 80,
        })
        self.log = setup_logging(self.cfg, force_stdout=True)
        self.gpio = FakeGPIO()
        self.sm = ButtonStateMachine(self.gpio, self.cfg, self.log)
        self.sm.start()

    def tearDown(self):
        self.sm.stop()

    def tap(self, duration_s=0.03):
        self.gpio.pressed = True
        time.sleep(duration_s)
        self.gpio.pressed = False
        time.sleep(0.02)

    def test_single_click(self):
        self.tap()
        self.assertEqual(self.sm.poll(0.3), ButtonEvent.SINGLE)

    def test_double_click(self):
        self.tap()
        time.sleep(0.03)
        self.tap()
        self.assertEqual(self.sm.poll(0.3), ButtonEvent.DOUBLE)

    def test_triple_click(self):
        for _ in range(3):
            self.tap()
            time.sleep(0.03)
        self.assertEqual(self.sm.poll(0.3), ButtonEvent.TRIPLE)

    def test_quad_click_is_sos(self):
        for _ in range(4):
            self.tap()
            time.sleep(0.03)
        self.assertEqual(self.sm.poll(0.3), ButtonEvent.QUAD)

    def test_five_clicks_still_language_mode(self):
        for _ in range(5):
            self.tap()
            time.sleep(0.03)
        self.assertEqual(self.sm.poll(0.3), ButtonEvent.TRIPLE)

    def test_long_press(self):
        self.gpio.pressed = True
        time.sleep(0.18)
        event = self.sm.poll(0.3)
        self.gpio.pressed = False
        self.assertEqual(event, ButtonEvent.LONG)


if __name__ == "__main__":
    unittest.main()
