# Physical power button (Pi 5, J2 header)

## Confirmed decisions

| Item | Decision |
| --- | --- |
| Board | Raspberry Pi 5 (current runnable target) |
| Charger/boost module | IP5306 module (present on the power path) |
| Button | **Separate** from the 1/2/3/long mode button |
| `Off` meaning | Graceful OS shutdown + press-again-to-wake |
| Full battery cut | **Not** selected in this pass |

## What the official docs actually say

Source fetched and read:
`raspberrypi/documentation` →
`documentation/asciidoc/computers/raspberry-pi/power-button.adoc`
(rendered at <https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-button>).

Verified statements:

- Pi 5 has a power-button section; J2 is a 2-pin jumper between the RTC battery
  connector and the board edge.
- Adding a **Normally Open (NO) momentary switch** across the two J2 pads gives
  the same behaviour as the on-board power button.
- Plugging in power for the first time boots automatically (no button press).
- On Raspberry Pi OS **Lite** (no desktop), a **single brief press** initiates a
  clean shutdown. (With the desktop, one press opens a dialog; two quick presses
  shut down.)
- If the board is turned off **but still connected to power**, pressing the
  button restarts it.
- Press and **hold** forces a hard shutdown.

**Important:** this is a *graceful shutdown / wake* signal. It does **not** open
the battery circuit. The board keeps drawing a small standby current while
halted. The IP5306 boost output stays on because we are not using its KEY pin in
this design.

## Wiring (no GPIO pin numbers)

```
  Pi 5 J2 header (2 pads, near RTC battery + board edge)
     pad 1 o----+             +----o pad 2
                |             |
                +---[ NO ]----+
                    momentary
                    tactile switch
                    (press = close)

  Mode button (separate!) -> GPIO BCM 17 (ASSUMED, config-overridable)
                             See docs/WIRING.md
```

- No polarity: a switch is just a switch.
- Do **not** connect this button to GPIO 17. GPIO 17 is the mode button and is
  polled by the app; the J2 button is handled by Pi 5 firmware/power management.
- Keep the two wires short and strain-relieved. Confirm the J2 pads on your
  actual board before soldering — I cannot see your board.

## What must be true on the board

- The service is enabled so boot → app starts by itself:
  `sudo systemctl enable eduvision@pi.service` (done by `scripts/install_service.sh`).
- Firmware is reasonably current. Check with `sudo rpi-eeprom-update`. This repo
  was not tested on hardware, so I will not claim a specific minimum EEPROM
  version. If J2 does nothing, update the EEPROM using the official Raspberry Pi
  instructions for your OS release, then retry.

## Exact run / expected output

On the Pi, after wiring and with the service installed:

```bash
sudo systemctl status eduvision@pi.service --no-pager
```

Expect `Active: active (running)` and the unit path
`/etc/systemd/system/eduvision@.service`.

```bash
bash scripts/check_power_button.sh
```

Expect a report containing:
- detected board containing `Raspberry Pi 5`,
- `rpi-eeprom-update` output (or `not installed`),
- the current service state,
- the last 5 service log lines.

Now the physical test:

1. Briefly press the **J2** button.
   - In `sudo journalctl -u eduvision@pi.service -n 20` you should see
     `Shutdown signal 15 received`, then `Eduvision Glass stopped`.
   - The service becomes `inactive` as the OS halts. Speakers go silent.
2. Wait until the board is fully down (activity LED stops / several seconds).
3. Press the **J2** button again.
   - The board boots; systemd starts `eduvision@pi.service` automatically.
   - `sudo systemctl status eduvision@pi.service --no-pager` shows
     `Active: active (running)` again.
   - The wearable speaks the configured `starting` phrase (if a TTS tier works).
4. Press the **mode** button once. That must still be object mode — this proves
   the two buttons are independent.

## Limitations / uncertainty

- I did **not** run this on hardware. J2 behaviour is taken from the official
  doc quoted above; your EEPROM/OS version may differ.
- IP5306 modules differ: some expose a KEY/ON pad, some do not, and some shut the
  boost output off at very light load. We are not using KEY here, so the boost
  stays on and standby current continues. If you later want a true zero-drain
  power cut, tell me the exact module/pinout and we can design it — I will not
  guess the KEY pin.
- A long press on J2 is a **hard** shutdown. Do not use it as the normal off
  gesture; it can skip the graceful app cleanup.
- Safety unchanged: brand Li-Po with protection circuit only; charge on a
  non-flammable surface, never unattended.
