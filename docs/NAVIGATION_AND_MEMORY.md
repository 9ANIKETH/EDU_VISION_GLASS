# Waypoint navigation + local memory / RAG

Two local-first subsystems added together. Memory is **disabled by default**.
Waypoint listing/saving is available as a CLI tool, but active guidance
(`nav --go` / `nav --update`) is gated by `navigation.enabled: false` until you
verify a real location source. Both use only the Python standard library and
assume **no GPS pin, no map provider and no LLM vendor**.

## 1. Navigation — what it actually is

**It is bearing + distance guidance to saved waypoints. It is NOT street
turn-by-turn navigation.** There is no road graph, no street names, no traffic,
no one-way information, and no pedestrian routing. It cannot say "turn left at
the temple". It says, for example, "Head north-east, 140 metres to Home."

A blind user also needs to know which way they are facing. Without a compass /
IMU the device **cannot** know that, so the instruction is an absolute compass
bearing. Do not present it as "turn left/right" guidance.

Position comes from the same configured location provider as SOS
(`sos.location`). That provider is `unknown` by default. If you later configure
an IP/Wi-Fi endpoint or a GPS reader, guidance starts using it automatically —
no pin number is assumed here.

### Waypoints

Stored as JSON under `paths.data_dir/waypoints.json` (override with
`navigation.waypoints_file`). A waypoint is `name`, `latitude`, `longitude` and
an optional `note`.

### Commands and expected output

```bash
# List (empty at first)
eduvision nav --list
# -> []

# Save a place with coordinates you obtained yourself
eduvision nav --save Home --lat 20.0 --lon 77.0 --note "front door"
# -> VOICE: Saved Home.
#    "state": "saved"

eduvision nav --list
# -> [ { "name": "Home", "latitude": 20.0, ... } ]

# Try guidance with no location provider configured
eduvision nav --go Home
# -> VOICE: Current location is unknown. I cannot guide you yet.
#    "state": "location_unknown"   (no coordinates invented)

# Ask where the device thinks it is
eduvision nav --where
# -> VOICE: Current location is unknown...

# Remove
eduvision nav --remove Home
# -> VOICE: Removed Home.
```

Five presses? No change — SOS uses four presses. Navigation is CLI-driven in
this stage; the running `serve` loop does not yet auto-announce bearings.

## 2. Memory — what it stores

Local SQLite database at `paths.data_dir/memory.sqlite`. Nothing is written
unless **both** `memory.enabled` and the matching per-kind flag are true:

| Flag | What it records |
| --- | --- |
| `record_objects` | object names from object mode |
| `record_text` | OCR text plus detected language |
| `record_sos` | SOS state/detail, never the contacted phone numbers |
| `record_navigation` | reserved for future waypoint events |

`retain_days` (default 90) prunes old rows. `memory clear --yes` wipes the store.
There is no cloud sync and no telemetry. Full-text search uses SQLite FTS5 when
available, with a LIKE-based fallback on builds without it.

### RAG answers

`memory answer "..."` retrieves the top `memory.top_k` relevant events and
builds a **grounded** answer from their text. With no LLM endpoint it is a
template answer that quotes the stored text — no invented facts. If you supply a
generic `memory.llm.endpoint`, that endpoint is only asked to rephrase the same
retrieved context. No provider or API shape is hard-coded. LLM endpoints use the
same hardened HTTP rules as SOS: HTTPS by default, no redirects, no private
addresses unless `allow_private_endpoints: true`, and a 2 MB response cap.
LLM text is control-character-stripped and capped before it can be spoken.

### Commands and expected output

```bash
# Off by default: inspect safely
eduvision memory --stats
# -> { "enabled": false, "count": 0, ... }

# After enabling in config and setting one record flag:
eduvision memory --add-note "The medicines are in the blue box"
# -> VOICE: Saved to memory.

eduvision memory --answer "Where are the medicines?"
# -> VOICE: I found 1 relevant memories. text: The medicines are in the blue box
#    "mode": "template", "hits": [ ... ]

eduvision memory --search box
eduvision memory --recent 5
eduvision memory --export data/memory_export.json

# Destructive, needs explicit confirmation:
eduvision memory --clear --yes
```

## 3. What you must supply to go further

- **GPS hardware**: exact module model, its device path / UART details, and
  power budget. I will not guess a pin or a `/dev/tty*` path.
- **Street routing**: provider docs + key if you want real turn-by-turn. Current
  guidance is deliberately not turn-by-turn.
- **LLM for RAG**: provider docs, endpoint, auth header and response field if
  you want rephrased answers instead of grounded template answers.
- **Data retention policy**: how long the blind user is comfortable keeping OCR
  text and location history on the device.

## 4. Privacy and safety

- Memory can contain **text the camera read** and possibly approximate
  location. Get explicit consent before enabling it; export/clear on request.
- `--clear` without `--yes` is refused.
- The device is **not a white cane replacement**. Waypoint guidance is not a
  mobility aid and does not detect obstacles; the ToF sensor alone does that.
- IP/Wi-Fi location may be wrong by kilometres. The spoken wording says
  "approximate location" and never claims precision.
- Never rely on a single stored memory for medicine, money or emergency
  decisions — verify independently.
