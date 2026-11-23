#!/usr/bin/env python3
"""Benchmark detection latency/FPS/RAM/temperature/battery and write a CSV log.

Works with a real camera (Pi 5) or a synthetic frame (sim/no hardware).
No package versions are assumed; optional libraries degrade to 'unknown'.

Example:
    PYTHONPATH=src python3 tools/bench.py --frames 50 --out bench.csv
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Optional

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from edu_vision.config import load_config  # noqa: E402
from edu_vision.logging_setup import setup_logging  # noqa: E402
from edu_vision.power import BatteryMonitor, read_temperature_c  # noqa: E402
from edu_vision.vision import create_detector  # noqa: E402


def peak_rss_mb() -> Optional[float]:
    """Best-effort peak resident memory in MB; None when unavailable."""
    status = Path("/proc/self/status")
    try:
        if status.is_file():
            for line in status.read_text(encoding="utf-8").splitlines():
                if line.startswith("VmHWM:"):
                    return round(float(line.split()[1]) / 1024.0, 1)
    except OSError:
        pass
    if importlib.util.find_spec("psutil"):
        try:
            import psutil  # type: ignore

            return round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass
    return None


def synthetic_frame(width: int, height: int) -> Any:
    import numpy as np

    return np.full((height, width, 3), 110, dtype="uint8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="JSON config override")
    parser.add_argument("--frames", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--out", default="bench.csv")
    parser.add_argument("--synthetic", action="store_true", help="Use a synthetic frame even if a camera is present")
    args = parser.parse_args()

    cfg = load_config(args.config)
    log = setup_logging(cfg, force_stdout=True)
    from edu_vision.hal import create_backend

    backend = create_backend(cfg, log)
    detector = create_detector(cfg, backend, log)
    battery = BatteryMonitor(cfg, log)

    frame: Any = None
    if args.synthetic or cfg.get("board", {}).get("backend") == "sim":
        frame = synthetic_frame(int(cfg["camera"]["width"]), int(cfg["camera"]["height"]))
    else:
        backend.camera().open()
        frame = backend.camera().read()
    if frame is None:
        print("ERROR: no frame available; use --synthetic")
        return 2

    print(f"Detector: {detector.name}; frames={args.frames}; warmup={args.warmup}")
    for _ in range(args.warmup):
        detector.detect(frame)

    rows = []
    try:
        for index in range(args.frames):
            started = time.perf_counter()
            detections = detector.detect(frame)
            latency_ms = (time.perf_counter() - started) * 1000.0
            temp, _source = read_temperature_c()
            batt = battery.check()
            ram_mb = peak_rss_mb()
            rows.append(
                {
                    "frame": index + 1,
                    "latency_ms": round(latency_ms, 4),
                    "fps_instant": round(1000.0 / latency_ms, 2) if latency_ms > 0 else "n/a",
                    "peak_ram_mb": ram_mb if ram_mb is not None else "unknown",
                    "temp_c": temp if temp is not None else "unknown",
                    "battery_state": batt.state,
                    "battery_estimated_percent": batt.estimated_percent if batt.estimated_percent is not None else "unknown",
                    "detections": len(detections),
                }
            )
    finally:
        detector.close()
        backend.close()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    latencies = [float(r["latency_ms"]) for r in rows]
    mean_ms = statistics.mean(latencies)
    print(f"Wrote {len(rows)} rows to {out_path}")
    if mean_ms >= 0.1:
        print(f"Mean latency: {mean_ms:.1f} ms -> {1000.0 / mean_ms:.1f} FPS (inference only, not full pipeline)")
        print(f"p95 latency: {sorted(latencies)[int(len(latencies) * 0.95) - 1]:.1f} ms")
    else:
        print(f"Mean latency {mean_ms:.4f} ms is below useful resolution (no-op detector?).")
        print("Load a real model to measure inference performance.")
    print("Note: battery figures are estimates unless a configured fuel gauge provides real telemetry.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
