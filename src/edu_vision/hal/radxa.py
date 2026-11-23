"""Radxa Zero 3W (RK3566) backend — scaffold, NOT hardware-verified.

Camera: OpenCV V4L2 using the configured device path.
GPIO:   libgpiod CLI (``gpioget`` / ``gpioset``) with chip+line from config.
Audio:  ALSA ``aplay`` CLI.
NPU:    RKNN Runtime Lite2 Python API (import checked lazily).

Nothing in this file assumes a particular 40-pin header mapping. You must set
``gpio.radxa_chip``, ``gpio.radxa_button_line`` and ``gpio.radxa_vibration_line``
after checking your board's pinout. Verify the RKNN Lite API against the docs
shipped with the toolkit version you install.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

from .base import Audio, BoardInfo, Camera, GPIO, HardwareBackend, NPU, NullGPIO, NullNPU
from .pi5 import ALSAAudio, AudioFallback, PiCamera


class GpiodCLI(GPIO):
    name = "libgpiod-cli"

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.chip = cfg.get("gpio", {}).get("radxa_chip")
        self.button_line = cfg.get("gpio", {}).get("radxa_button_line")
        self.vibration_line = cfg.get("gpio", {}).get("radxa_vibration_line")
        self._available: Optional[bool] = None

    def _ready(self) -> bool:
        # Poll runs every 5 ms: cache readiness so an unconfigured board does
        # not produce hundreds of identical warnings per second.
        if self._available is None:
            self._available = self._check_ready()
        return self._available

    def _check_ready(self) -> bool:
        if self.chip is None or self.button_line is None:
            self.log.warning("Radxa GPIO not configured; set gpio.radxa_chip and gpio.radxa_button_line")
            return False
        if shutil.which("gpioget") is None:
            self.log.warning("gpioget not found; install libgpiod tools")
            return False
        return True

    def button_pressed(self) -> bool:
        if not self._ready():
            return False
        active_low = bool(self.cfg["gpio"].get("button_active_low", True))
        try:
            result = subprocess.run(
                ["gpioget", str(self.chip), str(self.button_line)],
                check=False,
                timeout=1,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                return False
            value = int(result.stdout.strip().split()[0])
            return value == 0 if active_low else value == 1
        except Exception as exc:
            self.log.debug("gpioget failed: %s", exc)
            return False

    def set_vibration(self, on: bool) -> None:
        if not self.cfg.get("gpio", {}).get("vibration_enabled") or self.vibration_line is None:
            return
        if shutil.which("gpioset") is None:
            return
        try:
            subprocess.run(
                ["gpioset", str(self.chip), f"{self.vibration_line}={1 if on else 0}"],
                check=False,
                timeout=1,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            self.log.debug("gpioset failed: %s", exc)

    def close(self) -> None:
        self.set_vibration(False)


class RKNNLiteNPU(NPU):
    name = "rknn-lite2"

    def __init__(self, log: Any) -> None:
        self.log = log
        self._module: Any = None
        self._error: str = ""

    def available(self) -> bool:
        if self._module is not None:
            return True
        try:
            from rknnlite.api import RKNNLite  # type: ignore

            self._module = RKNNLite
            return True
        except Exception as exc:
            self._error = str(exc)
            return False

    def info(self) -> str:
        if self.available():
            return "RKNN Runtime Lite2 import OK (verify version against installed docs)"
        return f"RKNN Runtime Lite2 not importable: {self._error}"

    def close(self) -> None:
        return None


class RadxaBackend(HardwareBackend):
    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self._camera: Camera = PiCamera(cfg, log)  # picamera2 OR OpenCV V4L2; picamera2 simply fails on Radxa
        if cfg.get("gpio", {}).get("radxa_button_line") is not None:
            self._gpio: GPIO = GpiodCLI(cfg, log)
        else:
            self._gpio = NullGPIO()
        player = str(cfg.get("audio", {}).get("play_command", "aplay"))
        self._audio: Audio = ALSAAudio(cfg, log) if shutil.which(player) else AudioFallback(log)
        self._npu: NPU = RKNNLiteNPU(log)

    def board_info(self) -> BoardInfo:
        compatible = ""
        compat_path = Path("/proc/device-tree/compatible")
        if compat_path.exists():
            compatible = compat_path.read_bytes().replace(b"\x00", b",").decode("utf-8", "replace")
        return BoardInfo(
            name=compatible or "Radxa Zero 3W (assumed)",
            backend="radxa",
            detail="RK3566 / NPU support depends on installed RKNN runtime",
        )

    def camera(self) -> Camera:
        return self._camera

    def gpio(self) -> GPIO:
        return self._gpio

    def audio(self) -> Audio:
        return self._audio

    def npu(self) -> NPU:
        return self._npu
