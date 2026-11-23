import threading
import time
import unittest
from unittest.mock import patch

from edu_vision.config import load_config
from edu_vision.logging_setup import setup_logging
from edu_vision.safety.obstacle import ObstacleSystem
from edu_vision.safety.tof import ToFMonitor, ToFReading
from edu_vision.hal.base import GPIO


class FakeSensor:
    def __init__(self, ok=True, distance_cm=50.0):
        self.ok = ok
        self.distance_cm = distance_cm
        self.closed = False

    def open(self):
        pass

    def read(self):
        return ToFReading(self.distance_cm if self.ok else None, time.monotonic(), self.ok)

    def close(self):
        self.closed = True


class RecordingGPIO(GPIO):
    name = "recording"
    vibration = []

    def button_pressed(self):
        return False

    def set_vibration(self, on):
        self.vibration.append(on)

    def close(self):
        pass


class RecordingAudio:
    name = "recording-audio"
    beeps = []

    def play_wav(self, path):
        return True

    def beep(self, frequency_hz, duration_ms):
        self.beeps.append((frequency_hz, duration_ms))
        return True

    def close(self):
        pass


class FakeBackend:
    def __init__(self):
        self._gpio = RecordingGPIO()
        self._audio = RecordingAudio()

    def gpio(self):
        return self._gpio

    def audio(self):
        return self._audio


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(use_env=False)
        self.log = setup_logging(self.cfg, force_stdout=True)

    def test_tof_watchdog_fires_after_silence(self):
        self.cfg["safety"]["tof"]["watchdog_timeout_s"] = 0.2
        fired = threading.Event()
        monitor = ToFMonitor(self.cfg, self.log, lambda r: None, fired.set)
        monitor.sensor = FakeSensor(ok=True)
        monitor.interval_s = 0.05
        monitor.start()
        time.sleep(0.15)
        self.assertFalse(fired.is_set(), "watchdog must not fire while readings are OK")
        monitor.sensor.ok = False
        time.sleep(0.35)
        self.assertTrue(fired.is_set(), "watchdog must fire when sensor goes silent")
        monitor.stop()
        self.assertTrue(monitor.sensor.closed)

    def test_obstacle_beeps_and_vibrates_for_near_object(self):
        backend = FakeBackend()
        RecordingGPIO.vibration = []
        RecordingAudio.beeps = []
        with patch("edu_vision.safety.obstacle.speak", return_value=True):
            system = ObstacleSystem(self.cfg, backend, self.log)
            system.vibration_enabled = True
            system.handle_reading(ToFReading(50.0, time.monotonic(), True))
            time.sleep(0.01)
            system.handle_reading(ToFReading(50.0, time.monotonic(), True))
        self.assertGreaterEqual(len(RecordingAudio.beeps), 1)
        self.assertIn(True, RecordingGPIO.vibration)

    def test_obstacle_silent_when_far(self):
        backend = FakeBackend()
        RecordingGPIO.vibration = []
        RecordingAudio.beeps = []
        with patch("edu_vision.safety.obstacle.speak", return_value=True):
            system = ObstacleSystem(self.cfg, backend, self.log)
            system.handle_reading(ToFReading(300.0, time.monotonic(), True))
        self.assertEqual(RecordingAudio.beeps, [])


if __name__ == "__main__":
    unittest.main()
