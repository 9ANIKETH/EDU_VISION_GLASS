"""Waypoint guidance: absolute bearing + distance, not street turn-by-turn."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from .geo import describe_route
from .waypoints import WaypointStore


@dataclass
class NavigationResult:
    state: str = "idle"          # idle | saved | set | guiding | arrived | location_unknown | not_found | removed
    detail: str = ""
    destination: Optional[str] = None
    distance_m: Optional[float] = None
    bearing_deg: Optional[float] = None
    direction: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "detail": self.detail,
            "destination": self.destination,
            "distance_m": self.distance_m,
            "bearing_deg": self.bearing_deg,
            "direction": self.direction,
        }


class NavigationGuide:
    """Uses an injected location provider. Unknown location is never guessed."""

    def __init__(
        self,
        cfg: Dict[str, Any],
        log: Any = None,
        say: Any = None,
        location_provider: Any = None,
    ) -> None:
        self.cfg = cfg
        self.log = log
        self.say = say or (lambda key, **kwargs: False)
        section = cfg.get("navigation", {}) or {}
        self.language = str(cfg.get("language", {}).get("output_language", "en"))
        self.arrival_radius_m = float(section.get("arrival_radius_m", 20))
        self.store = WaypointStore(cfg, log)
        # Imported lazily so no GPS hardware or provider is required to import.
        if location_provider is not None:
            self.location = location_provider
        else:
            from ..sos.location import create_location_provider
            self.location = create_location_provider(cfg, log)
        self.destination: Optional[str] = None

    def _speak(self, key: str, **kwargs: Any) -> None:
        try:
            self.say(key, **kwargs)
        except Exception as exc:  # pragma: no cover - feedback must not block
            if self.log:
                self.log.warning("Navigation speech failed: %s", exc)

    def save(self, name: str, latitude: float, longitude: float, note: str = "") -> NavigationResult:
        try:
            waypoint = self.store.add(name, latitude, longitude, note)
        except ValueError as exc:
            return NavigationResult(state="not_found", detail=str(exc))
        self._speak("nav_saved", name=waypoint.name)
        return NavigationResult(state="saved", detail=f"saved {waypoint.name}", destination=waypoint.name)

    def save_current(self, name: str) -> NavigationResult:
        fix = self.location.get_location()
        if not fix.available:
            self._speak("nav_location_unknown")
            return NavigationResult(state="location_unknown", detail=fix.detail)
        return self.save(name, fix.latitude, fix.longitude, f"saved from {fix.source}")

    def remove(self, name: str) -> NavigationResult:
        removed = self.store.remove(name)
        if not removed:
            return NavigationResult(state="not_found", detail="no such waypoint")
        self._speak("nav_removed", name=name)
        return NavigationResult(state="removed", detail=f"removed {name}")

    def list_waypoints(self) -> list:
        return [w.as_dict() for w in self.store.list()]

    def go(self, name: str) -> NavigationResult:
        waypoint = self.store.get(name)
        if waypoint is None:
            self._speak("nav_not_found", name=name)
            return NavigationResult(state="not_found", detail="no such waypoint")
        self.destination = waypoint.name
        fix = self.location.get_location()
        if not fix.available:
            self._speak("nav_location_unknown")
            return NavigationResult(
                state="location_unknown",
                detail="destination selected but current location is unknown",
                destination=waypoint.name,
            )
        distance, bearing, direction = describe_route(
            fix.latitude, fix.longitude, waypoint.latitude, waypoint.longitude, self.language
        )
        self._speak("nav_guidance", direction=direction, distance=int(distance), name=waypoint.name)
        return NavigationResult(
            state="set", detail="guidance started", destination=waypoint.name,
            distance_m=distance, bearing_deg=bearing, direction=direction,
        )

    def update(self) -> Optional[NavigationResult]:
        if self.destination is None:
            return None
        waypoint = self.store.get(self.destination)
        if waypoint is None:
            self.destination = None
            return NavigationResult(state="not_found", detail="destination waypoint was deleted")
        fix = self.location.get_location()
        if not fix.available:
            self._speak("nav_location_unknown")
            return NavigationResult(state="location_unknown", detail=fix.detail, destination=self.destination)
        distance, bearing, direction = describe_route(
            fix.latitude, fix.longitude, waypoint.latitude, waypoint.longitude, self.language
        )
        if distance <= self.arrival_radius_m:
            self.destination = None
            self._speak("nav_arrived", name=waypoint.name)
            return NavigationResult(state="arrived", detail="arrived", destination=waypoint.name, distance_m=distance)
        self._speak("nav_guidance", direction=direction, distance=int(distance), name=waypoint.name)
        return NavigationResult(
            state="guiding", detail="guidance updated", destination=waypoint.name,
            distance_m=distance, bearing_deg=bearing, direction=direction,
        )

    def where(self) -> NavigationResult:
        fix = self.location.get_location()
        if not fix.available:
            self._speak("nav_location_unknown")
            return NavigationResult(state="location_unknown", detail=fix.detail)
        text = fix.describe()
        self._speak("nav_where", location=text)
        return NavigationResult(state="idle", detail=text)

    def cancel(self) -> NavigationResult:
        if self.destination is None:
            return NavigationResult(state="idle", detail="no active destination")
        name = self.destination
        self.destination = None
        return NavigationResult(state="idle", detail=f"cancelled guidance to {name}", destination=name)
