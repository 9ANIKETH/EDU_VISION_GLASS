<p align="center">
  <img src="docs/assets/hero.png" alt="Eduvision Glass — wearable accessibility assistant (3D concept render)" width="100%">
</p>

<h1 align="center">Eduvision Glass</h1>

<p align="center">
  <strong>A prototype wearable accessibility assistant for blind and low-vision users.</strong><br>
  Camera + VL53L1X ToF glasses · Neckband compute · Spoken feedback · Safety-first SOS scaffold.
</p>

<p align="center">
  <a href="#quick-start"><img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white"></a>
  <a href="#3d-hardware-showcase"><img alt="Hardware: Raspberry Pi 5 | Radxa Zero 3W" src="https://img.shields.io/badge/Hardware-Raspberry%20Pi%205%20%7C%20Radxa%20Zero%203W-c51a4a"></a>
  <a href="#project-status"><img alt="Prototype — hardware verification pending" src="https://img.shields.io/badge/Status-Prototype%20%C2%B7%20verification%20pending-orange"></a>
  <a href="#testing-and-measurement"><img alt="82 unit tests" src="https://img.shields.io/badge/Tests-82%20hardware--free%20tests-brightgreen"></a>
  <a href="LICENSE"><img alt="BSD 2-Clause License" src="https://img.shields.io/badge/License-BSD--2--Clause-blue"></a>
</p>

<p align="center">
  <a href="#real-prototype-footage">Real Prototype</a> ·
  <a href="#3d-hardware-showcase">3D Hardware</a> ·
  <a href="#hardware-subsystems">Subsystems</a> ·
  <a href="#mode-previews">Mode Previews</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#cli-reference">CLI</a> ·
  <a href="#documentation">Docs</a>
</p>

> **Safety notice — read before building or testing anything.**
> This prototype is **not a white-cane replacement** and is **not safety-certified**.
> Obstacle alerts come **only** from the VL53L1X ToF sensor — never from vision models or OCR.
> Use only a **brand Li-Po battery with an attached protection circuit (PCM)**.
> The section immediately below shows **real bench prototype recordings**; the
> 3D turntables and scenario reels further down are **illustrative concept visuals**.
> Read [docs/SAFETY.md](docs/SAFETY.md), [docs/WIRING.md](docs/WIRING.md), and the
> [blind-user test checklist](docs/BLIND_USER_TEST_CHECKLIST.md) before any real-world trial.

---

## Overview

Eduvision Glass is an experimental, hands-free wearable assistant combining a
camera-equipped pair of glasses with compact neckband compute. It provides spoken
guidance and simple tactile feedback while keeping hardware status, pin
assumptions, and failure modes explicit.

- **On-device object naming** using YOLO11n across RKNN, NCNN, or ONNX backends.
- **Text reading (OCR)** via Tesseract CLI with script/language detection and optional offline translation.
- **Scene description** using an optional online endpoint with timeout and offline fallback.
- **ToF obstacle alerts** from a VL53L1X sensor over I²C with an independent watchdog (stale ≠ “clear”).
- **Saved-waypoint guidance** using absolute compass bearing and distance (not street-level turn-by-turn routing).
- **Opt-in local memory** stored in SQLite (FTS5 + LIKE fallback) for grounded retrieval — zero cloud upload.
- **Deliberate SOS scaffold** with a 5 s spoken countdown, cancel window, automatic hospital SMS, and second-confirmation family call — **disabled by default**.
- **Hardware-free simulator (`sim`)**, diagnostics (`eduvision doctor`), systemd unit, and board setup scripts.

Features depend on optional packages, models, language packs, system tools, and
verified hardware. Code being implemented does not mean it has been validated on
a physical device.

---

## Real Prototype Footage

Short clips cut from the real bench recordings (`hard-ware-explain.MOV` and
`prototype-explain.mp4`), first exported as compact H.264 `.mp4` files with
audio in [`docs/assets/clips/`](docs/assets/clips/) and converted to animated
`.gif` previews below. **Click any GIF to open its `.mp4` clip with spoken audio.**

### Hardware Walkthrough *(real bench rig)*

<table>
  <tr>
    <td width="33%" align="center" valign="top">
      <a href="docs/assets/clips/proto-hw-camera.mp4"><img src="docs/assets/gifs/proto-hw-camera.gif" alt="Real prototype IMX708 camera and frame" width="100%"></a><br>
      <strong>01 · IMX708 Camera &amp; Frame</strong><br>
      <sub>Pi Camera 3 + CSI ribbon + heatsinked SBC · <a href="docs/assets/clips/proto-hw-camera.mp4">MP4 (6.2 s)</a></sub>
    </td>
    <td width="33%" align="center" valign="top">
      <a href="docs/assets/clips/proto-hw-usb-audio.mp4"><img src="docs/assets/gifs/proto-hw-usb-audio.gif" alt="Real prototype USB audio adapter and mic" width="100%"></a><br>
      <strong>02 · USB Audio &amp; Mic Adapter</strong><br>
      <sub>USB audio jack adapter wired to Raspberry Pi · <a href="docs/assets/clips/proto-hw-usb-audio.mp4">MP4 (7.0 s)</a></sub>
    </td>
    <td width="33%" align="center" valign="top">
      <a href="docs/assets/clips/proto-hw-bench.mp4"><img src="docs/assets/gifs/proto-hw-bench.gif" alt="Real prototype desk bench and CLI menu" width="100%"></a><br>
      <strong>03 · Bench Setup &amp; CLI Menu</strong><br>
      <sub>Wired rig with Guidance / AI / OCR menu · <a href="docs/assets/clips/proto-hw-bench.mp4">MP4 (2.5 s)</a></sub>
    </td>
  </tr>
</table>

### Live Guidance & Detection Demo *(real bench rig)*

<table>
  <tr>
    <td width="33%" align="center" valign="top">
      <a href="docs/assets/clips/proto-live-code.mp4"><img src="docs/assets/gifs/proto-live-code.gif" alt="Mounted glasses rig and guidance source code" width="100%"></a><br>
      <strong>01 · Mounted Rig &amp; Code</strong><br>
      <sub>Glasses atop monitor running guidance code · <a href="docs/assets/clips/proto-live-code.mp4">MP4 (3.1 s)</a></sub>
    </td>
    <td width="33%" align="center" valign="top">
      <a href="docs/assets/clips/proto-live-detection.mp4"><img src="docs/assets/gifs/proto-live-detection.gif" alt="Live multi-object detection on prototype rig" width="100%"></a><br>
      <strong>02 · Multi-Object Detection</strong><br>
      <sub>Live bounding boxes: person, cell phone, bottle · <a href="docs/assets/clips/proto-live-detection.mp4">MP4 (4.6 s)</a></sub>
    </td>
    <td width="33%" align="center" valign="top">
      <a href="docs/assets/clips/proto-guidance-walkthrough.mp4"><img src="docs/assets/gifs/proto-guidance-walkthrough.gif" alt="Left center right guidance walkthrough" width="100%"></a><br>
      <strong>03 · Zone &amp; Guidance Demo</strong><br>
      <sub>Left / center / right cues &amp; hand-distance units · <a href="docs/assets/clips/proto-guidance-walkthrough.mp4">MP4 (8.2 s)</a></sub>
    </td>
  </tr>
</table>

> *Note:* The raw `hard-ware-explain.MOV` (`109 MB`) exceeds GitHub's 100 MB file
> limit and is kept local via `.gitignore`; only the compact `.mp4` clips and
> `.gif` previews are committed. Bench detection footage is **not** a safety or
> mobility trial — VL53L1X ToF verification and blind-user field testing remain
> pending.

---

## 3D Hardware Showcase

### Full Eyewear 360° Concept Orbit

<p align="center">
  <img src="docs/assets/gifs/hardware-360.gif" alt="Eduvision Glass 3D concept orbital showcase" width="760">
</p>

<p align="center">
  <sub><strong>Concept form-factor orbit</strong> (cut from <code>Eduvison Glass_intro.mp4</code>) — illustrates a miniaturized all-in-frame target design. The current runnable prototype splits compute and battery onto a neckband (see <a href="docs/WIRING.md">docs/WIRING.md</a>).</sub>
</p>

### All Prototype Hardware — 360° Rotating 3D Views

Every individual hardware module in the documented prototype build
([`docs/WIRING.md`](docs/WIRING.md) and [`docs/POWER_BUTTON.md`](docs/POWER_BUTTON.md))
rendered as a studio-lit 360° rotating 3D turntable:

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-rpi5-360.gif" alt="Raspberry Pi 5 360-degree 3D turntable" width="100%"><br>
      <strong>Raspberry Pi 5</strong><br>
      <sub>Primary runnable neckband compute · 40-pin GPIO · J2 PWR header</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-radxa-zero-3w-360.gif" alt="Radxa Zero 3W 360-degree 3D turntable" width="100%"><br>
      <strong>Radxa Zero 3W</strong><br>
      <sub>RK3566 secondary target (scaffold · GPIO / I²C / RKNN unverified)</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-imx708-360.gif" alt="IMX708 Pi Camera Module 3 360-degree 3D turntable" width="100%"><br>
      <strong>IMX708 Camera (Pi Camera 3)</strong><br>
      <sub>15-pin CSI extension ribbon · 1280×720 capture target</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-vl53l1x-360.gif" alt="VL53L1X ToF distance sensor 360-degree 3D turntable" width="100%"><br>
      <strong>VL53L1X ToF Distance Sensor</strong><br>
      <sub>I²C bus <code>1</code>* · addr <code>0x29</code>* · obstacle alerts only (watchdog guarded)</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-battery-ip5306-360.gif" alt="106090 Li-Po battery with PCM and IP5306 module 360-degree 3D turntable" width="100%"><br>
      <strong>106090 Li-Po + PCM + IP5306 Boost</strong><br>
      <sub>~5000 mAh brand cell with PCM only · no verified fuel gauge yet</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-buttons-360.gif" alt="Mode button and separate J2 power switch 360-degree 3D turntable" width="100%"><br>
      <strong>Tactile Mode Button + J2 Power Switch</strong><br>
      <sub>Mode input (<code>BCM 17</code>*) · separate NO switch on Pi 5 <strong>J2</strong></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-audio-driver-360.gif" alt="Bone-conduction audio driver 360-degree 3D turntable" width="100%"><br>
      <strong>Bone-Conduction / Wired Audio</strong><br>
      <sub>3.5 mm / USB · spoken TTS + independent obstacle beep channel</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-vibration-motor-360.gif" alt="Optional vibration motor and transistor driver 360-degree 3D turntable" width="100%"><br>
      <strong>Vibration Motor + Transistor Driver</strong><br>
      <sub>Optional (<code>BCM 27</code>*, off default) · NPN + 1N4148 diode required</sub>
    </td>
  </tr>
</table>

> **Honest note:** These 360° studio models are **illustrative 3D renders**
> (not manufacturer CAD files or photographs of verified wiring). Verify exact
> breakout pinouts, VL53L1X VIN tolerance (3.3 V vs 5 V), and cable orientation
> before powering real hardware. All `*` pin/bus defaults are **ASSUMED**.

---

## Hardware Subsystems

<p align="center">
  <img src="docs/assets/hardware-layout.png" alt="Modular hardware subsystems overview — concept renders vs prototype specification" width="100%">
</p>

Each animated clip below maps a concept subsystem reveal from
`Eduvison Glass_intro.mp4` directly to its real prototype component and
verification status.

<table>
  <tr>
    <td width="33%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-compute-pcb.gif" alt="Compute module concept bay" width="100%"><br>
      <strong>01 · Compute Bay</strong><br>
      <sub>Raspberry Pi 5 (primary) / Radxa Zero 3W (scaffold)<br>Neckband-mounted on current prototype</sub>
    </td>
    <td width="33%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-battery-pcm.gif" alt="Li-Po battery and PCM concept bay" width="100%"><br>
      <strong>02 · Power &amp; PCM</strong><br>
      <sub>106090 ~5000 mAh brand Li-Po + PCM<br>IP5306 / BQ25895 boost · no fuel gauge yet</sub>
    </td>
    <td width="33%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-audio-module.gif" alt="Acoustic output module concept reveal" width="100%"><br>
      <strong>03 · Acoustic Output</strong><br>
      <sub>Wired or bone-conduction earphone<br>3.5 mm / USB · separate beep alert channel</sub>
    </td>
  </tr>
  <tr>
    <td width="33%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-sensor-module.gif" alt="Modular sensor port concept reveal" width="100%"><br>
      <strong>04 · Sensor Module</strong><br>
      <sub>VL53L1X ToF over I²C (bus <code>1</code>*, addr <code>0x29</code>*)<br>Obstacle alerts only · watchdog guarded</sub>
    </td>
    <td width="33%" align="center" valign="top">
      <img src="docs/assets/gifs/hw-tactile-button.gif" alt="Top tactile mode button concept press" width="100%"><br>
      <strong>05 · Tactile Input</strong><br>
      <sub>Mode button (<code>BCM 17</code>*, active-low)<br>Separate Pi 5 <strong>J2</strong> switch handles power</sub>
    </td>
    <td width="33%" valign="top">
      <strong>Hardware Verification Register</strong><br><br>
      <sub>
        • <code>camera.device</code>: <code>/dev/video0</code> (<strong>ASSUMED</strong>)<br>
        • <code>gpio.button_pin</code>: <code>17</code> (<strong>ASSUMED</strong>)<br>
        • <code>gpio.vibration_pin</code>: <code>27</code> (<strong>ASSUMED</strong>, disabled)<br>
        • <code>i2c.bus</code>: <code>1</code> · <code>tof_address</code>: <code>0x29</code> (<strong>ASSUMED</strong>)<br>
        • <code>gpio.radxa_chip</code> / line: <code>null</code> (<strong>UNSET</strong>)<br><br>
        Never drive a vibration motor directly from GPIO — use a transistor + flyback diode. Verify all rails with a multimeter before powering on.
      </sub>
    </td>
  </tr>
</table>

<p align="center"><sub><code>*</code> Assumed defaults in <code>config/default.json</code> — override with verified board values before powering real hardware.</sub></p>

### Bill of Materials (Planned Prototype)

| Part | Intended choice | Verification status |
| --- | --- | --- |
| Glasses camera | IMX708 / Pi Camera 3 on 15-pin extension | Cable length & orientation must be verified |
| Distance sensor | VL53L1X over I²C (default `0x29`) | Verify breakout VIN tolerance (3.3 V vs 5 V) & bus |
| Compute | Raspberry Pi 5 (primary), Radxa Zero 3W (fallback) | Pi 5 is runnable target; Radxa HAL is a scaffold |
| Audio | Wired or bone-conduction earphone (3.5 mm / USB) | Verify ALSA device and safe volume |
| Mode input | Momentary tactile button | Default `BCM 17` is an **assumption** |
| Power button | Separate Pi 5 **J2** header NO switch | Firmware-handled; see [docs/POWER_BUTTON.md](docs/POWER_BUTTON.md) |
| Battery | 106090 ~5000 mAh Li-Po + PCM + IP5306 / BQ25895 | Brand pack with PCM only; charge attended |
| Haptics | Beep + optional vibration motor | Vibration needs transistor + diode; off by default |

---

## Controls & Button Map

<p align="center">
  <img src="docs/assets/gifs/button-map.gif" alt="Animated Eduvision Glass tactile button map" width="760">
</p>

| Input | Mode / Action | Notes |
| --- | --- | --- |
| **1 press** | Object naming | On-device YOLO11n detection |
| **2 presses** | Read text (OCR) | Tesseract + script detection + optional translation |
| **3 presses** | Cycle output language | `en` · `bn` · `hi` (5+ presses also map here) |
| **Long press** | Describe scene | Online endpoint with timeout + offline fallback |
| **4 presses** | SOS / confirm pending call | **Disabled by default**; 5 s cancel window |
| **J2 button** | Physical power off / wake | Separate Pi 5 header switch (graceful shutdown) |

Timing (debounce, multi-click window, long-press threshold) is configurable in
`config/default.json`. See [docs/POWER_BUTTON.md](docs/POWER_BUTTON.md) and
[docs/SOS.md](docs/SOS.md).

---

## Mode Previews

All clips below are **concept scenario previews** extracted from `eduvison.mp4`
(with fictional distance overlays and garbled frames excluded). They illustrate
intended workflows rather than recorded hardware benchmarks.

| Object Mode *(1 press)* | Text & Signage Mode *(2 presses)* |
| :---: | :---: |
| <img src="docs/assets/gifs/object-mode.gif" alt="Object naming concept preview" width="100%"> | <img src="docs/assets/gifs/text-mode.gif" alt="Public signage and OCR concept preview" width="100%"> |
| <sub>White-cane user + chair detection concept.<br>Real alerts rely on VL53L1X ToF + YOLO11n.</sub> | <sub>Indoor lobby signage &amp; hazard scene.<br>Actual OCR runs locally via Tesseract CLI.</sub> |

| Scene Description *(Long press)* | SOS Workflow *(4 presses · disabled by default)* |
| :---: | :---: |
| <img src="docs/assets/gifs/describe-mode.gif" alt="Outdoor crosswalk scene description concept preview" width="100%"> | <img src="docs/assets/gifs/sos-countdown.gif" alt="SOS workflow concept preview — disabled by default" width="100%"> |
| <sub>Outdoor crosswalk awareness concept.<br>Falls back offline when no endpoint/network is set.</sub> | <sub>Concept only — no real phone numbers or dispatch.<br>Gateway acceptance ≠ help has arrived.</sub> |

<details>
<summary><strong>Static key-frame screenshots &amp; video timestamp map</strong></summary>

#### Key-frame screenshots (`docs/assets/screenshots/`)

| Object | Text | Describe | SOS |
| :---: | :---: | :---: | :---: |
| [![Object frame](docs/assets/screenshots/object-mode.png)](docs/assets/screenshots/object-mode.png) | [![Text frame](docs/assets/screenshots/text-mode.png)](docs/assets/screenshots/text-mode.png) | [![Describe frame](docs/assets/screenshots/describe-mode.png)](docs/assets/screenshots/describe-mode.png) | [![SOS frame](docs/assets/screenshots/sos-flow.png)](docs/assets/screenshots/sos-flow.png) |

#### Source video analysis map

Both source videos are `1280×720`, `30 fps`, H.264 / AAC:

- **`video/Eduvison Glass_intro.mp4` (`40.83 s`, 5.19 MB)** — 3D hardware studio concept:
  - `00:00–00:04.9`: Front hero & 3/4 optical aperture orbit → `hero.png`, `hardware-360.gif`
  - `00:05.0–00:12.4`: Rear dual-temple sweep → `hardware-360.gif`
  - `00:12.5–00:18.0`: Compute PCB hatch, heatsink & flex ribbons → `hw-compute-pcb.gif`
  - `00:18.6–00:22.0`: Closing orbit pan back to front → `hardware-360.gif`
  - `00:23.1–00:28.8`: Battery pouch, PCM & USB-C bay → `hw-battery-pcm.gif`
  - `00:32.1–00:34.7`: Acoustic module snap-in & sound wave → `hw-audio-module.gif`
  - `00:35.1–00:36.7`: Modular side sensor port insert → `hw-sensor-module.gif`
  - `00:36.9–00:40.5`: Top tactile mode button press → `hw-tactile-button.gif`, `button-map.gif`
- **`video/eduvison.mp4` (`63.24 s`, 12.56 MB)** — Real-world concept scenarios:
  - `00:05.0–00:07.0` & `00:15.0–00:16.3`: Corridor chair detection with white cane → `object-mode.gif` *(cut before fictional `12.6m` overlay)*
  - `00:26.2–00:34.3`: Sidewalk, temple tap & crosswalk guidance → `describe-mode.gif`
  - `00:36.1–00:41.1`: Construction hazard, temple tap, family alert & console → `sos-countdown.gif` *(skips garbled `00:38.2–00:39.0` map)*
  - `00:46.0–00:54.0`: Low-light / nighttime awareness *(skipped garbled `00:52–00:53` phone UI)*
  - `00:58.1–01:02.0`: Public lobby directional signs & floor caution sign → `text-mode.gif`

</details>

---

## Architecture

<p align="center">
  <img src="docs/assets/architecture.png" alt="Eduvision Glass system architecture and safety paths" width="100%">
</p>

- **One HAL, multiple backends:** Pi 5, Pi Zero, Radxa Zero 3W, and a hardware-free simulator (`sim`).
- **Graceful degradation:** Missing models, language packs, or network endpoints fall back honestly instead of fabricating results.
- **Separate obstacle path:** The VL53L1X monitor thread includes a watchdog; an invalid or stale reading is **never** reported as “clear”.
- **Deliberate SOS gating:** Disabled by default. Requires 4 quick presses → 5 s spoken cancel countdown → automatic SMS (`sms_kinds: ["hospital"]`), while voice calls (`call_kinds: ["family", "emergency"]`) wait for a **second** deliberate 4-press.

---

## Project Status

| Area | Status |
| --- | --- |
| Python package, configuration, logging & `doctor` CLI | Implemented |
| Raspberry Pi 5 camera, GPIO & audio HAL | Implemented; **physical hardware verification pending** |
| Radxa Zero 3W HAL | Scaffold; camera, GPIO lines & RKNN paths unverified |
| YOLO11n RKNN / NCNN / ONNX backends | Implemented; conversion not verified on board here |
| OCR + language detection + translation + TTS tiers | Implemented; depends on installed packs & system tools |
| Button state machine (1/2/3/long/4 press) | Implemented and unit-tested |
| ToF obstacle monitor + watchdog + beep/vibration | Implemented and unit-tested; wiring unverified |
| Thermal throttle & honest battery state | Implemented and unit-tested (no fuel gauge yet) |
| SOS with Twilio SMS/call adapter | Disabled by default; dry-run & log-only safe |
| Waypoint navigation & local SQLite memory/RAG | Optional scaffolds; off by default |
| systemd unit & board setup scripts | Provided; not run on target hardware here |
| Supervised real-world blind-user trial | **Not completed** |

> **Automated tests are not a safety certification.** The repo includes **82 hardware-free unit tests**; real sensors, cameras, power rails, and emergency flows must still be verified physically.

---

## Python Libraries and System Dependencies

The base install stays minimal; optional extras isolate hardware and ML packages.

| Library / tool | Role | Install / notes |
| --- | --- | --- |
| `numpy` | Core vision post-processing | Installed with the base package |
| `picamera2`, `gpiozero` | Raspberry Pi camera & GPIO | `pip install '.[pi5]'`; verify OS image support |
| `opencv-python` | Image preprocessing & PC workflows | Included in `pi5` and `pc` extras |
| `pytesseract` + Tesseract | OCR wrapper & OCR engine | `pip install '.[ocr]'`; install `tesseract` binary separately |
| `argostranslate` | Offline translation | `pip install '.[language]'`; packs installed separately |
| `lingua-language-detector` | Language detection | `pip install '.[language]'` (heuristic fallback if absent) |
| `ultralytics`, `onnxruntime` | ONNX export / runtime | `pip install '.[onnx]'` |
| Piper / MMS-TTS / eSpeak-NG | Speech synthesis tiers | External CLI/model packs; not bundled in extras |
| RKNN / NCNN & VL53L1X driver | Board/sensor-specific runtimes | Platform/version-dependent; see [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) |

Extras can be combined, e.g. `python -m pip install -e '.[pi5,ocr,language]'`.

---

## Quick Start

Requires **Python 3.9+**. Real hardware requires a compatible Linux / Raspberry Pi OS image; the simulator runs on Windows, macOS, and Linux.

### Install & run tests

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e '.[pc]'

# Run the hardware-free unit tests
PYTHONPATH=src python -m unittest discover -s tests -v

# Check the simulator backend
PYTHONPATH=src EDUVISION_BOARD_BACKEND=sim python -m edu_vision doctor
```

Windows PowerShell:

```powershell
$env:PYTHONPATH='src'; python -m unittest discover -s tests -v
$env:PYTHONPATH='src'; $env:EDUVISION_BOARD_BACKEND='sim'; python -m edu_vision doctor
```

Expected: backend `sim`, `Config problems: 0`, and a dependency status report.

### Configure `.env`

```bash
cp .env.example .env
chmod 600 .env
eduvision --env-file .env doctor
```

Only `EDUVISION_*` keys are loaded, values are never logged, and already-exported
variables take precedence by default. Never store API keys or phone numbers in
JSON config. Full precedence table: [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md).

---

## CLI Reference

| Command | Purpose |
| --- | --- |
| `eduvision doctor --camera-test` | Show detected backend, dependencies, and optional test frame |
| `eduvision object` | Capture once and name detected objects |
| `eduvision text` | Capture, run OCR, detect script/language, and answer |
| `eduvision describe` | Online scene description with offline fallback |
| `eduvision language --list` | List installed language packs |
| `eduvision serve` | Run the button-driven service loop (used by systemd) |
| `eduvision sos --dry-run` | Print the SOS plan with no network access or call |
| `eduvision sos --confirm` | Trigger SOS (disabled until explicitly configured) |
| `eduvision nav --list` | List saved waypoints |
| `eduvision memory --stats` | Inspect opt-in local SQLite memory |

Global flags: `--config PATH`, `--env-file PATH`, `--dotenv-override`, `--no-dotenv`, `--no-env`.

---

## Testing and Measurement

```bash
PYTHONPATH=src python tools/bench.py --frames 50 --out bench.csv
PYTHONPATH=src python tools/ocr_accuracy.py --images-dir data/ocr_tests --out ocr_report.csv
PYTHONPATH=src python tools/tts_samples.py --lang en --lang bn --out-dir data/tts_samples
```

`bench.py` measures inference-only latency/FPS, RAM, temperature, and battery
log state. Full end-to-end latency is slower. Without a verified fuel gauge,
battery percentage remains `unknown`.

---

## Board Setup and Deployment

- **Raspberry Pi 5:** `bash scripts/setup_pi5.sh`
- **Radxa Zero 3W:** `bash scripts/setup_radxa.sh` *(scaffold — verify hardware first)*
- **systemd service:** `sudo bash scripts/install_service.sh pi` *(reads optional mode-`0600` `/opt/eduvision/.env` and `/etc/eduvision/env`)*

Convert YOLO11n models on a PC using [docs/RKNN_CONVERSION.md](docs/RKNN_CONVERSION.md).

---

## Repository Layout

```text
config/                 Default configuration & example user override
src/edu_vision/
  hal/                  Base + Pi 5 + Pi Zero + Radxa + simulator backends
  vision/               YOLO11 detectors + raw-output decoder
  ocr/                  Tesseract CLI wrapper
  language/             Packs, detection, translation, phrases & TTS tiers
  input/                Button state machine
  cloud/                Online describe with timeout + offline fallback
  safety/               VL53L1X reader, watchdog & obstacle mapping
  power/                Thermal monitor & honest battery state
  sos/                  Contacts, location, Twilio SMS/call, countdown & confirm
  navigation/           Saved waypoints + bearing/distance guidance
  memory/               Local SQLite event memory + grounded retrieval
  app.py, cli.py        Orchestration & CLI entry points
tools/                  Bench, conversion, calibration, OCR & TTS utilities
scripts/                Board setup, J2 check & systemd installer
deploy/                 eduvision@.service template
docs/                   Safety, wiring, SOS, conversion, testing & assets
  assets/               Hero, architecture, hardware board, screenshots, 6 MP4 clips & 25 GIFs
tests/                  82 hardware-free unit tests
```

---

## Roadmap

- [x] Simulator backend, config precedence, logging & `doctor` CLI
- [x] YOLO post-processing, OCR, language detection, translation & TTS tiers
- [x] Button state machine, ToF watchdog, thermal throttle & honest battery state
- [x] SOS scaffold with countdown, cancel & Twilio SMS/call adapter
- [x] Waypoint navigation & opt-in local SQLite memory/RAG
- [ ] Verify Pi 5 camera, GPIO, I²C, audio & J2 power switch on real hardware
- [ ] Verify Radxa Zero 3W HAL, GPIO lines & RKNN runtime
- [ ] Run a supervised Twilio SMS/call drill with consenting recipients
- [ ] Complete a blind-user field trial with a sighted assistant present
- [ ] Validate models, language packs & observed battery runtime on hardware

---

## Documentation

| Document | Coverage |
| --- | --- |
| [docs/SAFETY.md](docs/SAFETY.md) | Non-negotiable safety rules & battery concerns |
| [docs/WIRING.md](docs/WIRING.md) | Split wiring diagram & assumption register |
| [docs/POWER_BUTTON.md](docs/POWER_BUTTON.md) | Separate Pi 5 J2 power button behaviour |
| [docs/SOS.md](docs/SOS.md) | SOS flow, Twilio setup, consent & supervised drills |
| [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) | `.env`, precedence & systemd secrets |
| [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) | Optional packages, upstream API notes & caveats |
| [docs/RKNN_CONVERSION.md](docs/RKNN_CONVERSION.md) | YOLO11n → ONNX → RKNN conversion |
| [docs/FINETUNING.md](docs/FINETUNING.md) | Fine-tuning scaffold notes |
| [docs/NAVIGATION_AND_MEMORY.md](docs/NAVIGATION_AND_MEMORY.md) | Waypoints & grounded local SQLite memory |
| [docs/BLIND_USER_TEST_CHECKLIST.md](docs/BLIND_USER_TEST_CHECKLIST.md) | Mandatory field-test checklist |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common failures & fixes |
| [docs/assets/README.md](docs/assets/README.md) | Media asset inventory & capture rules |

---

## Contributing

1. Run `PYTHONPATH=src python -m unittest discover -s tests` (with the `pc` extra installed).
2. Keep hardware claims honest: mark assumed pins and unverified paths clearly.
3. Never commit real phone numbers, API keys, tokens, exact addresses, or private media.
4. Update the matching docs when behaviour, config, or assets change.

## License

BSD 2-Clause License. Copyright (c) 2026, ANIKETH DEY. See [LICENSE](LICENSE).

## Suggested GitHub Repository Topics

`accessibility` · `assistive-technology` · `blind` · `computer-vision` · `raspberry-pi` · `radxa` · `python` · `object-detection` · `ocr` · `text-to-speech` · `embedded-linux` · `wearables`

---

> **Not a white-cane replacement. Obstacle alerts from the VL53L1X sensor only.**
> A gateway accepting an SOS request is **not** proof that a call connected or
> that help arrived. IP/Wi-Fi location is approximate and can be off by kilometres.
