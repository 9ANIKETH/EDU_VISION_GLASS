"""VL53L1X ToF reader thread with a safety watchdog.

The Pimoroni ``VL53L1X`` Python API is used when installed:
VL53L1X.VL53L1X(i2c_bus, i2c_address), open(), start_ranging(1),
get_distance() (mm; -1 for rejected reads), stop_ranging().
Verify bus/address on your board with `i2cdetect -y <bus>`.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional


@dataclass
class ToFReading:
    distance_cm: Optional[float]
    timestamp: float
    ok: bool
    detail: str = ""


class ToFSensor:
    """Wrapper around an optional VL53L1X driver; supports simulation."""

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.sensor: Any = None
        self.simulate = bool(cfg.get("safety", {}).get("tof", {}).get("simulate", False))

    def open(self) -> None:
        if self.simulate:
            self.log.info("ToF simulation enabled")
            return
        try:
            import VL53L1X  # type: ignore

            tcfg = self.cfg.get("i2c", {})
            bus = int(tcfg.get("bus", 1))
            address = int(str(tcfg.get("tof_address", "0x29")), 16)
            self.sensor = VL53L1X.VL53L1X(i2c_bus=bus, i2c_address=address)
            self.sensor.open()
            self.sensor.start_ranging(1)  # short range
            self.log.info("VL53L1X opened on i2c-%s @ %s", bus, hex(address))
        except Exception as exc:
            self.log.warning("VL53L1X could not be opened: %s", exc)
            self.sensor = None

    def read(self) -> ToFReading:
        now = time.monotonic()
        if self.sensor is None:
            return ToFReading(None, now, False, "sensor unavailable")
        try:
            mm = self.sensor.get_distance()
            if mm is None or int(mm) < 0:
                return ToFReading(None, now, False, "rejected measurement")
            return ToFReading(int(mm) / 10.0, now, True)
        except Exception as exc:
            return ToFReading(None, now, False, str(exc)[:120])

    def close(self) -> None:
        if self.sensor is not None:
            try:
                self.sensor.stop_ranging()
            except Exception:
                pass
            self.sensor = None


class ToFMonitor:
    """Polls the sensor in a thread and emits readings plus watchdog state."""

    def __init__(
        self,
        cfg: Dict[str, Any],
        log: Any,
        on_reading: Callable[[ToFReading], None],
        on_watchdog: Callable[[], None],
    ) -> None:
        self.cfg = cfg
        self.log = log
        self.on_reading = on_reading
        self.on_watchdog = on_watchdog
        self.sensor = ToFSensor(cfg, log)
        tcfg = cfg.get("safety", {}).get("tof", {})
        self.interval_s = 0.1
        self.watchdog_s = float(tcfg.get("watchdog_timeout_s", 3.0))
        self._last_ok = 0.0
        self._watchdog_fired = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._watchdog_thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if not self.cfg.get("safety", {}).get("tof", {}).get("enabled", True):
            self.log.info("ToF disabled in config")
            return
        self.sensor.open()
        self._last_ok = time.monotonic()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="tof-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None
        self.sensor.close()

    def _run_watchdog(self) -> None:
        try:
            self.on_watchdog()
        except Exception as exc:  # pragma: no cover
            self.log.exception("ToF watchdog callback failed: %s", exc)

    def _run(self) -> None:
        while not self._stop.is_set():
            reading = self.sensor.read()
            if reading.ok:
                self._last_ok = reading.timestamp
                if self._watchdog_fired:
                    self.log.info("ToF sensor responding again")
                    self._watchdog_fired = False
            elif (reading.timestamp - self._last_ok) >= self.watchdog_s and not self._watchdog_fired:
                self.log.error("ToF watchdog: no valid reading for %.1fs", self.watchdog_s)
                self._watchdog_fired = True
                # TTS can take seconds; never block the sensor polling loop.
                if self._watchdog_thread is None or not self._watchdog_thread.is_alive():
                    self._watchdog_thread = threading.Thread(
                        target=self._run_watchdog, name="tof-watchdog", daemon=True
                    )
                    self._watchdog_thread.start()
            try:
                self.on_reading(reading)
            except Exception as exc:  # pragma: no cover
                self.log.debug("ToF reading callback failed: %s", exc)
            self._stop.wait(self.interval_s)
