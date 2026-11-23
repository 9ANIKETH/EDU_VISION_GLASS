<p align="center">
  <img src="docs/assets/hero.png" alt="Eduvision Glass — wearable camera assistant" width="100%">
</p>

<h1 align="center">Eduvision Glass</h1>

<p align="center">
  A wearable camera assistant for blind and low-vision users.<br>
  Camera + ToF glasses, neckband compute, spoken feedback, and a safety-first SOS path.
</p>

<p align="center">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="Raspberry Pi 5 and Radxa Zero 3W" src="https://img.shields.io/badge/platform-Raspberry%20Pi%205%20%7C%20Radxa%20Zero%203W-c51a4a">
  <img alt="Prototype status" src="https://img.shields.io/badge/status-prototype%20%C2%B7%20hardware%20verification%20pending-orange">
  <img alt="BSD 2-Clause License" src="https://img.shields.io/badge/license-BSD--2--Clause-blue">
  <img alt="82 tests passing" src="https://img.shields.io/badge/tests-82%20passing-brightgreen">
</p>

> **Safety first — read this before building anything.**
> This project is **not a white cane replacement**. Obstacle alerts come **only**
> from the VL53L1X ToF sensor. Use only a **brand Li-Po pack with a protection
> circuit (PCM)**. See [docs/SAFETY.md](docs/SAFETY.md) and
> [docs/WIRING.md](docs/WIRING.md).

---

## What it does

Eduvision Glass gives a user hands-free, spoken information through a pair of
glasses and a small neckband computer:

- **Name objects** around the user with an on-device YOLO11n detector.
- **Read text** with OCR, detect the script/language, and optionally translate.
- **Describe a scene** with an online model when configured, plus an offline
  fallback.
- **Warn about obstacles** with the ToF sensor using beeps and optional
  vibration.
- **Guide to saved waypoints** using bearing and distance — not street-level
  turn-by-turn routing.
- **Remember local events** in opt-in SQLite memory with grounded retrieval.
- **Trigger SOS** with a deliberate button sequence, a spoken countdown, and a
  cancel window. SOS is disabled by default.

The design goal is honest hardware behaviour: no invented pins, no fabricated
sensor readings, and no claim that a gateway accepting a request means help has
arrived.

---

## Demo and media

The images below are **placeholders** so the README renders cleanly. Replace
them with real captures. Static GIF placeholders are already in
[`docs/assets/gifs/`](docs/assets/gifs/) — replace them with recorded demos.
See [`docs/assets/README.md`](docs/assets/README.md) for the full naming guide.

| Object mode | Text mode |
|:---:|:---:|
| [![Object mode](docs/assets/screenshots/object-mode.png)](docs/assets/screenshots/object-mode.png) | [![Text mode](docs/assets/screenshots/text-mode.png)](docs/assets/screenshots/text-mode.png) |
| 1 press → objects named | 2 presses → text read/translated |

| Describe mode | SOS flow |
|:---:|:---:|
| [![Describe mode](docs/assets/screenshots/describe-mode.png)](docs/assets/screenshots/describe-mode.png) | [![SOS flow](docs/assets/screenshots/sos-flow.png)](docs/assets/screenshots/sos-flow.png) |
| Long press → scene description | 4 presses → countdown/cancel, supervised only |

To use a GIF, replace the PNG path with the matching file, for example:

```markdown
![Object mode](docs/assets/gifs/object-mode.gif)
```

---

## Project status (honest)

| Area | Status |
| --- | --- |
| Configuration, logging, `doctor` CLI | Working |
| Pi 5 HAL (camera / GPIO / audio) | Implemented; **not hardware-verified here** |
| Radxa Zero 3W HAL | Scaffold; auto-selected; camera/GPIO/RKNN unverified |
| YOLO11n RKNN / NCNN / ONNX backends | Implemented; conversion not run here |
| OCR + language detection + translation + TTS tiers | Implemented; depends on installed packs |
| Button state machine (1/2/3/long/4 press) | Implemented and unit-tested |
| ToF thread + watchdog + obstacle beep/vibration | Implemented and unit-tested |
| Thermal throttle + battery state | Implemented and unit-tested |
| SOS with Twilio SMS/call adapter | Disabled by default; hospital SMS auto, family call needs a second confirmation |
| Waypoint navigation + local memory/RAG | Offline scaffold, off by default |
| systemd + setup scripts | Provided; not run on this machine |
| Real-world blind-user trial | **Not done** — complete the checklist before relying on the device |

**82 unit tests currently pass** without real hardware. That is not a safety
certification.

---

## Architecture

<p align="center">
  <img src="docs/assets/architecture.png" alt="Eduvision Glass architecture" width="900">
</p>

```text
Camera ──┐
ToF ─────┼──> HAL ──> perception ──> speech / feedback
Button ──┘              │
                        ├──> obstacle safety (beep + optional vibration)
                        ├──> SOS controller (countdown + cancel)
                        └──> opt-in local memory (SQLite)
```

- **One HAL, several backends:** Pi 5, Pi Zero, Radxa Zero 3W, and a simulator.
- **Perception is optional at runtime:** missing models or language packs
  degrade gracefully instead of pretending to work.
- **Safety is a separate path:** the ToF monitor has a watchdog; an invalid or
  stale reading is never reported as “clear”.
- **SOS is deliberately slow:** a countdown and a second deliberate confirmation
  for calls reduce accidental emergency traffic.

---

## Hardware

<p align="center">
  <img src="docs/assets/hardware-layout.png" alt="Hardware layout placeholder" width="900">
</p>

| Part | Intended choice | Verification status |
| --- | --- | --- |
| Glasses camera | IMX708 / Pi Camera 3 on a 15-pin extension | Cable/orientation must be checked |
| Distance sensor | VL53L1X over I2C (default address `0x29`) | Bus and address must be checked |
| Compute | Raspberry Pi 5 (primary), Radxa Zero 3W (fallback) | Pi 5 is the runnable target; Radxa HAL is a scaffold |
| Audio | Wired or bone-conduction earphone via 3.5 mm / USB | Device and volume must be checked |
| Mode input | Tactile button | Default pins are **assumptions** |
| Power button | Separate Pi 5 **J2** header switch | Firmware-handled; see [docs/POWER_BUTTON.md](docs/POWER_BUTTON.md) |
| Battery | 106090 ~5000 mAh Li-Po + PCM + IP5306/BQ25895 | Brand pack with PCM only |
| Feedback | Beep + optional vibration motor | Vibration needs a driver; never drive a motor directly from GPIO |

All pin numbers, I2C buses and device paths are configurable defaults, not
confirmed facts. Read [docs/WIRING.md](docs/WIRING.md) before powering real
hardware.

---

## Quick start

### Requirements

- Python **3.9+**
- Linux / Raspberry Pi OS for real hardware
- Windows, macOS or Linux for the simulator backend
- Optional feature packages: camera, OCR, translation, ONNX/RKNN/NCNN runtimes

### Install

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install -e .
```

### Run the tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Windows PowerShell:

```powershell
$env:PYTHONPATH='src'; python -m unittest discover -s tests -v
```

### Check the simulator

```bash
PYTHONPATH=src EDUVISION_BOARD_BACKEND=sim python -m edu_vision doctor
```

Windows PowerShell:

```powershell
$env:PYTHONPATH='src'; $env:EDUVISION_BOARD_BACKEND='sim'; python -m edu_vision doctor
```

Expected: detected backend `sim`, `Config problems: 0`, and a board/dependency
report. Missing optional dependencies are not fatal until that feature is used.

### Configure the environment

```bash
cp .env.example .env
chmod 600 .env
# edit only the EDUVISION_* values you need
eduvision --env-file .env doctor
```

The loader accepts only `EDUVISION_*` keys, never logs values, and lets
already-exported variables win by default. `.env` is gitignored. Full list:
[docs/ENVIRONMENT.md](docs/ENVIRONMENT.md).

Minimal simulator example:

```dotenv
EDUVISION_BOARD_BACKEND=sim
EDUVISION_OUTPUT_LANGUAGE=en
```

Never put API keys or phone numbers in JSON config. Twilio credentials stay in
the environment or a mode-`0600` file.

---

## CLI

| Command | What it does |
| --- | --- |
| `eduvision doctor --camera-test` | Show detected backend, dependencies and one test frame |
| `eduvision object` | Capture once and name detected objects |
| `eduvision text` | Capture once, OCR, detect language and answer |
| `eduvision describe` | Online scene description with offline fallback |
| `eduvision language --list` | List installed language packs |
| `eduvision serve` | Run the button-driven service loop (used by systemd) |
| `eduvision sos --dry-run` | Show the SOS plan; no network access, no call |
| `eduvision sos --confirm` | Trigger SOS (disabled until configured) |
| `eduvision sos --confirm --with-call` | Supervised test: SMS plus second call confirmation |
| `eduvision nav --list` | List saved waypoints |
| `eduvision memory --stats` | Inspect opt-in local memory |

Global options:

| Option | Purpose |
| --- | --- |
| `--config PATH` | JSON config override |
| `--env-file PATH` | Load a specific `.env` file |
| `--dotenv-override` | Let `.env` replace already-exported variables |
| `--no-dotenv` | Do not read any `.env` file |
| `--no-env` | Ignore `EDUVISION_*` config overrides |

---

## Button map

| Action | Mode |
| --- | --- |
| 1 press | Object naming |
| 2 presses | Read text |
| 3 presses | Cycle output language |
| Long press | Describe scene (online, with offline fallback) |
| 4 presses | SOS / confirm pending call (disabled by default; 5+ presses still select language mode) |

Every action gives spoken feedback. Debounce, multi-click window and long-press
timing are configurable in `config/default.json`. The physical power button is
**separate** from the mode button and uses the Pi 5 J2 header — see
[docs/POWER_BUTTON.md](docs/POWER_BUTTON.md).

**SOS is not a live emergency service until you configure it.** No phone number,
API key or credential is included. Hospital SMS is automatic; family calls need
a second deliberate 4-press. Read [docs/SOS.md](docs/SOS.md) before enabling it.

---

## Configuration

```text
config/default.json          All settings; pins/device paths are ASSUMED and overridable
config/example_user.json     Copy to /etc/eduvision/config.json on the board
.env.example                 Safe environment template; copy to .env
```

Priority, highest first:

1. Already-exported `EDUVISION_*` variables
2. `.env` values
3. JSON config override (`--config` or `EDUVISION_CONFIG`)
4. Built-in defaults in `config/default.json`

See [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) for precedence details and the
complete variable table.

---

## Project layout

```text
config/                     Default config + example user overrides
src/edu_vision/
  hal/                      Base + Pi 5 + Pi Zero + Radxa + simulator backends
  vision/                   YOLO11 detectors + raw-output decoder
  ocr/                      Tesseract CLI wrapper
  language/                 Packs, detection, translation, phrases, TTS tiers
  input/                    Button state machine
  cloud/                    Online describe with timeout + offline fallback
  safety/                   VL53L1X reader, watchdog, obstacle mapping
  power/                    Thermal monitor, honest battery state
  sos/                      Contacts, location, Twilio SMS/call, countdown, confirmation
  navigation/               Saved waypoints + bearing/distance guidance
  memory/                   Local SQLite event memory + grounded retrieval
  app.py, cli.py            Orchestration + commands
tools/                      Calibration, conversion, bench, OCR accuracy, TTS samples
scripts/                    Pi 5 / Radxa setup, systemd install
deploy/eduvision@.service   systemd template unit (instance = user name)
docs/                       Wiring, safety, SOS, conversion, testing, troubleshooting
docs/assets/                README hero, diagrams, screenshots and GIF slots
tests/                      82 hardware-free unit tests
```

---

## Board setup and deployment

- Raspberry Pi 5: `bash scripts/setup_pi5.sh`
- Radxa Zero 3W: `bash scripts/setup_radxa.sh` (scaffold — verify hardware first)
- systemd service: `sudo bash scripts/install_service.sh pi`

The unit reads optional secret files from `/opt/eduvision/.env` and
`/etc/eduvision/env`; install the service with either file at mode `0600`.

Then follow [docs/RKNN_CONVERSION.md](docs/RKNN_CONVERSION.md) on a PC to build
the model, and [docs/BLIND_USER_TEST_CHECKLIST.md](docs/BLIND_USER_TEST_CHECKLIST.md)
before any real-world trial.

---

## Testing and measurement

```bash
PYTHONPATH=src python tools/bench.py --frames 50 --out bench.csv
PYTHONPATH=src python tools/ocr_accuracy.py --images-dir data/ocr_tests --out ocr_report.csv
PYTHONPATH=src python tools/tts_samples.py --lang en --lang bn --out-dir data/tts_samples
```

`bench.py` reports inference-only latency/FPS plus RAM, temperature and battery
figures. The full pipeline (camera + postprocess + speech) is slower. Record
observed runtime; there is no fuel gauge, so battery percentage stays `unknown`
unless a validated readout format is configured.

---

## Roadmap and known limitations

- [x] Simulator backend, configuration, logging and `doctor`
- [x] YOLO post-processing, OCR, language detection, translation, TTS tiers
- [x] Button state machine, ToF watchdog, thermal and battery honesty
- [x] SOS scaffold with countdown, cancel, Twilio SMS/call adapter
- [x] Waypoint navigation and opt-in local memory/RAG
- [ ] Verify Pi 5 camera, GPIO, I2C, audio and J2 power button on real hardware
- [ ] Verify Radxa Zero 3W HAL, camera, GPIO lines and RKNN runtime
- [ ] Run a supervised Twilio SMS/call drill with consenting recipients
- [ ] Complete a blind-user field trial with a sighted assistant present
- [ ] Add a verified GPS module and a street-routing provider if required

Not included or assumed: emergency numbers, GPS pins, map endpoints, LLM
provider details, Bluetooth phone-backup protocol, or battery fuel-gauge format.

---

## Documentation

| Document | What it covers |
| --- | --- |
| [docs/SAFETY.md](docs/SAFETY.md) | Safety rules and limitations |
| [docs/WIRING.md](docs/WIRING.md) | Text wiring diagram and assumption register |
| [docs/POWER_BUTTON.md](docs/POWER_BUTTON.md) | Pi 5 J2 power-button behaviour |
| [docs/SOS.md](docs/SOS.md) | SOS flow, Twilio setup, consent and drills |
| [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) | `.env`, precedence and systemd secrets |
| [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) | Optional packages and system tools |
| [docs/RKNN_CONVERSION.md](docs/RKNN_CONVERSION.md) | Model conversion workflow |
| [docs/FINETUNING.md](docs/FINETUNING.md) | Fine-tuning notes |
| [docs/NAVIGATION_AND_MEMORY.md](docs/NAVIGATION_AND_MEMORY.md) | Waypoints and grounded local memory |
| [docs/BLIND_USER_TEST_CHECKLIST.md](docs/BLIND_USER_TEST_CHECKLIST.md) | Mandatory field-test checklist |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common failures and fixes |
| [docs/assets/README.md](docs/assets/README.md) | README media/GIF slots |

---

## Contributing

Before opening a pull request:

1. Run `PYTHONPATH=src python -m unittest discover -s tests`.
2. Keep hardware claims honest: mark assumed pins and unverified paths clearly.
3. Never commit real phone numbers, API keys, tokens, addresses or private media.
4. Update the relevant document when behaviour or config changes.

---

## License

BSD 2-Clause License. Copyright (c) 2026, ANIKETH DEY. See [LICENSE](LICENSE).

---

> **Not a white cane replacement. Obstacle warning from the sensor only.**
> A gateway accepting an SOS request is **not** proof that a call connected or
> that help has arrived. IP/Wi-Fi location is approximate and can be wrong by
> kilometres.
