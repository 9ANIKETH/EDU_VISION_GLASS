# Text wiring diagram (assumptions clearly marked)

**Nothing here is a confirmed pinout.** The user delegated wiring choice, and
no board schematic was supplied. All numbers below are configurable defaults in
`config/default.json`. Verify with a multimeter and your board's pinout BEFORE
connecting the battery or powering the board.

```
        GLASSES SIDE                       NECKBAND SIDE
  +----------------------+            +----------------------------+
  | IMX708 (Pi Cam 3)    |  15-pin    | Pi 5 / Radxa Zero 3W       |
  | camera module        |============| CSI connector (verify cable)|
  +----------------------+  ribbon    |                            |
                                      | VL53L1X ToF breakout       |
  +----------------------+            |   VIN  -> 3V3 (NOT 5V)*     |
  | VL53L1X ToF          |------------|   GND  -> GND               |
  | (on glasses frame)   |  I2C 4wire |   SDA  -> I2C SDA (bus ?)   |
  +----------------------+            |   SCL  -> I2C SCL (bus ?)   |
                                      |   XSHUT/GPIO1 -> optional   |
                                      |   (leave unconnected if not |
                                      |    used by your breakout)   |
  +----------------------+            |                            |
  | Tactile button       |------------| GPIO (ASSUMED BCM 17)      |
  | one side to GND      |            | other side -> GPIO,        |
  |                      |            | internal pull-up enabled   |
  +----------------------+            | (button_active_low=true)   |
                                      |                            |
  +----------------------+            |                            |
  | Bone-conduction /    |  3.5mm /   | USB sound card or onboard   |
  | wired earphone       |  solder    | audio -> aplay device       |
  +----------------------+            |                            |
  +----------------------+            |                            |
  | Microphone (optional)|------------| USB mic / Pi audio HAT      |
  +----------------------+            |                            |
  +----------------------+            |                            |
  | Vibration motor      |-- transistor< GPIO (ASSUMED BCM 27)     |
  | (optional, NOT direct|  + diode   | vibration_enabled=false by  |
  |  from GPIO!)         |            | default - wire driver first |
  +----------------------+            +----------------------------+
                                                |
  +----------------------+            +----------------------------+
  | 106090 Li-Po 5000mAh |------------| IP5306 / BQ25895 module    |
  | + PCM (brand only)   |            | -> 5V boost -> board 5V/GND|
  +----------------------+            +----------------------------+
```

\* Check your VL53L1X breakout: many are 3.3 V tolerant on I2C but some have a
5 V regulator. Connecting VIN to the wrong rail can destroy the sensor or the
board. Verify from the breakout's datasheet.

## Separate power button (Pi 5)

Confirmed decision: the physical on/off button is **separate** from the mode
button, and the IP5306 boost module stays on. The button goes to the Pi 5 **J2**
header (2 pads, near the RTC battery connector), **not** to a GPIO pin:

```
  J2 pad 1 o----+             +----o J2 pad 2
                |             |
                +---[ NO ]----+   momentary tactile switch
```

A brief press gives a clean shutdown; a second press boots the board again
while power remains connected. No GPIO number is assumed, so there is nothing
to configure. Full details, official-doc source and test steps:
[docs/POWER_BUTTON.md](POWER_BUTTON.md).

## Assumption register (must be verified or overridden)

| Item | Config key | Default | Status |
| --- | --- | --- | --- |
| Button pin | `gpio.button_pin` | 17 | ASSUMED |
| Button active low | `gpio.button_active_low` | true | ASSUMED wiring style |
| Vibration pin | `gpio.vibration_pin` | 27 | ASSUMED |
| Vibration driver | `gpio.vibration_enabled` | false | Disabled until driver wired |
| I2C bus | `i2c.bus` | 1 | ASSUMED (common on Pi) |
| ToF address | `i2c.tof_address` | 0x29 | Common default; verify with `i2cdetect` |
| Camera device | `camera.device` | /dev/video0 | ASSUMED (V4L2 fallback) |
| Radxa GPIO chip | `gpio.radxa_chip` | null | UNSET — you must fill this |
| Radxa button line | `gpio.radxa_button_line` | null | UNSET — you must fill this |
| Radxa I2C bus | `i2c.bus` | 1 | ASSUMED (active default), NOT verified for Radxa |

If a value is `null`, the corresponding hardware feature is disabled rather
than guessed. `eduvision doctor` reports which HAL is actually active.
