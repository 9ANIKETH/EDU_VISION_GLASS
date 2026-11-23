# SOS emergency alert system

**Status: scaffold with a real Twilio adapter; still disabled by default.**
It will not send an SMS or place a call until you supply your own Twilio
credentials, your own Twilio phone number, and real contacts. I did not invent
an emergency number, an API key, a maps provider or a GPS pin.

## Decisions recorded

| Item | User decision |
| --- | --- |
| Provider | **Twilio** (verified public REST API shapes) |
| Country | India (exact numbers **still to be supplied**) |
| Routing | **Hospital → automatic location SMS; family → manual call** |
| Trigger | 4 quick presses of the mode button; no new GPIO pin assumed |
| Safety window | Spoken countdown (default 5 s) with cancel, then a **second** deliberate 4-press to call |
| Nearby hospitals | Online maps API (provider + key **still to be supplied**) |
| Location | Wi-Fi / IP approximate (provider + key **still to be supplied**) |
| Bluetooth backup | Stage 2 — not built yet (needs a verified phone pairing/control method) |

## What works right now (without any provider)

- 4 quick presses → `QUAD` event → `SOSController.trigger()`.
- Spoken messages in English, Bengali and Hindi.
- Countdown with cancel (any other button action or shutdown also cancels).
- Recipient ordering: your emergency number first, then nearest configured
  hospitals **only when a real location is available**, then family.
- `LocationFix` returns `location unknown` — never fabricated coordinates.
- After the countdown: automatic SMS goes to `sms_kinds` (default `hospital`).
  Voice calls to `call_kinds` (default `family`, `emergency`) are **queued**,
  not placed.
- A **second 4-press** confirms the pending call. Any other button press or
  shutdown clears the pending call.
- `LogOnlyMessage` / `LogOnlyTransport` record intent and **send nothing**.
- `eduvision sos --dry-run` prints the exact plan with no network access.
- A generic config-driven HTTP gateway remains available for voice (`sos.call.provider =
  "http-gateway"`) if you use a different provider.

## Twilio setup (Stage 1)

Twilio's public API shapes were verified from their docs:

- SMS: `POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Messages.json`
  with form fields `To`, `From`, `Body`.
- Voice: `POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Calls.json`
  with form fields `To`, `From`, and `Twiml` (or `Url`).
- Auth: HTTP Basic using Account SID + Auth Token (or API Key + Secret).
- A JSON response is accepted only if it contains a resource `sid` and a non-failing
  `status`.

**No SID, token or phone number is stored in config.** Credentials are read only
from environment variables whose names you list in `allowed_credential_env`.

### Steps

1. Get a Twilio account, a Twilio phone number with SMS + Voice capability, your
   Account SID and Auth Token (or an API Key/Secret pair).
2. Put the credentials in the environment (never in the config file):

   ```powershell
   $env:EDUVISION_TWILIO_ACCOUNT_SID = "<your Account SID>"
   $env:EDUVISION_TWILIO_AUTH_TOKEN  = "<your Auth Token>"
   ```

   Alternatively copy `.env.example` to `.env`, uncomment the two Twilio
   lines, fill them, and run `chmod 600 .env`. The loader reads it
   automatically for interactive commands; see `docs/ENVIRONMENT.md`.

   For systemd, the shipped unit already reads `/opt/eduvision/.env` and
   `/etc/eduvision/env` via `EnvironmentFile=-...`. Keep either file at mode
   `0600`; no unit edit is needed.
3. In your user config, set:

   ```json
   "sos": {
     "enabled": true,
     "sms_mode": "auto",
     "call_mode": "manual",
     "sms_kinds": ["hospital"],
     "call_kinds": ["family", "emergency"],
     "sms": {
       "provider": "twilio",
       "from_number": "+<your Twilio number in E.164>"
     },
     "call": {
       "provider": "twilio",
       "from_number": "+<your Twilio number in E.164>"
     },
     "contacts": [
       {"name": "Family member", "phone": "+91...", "kind": "family"},
       {"name": "Hospital", "phone": "+91...", "kind": "hospital",
        "latitude": 0.0, "longitude": 0.0}
     ]
   }
   ```

4. Verify with `eduvision sos --dry-run`. Nothing is sent in a dry run.
5. Do a supervised live drill with a real recipient before relying on it.

### Voice message

By default the call speaks the SOS message via inline TwiML:
`<Response><Say>...escaped message...</Say></Response>`. You can instead set
`call.voice_url` to a TwiML URL you control, or `call.twiml_template` with a
`$message` placeholder. The message is XML-escaped before insertion.

## Config shape (no real values included)

```json
"sos": {
  "enabled": false,
  "confirm_s": 5,
  "max_retries": 1,
  "max_recipients": 5,
  "allow_short_emergency_number": false,
  "sms_mode": "auto",
  "call_mode": "manual",
  "sms_kinds": ["hospital"],
  "call_kinds": ["family", "emergency"],
  "emergency_number": "",
  "contacts": [
    {"name": "Family member", "phone": "", "kind": "family"},
    {"name": "Hospital", "phone": "", "kind": "hospital",
     "latitude": null, "longitude": null}
  ],
  "hospitals": {
    "mode": "saved_list", "max_nearest": 1, "endpoint": "",
    "allow_insecure_http": false, "allow_private_endpoints": false
  },
  "location": {
    "endpoint": "", "response_paths": {},
    "allow_insecure_http": false, "allow_private_endpoints": false
  },
  "transport": {
    "_note": "Legacy generic call gateway; used only when sos.call.provider is empty.",
    "endpoint": "", "body_template": "",
    "allow_insecure_http": false, "allow_private_endpoints": false
  },
  "call": {
    "provider": "log-only",
    "endpoint_base": "https://api.twilio.com/2010-04-01",
    "account_sid_env": "EDUVISION_TWILIO_ACCOUNT_SID",
    "auth_token_env": "EDUVISION_TWILIO_AUTH_TOKEN",
    "allowed_credential_env": ["EDUVISION_TWILIO_ACCOUNT_SID", "EDUVISION_TWILIO_AUTH_TOKEN"],
    "from_number": "",
    "voice_url": "",
    "twiml_template": "",
    "timeout_s": 8
  },
  "sms": {
    "provider": "log-only",
    "endpoint_base": "https://api.twilio.com/2010-04-01",
    "account_sid_env": "EDUVISION_TWILIO_ACCOUNT_SID",
    "auth_token_env": "EDUVISION_TWILIO_AUTH_TOKEN",
    "allowed_credential_env": ["EDUVISION_TWILIO_ACCOUNT_SID", "EDUVISION_TWILIO_AUTH_TOKEN"],
    "from_number": "",
    "timeout_s": 8
  }
}
```

`enabled` stays `false` until you have verified everything. `doctor` reports a
config problem if you enable SOS without contacts, without a call transport, or
with a Twilio provider that lacks credentials/allowlist/from-number.

### Hardened HTTP and dialling rules

- Twilio/HTTPS endpoints only by default. Plain HTTP is allowed only for
  `localhost` / loopback unless you explicitly set `allow_insecure_http: true`.
- Private, link-local, multicast and reserved addresses are rejected by default;
  `allow_private_endpoints: true` is an explicit opt-in for a trusted LAN gateway.
- Redirects are **not followed**, URLs must not contain credentials, response
  bodies are capped at 2 MB, and header names/values are validated.
- Phone numbers must be E.164-like (7–15 digits, optional `+`). Short emergency
  codes require `allow_short_emergency_number: true` (and
  `call.allow_short_number: true` for Twilio). Invalid remote hospital entries
  are dropped.
- `max_nearest` is applied **after** saved and online hospital results are
  merged, and `max_recipients` caps the final list. No unlimited dialling spree.
- A failed or throwing gateway is reported, never crashed on. `gateway accepted
  request` never means "call connected" or "SMS delivered".
- Twilio credential variable names must be in `allowed_credential_env`; the
  Account SID must look like `AC` + 32 hex characters. Tokens never appear in
  logs.

CLI review output masks phone numbers and redacts coordinates by default.
`eduvision sos --dry-run --show-pii` reveals them only for supervised operator
review; logs always keep numbers masked and coordinates redacted.

## Run and expected output

```bash
# 1. Always start here. Prints the plan; no network, no dialling.
eduvision sos --dry-run
```

Expect JSON with `"state": "disabled"` (SOS is off by default),
`"transport": "log-only-sms+log-only"`, `"location_source": "none"`,
`"delivered_count": 0`, and a message containing `location unknown (not fetched
in dry run)`. Nothing is dialled and no network request is made.

```bash
# 2. Trigger with the current safe defaults (disabled).
eduvision sos --confirm
```

Expect `VOICE: SOS is disabled.` and JSON `"state": "disabled"`, with
`"delivered_count": 0`. **No call is made.**

```bash
# 3. Supervised test of the full two-stage flow (only after real config).
eduvision sos --confirm --with-call
```

This sends the automatic SMS and then immediately performs the second
confirmation for the voice call. It is for supervised testing only; in normal
use the second confirmation is a second 4-press on the device.

```bash
# 4. In the running service, 4 quick presses produce the same result.
sudo systemctl restart eduvision@pi.service
sudo journalctl -u eduvision@pi.service -f
# press the mode button 4 times quickly -> SMS
# press the mode button 4 times again -> call
```

Expect the countdown, then `Location message sent. Press the button four times
again to call family.` After the second 4-press, expect `SOS request accepted
... Answer is not confirmed.` Five presses still select the next language
(verified by unit test).

## Safety, privacy and limits — read before enabling

- **This is not a replacement for primary emergency services.** A gateway
  accepting an HTTP request is **not** proof that a call connected, that anyone
  answered, or that help is arriving. The spoken message says exactly that.
- **Consent:** get explicit permission from every family member before storing
  their number. Sending an approximate location and a message is a disclosure.
- **False alarms:** the 5-second spoken countdown plus a second deliberate
  confirmation exist so an accidental 4-press cannot immediately call anyone.
  Do not set `call_mode: "auto"` on a device used in the field without user
  agreement.
- **Privacy:** location and message go to whichever endpoints you configure,
  possibly to third parties (Twilio). `sos` events are also written to the log.
- **Power:** an internet call keeps Wi-Fi/cellular and the CPU active. With a
  5000 mAh pack and no fuel gauge, runtime is unknown — see `docs/SAFETY.md`.
- **No internet** → no SMS or call. Keep a physical way to call for help.
- **IP/Wi-Fi location is approximate**, sometimes wrong by kilometres. The
  message labels it approximate; never describe it as an exact position.
- **Hospitals from a saved list** are only "nearby" if real coordinates were
  supplied and a real location fix exists. Otherwise they are skipped.

## Verification checklist (before real use)

- [ ] `eduvision sos --dry-run` shows the correct numbers **masked in review**,
       correct transport names (`log-only-sms+log-only`), no invented location.
- [ ] Twilio credentials are only in the environment / 0600 EnvironmentFile,
       never in the config file or repository.
- [ ] Hospital SMS tested in a supervised drill; confirm the recipient got the
       message and the spoken wording is true.
- [ ] Family call tested in a supervised drill with the second 4-press.
- [ ] Countdown cancel tested with a blind user; they can cancel reliably.
- [ ] Family contacts confirmed by phone before being added.
- [ ] Location smoke test: with network off, message says `location unknown`.
- [ ] Failure drill: gateway down → failure reported, app keeps running
       (covered by `tests/test_audit_hardening.py` with a failing transport).
- [ ] Full `docs/BLIND_USER_TEST_CHECKLIST.md` re-run after enabling SOS.

## Stage 2 (not built): Bluetooth phone backup

The requested "connect once, reconnect automatically, phone system emergency
backup" behavior needs a verified phone-side mechanism. Options that still need
your decision and proof of concept:

- Companion app using BLE with bond/reconnect (needs app + OS permissions).
- HFP / AT-command control from a Pi Bluetooth module (phone-dependent).

I will not scaffold a protocol I cannot verify. Give me the exact phone/OS and
pairing method, and I will design it with the same disabled-by-default safety.
