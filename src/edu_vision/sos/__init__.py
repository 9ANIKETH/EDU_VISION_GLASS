"""Safety scaffold for emergency SOS.

Nothing here is enabled by default and no phone numbers, API keys, provider
URLs or pin numbers are invented. See docs/SOS.md before enabling.
"""

from .controller import SOSController
from .directory import load_contacts, select_recipients
from .location import HttpLocationProvider, UnknownLocationProvider, create_location_provider
from .models import Contact, LocationFix, SOSResult
from .transport import (
    CallTransport,
    HttpCallTransport,
    LogOnlyMessage,
    LogOnlyTransport,
    MessageTransport,
    TwilioCallTransport,
    TwilioSmsTransport,
    create_call_transport,
    create_message_transport,
)

__all__ = [
    "SOSController", "Contact", "LocationFix", "SOSResult",
    "load_contacts", "select_recipients",
    "HttpLocationProvider", "UnknownLocationProvider", "create_location_provider",
    "CallTransport", "MessageTransport",
    "HttpCallTransport", "LogOnlyTransport", "LogOnlyMessage",
    "TwilioCallTransport", "TwilioSmsTransport",
    "create_call_transport", "create_message_transport",
]
