"""Small data objects for the SOS subsystem. No phone numbers or URLs live here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class Contact:
    name: str
    phone: str
    kind: str = "family"          # family | hospital | emergency
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    distance_km: Optional[float] = None
    source: str = "config"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "phone": self.phone,
            "kind": self.kind,
            "distance_km": self.distance_km,
            "source": self.source,
        }


@dataclass(frozen=True)
class LocationFix:
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    accuracy_m: Optional[float] = None
    source: str = "none"
    detail: str = "no location provider configured"

    @property
    def available(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    def describe(self) -> str:
        """Human sentence used in the SOS message. Never invents coordinates."""
        if not self.available:
            return "location unknown"
        text = f"{self.latitude:.6f}, {self.longitude:.6f}"
        if self.accuracy_m is not None:
            text += f" (accuracy about {self.accuracy_m:.0f} metres)"
        return f"{text} via {self.source}"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "accuracy_m": self.accuracy_m,
            "source": self.source,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class SOSAttempt:
    contact: Contact
    delivered: bool
    detail: str
    channel: str = "call"         # call | sms

    def as_dict(self) -> Dict[str, Any]:
        return {
            "contact": self.contact.as_dict(),
            "delivered": self.delivered,
            "channel": self.channel,
            "detail": self.detail,
        }


@dataclass
class SOSResult:
    # idle | confirming | awaiting_call | cancelled | sent | failed | disabled | not_configured
    state: str = "idle"
    detail: str = ""
    location: Optional[LocationFix] = None
    recipients: List[Contact] = field(default_factory=list)
    attempts: List[SOSAttempt] = field(default_factory=list)
    message: str = ""
    transport: str = "none"
    location_source: str = "none"
    triggered_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def delivered_count(self) -> int:
        return sum(1 for a in self.attempts if a.delivered)

    @property
    def sms_accepted_count(self) -> int:
        return sum(1 for a in self.attempts if a.delivered and a.channel == "sms")

    @property
    def call_accepted_count(self) -> int:
        return sum(1 for a in self.attempts if a.delivered and a.channel == "call")

    def as_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "detail": self.detail,
            "triggered_at": self.triggered_at,
            "message": self.message,
            "transport": self.transport,
            "location_source": self.location_source,
            "location": self.location.as_dict() if self.location else None,
            "recipients": [c.as_dict() for c in self.recipients],
            "attempts": [a.as_dict() for a in self.attempts],
            "delivered_count": self.delivered_count,
            "sms_accepted_count": self.sms_accepted_count,
            "call_accepted_count": self.call_accepted_count,
        }
