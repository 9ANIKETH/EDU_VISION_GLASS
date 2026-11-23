"""Offline waypoint navigation scaffold. No GPS pin or routing API is assumed."""

from .geo import direction_word, haversine_m, initial_bearing_deg
from .guide import NavigationGuide, NavigationResult
from .waypoints import Waypoint, WaypointStore

__all__ = [
    "NavigationGuide", "NavigationResult", "Waypoint", "WaypointStore",
    "haversine_m", "initial_bearing_deg", "direction_word",
]
