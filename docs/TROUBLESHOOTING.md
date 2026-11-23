# Troubleshooting

Start with:

```bash
eduvision doctor --camera-test
```

It prints the detected backend, config problems, missing dependencies and one
camera frame. `MISSING` for an optional dependency is fine until that feature is used.

## Camera

- **No frame from `doctor --camera-test`**
  - Pi 5: enable the camera in `raspi-config`, verify with `libcamera-hello`.
  - Check the 15-pin ribbon orientation and seating.
  - Try `camera.backend = "v4l2"` and confirm `/dev/video0` exists.
  - On Radxa, set `camera.device` to the path shown by `v4l2-ctl --list-devices`.
- **Frame is BGR instead of RGB** — camera backends return BGR for OpenCV; the
  detector converts to RGB. Do not add a second conversion.

## VL53L1X / ToF

- **`doctor` shows no ToF** — check `i2cdetect -y <bus>` for 0x29. Set `i2c.bus`
  from `i2cdetect -l`. Verify VIN is 3.3 V if your breakout requires it.
- **Frequent watchdog message** — the sensor is returning rejected reads; check
  wiring, lighting (sunlight can saturate ToF), and increase `watchdog_timeout_s`.
- **Beeps but no alerts** — `audio.play_command` may be missing. Check `aplay -l`.

## GPIO / button

- **Button does nothing** — `gpio.button_pin` is an ASSUMPTION (17). Confirm your
  wiring and set the real BCM pin. On Radxa you must set `radxa_chip` and
  `radxa_button_line` from the pinout; they are `null` by default.
- **Button always "pressed"** — flip `gpio.button_active_low`.
- **Double clicks register as single** — reduce `button_multi_click_window_ms`
  or `button_debounce_ms`. State-machine tests cover all four gestures.

## Audio / TTS

- **No speech** — check `aplay`, then `espeak-ng -v en -w /tmp/t.wav "test"`.
  TTS tiers run Piper -> MMS -> eSpeak; install at least one.
- **Piper silent** — set `language.piper.voice` or place a voice in `data_dir`.
- **MMS tries to download** — `local_files_only` defaults to `true`. Pre-stage
  the model, or explicitly set it to `false` for a deliberate one-time download.
- **Wrong language voice** — check `language.output_language` and `voices` maps.

## OCR / language

- **`tesseract --list-langs` empty** — install `tesseract-ocr-eng`,
  `tesseract-ocr-ben`, `tesseract-ocr-hin` etc. `language --list` enumerates
  what is actually installed.
- **Bangla/Hindi misdetected as English** — Lingua needs Python >= 3.12 for the
  v2 API; on older Python the script heuristic is used. For short Latin-script
  text the heuristic returns `en`. Add a user language with 3 presses if needed.
- **Translation missing** — Argos packages are not auto-installed
  (`install_packages_at_runtime: false`). Install the language pair yourself.

## Model / inference

- **`detector.name = none`** — no model files at configured paths. Follow
  `docs/RKNN_CONVERSION.md`. `doctor` lists which paths are present.
- **YOLO11 export fails** — re-run the converter with `--fallback-yolov8`.
  YOLOv8n is documented in RKNN Model Zoo and keeps the same 80-class order.
- **RKNN import fails** — RKNN Runtime Lite2 must be installed on the board from
  vendor docs; RKNN-Toolkit2 is PC-only. Verify with the import line in
  `scripts/setup_radxa.sh`.
- **NCNN model unavailable** — it requires explicit `ncnn_input` and `ncnn_outputs`
  from the `.param` file. Do not guess blob names. An explicit `backend: "ncnn"`
  fails on first object-mode use; with `backend: "auto"` it is skipped.
- **Wrong labels** — RKNN/NCNN need the Rockchip-optimised ONNX (postprocess/DFL
  removed). Stock Ultralytics ONNX must use `inference.backend = "onnxruntime"`
  and the `onnx` extra (`pip install -e '.[onnx]'`). If your export uses a
  different class order, set `inference.class_names` to that exact list.
- **Endpoint rejected as unsafe** — HTTPS is required except for loopback;
  private/link-local addresses need an explicit `allow_private_endpoints: true`,
  and plain HTTP needs `allow_insecure_http: true`. Redirects are not followed.
  Check `eduvision doctor` for the exact problem string.

## Power / thermal

- **"Battery level is unknown"** — expected with no fuel gauge. Set a real gauge
  and `readout_kind: "percent"` only after validating its output. See `SAFETY.md`.
- **AI keeps throttling** — improve airflow/heatsink, or raise `throttle_c` only
  after measuring safe temperatures. Do not disable the check in the field.
- **Service restarts repeatedly** — check `journalctl -u eduvision@<user> -f`.
  The unit now allows at most 5 starts in 300 s and does not restart a SIGKILL
  (`137`) that happened during shutdown.

## SOS

- **`SOS is disabled`** — expected default. Set `sos.enabled: true` only after
  supplying real contacts and a gateway; `doctor` then reports any missing config.
- **`No calling service is configured`** — `sos.transport.endpoint` is empty.
  No call was placed. Get the exact gateway docs from your provider.
- **`location unknown`** — no geolocation endpoint configured, or the lookup
  failed. The system deliberately refuses to invent coordinates.
- **4 presses do nothing SOS-related** — check `sos.enabled`, then
  `eduvision sos --dry-run`. Five or more presses still map to language mode.
- **Gateway accepted but nobody answered** — the spoken message says this is
  unconfirmed. Do not treat SOS as a guaranteed emergency service.

## Navigation and memory

- **`nav --go` says location unknown** — no location provider configured. Set up
  the same `sos.location` endpoint used by SOS, or supply a real GPS reader.
  Nothing is invented. See `docs/NAVIGATION_AND_MEMORY.md`.
- **Direction sounds wrong** — guidance is an absolute compass bearing. Without
  a compass/IMU the device does not know which way the user is facing; it is not
  "turn left/right" navigation.
- **`memory --stats` shows `enabled: false`** — expected. Enable `memory.enabled`
  and the specific `record_*` flag you consent to.
- **Search finds nothing** — check the stored wording with `memory --recent 5`.
  FTS5 is optional; builds without it fall back to substring matching.
- **`--clear` refused** — `--yes` is required by design.

## Service

```bash
sudo systemctl status eduvision@pi.service
sudo journalctl -u eduvision@pi.service -f
sudo systemctl restart eduvision@pi.service
```

The unit uses journald (no unbounded `append:` files), so read logs with
`journalctl` only. The application also writes a rotating `eduvision.log` inside
`logging.dir` when that directory is writable by the service user.
