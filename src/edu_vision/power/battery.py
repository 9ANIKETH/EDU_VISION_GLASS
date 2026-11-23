"""Honest battery state: real telemetry only when a readout is configured.

Your Li-Po + IP5306/BQ25895 module has NO verified fuel-gauge path. Without a
configured readout this module reports percentage=None and state="unknown".
It will NOT claim a battery level it did not measure. A clearly-labelled
time-based estimate is provided for logging only, never as a measurement.

SAFETY: use a brand Li-Po pack with a protection circuit (PCM). Never rely on
software alone for over-discharge protection.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

BATTERY_UNKNOWN_PHRASE = "Battery level is unknown. No fuel gauge is connected. Charge based on your own schedule."


@dataclass
class BatteryStatus:
    percent: Optional[float]
    state: str  # unknown | ok | low | critical
    source: str  # readout | estimate | unavailable
    estimated_percent: Optional[float]
    elapsed_s: float
    detail: str


class BatteryMonitor:
    def __init__(self, cfg: Dict[str, Any], log: Any) -> None:
        bcfg = cfg.get("safety", {}).get("battery", {})
        self.cfg = cfg
        self.log = log
        self.readout_available = bool(bcfg.get("readout_available", False))
        self.readout_path = bcfg.get("readout_path")
        # Explicit format declaration: "percent" or "voltage". Never guess.
        self.readout_kind = bcfg.get("readout_kind")
        self.capacity_mah = float(bcfg.get("capacity_mah", 5000))
        self.assumed_current_ma = float(bcfg.get("assumed_current_ma", 450))
        self.low_percent = float(bcfg.get("low_percent", 20))
        self.critical_percent = float(bcfg.get("critical_percent", 10))
        self.estimate_enabled = bool(bcfg.get("estimate_enabled", True))
        self._start = time.monotonic()
        self._last_state = "unknown"

    def _read_percent(self) -> Optional[float]:
        if not self.readout_available or not self.readout_path:
            return None
        if self.readout_kind != "percent":
            if self.readout_kind == "voltage":
                self.log.warning(
                    "Battery readout_kind=voltage is not supported: converting voltage to "
                    "state-of-charge requires a discharge curve that has not been supplied"
                )
            else:
                self.log.warning(
                    "Battery readout_kind is not set to 'percent'; ignoring readout. "
                    "Confirm your module's output format before enabling telemetry."
                )
            return None
        try:
            raw = Path(str(self.readout_path)).read_text(encoding="utf-8").strip()
            value = float(raw.split()[0])
            if 0.0 <= value <= 100.0:
                return value
            self.log.warning("Battery readout %s is not a 0-100 percent value: %s", self.readout_path, raw[:50])
        except (OSError, ValueError, IndexError) as exc:
            self.log.warning("Battery readout unreadable: %s", exc)
        return None

    def _estimated_percent(self, elapsed_s: float) -> Optional[float]:
        if not self.estimate_enabled or self.assumed_current_ma <= 0:
            return None
        capacity_h = self.capacity_mah / self.assumed_current_ma
        if capacity_h <= 0:
            return None
        remaining = 1.0 - (elapsed_s / 3600.0) / capacity_h
        return round(max(0.0, min(100.0, remaining * 100.0)), 1)

    def check(self) -> BatteryStatus:
        elapsed = time.monotonic() - self._start
        estimated = self._estimated_percent(elapsed)
        percent = self._read_percent()
        source = "readout" if percent is not None else "unavailable"
        detail = "no fuel gauge configured; percentage is not measured"

        if percent is None:
            state = "unknown"
            detail = (
                f"estimated {estimated}% after {elapsed / 60:.1f} min at assumed "
                f"{self.assumed_current_ma:.0f} mA — ESTIMATE ONLY, not measured"
            )
        elif percent <= self.critical_percent:
            state = "critical"
            detail = f"measured {percent:.0f}%"
        elif percent <= self.low_percent:
            state = "low"
            detail = f"measured {percent:.0f}%"
        else:
            state = "ok"
            detail = f"measured {percent:.0f}%"

        event = state != self._last_state and state in {"low", "critical"}
        self._last_state = state
        return BatteryStatus(percent, state, source, estimated, round(elapsed, 1), detail + (" [ALERT]" if event else ""))

    def reset_timer(self) -> None:
        """Call after a full charge when using the time-based estimate."""
        self._start = time.monotonic()
        self.log.info("Battery estimate timer reset (assume full charge)")
