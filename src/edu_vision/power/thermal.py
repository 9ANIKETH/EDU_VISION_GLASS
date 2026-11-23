"""CPU temperature monitor with AI throttling and a spoken warning.

Reads the first available Linux thermal zone (millidegrees Celsius) or the
Pi's ``vcgencmd measure_temp``. On systems without either source the monitor
reports unknown and never fires false warnings.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

TEMP_PATHS = (
    Path("/sys/class/thermal/thermal_zone0/temp"),
    Path("/sys/devices/virtual/thermal/thermal_zone0/temp"),
)


@dataclass
class ThermalStatus:
    temperature_c: Optional[float]
    throttled: bool
    warning: bool
    detail: str


def read_temperature_c() -> tuple[Optional[float], str]:
    """Return (temperature_c, source). (None, reason) when unavailable."""
    for path in TEMP_PATHS:
        try:
            if path.is_file():
                raw = path.read_text(encoding="utf-8").strip()
                value = float(raw)
                # Linux reports millidegrees on most SoCs; detect the scale.
                celsius = value / 1000.0 if value > 200 else value
                return round(celsius, 1), str(path)
        except (OSError, ValueError):
            continue

    if shutil.which("vcgencmd"):
        try:
            result = subprocess.run(
                ["vcgencmd", "measure_temp"], check=False, capture_output=True, text=True, timeout=3
            )
            text = result.stdout.strip()  # e.g. "temp=48.2'C"
            if "temp=" in text:
                value = float(text.split("temp=", 1)[1].split("'", 1)[0])
                return round(value, 1), "vcgencmd"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass

    return None, "no temperature source available"


class ThermalMonitor:
    """Checks temperature periodically; latches a warning until cooldown."""

    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        tcfg = cfg.get("safety", {}).get("thermal", {})
        self.cfg = cfg
        self.log = log
        self.enabled = bool(tcfg.get("enabled", True))
        self.warning_c = float(tcfg.get("warning_c", 75))
        self.throttle_c = float(tcfg.get("throttle_c", 82))
        self.hysteresis_c = float(tcfg.get("hysteresis_c", 5))
        self._warning_active = False

    def check(self) -> ThermalStatus:
        if not self.enabled:
            return ThermalStatus(None, False, False, "thermal monitor disabled")

        temp, source = read_temperature_c()
        if temp is None:
            return ThermalStatus(None, False, False, source)

        warning_now = temp >= self.warning_c
        event = False
        if warning_now and not self._warning_active:
            self._warning_active = True
            event = True
            self.log.warning("CPU temperature %.1fC >= %.1fC warning threshold", temp, self.warning_c)
        elif not warning_now and self._warning_active and temp <= self.warning_c - self.hysteresis_c:
            self._warning_active = False
            self.log.info("CPU temperature cooled to %.1fC", temp)

        throttled = temp >= self.throttle_c
        detail = f"{source} (warn>={self.warning_c:.0f}C, throttle>={self.throttle_c:.0f}C)"
        return ThermalStatus(temp, throttled, event, detail)
