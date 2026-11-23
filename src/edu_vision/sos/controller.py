"""SOS state machine: confirm -> SMS (auto) -> call (manual), with honest reporting."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, Set

from .directory import emergency_contact, load_contacts, select_recipients
from .location import LocationProvider, create_location_provider
from .models import Contact, LocationFix, SOSAttempt, SOSResult
from .transport import (
    CallTransport,
    MessageTransport,
    build_message,
    create_call_transport,
    create_message_transport,
)

_DEFAULT_SMS_KINDS = {"hospital"}
_DEFAULT_CALL_KINDS = {"family", "emergency"}


class SOSController:
    """Trigger with a deliberate gesture, then speak a cancel window.

    Safety choices:
    * disabled by default; nothing is dialled without explicit config
    * no phone numbers, endpoints or keys are invented
    * hospital contacts get an automatic location SMS
    * family/emergency voice calls need a second deliberate confirmation
    * 'gateway accepted request' is never called 'call connected'
    """

    def __init__(
        self,
        cfg: Dict[str, Any],
        log: Any = None,
        say: Optional[Callable[..., bool]] = None,
        transport: Optional[CallTransport] = None,
        sms_transport: Optional[MessageTransport] = None,
        location_provider: Optional[LocationProvider] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self.cfg = cfg
        self.log = log
        self.say = say or (lambda key, **kwargs: False)
        self.transport = transport or create_call_transport(cfg, log)
        self.sms_transport = sms_transport or create_message_transport(cfg, log)
        self.location = location_provider or create_location_provider(cfg, log)
        self.sleep = sleep_fn or time.sleep
        self.clock = clock or time.monotonic
        section = cfg.get("sos", {}) or {}
        self.enabled = bool(section.get("enabled", False))
        self.confirm_s = max(0.0, float(section.get("confirm_s", 5)))
        self.max_retries = max(1, min(5, int(section.get("max_retries", 1) or 1)))
        self.retry_delay_s = max(0.0, float(section.get("retry_delay_s", 2) or 0))
        self.message_template = str(
            section.get("message_template")
            or "Emergency SOS from Eduvision Glass. Location: {location}. The user needs help."
        )
        self.sms_mode = str(section.get("sms_mode", "auto")).strip().lower()
        self.call_mode = str(section.get("call_mode", "manual")).strip().lower()
        self.sms_kinds: Set[str] = {
            str(k).strip().lower() for k in (section.get("sms_kinds") or _DEFAULT_SMS_KINDS)
        }
        self.call_kinds: Set[str] = {
            str(k).strip().lower() for k in (section.get("call_kinds") or _DEFAULT_CALL_KINDS)
        }
        self.result = SOSResult(state="idle", detail="not triggered")
        self._deadline: Optional[float] = None
        self._pending_calls: List[Contact] = []
        self._notes = ""

    @property
    def confirming(self) -> bool:
        return self.result.state == "confirming"

    @property
    def has_pending_call(self) -> bool:
        """True after SMS dispatch when a deliberate call confirmation is due."""
        return bool(self._pending_calls)

    def _speak(self, key: str, **kwargs: Any) -> None:
        try:
            self.say(key, **kwargs)
        except Exception as exc:  # pragma: no cover - feedback must never block SOS
            if self.log:
                self.log.warning("SOS spoken feedback failed: %s", exc)

    def _needs(self) -> tuple[bool, bool]:
        """Return (needs_sms, needs_call) for the configured recipient kinds."""
        contacts = load_contacts(self.cfg, self.log)
        all_kinds = {c.kind for c in contacts}
        if emergency_contact(self.cfg) is not None:
            all_kinds.add("emergency")
        return (
            self.sms_mode != "off" and bool(all_kinds & self.sms_kinds),
            self.call_mode != "off" and bool(all_kinds & self.call_kinds),
        )

    def trigger(self, skip_confirm: bool = False) -> SOSResult:
        """Begin SOS. With skip_confirm=False the caller must call tick()."""
        if not self.enabled:
            self.result = SOSResult(
                state="disabled", detail="SOS is disabled in config",
                transport=self.transport.name,
            )
            self._speak("sos_disabled")
            return self.result

        contacts = load_contacts(self.cfg, self.log)
        has_recipient = bool(contacts) or emergency_contact(self.cfg) is not None
        if not has_recipient:
            self.result = SOSResult(
                state="not_configured",
                detail="no emergency number or contacts configured",
                transport=self.transport.name,
            )
            self._speak("sos_not_configured")
            return self.result

        needs_sms, needs_call = self._needs()
        if not needs_sms and not needs_call:
            self.result = SOSResult(
                state="failed",
                detail="no channel is enabled for these recipient kinds",
                transport=self.transport.name,
            )
            self._speak("sos_no_transport")
            return self.result
        if needs_sms and not self.sms_transport.configured:
            self.result = SOSResult(
                state="failed",
                detail="no SMS transport configured; nothing was sent",
                transport=self.sms_transport.name,
            )
            self._speak("sos_no_transport")
            return self.result
        if needs_call and not self.transport.configured:
            self.result = SOSResult(
                state="failed",
                detail="no call transport configured; nothing was dialled",
                transport=self.transport.name,
            )
            self._speak("sos_no_transport")
            return self.result

        if skip_confirm or self.confirm_s <= 0:
            return self.dispatch()

        self._deadline = self.clock() + self.confirm_s
        self.result = SOSResult(
            state="confirming",
            detail=f"cancellable for {self.confirm_s:.0f} seconds",
            transport=self.transport.name,
            location_source=self.location.name,
        )
        self._speak("sos_confirm", seconds=int(self.confirm_s))
        if self.log:
            self.log.warning("SOS triggered: dispatch in %.0fs, cancel available", self.confirm_s)
        return self.result

    def tick(self) -> Optional[SOSResult]:
        if not self.confirming or self._deadline is None:
            return None
        if self.clock() < self._deadline:
            return None
        self._deadline = None
        return self.dispatch()

    def cancel(self) -> Optional[SOSResult]:
        was_active = self.confirming or bool(self._pending_calls)
        self._deadline = None
        self._pending_calls = []
        if not was_active:
            return None
        self.result.state = "cancelled"
        self.result.detail = "cancelled before dispatch; no further request was sent"
        self._speak("sos_cancelled")
        if self.log:
            self.log.info("SOS cancelled by user")
        return self.result

    def dispatch(self) -> SOSResult:
        """Fetch location, choose recipients, send automatic SMS, queue calls."""
        try:
            location = self.location.get_location()
        except Exception as exc:
            if self.log:
                self.log.warning("SOS location lookup failed: %s", exc)
            location = LocationFix(source=self.location.name, detail="location lookup failed")
        try:
            recipients, notes = select_recipients(
                load_contacts(self.cfg, self.log), location, self.cfg, self.log
            )
        except Exception as exc:
            if self.log:
                self.log.warning("SOS recipient lookup failed: %s", exc)
            recipients, notes = [], f"recipient lookup failed: {exc}"
        message = build_message(self.message_template, location.describe())
        self._notes = notes
        result = SOSResult(
            state="confirming",
            detail=notes,
            location=location,
            recipients=recipients,
            message=message,
            transport=f"{self.sms_transport.name}+{self.transport.name}",
            location_source=location.source,
        )
        if not recipients:
            result.state = "not_configured"
            result.detail = (notes + "; " if notes else "") + "no recipient available"
            self.result = result
            self._speak("sos_no_contacts")
            return result

        sms_recipients = [
            c for c in recipients if c.kind.lower() in self.sms_kinds and self.sms_mode != "off"
        ]
        call_recipients = [
            c for c in recipients if c.kind.lower() in self.call_kinds and self.call_mode != "off"
        ]

        # Automatic SMS first: the location message is the time-critical part.
        for contact in sms_recipients:
            self._attempt(contact, message, "sms", result)

        sms_ok = result.sms_accepted_count > 0
        if self.call_mode == "manual" and call_recipients:
            self._pending_calls = list(call_recipients)
            prefix = notes + "; " if notes else ""
            if sms_ok:
                result.state = "awaiting_call"
                result.detail = prefix + "location SMS accepted; call needs confirmation"
                self._speak("sos_sms_sent_call_pending")
            else:
                result.state = "awaiting_call"
                result.detail = prefix + "SMS not accepted; call still needs confirmation"
                self._speak("sos_sms_failed_call_pending")
            self.result = result
            if self.log:
                self.log.warning(
                    "SOS SMS phase: state=%s sms_accepted=%d awaiting_call=%d",
                    result.state, result.sms_accepted_count, len(self._pending_calls),
                )
            return result

        for contact in call_recipients:
            self._attempt(contact, message, "call", result)

        self._finish(result, notes)
        return result

    def _attempt(self, contact: Contact, message: str, channel: str, result: SOSResult) -> None:
        """One contact, with bounded retries. Never raises to the caller."""
        for attempt_no in range(self.max_retries):
            try:
                if channel == "sms":
                    delivered, detail = self.sms_transport.send(contact.phone, message)
                else:
                    delivered, detail = self.transport.call(contact.phone, message)
            except Exception as exc:
                # A broken gateway must be reported, never crash the app.
                delivered, detail = False, f"transport error: {type(exc).__name__}"
                if self.log:
                    self.log.warning("SOS %s transport failed: %s", channel, type(exc).__name__)
            result.attempts.append(
                SOSAttempt(contact, delivered, f"attempt {attempt_no + 1}: {detail}", channel)
            )
            if delivered:
                break
            if attempt_no + 1 < self.max_retries:
                self.sleep(self.retry_delay_s)

    def _finish(self, result: SOSResult, notes: str) -> None:
        prefix = notes + "; " if notes else ""
        if result.delivered_count:
            result.state = "sent"
            result.detail = prefix + "gateway request accepted; answer/delivery not confirmed"
            self._speak("sos_sent", count=result.delivered_count)
        else:
            result.state = "failed"
            result.detail = prefix + "no delivery request was accepted"
            self._speak("sos_failed")
        self._pending_calls = []
        self.result = result
        if self.log:
            self.log.warning(
                "SOS finished: state=%s sms=%d call=%d",
                result.state, result.sms_accepted_count, result.call_accepted_count,
            )

    def confirm_call(self) -> SOSResult:
        """Second deliberate action: place the pending family/emergency calls."""
        if not self._pending_calls:
            return self.result
        result = self.result
        message = result.message or build_message(self.message_template, "location unknown")
        for contact in self._pending_calls:
            self._attempt(contact, message, "call", result)
        self._finish(result, self._notes)
        return result

    def dry_run(self) -> SOSResult:
        """Show the exact plan without network access and without dialling."""
        contacts = load_contacts(self.cfg, self.log)
        recipients, notes = select_recipients(contacts, LocationFix(), self.cfg, self.log)
        message = build_message(self.message_template, "location unknown (not fetched in dry run)")
        return SOSResult(
            state="disabled" if not self.enabled else "idle",
            detail="dry run: nothing was dialled; " + (notes or "no notes"),
            recipients=recipients,
            message=message,
            transport=f"{self.sms_transport.name}+{self.transport.name}",
            location_source=self.location.name,
        )
