"""Small geography helpers. No map data or routing engine is assumed."""

from __future__ import annotations

import math
from typing import Optional, Tuple

DIRECTION_WORDS = {
    "en": ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"],
    "bn": ["উত্তর", "উত্তর-পূর্ব", "পূর্ব", "দক্ষিণ-পূর্ব", "দক্ষিণ", "দক্ষিণ-পশ্চিম", "পশ্চিম", "উত্তর-পশ্চিম"],
    "hi": ["उत्तर", "उत्तर-पूर्व", "पूर्व", "दक्षिण-पूर्व", "दक्षिण", "दक्षिण-पश्चिम", "पश्चिम", "उत्तर-पश्चिम"],
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(min(1.0, a)))


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compass bearing in degrees: 0 = north, 90 = east."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta = math.radians(lon2 - lon1)
    y = math.sin(delta) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(delta)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def direction_word(bearing_deg: float, lang: str = "en") -> str:
    words = DIRECTION_WORDS.get(lang, DIRECTION_WORDS["en"])
    index = int((bearing_deg % 360) / 45 + 0.5) % 8
    return words[index]


def describe_route(
    from_lat: float, from_lon: float, to_lat: float, to_lon: float, lang: str = "en"
) -> Tuple[float, float, str]:
    """Return (distance_m, bearing_deg, spoken direction word)."""
    distance = haversine_m(from_lat, from_lon, to_lat, to_lon)
    bearing = initial_bearing_deg(from_lat, from_lon, to_lat, to_lon)
    return distance, bearing, direction_word(bearing, lang)


def valid_coordinates(latitude: Optional[float], longitude: Optional[float]) -> bool:
    if latitude is None or longitude is None:
        return False
    return -90 <= latitude <= 90 and -180 <= longitude <= 180
