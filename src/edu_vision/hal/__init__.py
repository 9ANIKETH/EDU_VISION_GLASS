"""Automatic HAL backend selection."""

from __future__ import annotations

import platform
from pathlib import Path
from typing import Any, Dict

from ..config import get_path
from .base import HardwareBackend
from .pi5 import Pi5Backend
from .radxa import RadxaBackend
from .sim import SimBackend


def detect_board_name() -> str:
    for path in ("/proc/device-tree/model",):
        p = Path(path)
        if p.exists():
            return p.read_text(errors="replace").strip("\x00").strip()
    return platform.platform()


def detect_backend_name(cfg: Dict[str, Any]) -> str:
    forced = get_path(cfg, "board.force") or get_path(cfg, "board.backend")
    if forced and forced != "auto":
        return str(forced)
    model = detect_board_name().lower()
    if "raspberry pi 5" in model:
        return "pi5"
    if "raspberry pi zero 2" in model or "zero 2 w" in model:
        return "pizero"
    if "radxa" in model or "rk3566" in model or "rk3568" in model:
        return "radxa"
    return "sim"


def create_backend(cfg: Dict[str, Any], log: Any) -> HardwareBackend:
    backend_name = detect_backend_name(cfg)
    if backend_name == "radxa":
        backend = RadxaBackend(cfg, log)  # type: HardwareBackend
    elif backend_name in ("pi5", "pizero"):
        backend = Pi5Backend(cfg, log, name=backend_name)
    elif backend_name == "sim":
        backend = SimBackend(cfg, log)
    else:
        raise ValueError(f"Unknown HAL backend {backend_name!r}")
    log.info("HAL backend selected: %s (%s)", backend_name, backend.board_info().name)
    return backend
