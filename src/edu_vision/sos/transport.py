"""Call transports. Nothing is dialled unless the user configures an endpoint."""

from __future__ import annotations

import base64
import json
import os
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Tuple
from urllib.parse import urlencode
from xml.sax.saxutils import escape

from .directory import valid_phone
from .http_client import dig, render, request_bytes, request_json


class CallTransport(ABC):
    @abstractmethod
    def call(self, phone: str, message: str) -> Tuple[bool, str]:
        """Return (delivered_request, detail). A request being accepted is NOT
        proof that a human answered or that emergency services were reached."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def configured(self) -> bool: ...


class MessageTransport(ABC):
    """SMS-style delivery. Acceptance is NOT delivery confirmation."""

    @abstractmethod
    def send(self, phone: str, message: str) -> Tuple[bool, str]: ...

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def configured(self) -> bool: ...


class LogOnlyMessage(MessageTransport):
    name = "log-only-sms"

    def __init__(self, log: Any = None) -> None:
        self.log = log

    @property
    def configured(self) -> bool:
        return False

    def send(self, phone: str, message: str) -> Tuple[bool, str]:
        detail = "no SMS transport configured; nothing was sent"
        if self.log:
            self.log.warning("SOS would text %s: %s", mask_phone(phone), redact_message(message))
        return False, detail


def mask_phone(phone: str) -> str:
    """Keep just enough digits to recognise a number in a log."""
    value = str(phone)
    if len(value) <= 4:
        return "***"
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


_COORDINATE_RE = re.compile(r"-?\d{1,3}\.\d{3,}")


def redact_message(message: str) -> str:
    """Remove coordinates from log output; the caller still needs the real text."""
    return _COORDINATE_RE.sub("<location redacted>", str(message))


class LogOnlyTransport(CallTransport):
    """Safe default: record the intended call, place no call at all."""

    name = "log-only"

    def __init__(self, log: Any = None) -> None:
        self.log = log

    @property
    def configured(self) -> bool:
        return False

    def call(self, phone: str, message: str) -> Tuple[bool, str]:
        detail = "no call transport configured; nothing was dialled"
        if self.log:
            self.log.warning(
                "SOS would call %s with message: %s", mask_phone(phone), redact_message(message)
            )
        return False, detail


class HttpCallTransport(CallTransport):
    """Generic HTTP-to-telephony gateway adapter.

    Endpoint, authentication headers and body template come from config. This
    class deliberately reports only that the gateway accepted the request.
    """

    name = "http-gateway"

    def __init__(self, cfg: Dict[str, Any], log: Any = None) -> None:
        self.cfg = cfg
        self.log = log
        self.endpoint = str(cfg.get("endpoint") or "")
        self.method = str(cfg.get("method") or "POST")
        self.headers = dict(cfg.get("headers") or {})
        self.body_template = str(cfg.get("body_template") or "")
        try:
            self.timeout_s = max(0.1, float(cfg.get("timeout_s", 8) or 8))
        except (TypeError, ValueError):
            self.timeout_s = 8.0
        self.allow_insecure_http = bool(cfg.get("allow_insecure_http", False))
        self.allow_private = bool(cfg.get("allow_private_endpoints", False))
        self.allow_short = bool(cfg.get("allow_short_emergency_number", False))

    @property
    def configured(self) -> bool:
        return bool(self.endpoint)

    def call(self, phone: str, message: str) -> Tuple[bool, str]:
        if not valid_phone(phone, allow_short=self.allow_short):
            return False, "refusing to dial an invalid phone number"
        _payload, error = request_json(
            self.endpoint,
            method=self.method,
            headers=self.headers,
            body_template=self.body_template,
            substitutions={"phone": phone, "message": message},
            timeout_s=self.timeout_s,
            allow_insecure_http=self.allow_insecure_http,
            allow_private=self.allow_private,
        )
        if error:
            if self.log:
                self.log.warning("SOS gateway request failed: %s", error)
            return False, error
        return True, "gateway accepted the request (answer not confirmed)"


# ---------------------------------------------------------------------------
# Twilio adapters. REST shapes below are from Twilio's public API reference:
#   POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Messages.json
#   POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Calls.json
# Form body, HTTP Basic auth, JSON response with a resource `sid`.
# No SID, token, phone number or endpoint is hard-coded; all come from config
# and environment variables listed in an allowlist.
# ---------------------------------------------------------------------------

_TWILIO_SID_RE = re.compile(r"^AC[0-9a-fA-F]{32}$")
_DEFAULT_TWILIO_BASE = "https://api.twilio.com/2010-04-01"
_DEFAULT_CRED_ENV = ["EDUVISION_TWILIO_ACCOUNT_SID", "EDUVISION_TWILIO_AUTH_TOKEN"]


class TwilioBase:
    """Shared config/auth logic. Acceptance is never reported as delivery."""

    def __init__(self, cfg: Dict[str, Any], log: Any = None) -> None:
        self.cfg = cfg
        self.log = log
        self.endpoint_base = str(cfg.get("endpoint_base") or _DEFAULT_TWILIO_BASE).rstrip("/")
        self.account_sid_env = str(cfg.get("account_sid_env") or "").strip()
        self.auth_token_env = str(cfg.get("auth_token_env") or "").strip()
        self.allowed_env = [
            str(name) for name in (cfg.get("allowed_credential_env") or _DEFAULT_CRED_ENV)
        ]
        self.from_number = str(cfg.get("from_number") or "").strip()
        self.allow_short = bool(cfg.get("allow_short_number", False))
        self.allow_insecure_http = bool(cfg.get("allow_insecure_http", False))
        self.allow_private = bool(cfg.get("allow_private_endpoints", False))
        try:
            self.timeout_s = max(0.1, float(cfg.get("timeout_s", 8) or 8))
        except (TypeError, ValueError):
            self.timeout_s = 8.0

    @property
    def configured(self) -> bool:
        return bool(self.from_number and self.account_sid_env and self.auth_token_env)

    def _credentials(self) -> Tuple[Optional[Tuple[str, str]], str]:
        if self.account_sid_env not in self.allowed_env:
            return None, "Twilio Account SID variable is not allowlisted"
        if self.auth_token_env not in self.allowed_env:
            return None, "Twilio Auth Token variable is not allowlisted"
        sid = os.environ.get(self.account_sid_env, "").strip()
        token = os.environ.get(self.auth_token_env, "").strip()
        if not sid or not token:
            return None, "Twilio credentials are not present in the environment"
        if not _TWILIO_SID_RE.fullmatch(sid):
            return None, "Twilio Account SID has an unexpected format"
        return (sid, token), ""

    def _post(
        self, resource: str, fields: Dict[str, str], sid: str, token: str
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        endpoint = f"{self.endpoint_base}/Accounts/{sid}/{resource}"
        body = urlencode(fields).encode("utf-8")
        secret = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
        headers = {
            "Authorization": f"Basic {secret}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        raw, error = request_bytes(
            endpoint,
            method="POST",
            headers=headers,
            body=body,
            timeout_s=self.timeout_s,
            allow_insecure_http=self.allow_insecure_http,
            allow_private=self.allow_private,
        )
        if error:
            return None, error
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except (UnicodeError, ValueError):
            return None, "invalid Twilio JSON response"
        if not isinstance(data, dict) or not data.get("sid"):
            return None, "Twilio response did not contain a resource SID"
        return data, ""


class TwilioSmsTransport(TwilioBase, MessageTransport):
    """Sends an SMS with a location message. `sent` means request accepted."""

    name = "twilio-sms"

    def send(self, phone: str, message: str) -> Tuple[bool, str]:
        if not valid_phone(phone):
            return False, "refusing to text an invalid phone number"
        credentials, error = self._credentials()
        if error:
            return False, error
        sid, token = credentials
        data, error = self._post(
            "Messages.json",
            {"To": phone, "From": self.from_number, "Body": message},
            sid,
            token,
        )
        if error:
            if self.log:
                self.log.warning("Twilio SMS request failed: %s", error)
            return False, error
        status = str(data.get("status") or "")
        if status in {"failed", "undelivered", "canceled"}:
            return False, f"Twilio rejected the message (status={status})"
        return True, "Twilio accepted the message request (delivery not confirmed)"


class TwilioCallTransport(TwilioBase, CallTransport):
    """Places a voice call. `sent` means request accepted, NOT answer confirmed."""

    name = "twilio-call"

    def call(self, phone: str, message: str) -> Tuple[bool, str]:
        if not valid_phone(phone, allow_short=self.allow_short):
            return False, "refusing to dial an invalid phone number"
        credentials, error = self._credentials()
        if error:
            return False, error
        sid, token = credentials
        fields: Dict[str, str] = {"To": phone, "From": self.from_number}
        voice_url = str(self.cfg.get("voice_url") or "").strip()
        twiml_template = str(self.cfg.get("twiml_template") or "").strip()
        if voice_url:
            fields["Url"] = voice_url
        elif twiml_template:
            fields["Twiml"] = render(twiml_template, message=escape(str(message)))
        else:
            # Minimal documented TwiML that speaks the supplied message once.
            fields["Twiml"] = f"<Response><Say>{escape(str(message))}</Say></Response>"
        data, error = self._post("Calls.json", fields, sid, token)
        if error:
            if self.log:
                self.log.warning("Twilio call request failed: %s", error)
            return False, error
        status = str(data.get("status") or "")
        if status in {"failed", "busy", "no-answer", "canceled"}:
            return False, f"Twilio rejected the call (status={status})"
        return True, "Twilio accepted the call request (answer not confirmed)"


def create_call_transport(cfg: Dict[str, Any], log: Any = None) -> CallTransport:
    """Voice transport: log-only by default, Twilio or generic gateway by config."""
    sos = cfg.get("sos", {}) or {}
    section = sos.get("call", {}) or {}
    provider = str(section.get("provider") or "").strip().lower()
    if not provider:
        # Legacy shape: sos.transport with an endpoint.
        section = sos.get("transport", {}) or {}
        if not section.get("endpoint"):
            return LogOnlyTransport(log)
        return HttpCallTransport(section, log)
    if provider == "twilio":
        return TwilioCallTransport(section, log)
    if provider == "http-gateway" and section.get("endpoint"):
        return HttpCallTransport(section, log)
    return LogOnlyTransport(log)


def create_message_transport(cfg: Dict[str, Any], log: Any = None) -> MessageTransport:
    """SMS transport: log-only by default, Twilio by config."""
    section = (cfg.get("sos", {}) or {}).get("sms", {}) or {}
    if str(section.get("provider") or "").strip().lower() == "twilio":
        return TwilioSmsTransport(section, log)
    return LogOnlyMessage(log)


def build_message(template: str, location_text: str) -> str:
    """Fill only the {location} field; no other dynamic data is invented."""
    return render(str(template).replace("{location}", "$location"), location=location_text)
