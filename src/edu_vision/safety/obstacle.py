"""Beep rate / vibration mapping from ToF distance.

Safety rule: warnings come from the ToF sensor only. This is not a white cane
replacement and must never be presented as one.
"""

from __future__ import annotations

import time
from typing import Any, Dict

from ..language import phrase
from ..language.tts import speak
from .tof import ToFMonitor, ToFReading


class ObstacleSystem:
    def __init__(self, cfg: Dict[str, Any], backend: Any, log: Any, language: str = "en") -> None:
        self.cfg = cfg
        self.backend = backend
        self.log = log
        self.language = language
        tcfg = cfg.get("safety", {}).get("tof", {})
        self.warning_cm = float(tcfg.get("warning_distance_cm", 150))
        self.critical_cm = float(tcfg.get("critical_distance_cm", 70))
        self.beep_far_s = float(tcfg.get("beep_period_ms_far", 1200)) / 1000.0
        self.beep_near_s = float(tcfg.get("beep_period_ms_near", 180)) / 1000.0
        self.freq = int(cfg.get("audio", {}).get("beep_frequency_hz", 1800))
        self.duration_ms = int(cfg.get("audio", {}).get("beep_duration_ms", 70))
        self.vibration_enabled = bool(cfg.get("gpio", {}).get("vibration_enabled", False))
        # Fresh boots have monotonic uptime near zero; allow an immediate first warning.
        self._last_beep = -float("inf")
        self._last_spoken = -float("inf")
        self._vibration_until = 0.0
        self.monitor = ToFMonitor(cfg, log, self.handle_reading, self.announce_sensor_silent)

    def start(self) -> None:
        self.monitor.start()

    def stop(self) -> None:
        self.backend.gpio().set_vibration(False)
        self.monitor.stop()

    def announce_sensor_silent(self) -> None:
        text = phrase("tof_silent", self.language)
        speak(text, self.language, self.cfg, self.backend.audio(), self.log)

    def handle_reading(self, reading: ToFReading) -> None:
        now = time.monotonic()
        try:
            if not reading.ok:
                return

            distance = reading.distance_cm
            if distance is None:
                return

            if distance <= self.critical_cm:
                period = self.beep_near_s
                if self.vibration_enabled:
                    self._vibration_until = now + 0.25
                if (now - self._last_spoken) >= 8.0:
                    self.log.warning("Critical obstacle: %.0f cm", distance)
                    speak(phrase("obstacle", self.language), self.language, self.cfg, self.backend.audio(), self.log)
                    self._last_spoken = now
            elif distance <= self.warning_cm:
                period = self.beep_far_s
                if self.vibration_enabled:
                    self._vibration_until = now + 0.1
            else:
                period = 0.0
                self._vibration_until = 0.0

            if period and (now - self._last_beep) >= period:
                self.backend.audio().beep(self.freq, self.duration_ms)
                self._last_beep = now
        finally:
            # Even a rejected read must be able to switch vibration off.
            self.backend.gpio().set_vibration(now < self._vibration_until)
