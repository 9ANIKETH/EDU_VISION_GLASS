# Real-world blind-user test checklist

**Do not skip this.** The code passing unit tests does not mean the product is
safe or useful. Run this with a sighted assistant present, in a controlled space
first, and stop immediately if any step feels unsafe.

## 0. Preconditions

- [ ] Li-Po pack is a **brand** pack **with PCM**. No bare/swollen/damaged cells.
- [ ] All wires are strain-relieved; nothing can short against the frame.
- [ ] Camera ribbon and ToF board are mechanically secure on the glasses.
- [ ] Audio output works at a comfortable volume: `eduvision doctor` + a WAV test.
- [ ] `eduvision doctor` reports the expected backend and no config problems.
- [ ] Battery is charged; charging happens on a non-flammable surface, unattended-free.

## 1. Bench / stationary tests (sighted assistant present)

- [ ] 1 press -> "Object mode" spoken, then objects named for a known object set.
- [ ] 2 presses -> "Text mode" spoken, a printed English sample is read back correctly.
- [ ] 2 presses with a Bangla/Hindi sample -> language auto-detected, answer in chosen output language.
- [ ] 3 presses -> language cycles and the new language is spoken.
- [ ] Long press -> "Describing scene", then online result or offline fallback within `timeout_s`.
- [ ] Disconnect network -> long press still speaks the offline fallback (no hang).
- [ ] Put a hand in front of ToF at 150 cm -> slower beeps; at 70 cm -> faster beeps.
- [ ] If vibration is fitted: verify it pulses with distance, not continuously.
- [ ] Cover/unplug the ToF sensor for > `watchdog_timeout_s` -> watchdog message spoken.
- [ ] Place a warm load / run bench until hot -> thermal warning and AI throttle trigger.
- [ ] Confirm idle after `idle_sleep_s` releases camera and model (check log).

## 2. Measurement runs

- [ ] `python3 tools/bench.py --frames 100 --out bench.csv` — record mean/p95 latency and temperature.
- [ ] `python3 tools/ocr_accuracy.py --images-dir data/ocr_tests --out ocr_report.csv`
      with at least 20 images per language (en/bn/hi), varied lighting and distance.
- [ ] `python3 tools/tts_samples.py --lang en --lang bn --lang hi` — a blind user rates intelligibility.
- [ ] Record a battery runtime log: start a full charge, run `serve`, note elapsed time
      until the device shuts down or warns. Remember: **no fuel gauge**, so this is
      an observed runtime, not a measured percentage.

## 3. Guided real-world trial (controlled area)

- [ ] User wears the glasses with the assistant nearby but not prompting.
- [ ] User finds 3 familiar objects unaided, then repeats with the device.
- [ ] User reads a familiar sign/label with and without text mode.
- [ ] User reports whether spoken feedback is understandable at walking noise levels.
- [ ] User reports whether beep rate changes are noticeable and non-alarming.
- [ ] User confirms they understood the "not a white cane" limitation.

## 4. Failure drills

- [ ] Simulate TTS failure (unplug speaker) — beeps/vibration still work if fitted.
- [ ] Simulate camera failure (`--camera-test` fails) — device speaks "could not see a frame".
- [ ] Sudden reboot/power loss — service restarts cleanly via systemd.
- [ ] Cover/unplug the VL53L1X (or break I2C) — watchdog message is spoken and no
      false "clear" is implied. The ToF monitor is a thread, not a separate process.
- [ ] Brief press of the **J2 power button** — journal shows `Shutdown signal 15 received`
      and `Eduvision Glass stopped`; OS shuts down cleanly (see docs/POWER_BUTTON.md).
- [ ] Press J2 again after halt — board boots, service returns to `active (running)`
      without anyone typing a command.
- [ ] Press the **mode** button after that reboot — object mode still responds,
      proving the power and mode buttons are independent.
- [ ] Four quick presses — SOS spoken feedback matches the configured state. With
      default config it must say "SOS is disabled" and make **no** call.
- [ ] During a supervised SOS countdown, press the mode button once — countdown is
      cancelled and no call is attempted (any non-QUAD action cancels).
- [ ] Five quick presses — still cycles language, proving 4-press SOS does not eat
      the existing gesture.
- [ ] If SOS is later enabled: the blind user can cancel within the spoken window
      and understands "gateway accepted" does **not** mean help is on the way.
- [ ] Navigation: user understands it gives absolute bearing + distance only,
      **not** turn-by-turn, and that it cannot detect obstacles.
- [ ] With no location provider, `nav --go Home` says location is unknown and
      invents no coordinates.
- [ ] Memory: user has given explicit consent for what is stored, and can export
      and clear it (`--clear --yes`).
- [ ] `memory --answer` with no LLM quotes stored text and invents no facts.

## 5. Sign-off

- [ ] All critical failures have documented mitigations in `docs/TROUBLESHOOTING.md`.
- [ ] User states in their own words what the device can and cannot do.
- [ ] Limitations printed on the case/quick card: not a cane, sensor-only alerts, no fuel gauge.

**Rule:** if any checklist item fails, fix it and re-run the full checklist. Do not
issue a device to a blind user based on a partial pass.
