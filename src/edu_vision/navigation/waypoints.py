"""Saved places, stored as JSON under the configured data directory."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .geo import valid_coordinates


@dataclass(frozen=True)
class Waypoint:
    name: str
    latitude: float
    longitude: float
    note: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "latitude": self.latitude, "longitude": self.longitude, "note": self.note}


class WaypointStore:
    def __init__(self, cfg: Dict[str, Any], log: Any = None) -> None:
        self.log = log
        self._lock = threading.RLock()
        configured = cfg.get("navigation", {}).get("waypoints_file")
        if configured:
            self.path = Path(str(configured))
        else:
            data_dir = Path(str(cfg.get("paths", {}).get("data_dir", "/var/lib/eduvision")))
            self.path = data_dir / "waypoints.json"

    def _load(self) -> List[Waypoint]:
        if not self.path.is_file():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            if self.log:
                self.log.warning("Could not read waypoints file: %s", exc)
            return []
        result: List[Waypoint] = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            try:
                latitude = float(item["latitude"])
                longitude = float(item["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            if not name or not valid_coordinates(latitude, longitude):
                continue
            result.append(Waypoint(name, latitude, longitude, str(item.get("note") or "")))
        return result

    def _save(self, waypoints: List[Waypoint]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(
            json.dumps([w.as_dict() for w in waypoints], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, self.path)

    def add(self, name: str, latitude: float, longitude: float, note: str = "") -> Waypoint:
        with self._lock:
            return self._add(name, latitude, longitude, note)

    def _add(self, name: str, latitude: float, longitude: float, note: str) -> Waypoint:
        name = name.strip()
        if not name:
            raise ValueError("waypoint name is empty")
        if not valid_coordinates(latitude, longitude):
            raise ValueError("latitude/longitude out of range")
        waypoint = Waypoint(name, float(latitude), float(longitude), note.strip())
        items = [w for w in self._load() if w.name.casefold() != name.casefold()]
        items.append(waypoint)
        items.sort(key=lambda w: w.name.casefold())
        self._save(items)
        return waypoint

    def remove(self, name: str) -> bool:
        with self._lock:
            return self._remove(name)

    def _remove(self, name: str) -> bool:
        items = self._load()
        remaining = [w for w in items if w.name.casefold() != name.strip().casefold()]
        if len(remaining) == len(items):
            return False
        self._save(remaining)
        return True

    def list(self) -> List[Waypoint]:
        with self._lock:
            return self._load()

    def get(self, name: str) -> Optional[Waypoint]:
        with self._lock:
            return self._get(name)

    def _get(self, name: str) -> Optional[Waypoint]:
        target = name.strip().casefold()
        return next((w for w in self._load() if w.name.casefold() == target), None)
