"""Sensor-based obstacle safety.

SAFETY NOTICE: warnings here come from the ToF distance sensor only.
This is not a white cane replacement and must not be relied upon for mobility.
"""

from .obstacle import ObstacleSystem
from .tof import ToFMonitor, ToFReading, ToFSensor

__all__ = ["ObstacleSystem", "ToFMonitor", "ToFReading", "ToFSensor"]
