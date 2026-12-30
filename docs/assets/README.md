# README media assets

This folder is the single home for README banners, diagrams, 3D hardware
turntables, animated concept GIFs, and key-frame screenshots.

> **Honesty rule:** All video-derived GIFs and 3D renders are **concept visuals**,
> not evidence of verified physical hardware behaviour. Keep the
> “not a white-cane replacement” notice and mark assumed pins clearly.

## Static graphics

| File | Size | Use |
| --- | --- | --- |
| `hero.png` | 1600 × 900 | Top-of-README hero banner (concept render) |
| `hardware-layout.png` | 1600 × 900 | 5-subsystem breakdown vs prototype spec |
| `architecture.png` | 1600 × 900 | System, HAL, safety, SOS & output data-flow diagram |
| `screenshots/object-mode.png` | 1280 × 720 | Mode 1 concept key frame |
| `screenshots/text-mode.png` | 1280 × 720 | Mode 2 signage/OCR concept key frame |
| `screenshots/describe-mode.png` | 1280 × 720 | Long-press crosswalk concept key frame |
| `screenshots/sos-flow.png` | 1280 × 720 | 4-press SOS concept key frame (off by default) |

## Animated GIFs (`gifs/`) & Short MP4 Clips (`clips/`)

### Real Prototype Bench Clips (MP4 with audio → GIF)

| GIF | MP4 Clip (with audio) | Source | Shows |
| --- | --- | --- | --- |
| `gifs/proto-hw-camera.gif` | `clips/proto-hw-camera.mp4` | `hard-ware-explain.MOV` | Real IMX708 camera, CSI ribbon & frame |
| `gifs/proto-hw-usb-audio.gif` | `clips/proto-hw-usb-audio.mp4` | `hard-ware-explain.MOV` | USB audio jack adapter & mic wired to Pi |
| `gifs/proto-hw-bench.gif` | `clips/proto-hw-bench.mp4` | `hard-ware-explain.MOV` | Desk bench setup & CLI mode menu |
| `gifs/proto-live-code.gif` | `clips/proto-live-code.mp4` | `prototype-explain.mp4` | Mounted rig over guidance source code |
| `gifs/proto-live-detection.gif` | `clips/proto-live-detection.mp4` | `prototype-explain.mp4` | Live multi-object detection (`person`, `cell phone`, `bottle`) |
| `gifs/proto-guidance-walkthrough.gif` | `clips/proto-guidance-walkthrough.mp4` | `prototype-explain.mp4` | Left / center / right zones & hand-distance cues |

### 3D 360° Hardware Component Turntables (Blender 5.2 renders)

| File | Component | Status / Notes |
| --- | --- | --- |
| `gifs/hw-rpi5-360.gif` | Raspberry Pi 5 | Primary neckband compute · J2 power header |
| `gifs/hw-radxa-zero-3w-360.gif` | Radxa Zero 3W | Secondary scaffold · GPIO / I²C / RKNN unverified |
| `gifs/hw-imx708-360.gif` | IMX708 Camera (Pi Cam 3) | 15-pin CSI ribbon · 1280×720 target |
| `gifs/hw-vl53l1x-360.gif` | VL53L1X ToF Sensor | I²C bus `1`* · addr `0x29`* (**ASSUMED**) |
| `gifs/hw-battery-ip5306-360.gif` | 106090 Li-Po + PCM + IP5306 | Brand cell with PCM only · no fuel gauge yet |
| `gifs/hw-buttons-360.gif` | Mode Button + J2 Switch | `BCM 17`* tactile + separate NO power switch |
| `gifs/hw-audio-driver-360.gif` | Bone-Conduction / Wired Audio | 3.5 mm / USB · speech + beep channel |
| `gifs/hw-vibration-motor-360.gif` | Vibration Motor + Driver | Optional (`BCM 27`*, off) · NPN + 1N4148 diode |

### Video-Derived Concept & Mode GIFs

| File | Source | Shows |
| --- | --- | --- |
| `gifs/hardware-360.gif` | `Eduvison Glass_intro.mp4` | 3D concept orbital showcase (0°–360° loop) |
| `gifs/hw-compute-pcb.gif` | `Eduvison Glass_intro.mp4` (13.2–17.8 s) | Compute bay hatch, SBC, heatsink & flex ribbons |
| `gifs/hw-battery-pcm.gif` | `Eduvison Glass_intro.mp4` (24.1–28.7 s) | Li-Po battery pouch, PCM & USB-C bay |
| `gifs/hw-audio-module.gif` | `Eduvison Glass_intro.mp4` (32.15–34.7 s) | Acoustic / bone-conduction module snap-in |
| `gifs/hw-sensor-module.gif` | `Eduvison Glass_intro.mp4` (35.15–36.8 s) | Modular side sensor port insert |
| `gifs/hw-tactile-button.gif` | `Eduvison Glass_intro.mp4` (36.9–40.5 s) | Top tactile mode button press & pulse |
| `gifs/button-map.gif` | `Eduvison Glass_intro.mp4` + HUD | Animated 1/2/3/long/4-press control guide |
| `gifs/object-mode.gif` | `eduvison.mp4` (5.05–7.0 s, 15.05–16.3 s) | Object naming concept (excludes fictional `12.6m` overlay) |
| `gifs/text-mode.gif` | `eduvison.mp4` (58.1–61.95 s) | Lobby signage & caution-sign concept for OCR mode |
| `gifs/describe-mode.gif` | `eduvison.mp4` (26.2–34.3 s cuts) | Sidewalk, temple tap & crosswalk concept |
| `gifs/sos-countdown.gif` | `eduvison.mp4` (36.1–41.1 s cuts) | SOS concept (skips garbled `38.2–39.0 s` map; off by default) |

## Capture rules

- Keep GIFs compact (landscape 16:9, ideally ≤ 2 MB each, hero turntable ≤ 3.5 MB).
- Remove or blur faces, phone numbers, exact locations, API keys, and any
  garbled AI text before committing.
- Never record a live SOS call or real emergency number; use dry-run or
  simulator captures and keep the white-cane disclaimer visible.
- Label diagrams **assumed/verified** identically to `docs/WIRING.md`.
