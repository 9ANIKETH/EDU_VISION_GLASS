"""Raspberry Pi 5 / Pi Zero 2 W backend.

Camera: picamera2 (Raspberry Pi Camera Module 3 / IMX708) with OpenCV V4L2 fallback.
GPIO:   gpiozero (BCM numbering by default).
Audio:  ALSA ``aplay`` CLI. A generated sine WAV is used for beeps.
NPU:    none (CPU inference only).

Library availability is checked at runtime; no version is hardcoded here.
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, Optional

from .base import Audio, BoardInfo, Camera, GPIO, HardwareBackend, NPU, NullGPIO, NullNPU


class PiCamera(Camera):
    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self._picam: Any = None
        self._cap: Any = None
        self._mode = "none"

    @property
    def name(self) -> str:
        return f"picamera2/v4l2({self._mode})"

    def open(self) -> None:
        requested = self.cfg.get("camera", {}).get("backend", "auto")
        if requested in ("auto", "picamera2"):
            self._try_picamera2()
        if self._mode == "none" and requested in ("auto", "v4l2"):
            self._try_v4l2()
        if self._mode == "none":
            self.log.warning("Pi camera could not be opened; check libcamera/picamera2 or /dev/video0")

    def _try_picamera2(self) -> None:
        try:
            from picamera2 import Picamera2  # type: ignore

            cam = Picamera2()
            size = (
                int(self.cfg["camera"].get("width", 1280)),
                int(self.cfg["camera"].get("height", 720)),
            )
            config = cam.create_preview_configuration(main={"size": size, "format": "RGB888"})
            cam.configure(config)
            cam.start()
            for _ in range(int(self.cfg["camera"].get("warmup_frames", 3))):
                cam.capture_array()
            self._picam = cam
            self._mode = "picamera2"
            self.log.info("Camera opened via picamera2 at %sx%s", size[0], size[1])
        except Exception as exc:
            self.log.debug("picamera2 unavailable: %s", exc)

    def _try_v4l2(self) -> None:
        try:
            import cv2  # type: ignore

            device = self.cfg["camera"].get("device", "/dev/video0")
            cap = cv2.VideoCapture(device)
            if not cap.isOpened():
                cap.release()
                return
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(self.cfg["camera"].get("width", 1280)))
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(self.cfg["camera"].get("height", 720)))
            cap.set(cv2.CAP_PROP_FPS, int(self.cfg["camera"].get("fps", 15)))
            for _ in range(int(self.cfg["camera"].get("warmup_frames", 3))):
                cap.read()
            self._cap = cap
            self._mode = "v4l2"
            self.log.info("Camera opened via OpenCV V4L2 on %s", device)
        except Exception as exc:
            self.log.debug("OpenCV V4L2 unavailable: %s", exc)

    def read(self) -> Optional[Any]:
        if self._mode == "picamera2" and self._picam is not None:
            return self._picam.capture_array()
        if self._mode == "v4l2" and self._cap is not None:
            ok, frame = self._cap.read()
            return frame if ok else None
        return None

    def close(self) -> None:
        if self._picam is not None:
            try:
                self._picam.stop()
            except Exception:
                pass
        if self._cap is not None:
            self._cap.release()
        self._picam = None
        self._cap = None
        self._mode = "none"


class PiGPIO(GPIO):
    """gpiozero-backed GPIO. Active-low button wiring is the default assumption."""

    name = "gpiozero"

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self._button: Any = None
        self._vibration: Any = None

    def open(self) -> None:
        try:
            from gpiozero import Button, OutputDevice  # type: ignore

            gpio_cfg = self.cfg["gpio"]
            pin = gpio_cfg.get("button_pin")
            if pin is not None:
                active_low = bool(gpio_cfg.get("button_active_low", True))
                # bounce_time=None: the state machine owns debounce timing.
                self._button = Button(int(pin), pull_up=active_low, bounce_time=None)
                self.log.info("Button on BCM %s (active_low=%s)", pin, active_low)
            if gpio_cfg.get("vibration_enabled") and gpio_cfg.get("vibration_pin") is not None:
                self._vibration = OutputDevice(
                    int(gpio_cfg["vibration_pin"]), active_high=True, initial_value=False
                )
                self.log.info("Vibration on BCM %s (via driver transistor)", gpio_cfg["vibration_pin"])
        except Exception as exc:
            self.log.warning("gpiozero unavailable or pin setup failed: %s", exc)
            self.log.warning("Hardware buttons will not work until GPIO is configured correctly")

    def button_pressed(self) -> bool:
        return bool(self._button.is_pressed) if self._button is not None else False

    def set_vibration(self, on: bool) -> None:
        if self._vibration is None:
            return
        if on:
            self._vibration.on()
        else:
            self._vibration.off()

    def close(self) -> None:
        if self._vibration is not None:
            self._vibration.off()
            self._vibration.close()
        if self._button is not None:
            self._button.close()
        self._button = None
        self._vibration = None


class ALSAAudio(Audio):
    name = "aplay"

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.command = cfg.get("audio", {}).get("play_command", "aplay")

    def open(self) -> None:
        """Apply a mixer level only if you supply an exact ALSA control name."""
        acfg = self.cfg.get("audio", {})
        control = str(acfg.get("volume_control") or "").strip()
        percent = acfg.get("volume_percent")
        if not control or percent is None:
            return
        try:
            value = int(percent)
        except (TypeError, ValueError):
            self.log.warning("audio.volume_percent must be an integer; ignoring")
            return
        if not 0 <= value <= 100:
            self.log.warning("audio.volume_percent must be 0-100; ignoring")
            return
        command = str(acfg.get("volume_command") or "amixer")
        if shutil.which(command) is None:
            self.log.warning("Volume command %s not found; using system default", command)
            return
        try:
            result = subprocess.run(
                [command, "sset", control, f"{value}%"],
                check=False,
                timeout=10,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                self.log.warning("Could not set audio control %s; using system default", control)
        except Exception as exc:
            self.log.warning("Volume setup failed: %s", exc)

    def _base_cmd(self) -> list[str]:
        cmd = [str(self.command)]
        device = self.cfg.get("audio", {}).get("device")
        if device:
            cmd += ["-D", str(device)]
        return cmd

    def play_wav(self, path: str) -> bool:
        if shutil.which(str(self.command)) is None:
            self.log.debug("audio player %s not found", self.command)
            return False
        try:
            result = subprocess.run(
                self._base_cmd() + [str(path)],
                check=False,
                timeout=30,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            if result.returncode != 0:
                self.log.warning("playback failed: %s", result.stderr.decode("utf-8", "replace")[:300])
                return False
            return True
        except Exception as exc:
            self.log.warning("playback error: %s", exc)
            return False

    def beep(self, frequency_hz: int, duration_ms: int) -> bool:
        if shutil.which(str(self.command)) is None:
            return False
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            rate = 22050
            count = int(rate * duration_ms / 1000)
            with wave.open(str(tmp_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                frames = bytearray()
                for i in range(count):
                    value = int(12000 * math.sin(2 * math.pi * frequency_hz * i / rate))
                    frames += int(value).to_bytes(2, "little", signed=True)
                wav.writeframes(bytes(frames))
            return self.play_wav(str(tmp_path))
        finally:
            try:
                tmp_path.unlink()
            except OSError:
                pass

    def close(self) -> None:
        return None


class Pi5Backend(HardwareBackend):
    def __init__(self, cfg: Dict[str, Any], log: Any, name: str = "pi5") -> None:
        self.cfg = cfg
        self.log = log
        self._name = name
        self._cam: Camera = PiCamera(cfg, log)
        pin = cfg.get("gpio", {}).get("button_pin")
        self._gpio: GPIO = PiGPIO(cfg, log) if pin is not None else NullGPIO()
        self._audio: Audio = ALSAAudio(cfg, log) if shutil.which(str(cfg.get("audio", {}).get("play_command", "aplay"))) else AudioFallback(log)
        self._npu: Any = NullNPU()

    def board_info(self) -> BoardInfo:
        model = ""
        model_path = Path("/proc/device-tree/model")
        if model_path.exists():
            model = model_path.read_text(errors="replace").strip("\x00").strip()
        return BoardInfo(name=model or "Raspberry Pi (assumed)", backend=self._name, detail="CPU inference")

    def camera(self) -> Camera:
        return self._cam

    def gpio(self) -> GPIO:
        return self._gpio

    def audio(self) -> Audio:
        return self._audio

    def npu(self) -> NPU:
        return self._npu


class AudioFallback(Audio):
    """Used when aplay is not installed yet (e.g. dev machine)."""

    name = "audio-unavailable"

    def __init__(self, log: Any) -> None:
        self.log = log

    def play_wav(self, path: str) -> bool:
        self.log.info("audio playback unavailable; would play %s", path)
        return False

    def beep(self, frequency_hz: int, duration_ms: int) -> bool:
        self.log.debug("audio playback unavailable; would beep")
        return False

    def close(self) -> None:
        return None
