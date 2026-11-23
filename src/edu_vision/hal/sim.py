"""Simulated backend for development without board hardware."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from .base import Audio, BoardInfo, Camera, GPIO, HardwareBackend, NullNPU


class SimCamera(Camera):
    name = "sim-camera"

    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self._frame: Any = None

    def open(self) -> None:
        try:
            import numpy as np

            height = int(self.cfg.get("camera", {}).get("height", 720))
            width = int(self.cfg.get("camera", {}).get("width", 1280))
            self._frame = np.full((height, width, 3), 96, dtype="uint8")
        except Exception:
            self._frame = None

    def read(self) -> Optional[Any]:
        return self._frame

    def close(self) -> None:
        self._frame = None


class SimGPIO(GPIO):
    name = "sim-gpio"

    def __init__(self) -> None:
        self._pressed = False

    def button_pressed(self) -> bool:
        return self._pressed

    def press(self) -> None:
        self._pressed = True

    def release(self) -> None:
        self._pressed = False

    def set_vibration(self, on: bool) -> None:
        return None

    def close(self) -> None:
        self._pressed = False


class SimAudio(Audio):
    name = "sim-audio"

    def __init__(self, log: Any) -> None:
        self.log = log

    def play_wav(self, path: str) -> bool:
        self.log.info("[sim audio] play %s", path)
        return True

    def beep(self, frequency_hz: int, duration_ms: int) -> bool:
        self.log.info("[sim audio] beep %sHz/%sms", frequency_hz, duration_ms)
        return True

    def close(self) -> None:
        return None


class SimBackend(HardwareBackend):
    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self._cam = SimCamera(cfg)
        self._gpio = SimGPIO()
        self._audio = SimAudio(log)
        self._npu = NullNPU()

    def board_info(self) -> BoardInfo:
        return BoardInfo(name="Simulator", backend="sim", detail="no real hardware")

    def camera(self) -> Camera:
        return self._cam

    def gpio(self) -> GPIO:
        return self._gpio

    def audio(self) -> Audio:
        return self._audio

    def npu(self) -> NPU:
        return self._npu
