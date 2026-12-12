# servo_driver firmware: bring-up

**Status (2026-12-10): bring-up firmware, not the product firmware.** [PLAN.md](PLAN.md) describes the full firmware, and it is still
under review. This version checks the board's motion sensor, its receiver input and its power supplies from a USB console.
**It never drives the servo outputs. Both 5 V regulators stay off unless the `reg` command turns them on,** and `reg` refuses
without at least 6.0 V at the XT60, so it is safe with only USB connected.

| Part | State |
|---|---|
| USB console (CDC), picotool reset | Works |
| BMI270 motion sensor (U4) on SPI0 | Works: every check in `imu test` passes on the first board |
| S.BUS / i-BUS input on J3 (GPIO1), with auto-detect | Unit tests pass on the board. The loopback test (`rxtest`) is still to run |
| Battery voltage, VBUS, power-good | Read in `status`. Battery reading checked from 1 to 8.4 V (see [Power](#power-battery-sense-and-5-v-regulators)) |
| 5 V regulators (U5, U6) | Bench `reg` command with a 6.0 V battery guard. Both start and hold power-good with no load |
| Servo outputs, ESP32 link, storage | Not started (PLAN.md phases 2 to 9) |

## Build and load (Windows)

Uses rc_usb's setup: Pico SDK 2.3.1, CMake, Ninja and ARM GCC, all installed in `%USERPROFILE%\.pico-sdk` by VS Code's Raspberry Pi Pico
extension.

```
tools\build.ps1          # build\servo_driver.uf2
tools\build.ps1 -Load    # build, then load it with picotool. Works while this firmware runs, or in BOOTSEL
```

A board with no firmware starts in BOOTSEL and shows up as a drive named `RP2350`. Copy `build\servo_driver.uf2` onto it, or use
`-Load`. The `bootsel` command restarts the board in BOOTSEL.

## Console

The board appears as a USB serial port (VID 2E8A). Any terminal works; type `echo on` to see what you type, and `help` for the
command list. Each reply ends with `@ok` or `@error <reason>`. Test results are `@result <name> pass|fail <detail>` lines,
followed by `@summary`, the same format as rc_usb. `tools/servodrv.py` sends commands and prints the replies. It needs pyserial
(rc_usb's `.venv` has it):

```
python tools\servodrv.py status "imu test" rxtest
```

| Command | What it does |
|---|---|
| `status` | Uptime, chip ID, VBUS, battery voltage, power-good, chip temperature, IMU, receiver, generator |
| `imu` | IMU state, interrupt counts, temperature, latest sample and which axis points down |
| `imu id` | Read the chip ID directly (0x24) |
| `imu read` | Wait for the next sample and print it |
| `imu stream [s] [hz]` | CSV: `t_ms,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps`. Default 5 s at 20 Hz, up to 60 s and 200 Hz |
| `imu start` | Soft reset and load the configuration again |
| `imu test` | The automatic checks below. Keep the board still (about 3 s) |
| `rx` | Receiver auto-detect state and its counters, and the S.BUS pin level |
| `input [auto\|sbus\|ibus]` | Auto-detect (default) or one protocol only |
| `channels` | The last frame, in microseconds, with the S.BUS flags |
| `gen [off\|ibus\|sbus-inverted\|sbus] [failsafe]` | Test signal on J24 pin 3 (see below) |
| `rxtest` | Loopback test of all three receiver settings (needs the wire) |
| `probe` | Time the S.BUS pin's high pulses for 100 ms: what is wired to J3? |
| `test [filter]` | rc_usb's unit tests (console, S.BUS, i-BUS, auto-detect) |
| `gpio <n>` | One pin as it really is: function (5 = SIO), direction, driven level, the pad's own reading, and the pad settings including RP2350 isolation |
| `reg [left\|right] [on\|off]` | 5 V regulators: state, or on/off. `on` needs 6.0 V at the XT60, does the left first and waits up to 50 ms for each power-good |
| `led auto\|on\|off`, `echo`, `version`, `bootsel`, `reboot` | |

**Status LED (auto):**
- fast 5 Hz blink: the IMU is not running
- on, with a short off blink each second: a receiver is locked
- double blink: the receiver signal was lost
- short blink each second: no receiver

## Motion sensor (BMI270)

`src/hw/imu.cpp` uses Bosch's SensorAPI (`lib/bmi270_api`, BSD-3-Clause), vendored unchanged from nerf_board (VENDOR.txt):
- **SPI:** SPI0 mode 0 at 8 MHz, with CS driven by hand. Bosch's code makes the dummy read that switches the sensor to SPI, and drops the
  dummy byte from each read.
- **Bursts:** 64 bytes. Bosch's read buffer is 128 bytes and has no bounds check, so a burst must leave room for the dummy byte.
- **Settings:** accelerometer ±8 g, gyroscope ±2000 deg/s, both at 200 Hz in performance mode, advanced power save off.
- **Interrupts:** both pins push-pull, active high, not latched. Data-ready goes to INT1, and the main loop reads a sample after each edge.
  If no edge comes for 50 ms it reads anyway, and counts that in `polled_reads`.
- **Axes:** the board's axes. Seen from the front with USB-C at the top: X right, Y up, Z out of the front. Lying flat, front up, it
  reads `gravity=+Z`.

`imu test` checks:

| Check | Passes when |
|---|---|
| `imu_chip_id` | CHIP_ID is 0x24 |
| `imu_config` | The 8 KB configuration loaded: INTERNAL_STATUS = 0x01 |
| `imu_int1` | 200 data-ready edges a second ±10 % on GPIO24, with no polled reads |
| `imu_int2` | With data-ready moved to INT2: 100 edges in 0.5 s ±10 % on GPIO25, and none on INT1 (so the two lines are not shorted) |
| `imu_accel_rest` | The average of 100 samples is 0.9 to 1.1 g |
| `imu_gyro_rest` | The average is under 3 deg/s on each axis, and the noise (standard deviation) is under 1 deg/s |
| `imu_temp` | The sensor's temperature is 0 to 70 °C |
| `imu_selftest` | Bosch's accelerometer self-test passes. It ends with a soft reset, so the configuration loads again |

**Results, first board (2026-12-10, USB only, on the bench):** all 8 checks pass.

| Measurement | Value |
|---|---|
| Configuration load | 38 ms |
| Data-ready rate | 203 Hz. The sensor's own clock is about 1.5 % fast |
| At rest | \|a\| = 1.003 g, accelerometer noise about 1.2 mg |
| Gyroscope | Offset -0.34, 0.35, -0.13 deg/s, noise about 0.07 deg/s |
| Self-test | 188 ms |

Bosch's `bmi2_map_data_int()` only **adds** a pin to a mapping, so moving data-ready from INT1 to INT2 left it on both.
`imu::map_data_ready()` clears both pins first.

## Power: battery sense and 5 V regulators

**`reg` is a bench command,** not the product's power control (PLAN.md section 7). Its rules:
- `reg ... on` is refused below **6.0 V** at the XT60, so the regulators never start on USB alone, where power-good can read high.
- `reg on` turns on the left regulator, waits for its power-good, then turns on the right. With no power-good in 50 ms, that side is
  turned off again and the command fails.
- **Battery guard:** while either regulator is on, the main loop reads the battery every 10 ms and turns both off after 100 ms
  below 6.0 V. `status` and `reg` then show `reg_cutoff=1` until the next `reg ... on`. The 6.6 V / 1 s rule and the 7.4 V
  restart level from STATUS.md are not in this version.

**Results, first board (2026-12-11):** DP100 bench supply into the XT60, limited to 100 mA, USB connected, nothing on the servo
headers.

| Check | Result |
|---|---|
| Battery reading, 1 to 8.4 V | Linear. Reads **1.6 % low**: 6.55 V at 6.59 V, 8.32 V at 8.39 V. A fit of `V = 4.668 mV x raw - 63 mV` (the firmware assumes 4.593 mV and no offset) is within 5 mV from 2 to 8.4 V. With nothing connected, `vbat_raw` is 18 (0.08 V) |
| Power-good, regulators off | High below 2 V input, low from 2 V up: as TI's Table 6-2 |
| `reg on` with no battery, and at 5.8 V | Refused |
| Left, then right on at 7.4 V | Power-good after 14 ms each (10 ms soft start) |
| Both on, 6.2 to 8.4 V | Power-good held on both |
| Battery guard | Dropping to 5.8 V turned both off within about 0.2 s (not timed more closely), with `reg_cutoff=1` |
| Input current | **0 mA on the DP100's display throughout**, even with both regulators on. See below |

**Not yet checked:**
- The 5 V output voltages: power-good only says each is within its window. Measure the **+** pins with a meter.
- **Diode D3:** above about 5.3 V at the XT60, the logic should run from the XT60 instead of USB and draw about 10 mA there. The DP100
  read 0 mA, so either it can't resolve that little current or D3 isn't conducting. Unplugging USB with the XT60 at 7.4 V settles it:
  the board should keep running.
- Any load, and heating.

## Receiver input (S.BUS and i-BUS)

The decoders and auto-detect are rc_usb's, copied unchanged:
- `src/input/` (`sbus`, `ibus`, `receiver`, and `pulse`, which the receiver code includes)
- `src/board/serial_in`
- `src/core/console`
- the tests in `test/`

The `PLAN.md` references in those files mean **rc_usb's** firmware/PLAN.md. Keep them identical, so they can move to a shared folder
later (PLAN.md section 11).

**Auto-detect:** the input on GPIO1 (UART0 RX) cycles through three settings, 100 ms each, and locks after 3 good frames in a row:
- i-BUS: 115200 8N1
- S.BUS inverted: 100000 8E2, inverted in the pad (`INOVER`), which is what real S.BUS receivers send
- S.BUS not inverted

After 1 s with no good frame, it searches again. The link counts as **lost** after 100 ms with no frame, or when S.BUS frames carry the
failsafe flag. This board has no PWM or PPM input, so `input` refuses those modes.

### Loopback test (no receiver, no battery)

The generator sends frames from the ESP32 header's TX pin, **J24 pin 3** (UART1 TX, GPIO42).

1. Unplug any ESP32 from J24 and anything from J3.
2. Connect **one wire from J24 pin 3 to J3 pin 3 (S)**. Do not connect any other pin.
3. Run `rxtest`. For i-BUS, inverted S.BUS and normal S.BUS in turn, it checks:
   - auto-detect finds the right protocol
   - 500 ms of frames come through with no bad frames or UART errors
   - every channel arrives as sent
   - on S.BUS, the failsafe flag comes through and counts as link lost

   Last, it checks that the link drops and the search restarts when the signal stops.

The test signal on every channel:
- CH1 sweeps from 1000 to 2000 µs and back every 2 s
- every other channel n is 1000 + 50 × n µs: CH2 = 1100, up to CH16 = 1800

With `gen ...` running, `channels` shows them live.

### A real receiver

**J3's + pin is powered from the left 5 V regulator, which stays off in this firmware and has no power without a battery.** To try a
receiver on USB only, power it separately and connect only its ground to J3 pin 1 and its signal to J3 pin 3. **Do not feed 5 V into
J3's + pin:** that drives the left servo rail and U5's output backwards. The signal must suit a 3.3 V input, and R16 (1k) limits the
current. `rx` and `channels` show what it finds, and `probe` shows the raw pulses if nothing locks.

## Files

```
CMakeLists.txt  boards/servo_driver.h  pico_sdk_import.cmake
src/main.cpp            main loop: receiver, generator, IMU, LED, console
src/app.h               state shared with the commands
src/commands.cpp        the console commands and the hardware tests (imu test, rxtest)
src/board/              pins.h (by hand, checked against the netlist; to be generated), board.cpp, serial_in (rc_usb)
src/hw/                 imu (BMI270), rc_gen (test signal), usb_console (SDK CDC stdio)
src/core/ src/input/    from rc_usb, unchanged
lib/bmi270_api/         Bosch SensorAPI, unchanged
test/                   from rc_usb, unchanged; run on the board with `test`
tools/                  build.ps1, servodrv.py
```

The USB console is the SDK's CDC stdio (`pico_stdio_usb`). rc_usb has its own TinyUSB descriptors because it is also a joystick,
and this board doesn't need that yet. Commands that wait (`imu test`, `imu stream`, `rxtest`) keep the receiver, generator and IMU
running, but they count toward `loop_max_us`.
