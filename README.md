<p align="center">
  <img src="docs/assets/hero.png" alt="Eduvision Glass — wearable accessibility assistant" width="100%">
</p>

<h1 align="center">Eduvision Glass</h1>

<p align="center">
  A prototype wearable accessibility assistant for blind and low-vision users.<br>
  Camera, distance sensing, tactile controls and spoken feedback on compact hardware.
</p>

<p align="center">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="Raspberry Pi 5 and Radxa Zero 3W" src="https://img.shields.io/badge/Hardware-Raspberry%20Pi%205%20%7C%20Radxa%20Zero%203W-c51a4a">
  <img alt="Prototype — hardware verification pending" src="https://img.shields.io/badge/Status-Prototype%20%7C%20verification%20pending-orange">
  <img alt="82 hardware-free tests" src="https://img.shields.io/badge/Tests-82%20passing-brightgreen">
  <img alt="BSD 2-Clause License" src="https://img.shields.io/badge/License-BSD--2--Clause-blue">
</p>

> **Safety notice:** This prototype is **not a white-cane replacement** and is not safety-certified. Obstacle alerts rely on the VL53L1X sensor; they are not a guarantee of a clear path. Hardware integrations and field use require careful verification. Read [Safety](docs/SAFETY.md), [Wiring](docs/WIRING.md) and the [blind-user test checklist](docs/BLIND_USER_TEST_CHECKLIST.md) before any trial.

## Overview

Eduvision Glass is an experimental, hands-free assistant designed around a camera-equipped pair of glasses and a compact computer worn on a neckband. It aims to provide spoken information and simple feedback while keeping hardware status and limitations explicit.

### Features

- On-device object detection using YOLO-family models and supported inference backends.
- OCR, language detection, optional translation and speech output.
- Optional scene description with an offline fallback.
- VL53L1X time-of-flight obstacle alerts with a watchdog; optional vibration feedback.
- Saved-waypoint bearing and distance guidance (not street-level turn-by-turn navigation).
- Opt-in local SQLite memory with grounded retrieval.
- Deliberate SOS flow with a countdown and cancel window; disabled by default.
- Simulator backend, configuration tools, diagnostics and deployment scripts.

Features depend on optional packages, models, language packs, system tools and verified hardware. A component being implemented does not mean it has been validated on a physical device.

## Project status

| Area | Status |
| --- | --- |
| Python package, configuration, logging and `doctor` CLI | Implemented |
| Raspberry Pi 5 camera, GPIO and audio integration | Implemented; physical hardware verification pending |
| Radxa Zero 3W integration | Scaffold; camera, GPIO and RKNN paths require verification |
| Object detection, OCR, language and speech pipelines | Implemented; models, packs and runtimes are installation-dependent |
| ToF obstacle monitor, button state machine and watchdog | Implemented and unit-tested; sensor setup must be verified |
| SOS, navigation and local memory | Optional scaffolds; disabled or off by default |
| Automated tests | 82 hardware-free tests reported passing; not a safety certification |
| Supervised real-world user trial | Not completed |

## Supported hardware

- **Primary target:** Raspberry Pi 5
- **Secondary prototype target:** Radxa Zero 3W (integration scaffold; verify before use)
- **Sensors and peripherals:** camera, VL53L1X over I²C, tactile button, audio output and optional vibration motor

Pin numbers, buses, device paths and peripheral compatibility may vary. Treat configuration defaults as assumptions until checked against your board. Never connect a vibration motor directly to a GPIO pin. See [Wiring](docs/WIRING.md) and [Power button](docs/POWER_BUTTON.md).

## Python libraries and system dependencies

The core install is intentionally small. Optional extras are separated so users only install dependencies for the features they intend to try.

| Library / tool | Role | Install / notes |
| --- | --- | --- |
| NumPy | Core vision post-processing | Installed with the base package |
| Picamera2 | Raspberry Pi camera access | `pip install '.[pi5]'`; verify availability on your Raspberry Pi OS image |
| gpiozero | Raspberry Pi GPIO access | `pip install '.[pi5]'` |
| OpenCV (`opencv-python`) | Image processing and PC workflows | Included in `pi5` and `pc` extras |
| pytesseract + Tesseract OCR | OCR wrapper and OCR engine | `pip install '.[ocr]'`; install the Tesseract system executable separately |
| Argos Translate | Optional offline translation | `pip install '.[language]'`; language packs are installed separately |
| Lingua Language Detector | Optional language identification | `pip install '.[language]'`; check the selected version's Python compatibility |
| Ultralytics + ONNX Runtime | Optional model export/inference workflows | `pip install '.[onnx]'`; model files and runtime compatibility are separate concerns |
| pytest | Optional PC/test tooling | `pip install '.[pc]'`; the documented test command uses Python's `unittest` runner |
| eSpeak-NG / Piper | Optional speech engines, depending on configuration | System/CLI tools; not installed by the Python extras |
| RKNN / NCNN runtimes and VL53L1X driver | Optional board/model-specific integrations | Installation and APIs are platform/version-dependent; see [dependency notes](docs/DEPENDENCIES.md) |

Extras can be combined, for example `pip install '.[pi5,ocr,language]'`. On Raspberry Pi OS, camera and hardware packages may need to be installed using the distribution's supported method. See [Dependency notes](docs/DEPENDENCIES.md) for known compatibility caveats.

## Quick start

Requires Python **3.9 or newer**. For hardware, use a compatible Linux image; the simulator can be used on Windows, macOS or Linux.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .

# Run the hardware-free test suite
PYTHONPATH=src python -m unittest discover -s tests -v

# Check the simulator backend
PYTHONPATH=src EDUVISION_BOARD_BACKEND=sim python -m edu_vision doctor
```

The repository currently reports **82 passing unit tests**. Tests do not exercise physical sensors, camera hardware, emergency calling or real-world accessibility outcomes.

To install optional features, select the relevant extras, e.g.:

```bash
python -m pip install -e '.[ocr,language]'
```

## CLI examples

| Command | Purpose |
| --- | --- |
| `eduvision doctor --camera-test` | Report the selected backend, dependencies and optionally a camera frame |
| `eduvision object` | Capture once and name detected objects |
| `eduvision text` | Capture, run OCR and provide a spoken response |
| `eduvision describe` | Request a scene description with configured fallback behavior |
| `eduvision language --list` | List installed language packs |
| `eduvision serve` | Start the button-driven service loop |
| `eduvision sos --dry-run` | Preview the SOS plan without calling or sending a message |
| `eduvision nav --list` | List saved waypoints |
| `eduvision memory --stats` | Inspect opt-in local memory statistics |

SOS is disabled by default. A request accepted by a gateway is not proof that a call connected or that help arrived. Never test emergency features with real emergency numbers or without informed consent.

## Controls

| Input | Action |
| --- | --- |
| 1 press | Object naming |
| 2 presses | Read text |
| 3 presses | Cycle output language |
| Long press | Scene description |
| 4 presses | SOS flow / confirm a pending call (disabled by default) |

Button timing is configurable. The physical power switch is separate from the mode button.

## Repository structure

```text
config/                 Default configuration and user example
src/edu_vision/         Application package, HAL, vision, OCR, language and safety modules
tests/                  Hardware-free unit tests
tools/                  Bench, conversion, calibration and sample utilities
scripts/                Board setup and service installation
deploy/                 systemd service template
docs/                   Safety, wiring, setup, dependency and troubleshooting guides
```

## Documentation

- [Safety](docs/SAFETY.md) · [Wiring](docs/WIRING.md) · [Power button](docs/POWER_BUTTON.md)
- [Dependencies](docs/DEPENDENCIES.md) · [Environment configuration](docs/ENVIRONMENT.md) · [Troubleshooting](docs/TROUBLESHOOTING.md)
- [SOS setup and limitations](docs/SOS.md) · [Navigation and memory](docs/NAVIGATION_AND_MEMORY.md)
- [RKNN conversion](docs/RKNN_CONVERSION.md) · [Fine-tuning notes](docs/FINETUNING.md)
- [Blind-user test checklist](docs/BLIND_USER_TEST_CHECKLIST.md) · [Media asset guide](docs/assets/README.md)

## Roadmap

- [ ] Verify Raspberry Pi 5 camera, GPIO, I²C, audio and power-switch behavior on physical hardware.
- [ ] Verify Radxa Zero 3W hardware support and model runtime.
- [ ] Complete supervised testing of optional SOS integrations with consenting participants.
- [ ] Complete an accessibility field trial with a sighted assistant present.
- [ ] Validate supported models, language packs and measured performance on target hardware.

## Contributing

Before submitting a change, run `PYTHONPATH=src python -m unittest discover -s tests`. Keep hardware claims explicit, document assumptions, and never commit API keys, phone numbers, private locations or personal media.

## License

BSD 2-Clause License. Copyright (c) 2026, ANIKETH DEY. See [LICENSE](LICENSE).

## Suggested GitHub repository topics

`accessibility` · `assistive-technology` · `blind` · `computer-vision` · `raspberry-pi` · `radxa` · `python` · `object-detection` · `ocr` · `text-to-speech` · `embedded-linux` · `wearables`

> **Not a white-cane replacement.** Do not rely on this prototype for independent mobility, emergency response or safety-critical decisions. Hardware verification and supervised trials are still required.
