# Safety rules (non-negotiable)

1. **Not a white cane replacement.** This device is an aid for object naming,
   text reading and optional sensor-based proximity alerts. It must never be
   presented or used as a mobility aid or a substitute for a cane or guide dog.
2. **Obstacle warnings come from the ToF sensor only.** OCR/model output is
   never used to claim an obstacle is clear. If the VL53L1X stops responding,
   the watchdog announces: *"Distance sensor is not responding. Do not rely on
   obstacle alerts."*
3. **Brand Li-Po with a protection circuit only.** Use a reputable 106090-sized
   pack with an attached PCM. Do not use bare cells, damaged/swollen packs, or
   a charger/boost module without over-charge, over-discharge and short-circuit
   protection.
4. **Charge in a fire-safe area**, on a non-flammable surface, never unattended
   overnight, and never on a bed or soft furniture. Stop using the pack if it
   becomes warm during normal (not charging) use, smells unusual, or is swollen.
5. **No real battery percentage is claimed unless a fuel gauge is connected.**
   Default config has `readout_available: false`. The time-based estimate is
   labelled as an estimate and is only for logging. Voltage readouts are
   ignored until a discharge curve is supplied — a single voltage is not a
   state-of-charge measurement.
6. **Thermal and power limits are advisory.** Above `throttle_c` the AI model
   is not run. The spoken warning is a prompt to stop and cool down, not a
   guarantee of safe operation.
7. **Online describe is not private or guaranteed.** Frames are sent to the
   endpoint you configure. Assume the service operator can see them. Requests
   time out and fall back offline.
8. **Do not rely on TTS for critical alerts.** If audio fails, the device may
   not speak. Beeps and vibration are separate channels; test all of them.

## Flag: battery safety concern

Your described power path (Li-Po + IP5306/BQ25895 charge/boost) has **no verified
fuel gauge**. That means:
- Software cannot detect an over-discharge condition.
- The PCM on the pack is the primary protection; do not remove or bypass it.
- Add a real coulomb counter (and set `readout_kind: "percent"` only after
  validating its output) if you need dependable low-battery warnings.

Until then, treat runtime as unknown and recharge on a fixed schedule you have
validated by observation.
