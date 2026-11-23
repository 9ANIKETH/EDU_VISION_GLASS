import os
import unittest
from typing import Any, Dict, List, Tuple
from unittest.mock import patch

from edu_vision.config import load_config
from edu_vision.logging_setup import setup_logging
from edu_vision.sos import SOSController
from edu_vision.sos.directory import select_recipients
from edu_vision.sos.location import create_location_provider
from edu_vision.sos.models import Contact, LocationFix
from edu_vision.sos.transport import (
    CallTransport,
    MessageTransport,
    TwilioCallTransport,
    TwilioSmsTransport,
    build_message,
    create_call_transport,
    create_message_transport,
)


class FakeTransport(CallTransport):
    name = "fake"
    configured = True

    def __init__(self, succeed: bool = True) -> None:
        self.calls: List[Tuple[str, str]] = []
        self.succeed = succeed

    def call(self, phone: str, message: str) -> Tuple[bool, str]:
        self.calls.append((phone, message))
        return self.succeed, "fake result"


class FakeMessage(MessageTransport):
    name = "fake-sms"
    configured = True

    def __init__(self, succeed: bool = True) -> None:
        self.sent: List[Tuple[str, str]] = []
        self.succeed = succeed

    def send(self, phone: str, message: str) -> Tuple[bool, str]:
        self.sent.append((phone, message))
        return self.succeed, "fake sms result"


class FakeProvider:
    name = "fake-location"

    def __init__(self, fix: LocationFix) -> None:
        self.fix = fix

    def get_location(self) -> LocationFix:
        return self.fix


class SOSTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_config(use_env=False)
        self.log = setup_logging(self.cfg, force_stdout=True)
        self.spoken: List[str] = []

    def say(self, key: str, **kwargs: Any) -> bool:
        self.spoken.append(key)
        return True

    def enabled_cfg(self, with_contact: bool = True) -> Dict[str, Any]:
        self.cfg["sos"]["enabled"] = True
        self.cfg["sos"]["confirm_s"] = 1
        if with_contact:
            self.cfg["sos"]["contacts"] = [
                {"name": "Family A", "phone": "+910000000001", "kind": "family"}
            ]
        return self.cfg

    def test_disabled_by_default(self) -> None:
        transport = FakeTransport()
        controller = SOSController(self.cfg, self.log, say=self.say, transport=transport)
        result = controller.trigger()
        self.assertEqual(result.state, "disabled")
        self.assertEqual(transport.calls, [])
        self.assertIn("sos_disabled", self.spoken)

    def test_enabled_without_contacts_does_not_call(self) -> None:
        self.enabled_cfg(with_contact=False)
        transport = FakeTransport()
        controller = SOSController(self.cfg, self.log, say=self.say, transport=transport)
        result = controller.trigger()
        self.assertEqual(result.state, "not_configured")
        self.assertEqual(transport.calls, [])

    def test_log_only_transport_never_dials(self) -> None:
        self.enabled_cfg()
        transport = FakeTransport()
        transport.configured = False  # type: ignore[assignment]
        controller = SOSController(self.cfg, self.log, say=self.say, transport=transport)
        result = controller.trigger()
        self.assertEqual(result.state, "failed")
        self.assertEqual(transport.calls, [])
        self.assertIn("sos_no_transport", self.spoken)

    def test_cancel_prevents_dispatch(self) -> None:
        self.enabled_cfg()
        transport = FakeTransport()
        now = [0.0]
        controller = SOSController(
            self.cfg, self.log, say=self.say, transport=transport,
            location_provider=FakeProvider(LocationFix()), clock=lambda: now[0],
        )
        controller.trigger()
        self.assertTrue(controller.confirming)
        cancelled = controller.cancel()
        self.assertIsNotNone(cancelled)
        self.assertIsNone(controller.tick())
        self.assertEqual(transport.calls, [])

    def test_countdown_dispatches_after_deadline(self) -> None:
        self.enabled_cfg()
        self.cfg["sos"]["call_mode"] = "auto"  # focus on countdown timing
        transport = FakeTransport()
        now = [0.0]
        controller = SOSController(
            self.cfg, self.log, say=self.say, transport=transport,
            location_provider=FakeProvider(LocationFix()),
            clock=lambda: now[0], sleep_fn=lambda _s: None,
        )
        controller.trigger()
        self.assertIsNone(controller.tick())
        now[0] = 2.0
        result = controller.tick()
        self.assertIsNotNone(result)
        self.assertEqual(result.state, "sent")
        self.assertEqual(len(transport.calls), 1)
        self.assertIn("+910000000001", transport.calls[0][0])
        self.assertIn("location unknown", transport.calls[0][1])

    def test_dry_run_makes_no_call_and_no_lookup(self) -> None:
        self.enabled_cfg()

        class ExplodingTransport(FakeTransport):
            def call(self, phone: str, message: str) -> Tuple[bool, str]:
                raise AssertionError("dry_run must not call the transport")

        class ExplodingProvider:
            name = "exploding"

            def get_location(self) -> LocationFix:
                raise AssertionError("dry_run must not fetch location")

        controller = SOSController(
            self.cfg, self.log, say=self.say,
            transport=ExplodingTransport(), location_provider=ExplodingProvider(),  # type: ignore[arg-type]
        )
        result = controller.dry_run()
        self.assertEqual(len(result.recipients), 1)
        self.assertIn("nothing was dialled", result.detail)
        self.assertIn("location unknown", result.message)

    def test_nearest_hospital_first(self) -> None:
        fix = LocationFix(latitude=20.0, longitude=77.0, source="test")
        contacts = [
            Contact("Far hospital", "+910000000002", "hospital", 20.5, 77.5),
            Contact("Near hospital", "+910000000003", "hospital", 20.01, 77.01),
            Contact("Family", "+910000000004", "family"),
        ]
        recipients, _ = select_recipients(contacts, fix, self.cfg, self.log)
        self.assertEqual(recipients[0].name, "Near hospital")
        self.assertIsNotNone(recipients[0].distance_km)

    def test_unknown_location_skips_hospital_listing(self) -> None:
        contacts = [
            Contact("Hospital", "+910000000002", "hospital", 20.01, 77.01),
            Contact("Family", "+910000000004", "family"),
        ]
        recipients, notes = select_recipients(contacts, LocationFix(), self.cfg, self.log)
        self.assertEqual([c.name for c in recipients], ["Family"])
        self.assertIn("location unknown", notes)

    def test_default_location_provider_is_unknown(self) -> None:
        provider = create_location_provider(self.cfg, self.log)
        self.assertEqual(provider.name, "none")
        self.assertFalse(provider.get_location().available)

    def test_message_template_only_fills_location(self) -> None:
        text = build_message("Help. Place: {location}.", "12.3, 45.6")
        self.assertEqual(text, "Help. Place: 12.3, 45.6.")

    def test_default_transports_are_log_only(self) -> None:
        self.assertEqual(create_call_transport(self.cfg).name, "log-only")
        self.assertEqual(create_message_transport(self.cfg).name, "log-only-sms")

    def test_hospital_sms_and_family_call_split(self) -> None:
        self.enabled_cfg()
        self.cfg["sos"]["contacts"] = [
            {"name": "Near hospital", "phone": "+910000000002", "kind": "hospital",
             "latitude": 20.0, "longitude": 77.0},
            {"name": "Family A", "phone": "+910000000001", "kind": "family"},
        ]
        self.cfg["sos"]["sms_mode"] = "auto"
        self.cfg["sos"]["call_mode"] = "manual"
        sms = FakeMessage()
        calls = FakeTransport()
        controller = SOSController(
            self.cfg, self.log, say=self.say, transport=calls, sms_transport=sms,
            location_provider=FakeProvider(LocationFix(latitude=20.0, longitude=77.0, source="test")),
            sleep_fn=lambda _s: None,
        )
        result = controller.dispatch()
        self.assertEqual(result.state, "awaiting_call")
        self.assertEqual(len(sms.sent), 1)
        self.assertEqual(sms.sent[0][0], "+910000000002")
        self.assertEqual(calls.calls, [])
        self.assertTrue(controller.has_pending_call)
        self.assertIn("sos_sms_sent_call_pending", self.spoken)

        confirmed = controller.confirm_call()
        self.assertEqual(confirmed.state, "sent")
        self.assertEqual(len(calls.calls), 1)
        self.assertEqual(calls.calls[0][0], "+910000000001")
        self.assertFalse(controller.has_pending_call)
        self.assertIn("sos_sent", self.spoken)

    def test_cancel_clears_pending_call(self) -> None:
        self.enabled_cfg()
        self.cfg["sos"]["contacts"] = [
            {"name": "Family A", "phone": "+910000000001", "kind": "family"}
        ]
        calls = FakeTransport()
        controller = SOSController(
            self.cfg, self.log, say=self.say, transport=calls, sms_transport=FakeMessage(),
            location_provider=FakeProvider(LocationFix()), sleep_fn=lambda _s: None,
        )
        controller.dispatch()
        self.assertTrue(controller.has_pending_call)
        cancel = controller.cancel()
        self.assertIsNotNone(cancel)
        self.assertFalse(controller.has_pending_call)
        self.assertEqual(calls.calls, [])

    def test_twilio_sms_uses_configured_endpoint_and_form_body(self) -> None:
        cfg = {
            "provider": "twilio",
            "endpoint_base": "https://api.twilio.com/2010-04-01",
            "account_sid_env": "EDUVISION_TWILIO_ACCOUNT_SID",
            "auth_token_env": "EDUVISION_TWILIO_AUTH_TOKEN",
            "allowed_credential_env": ["EDUVISION_TWILIO_ACCOUNT_SID", "EDUVISION_TWILIO_AUTH_TOKEN"],
            "from_number": "+910000000099",
        }
        sid = "AC" + "a" * 32
        token = "test-token"
        env = {
            "EDUVISION_TWILIO_ACCOUNT_SID": sid,
            "EDUVISION_TWILIO_AUTH_TOKEN": token,
        }
        with patch.dict(os.environ, env, clear=False), patch(
            "edu_vision.sos.transport.request_bytes",
            return_value=(b'{"sid":"SM' + b"b" * 32 + b'",  "status":"queued"}', ""),
        ) as req:
            ok, detail = TwilioSmsTransport(cfg).send("+910000000002", "Emergency, location 12.3, 45.6")
        self.assertTrue(ok, detail)
        args, kwargs = req.call_args
        self.assertEqual(
            args[0], f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        )
        self.assertEqual(kwargs["method"], "POST")
        body = kwargs["body"].decode("utf-8")
        self.assertIn("To=%2B910000000002", body)
        self.assertIn("From=%2B910000000099", body)
        self.assertIn("Body=Emergency", body)
        self.assertIn("Basic ", kwargs["headers"]["Authorization"])
        self.assertNotIn(token, str(kwargs["headers"]))

    def test_twilio_call_uses_twiml_with_escaped_message(self) -> None:
        cfg = {
            "provider": "twilio",
            "account_sid_env": "EDUVISION_TWILIO_ACCOUNT_SID",
            "auth_token_env": "EDUVISION_TWILIO_AUTH_TOKEN",
            "allowed_credential_env": ["EDUVISION_TWILIO_ACCOUNT_SID", "EDUVISION_TWILIO_AUTH_TOKEN"],
            "from_number": "+910000000099",
        }
        sid = "AC" + "a" * 32
        env = {
            "EDUVISION_TWILIO_ACCOUNT_SID": sid,
            "EDUVISION_TWILIO_AUTH_TOKEN": "test-token",
        }
        with patch.dict(os.environ, env, clear=False), patch(
            "edu_vision.sos.transport.request_bytes",
            return_value=(b'{"sid":"CA' + b"c" * 32 + b'",  "status":"queued"}', ""),
        ) as req:
            ok, detail = TwilioCallTransport(cfg).call("+910000000001", "Help <now> & stay")
        self.assertTrue(ok, detail)
        args, kwargs = req.call_args
        self.assertTrue(args[0].endswith("/Calls.json"))
        from urllib.parse import unquote_plus
        body = unquote_plus(kwargs["body"].decode("utf-8"))
        self.assertIn("<Response><Say>Help &lt;now&gt; &amp; stay</Say></Response>", body)

    def test_twilio_rejects_non_allowlisted_env_names(self) -> None:
        cfg = {
            "provider": "twilio",
            "account_sid_env": "SECRET_SID",
            "auth_token_env": "SECRET_TOKEN",
            "allowed_credential_env": ["EDUVISION_TWILIO_ACCOUNT_SID"],
            "from_number": "+910000000099",
        }
        env = {"SECRET_SID": "AC" + "a" * 32, "SECRET_TOKEN": "x"}
        with patch.dict(os.environ, env, clear=False), patch(
            "edu_vision.sos.transport.request_bytes"
        ) as req:
            ok, detail = TwilioSmsTransport(cfg).send("+910000000002", "Help")
        self.assertFalse(ok)
        self.assertIn("not allowlisted", detail)
        req.assert_not_called()

    def test_twilio_rejects_invalid_account_sid(self) -> None:
        cfg = {
            "provider": "twilio",
            "account_sid_env": "EDUVISION_TWILIO_ACCOUNT_SID",
            "auth_token_env": "EDUVISION_TWILIO_AUTH_TOKEN",
            "allowed_credential_env": ["EDUVISION_TWILIO_ACCOUNT_SID", "EDUVISION_TWILIO_AUTH_TOKEN"],
            "from_number": "+910000000099",
        }
        env = {"EDUVISION_TWILIO_ACCOUNT_SID": "NOT_A_SID", "EDUVISION_TWILIO_AUTH_TOKEN": "x"}
        with patch.dict(os.environ, env, clear=False), patch(
            "edu_vision.sos.transport.request_bytes"
        ) as req:
            ok, detail = TwilioSmsTransport(cfg).send("+910000000002", "Help")
        self.assertFalse(ok)
        self.assertIn("unexpected format", detail)
        req.assert_not_called()


if __name__ == "__main__":
    unittest.main()
