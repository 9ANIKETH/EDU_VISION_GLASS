"""Location providers. Unknown is a first-class result — never guess coordinates."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from .http_client import dig, request_json
from .models import LocationFix


class LocationProvider(ABC):
    @abstractmethod
    def get_location(self) -> LocationFix: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class UnknownLocationProvider(LocationProvider):
    """Default: refuse to claim any position."""

    name = "none"

    def __init__(self, detail: str = "no location provider configured") -> None:
        self._detail = detail

    def get_location(self) -> LocationFix:
        return LocationFix(source=self.name, detail=self._detail)


class HttpLocationProvider(LocationProvider):
    """Generic IP/Wi-Fi geolocation adapter driven entirely by config.

    The endpoint, headers, body template and JSON field paths all come from
    ``sos.location.*``. Nothing about a particular vendor is assumed.
    """

    name = "http-ip-wifi"

    def __init__(self, cfg: Dict[str, Any], log: Any = None) -> None:
        self.cfg = cfg
        self.log = log
        self.endpoint = str(cfg.get("endpoint") or "")
        self.method = str(cfg.get("method") or "GET")
        self.headers = dict(cfg.get("headers") or {})
        self.body_template = str(cfg.get("body_template") or "")
        try:
            self.timeout_s = max(0.1, float(cfg.get("timeout_s", 5) or 5))
        except (TypeError, ValueError):
            self.timeout_s = 5.0
        self.paths = dict(cfg.get("response_paths") or {})
        self.allow_insecure_http = bool(cfg.get("allow_insecure_http", False))
        self.allow_private = bool(cfg.get("allow_private_endpoints", False))

    def get_location(self) -> LocationFix:
        payload, error = request_json(
            self.endpoint,
            method=self.method,
            headers=self.headers,
            body_template=self.body_template,
            timeout_s=self.timeout_s,
            allow_insecure_http=self.allow_insecure_http,
            allow_private=self.allow_private,
        )
        if error:
            if self.log:
                self.log.warning("SOS location lookup failed: %s", error)
            return LocationFix(source=self.name, detail=error)
        try:
            latitude = _as_float(dig(payload, self.paths.get("latitude", "latitude")))
            longitude = _as_float(dig(payload, self.paths.get("longitude", "longitude")))
            accuracy = _as_float(dig(payload, self.paths.get("accuracy_m", "accuracy")))
        except (TypeError, ValueError) as exc:
            return LocationFix(source=self.name, detail=f"bad location response: {exc}")
        if latitude is None or longitude is None:
            return LocationFix(source=self.name, detail="location fields missing from response")
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return LocationFix(source=self.name, detail="location values out of range")
        if accuracy is not None and not (0 <= accuracy <= 100_000):
            accuracy = None
        return LocationFix(
            latitude=latitude,
            longitude=longitude,
            accuracy_m=accuracy,
            source=self.name,
            detail="approximate IP/Wi-Fi location",
        )


def _as_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    return float(value)


def create_location_provider(cfg: Dict[str, Any], log: Any = None) -> LocationProvider:
    section = cfg.get("sos", {}).get("location", {}) or {}
    if not section.get("endpoint"):
        return UnknownLocationProvider()
    return HttpLocationProvider(section, log)
