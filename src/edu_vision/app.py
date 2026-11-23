"""Top-level application orchestration."""

from __future__ import annotations

import signal
import time
from enum import Enum
from typing import Any, Dict, List, Optional

from .cloud import describe_scene
from .config import get_path
from .hal import create_backend
from .input import ButtonEvent, ButtonStateMachine
from .language import cycle_language, detect_language, enumerate_packs, phrase, speak, translate_text
from .language.packs import LANGUAGE_NAMES
from .logging_setup import get_logger
from .memory import MemoryStore
from .ocr import read_text
from .power import BatteryMonitor, ThermalMonitor
from .safety import ObstacleSystem
from .sos import SOSController
from .vision import create_detector


class Mode(Enum):
    OBJECT = "object"
    TEXT = "text"
    LANGUAGE = "language"
    DESCRIBE = "describe"


class EduVisionApp:
    def __init__(self, cfg: Dict[str, Any], log: Optional[Any] = None) -> None:
        self.cfg = cfg
        self.log = log or get_logger()
        self.backend = create_backend(cfg, self.log)
        # PiGPIO devices are created in open(), not in its constructor. Without
        # this call the primary Pi 5 target would never see a button press.
        try:
            self.backend.gpio().open()
        except Exception as exc:
            self.log.warning("GPIO could not be opened: %s", exc)
        try:
            self.backend.audio().open()
        except Exception as exc:
            self.log.warning("Audio setup failed: %s", exc)
        self.detector = create_detector(cfg, self.backend, self.log)
        self.language = str(cfg.get("language", {}).get("output_language", "en"))
        self.packs = enumerate_packs(cfg, self.log)
        allowed = [p.code for p in self.packs] or ["en", "bn", "hi"]
        self.allowed_languages = allowed
        self.buttons = ButtonStateMachine(self.backend.gpio(), cfg, self.log)
        self.obstacles = ObstacleSystem(cfg, self.backend, self.log, self.language)
        self.sos = SOSController(cfg, self.log, say=self.say)
        self.memory = MemoryStore(cfg, self.log)
        self.thermal = ThermalMonitor(cfg, self.log)
        self.battery = BatteryMonitor(cfg, self.log)
        self._camera_opened = False
        self._running = False
        self._last_activity = time.monotonic()
        self._ai_throttled = False
        # Allow a safety check immediately after boot instead of waiting for
        # monotonic uptime to exceed the check interval.
        self._last_thermal_s = -1e18
        self._last_battery_s = -1e18
        self._battery_state_announced = False
        self._battery_unknown_announced = False
        self._idle_sleep_s = float(cfg.get("power", {}).get("idle_sleep_s", 60))
        self._thermal_check_s = float(cfg.get("safety", {}).get("thermal", {}).get("check_s", 10))

    # ---------- helpers ----------

    def say(self, key: str, **kwargs: Any) -> bool:
        return speak(phrase(key, self.language, **kwargs), self.language, self.cfg, self.backend.audio(), self.log)

    def _remember(self, kind: str, text: str, lang: str = "", meta: Any = None) -> None:
        """Opt-in local memory write. Off unless the matching flag is enabled."""
        flag = {
            "object": "record_objects",
            "text": "record_text",
            "sos": "record_sos",
            "navigation": "record_navigation",
        }.get(kind)
        if not flag or not self.cfg.get("memory", {}).get(flag, False):
            return
        self.memory.add(kind, text, lang=lang, meta=meta)

    def ensure_camera(self) -> None:
        if not self._camera_opened:
            self.backend.camera().open()
            self._camera_opened = True

    def capture(self) -> Any:
        self.ensure_camera()
        return self.backend.camera().read()

    def _check_safety(self) -> None:
        """Periodic thermal + battery checks. Speaks warnings, never blocks."""
        now = time.monotonic()

        if (now - self._last_thermal_s) >= self._thermal_check_s:
            self._last_thermal_s = now
            status = self.thermal.check()
            self._ai_throttled = status.throttled
            if status.warning:
                self.log.warning("Thermal warning: %s", status.detail)
                self.say("thermal_warning")

        if (now - self._last_battery_s) >= self._thermal_check_s:
            self._last_battery_s = now
            batt = self.battery.check()
            self.log.debug("Battery: state=%s source=%s (%s)", batt.state, batt.source, batt.detail)
            if batt.state == "critical" and not self._battery_state_announced:
                self.say("critical_battery")
                self._battery_state_announced = True
            elif batt.state == "low" and not self._battery_state_announced:
                self.say("low_battery")
                self._battery_state_announced = True
            elif batt.state in {"ok", "unknown"} and self._battery_state_announced:
                self._battery_state_announced = False
            if batt.state != "unknown":
                self._battery_unknown_announced = False
            if batt.state == "unknown" and not self._battery_unknown_announced:
                self.say("battery_unknown")
                self._battery_unknown_announced = True

    def _sleep_if_idle(self, now: float) -> None:
        """Release camera + model after an idle period to save power."""
        if not self._camera_opened:
            return
        if (now - self._last_activity) < self._idle_sleep_s:
            return
        self.log.info("Idle for %.0fs: releasing camera and AI model", self._idle_sleep_s)
        cleaned = True
        try:
            self.backend.camera().close()
        except Exception as exc:  # pragma: no cover - best-effort power saving
            cleaned = False
            self.log.warning("Idle camera close failed: %s", exc)
        try:
            self.detector.close()
        except Exception as exc:  # pragma: no cover - best-effort power saving
            cleaned = False
            self.log.warning("Idle model close failed: %s", exc)
        if cleaned:
            self._camera_opened = False

    def language_name(self, code: Optional[str] = None) -> str:
        code = code or self.language
        for pack in self.packs:
            if pack.code == code:
                return pack.name
        return LANGUAGE_NAMES.get(code, code)

    def allowed_tesseract_codes(self) -> List[str]:
        return [p.code for p in self.packs if p.source == "tesseract"] or ["en"]

    # ---------- modes ----------

    def run_object(self) -> Dict[str, Any]:
        self.say("object")
        if self._ai_throttled:
            # Do not load/run the model while the CPU is too hot.
            self.say("thermal_warning")
            return {"mode": "object", "detections": [], "error": "throttled: device too hot"}
        frame = self.capture()
        if frame is None:
            self.say("no_frame")
            return {"mode": "object", "error": "no frame"}
        try:
            detections = self.detector.detect(frame)
        except Exception as exc:
            self.log.warning("Object detection failed: %s", exc)
            self.say("detector_unavailable")
            return {"mode": "object", "error": f"detector unavailable: {exc}"}
        reason = str(getattr(self.detector, "unavailable_reason", "") or "")
        if reason:
            self.say("detector_unavailable")
            return {"mode": "object", "error": f"detector unavailable: {reason}"}
        if not detections:
            self.say("no_objects")
            return {"mode": "object", "detections": []}
        labels = [d.label for d in detections[:5]]
        self._remember("object", ", ".join(labels), meta={"count": len(detections)})
        spoken_labels = ", ".join(labels)
        translated = translate_text(spoken_labels, "en", self.language, self.cfg, self.log)
        self.say("objects", items=translated)
        return {"mode": "object", "detections": [d.as_dict() for d in detections]}

    def run_text(self) -> Dict[str, Any]:
        self.say("text")
        frame = self.capture()
        if frame is None:
            self.say("no_frame")
            return {"mode": "text", "error": "no frame"}
        try:
            result = read_text(frame, self.cfg, self.log)
        except Exception as exc:
            self.log.warning("OCR failed: %s", exc)
            self.say("no_text")
            return {"mode": "text", "error": str(exc)}
        if not result.text:
            self.say("no_text")
            return {"mode": "text", "text": ""}
        self._remember("text", result.text, lang=result.detected_language)
        output = result.text
        if self.cfg.get("language", {}).get("answer_mode", "auto") == "auto":
            output = translate_text(output, result.detected_language, self.language, self.cfg, self.log)
        self.say("text_found", text=output[:300])
        return {
            "mode": "text",
            "text": output,
            "ocr_text": result.text,
            "detected_language": result.detected_language,
            "detector": result.detector_method,
            "confidence": result.mean_confidence,
        }

    def cycle_language(self) -> Dict[str, Any]:
        previous = self.language
        self.language = cycle_language(previous, self.packs)
        self.cfg["language"]["output_language"] = self.language
        # Obstacle prompts use their own cached language; keep them in sync.
        self.obstacles.language = self.language
        self.say("language_next", language=self.language_name())
        return {"mode": "language", "previous": previous, "current": self.language}

    def report_language(self) -> Dict[str, Any]:
        self.say("language_now", language=self.language_name())
        return {"mode": "language", "current": self.language}

    def run_describe(self) -> Dict[str, Any]:
        self.say("describe")
        frame = self.capture()
        if frame is None:
            self.say("no_frame")
            return {"mode": "describe", "error": "no frame"}
        result = describe_scene(frame, self.cfg, self.language, self.log)
        key = "describe_online" if result.online else "describe_offline"
        self.say(key, text=result.text)
        return {"mode": "describe", "text": result.text, "online": result.online, "detail": result.detail}

    def run_sos(self, skip_confirm: bool = False) -> Dict[str, Any]:
        """Four quick presses start SOS; a second four presses confirm the call."""
        if self.sos.has_pending_call:
            result = self.sos.confirm_call()
        else:
            result = self.sos.trigger(skip_confirm=skip_confirm)
        self._remember(
            "sos", result.detail or result.state,
            meta={
                "state": result.state,
                "delivered": result.delivered_count,
                "sms_accepted": result.sms_accepted_count,
                "call_accepted": result.call_accepted_count,
            },
        )
        return result.as_dict()

    def handle_event(self, event: ButtonEvent) -> Dict[str, Any]:
        mapping = {
            ButtonEvent.SINGLE: self.run_object,
            ButtonEvent.DOUBLE: self.run_text,
            ButtonEvent.TRIPLE: self.cycle_language,
            ButtonEvent.LONG: self.run_describe,
            ButtonEvent.QUAD: self.run_sos,
        }
        return mapping[event]()

    def _request_stop(self, signum: int, _frame: Any) -> None:
        """SIGTERM/SIGINT handler for systemd's graceful stop."""
        self.log.info("Shutdown signal %s received", signum)
        self._running = False

    def serve(self) -> None:
        self._running = True
        previous_handlers: Dict[Any, Any] = {}
        try:
            # signal.signal only works on the main thread; ignore failures elsewhere.
            for sig in (signal.SIGTERM, getattr(signal, "SIGINT", signal.SIGTERM)):
                previous_handlers[sig] = signal.signal(sig, self._request_stop)
        except (ValueError, OSError, AttributeError):  # pragma: no cover - platform dependent
            self.log.debug("Could not install shutdown signal handlers")
        try:
            self.buttons.start()
            self.obstacles.start()
            self.say("starting")
            self.log.info("Eduvision Glass service loop started")
            while self._running:
                event = self.buttons.poll(timeout_s=0.5)
                now = time.monotonic()
                self._check_safety()
                self.sos.tick()
                if event is not None:
                    self._last_activity = now
                    # Safety docs promise that any other action cancels SOS.
                    if event is not ButtonEvent.QUAD:
                        self.sos.cancel()
                    try:
                        self.handle_event(event)
                    except Exception as exc:
                        self.log.exception("Mode handler failed: %s", exc)
                        self.say("error")
                else:
                    self._sleep_if_idle(now)
        except KeyboardInterrupt:
            pass
        finally:
            for sig, previous in previous_handlers.items():  # pragma: no cover - main thread only
                try:
                    signal.signal(sig, previous or signal.SIG_DFL)
                except (ValueError, OSError, AttributeError):
                    pass
            self.close()

    def close(self) -> None:
        self._running = False
        self.sos.cancel()
        self.buttons.stop()
        self.obstacles.stop()
        # Speak while the audio HAL is still alive, then release resources.
        self.say("shutdown")
        self.detector.close()
        self.memory.close()
        self.backend.close()
        self.log.info("Eduvision Glass stopped")
