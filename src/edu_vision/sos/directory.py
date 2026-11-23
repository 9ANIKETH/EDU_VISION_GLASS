"""Recipient directory: validated contacts only, plus optional hospital lookup."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .http_client import dig, request_json
from .location import LocationFix
from .models import Contact

# E.164-like: 7-15 digits, optional leading '+'. Remote hospital JSON must use
# this; configured emergency short codes need an explicit opt-in (see below).
_PHONE_RE = re.compile(r"^\+?[1-9]\d{6,14}$")
_SHORT_RE = re.compile(r"^\d{3,6}$")
MAX_REMOTE_ITEMS = 10


def normalize_phone(value: Any) -> str:
    """Strip common formatting, then require an E.164-like number."""
    cleaned = re.sub(r"[\s()\-]", "", str(value or "")).strip()
    return cleaned if _PHONE_RE.fullmatch(cleaned) else ""


def valid_phone(value: Any, *, allow_short: bool = False) -> bool:
    if normalize_phone(value):
        return True
    if allow_short:
        return bool(_SHORT_RE.fullmatch(str(value or "").strip()))
    return False


def load_contacts(cfg: Dict[str, Any], log: Any = None) -> List[Contact]:
    """Accept only complete, format-valid entries. Never fabricate a number."""
    result: List[Contact] = []
    skipped = 0
    raw = cfg.get("sos", {}).get("contacts", []) or []
    for item in raw:
        if not isinstance(item, dict):
            skipped += 1
            continue
        name = str(item.get("name") or "").strip()
        phone = normalize_phone(item.get("phone"))
        if not name or not phone:
            skipped += 1
            continue
        kind = str(item.get("kind") or "family").strip()
        if kind not in {"family", "hospital", "emergency"}:
            kind = "family"
        latitude = _optional_float(item.get("latitude"))
        longitude = _optional_float(item.get("longitude"))
        result.append(Contact(name, phone, kind, latitude, longitude, source="config"))
    if skipped and log:
        log.warning("Ignored %d SOS contact(s) with missing or invalid phone numbers", skipped)
    return result


def emergency_contact(cfg: Dict[str, Any]) -> Optional[Contact]:
    """A single user-supplied number, included only if explicitly configured."""
    section = cfg.get("sos", {}) or {}
    number = str(section.get("emergency_number") or "").strip()
    if not number:
        return None
    allow_short = bool(section.get("allow_short_emergency_number", False))
    if not valid_phone(number, allow_short=allow_short):
        return None
    return Contact("Emergency services", normalize_phone(number) or number, "emergency", source="config")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(min(1.0, a)))


def online_hospitals(cfg: Dict[str, Any], location: LocationFix, log: Any = None) -> Tuple[List[Contact], str]:
    """Generic, config-driven hospital search. No maps vendor is assumed."""
    section = cfg.get("sos", {}).get("hospitals", {}) or {}
    if str(section.get("mode") or "saved_list") != "online":
        return [], "hospital lookup mode is not 'online'"
    if not section.get("endpoint"):
        return [], "online hospital lookup has no endpoint configured"
    if not location.available:
        return [], "location unknown; cannot search for a nearby hospital"
    paths = dict(section.get("response_paths") or {})
    payload, error = request_json(
        str(section.get("endpoint")),
        method=str(section.get("method") or "GET"),
        headers=dict(section.get("headers") or {}),
        body_template=str(section.get("body_template") or ""),
        substitutions={
            "latitude": str(location.latitude),
            "longitude": str(location.longitude),
        },
        timeout_s=float(section.get("timeout_s", 5) or 5),
        allow_insecure_http=bool(section.get("allow_insecure_http", False)),
        allow_private=bool(section.get("allow_private_endpoints", False)),
    )
    if error:
        if log:
            log.warning("SOS hospital lookup failed: %s", error)
        return [], error
    items = dig(payload, paths.get("items", "results")) or []
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        return [], "hospital response has no result list"
    contacts: List[Contact] = []
    for item in items[:MAX_REMOTE_ITEMS]:
        if not isinstance(item, dict):
            continue
        name = str(dig(item, paths.get("name", "name")) or "").strip()[:80]
        phone = normalize_phone(dig(item, paths.get("phone", "phone")))
        if not name or not phone:
            continue
        latitude = _optional_float(dig(item, paths.get("latitude", "latitude")))
        longitude = _optional_float(dig(item, paths.get("longitude", "longitude")))
        if latitude is not None and not -90 <= latitude <= 90:
            latitude = None
        if longitude is not None and not -180 <= longitude <= 180:
            longitude = None
        distance = None
        if latitude is not None and longitude is not None:
            distance = haversine_km(location.latitude, location.longitude, latitude, longitude)
        contacts.append(Contact(name, phone, "hospital", latitude, longitude, distance, source="online"))
    return contacts, ""


def select_recipients(
    contacts: List[Contact],
    location: LocationFix,
    cfg: Dict[str, Any],
    log: Any = None,
) -> Tuple[List[Contact], str]:
    """Order: user emergency number, nearest configured hospitals, family."""
    section = cfg.get("sos", {}).get("hospitals", {}) or {}
    sos_cfg = cfg.get("sos", {}) or {}
    notes: List[str] = []

    emergency = emergency_contact(cfg)
    hospitals = [c for c in contacts if c.kind == "hospital" and valid_phone(c.phone)]
    family = [c for c in contacts if c.kind in {"family", "emergency"} and valid_phone(c.phone)]

    if location.available:
        with_distance: List[Contact] = []
        for contact in hospitals:
            if contact.latitude is None or contact.longitude is None:
                continue  # no coordinates -> cannot honestly call it "nearby"
            distance = haversine_km(
                location.latitude, location.longitude, contact.latitude, contact.longitude
            )
            with_distance.append(
                Contact(
                    contact.name, contact.phone, contact.kind,
                    contact.latitude, contact.longitude, distance, contact.source,
                )
            )
        hospitals = with_distance
    else:
        notes.append("location unknown; nearest-hospital ordering skipped")
        hospitals = []

    online, online_note = online_hospitals(cfg, location, log)
    if online_note:
        notes.append(online_note)
    hospitals.extend(online)
    hospitals.sort(key=lambda c: c.distance_km if c.distance_km is not None else float("inf"))
    max_nearest = max(0, int(section.get("max_nearest", 1) or 1))
    hospitals = hospitals[:max_nearest]

    ordered: List[Contact] = []
    seen = set()
    for contact in ([emergency] if emergency else []) + hospitals + family:
        if contact is None or not valid_phone(contact.phone) or contact.phone in seen:
            continue
        seen.add(contact.phone)
        ordered.append(contact)
    max_recipients = max(1, min(10, int(sos_cfg.get("max_recipients", 5) or 5)))
    return ordered[:max_recipients], "; ".join(notes)


def _optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None
