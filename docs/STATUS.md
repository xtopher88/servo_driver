# Servo driver, rev A: engineering notes and status

[README.md](../README.md) describes the board. This file has the design decisions, parts, checks and open work. Read it
before changing or ordering the board.

A redesign of Riley's `bob_servo_control` board, generated with kicad_builder (`C:\Projects\AI_Design\kicad_builder`).
`design.py` holds the circuit, `board.yaml` the floor plan, `sch_layout.py` how each schematic block is drawn, `pcb_blocks.py` the drawn
blocks and `checks/` what the board
must do. Run commands from the kicad_builder folder:

```
.venv\Scripts\python.exe -m kicad_builder C:\Projects\AI_Design\servo_driver sync                      # design.py part fields and DNP onto the board
.venv\Scripts\python.exe -m kicad_builder C:\Projects\AI_Design\servo_driver export erc drc netlist bom jlc
.venv\Scripts\python.exe -m kicad_builder C:\Projects\AI_Design\servo_driver check
```

**`pcb/servo_driver.kicad_pcb` is routed by hand. Never run `build` or `all` on it, and never use `--overwrite-copper`:** they
would erase the routing. `sync` does not copy values, so change a Value on the board too. Run `export jlc` last, because the
checks fail if the order files are older than the board.

## What it is

| | |
|---|---|
| MCU | RP2354B (2 MB flash in package), 12 MHz crystal, BOOT and RESET buttons, SWD pads on the back, status LED (GPIO3) |
| Servo outputs | 20, in two columns of ten down the long edges. G-V-S from the edge inward, 330 ohm series resistor at each header. Each output has its own hardware PWM slice and A/B output: CH1-10 = GPIO4-13, CH11-20 = GPIO30-39 |
| Servo power | XT60PW-M (male) at the bottom edge, 2 x 1000 uF 16 V polymer (Panasonic 16SVF1000MX, 10.5 mm tall), SMBJ9.0A TVS on the top beside the connector. Servo current never passes a diode. Designed for up to 8.4 V (2S LiPo or HV servos) |
| Receiver | S.BUS (or any UART receiver) on a G-V-S header, UART0 RX = GPIO1 through 1k. Inversion in the RP2354's GPIO input (INOVER), so no inverter. GPIO0 (UART0 TX) is free for telemetry. The receiver runs from VSERVO, as on a servo bus: it sees the servo battery voltage (up to 8.4 V) and is off on USB alone |
| USB | The rc_usb port: Molex 217179-0001 USB-C, USBLC6-2P6 ESD array, 5.1k CC, 27 ohm series. VBUS sense on GPIO2 |
| Logic supply | LMR33620C buck (2.1 MHz, TI Table 9-2 values, Changjiang FNR4020S1R2NT 1.2 uH) to 3.3 V, from VSYS: the servo supply and USB VBUS diode-ORed through two PMEG4010CEJ. USB never powers the servos, and the servo battery never reaches the PC |
| Other | Bosch BMI270 accelerometer and gyroscope on SPI0 (replaces the old board's LIS3DH), servo-supply sense on ADC0 (47k/10k), four M3 holes |
| Board | 54 x 60 mm, 1.6 mm, 4 layers: F.Cu signals, VSERVO and GND; In1 GND; In2 VSERVO with +3V3 and +1V1 islands; B.Cu signals and GND. DRC uses JLCPCB's 4-layer limits (`rules` in board.yaml) |

## Decisions for the owner

These are defaults I chose. Each one is easy to change in `design.py` or `board.yaml`.

1. **USB-C on a 1.6 mm board.** Molex recommends 0.60 mm for the 217179-0001, so its shell legs reach about 38 % of the
   hole, as on rc_usb rev A. Accepted provisionally in `checks.thickness_accepted`.
2. **Servo supply range: up to 8.4 V.** This sets the TVS (9 V standoff), the 16 V bulk capacitors and the sense divider.
   The buck accepts up to 36 V, so only those three would change for a higher-voltage supply.
3. **No reverse-polarity FET** on the servo supply: the XT60 is keyed. The TVS would conduct and probably fail short if
   the supply were reversed. The OR diode protects the logic side.
4. **Channel count and numbering:** 2 x 10. The right column is numbered on round the board (CH11 at the bottom), so the
   GPIOs ascend with the channel number on both sides.
5. **VBUS sense and servo-supply sense added.** The LIS3DH was kept at first. The owner then chose the BMI270 (2026-11-29).
6. **Product positions** (XT60, USB-C, headers, buttons, holes) are first proposals.
7. **USB attach capacitance** is 10.22 uF nominal (the buck's 10 uF CIN + 220 nF charge through D_USB), against the USB
   2.0 limit of 10 uF. A 25 V 10 uF ceramic is below 10 uF at 5 V bias. The check allows 10.25 uF and says why.

## JLCPCB parts

All 33 BOM lines have an MPN and an LCSC number, checked live on 2026-11-29 (`build/jlc_sourcing.md`). No line needs a footprint
change. JLC fits 79 parts (32 BOM lines in the order file, where the two buttons share one). **14 of those parts are extended,**
and each adds a loading fee (the BMI270 is one, as the LIS3DH was). Every resistor and ceramic capacitor is basic, except the 27 ohm and 43.2k.

**The XT60 and all 21 headers are DNP,** soldered by hand as on rc_usb. They keep their LCSC numbers, so they can be bought with
the order. To have JLC fit them, remove `dnp=True` in `design.py`, then run `sync` and `export jlc`.

| Part | Now | Why |
|---|---|---|
| C1, C2 | Panasonic 16SVF1000MX (C3274494) | JLC had 3 of the KEMET part. 16 mOhm and 4.3 A rms ripple (KEMET: 15 mOhm, 2.7 A). The base and terminals are the same, so the footprint stays. KEMET's pads are 2.2 mm wide with a 4.5 mm gap, and Panasonic's are 1.9 and 4.3. KEMET's still cover Panasonic's terminals. The 3D model is still KEMET's, 2 mm too tall |
| L1 | Changjiang FNR4020S1R2NT (C167823) | JLC does not stock the Bourns part. **Isat is at least 5.1 A** (5.6 typical), above the buck's 4 A maximum limit. Bourns was 3.7 A typical, below it. The stock footprint matches the land pattern. L1 moved 0.2 and 0.25 mm |
| D1 | MCC SMBJ9.0A-TP (C914407) | Had no MPN. The datasheet confirms 9.0 V standoff and 15.4 V clamp at 39 A |
| C3 | 10 uF **50 V** X5R (C13585) | Basic, unlike the 25 V X7R part. Same 1206 size |
| D4, R15 | Green 0805 KT-0805G (C2297) and 330 ohm | As on rc_usb. The green LED was dim at 1k. D4's ground via moved clear of the larger pad |
| U4 | Bosch BMI270 (C2836813) | Replaces the LIS3DH. JLC had 16,598, against 961 of the LIS3DH. $2.39 each for one, against $1.86. See "The BMI270" |
| Y1, L2 | Unchanged: Abracon ABM8-272-T3 and AOTA-B201610S3R3-101-T | Raspberry Pi's reference parts. rc_usb replaced both because JLC did not have them, but it does now. L2 is polarity-marked, as the RP2350 datasheet asks |
| U2 | Unchanged: TI LMR33620CDDAR (C2070921) | **JLC had only 64. Check this one first.** Do not swap in an A or B version: they switch at 400 kHz and 1.4 MHz and need different parts around them |

**Check in JLC's placement preview before paying.** `export.jlc_corrections` has only the two corrections confirmed in
rc_usb's preview, for U1 and J2, and one for U4. **U4's 180 degrees comes from nerf_board,** which compared the same part and
footprint with JLC's. It has never been in a preview, and nerf_board's part is on the back. EasyEDA refused automated requests (HTTP 403), so **U2, Y1, L1, L2, D1, C1 and C2 have not been
compared with JLC's footprints, and have never been in a preview.** Check these most carefully:
- **C1 and C2:** + at the end marked + on the board. **Backwards, they can fail violently.**
- **D1:** cathode band toward VSERVO. Backwards, it shorts the battery.
- **L2:** the polarity mark. **U2, U4 and U1:** pin 1.

## The 2026-11-29 update

`tools/update_board.py` made these changes **in place on the hand-routed board** (the committed board at 5baafcc). Every part
except L1 stayed where it was, and no MCU pin or net changed. Other hand routing was kept, apart from the copper named below.
The generated placement now matches the real board for all 109 parts. R7, which had been moved by hand, is now an
anchor, as are five parts that the larger LED would otherwise have moved.

**1. Core regulator** (an rc_usb lesson). One 0.2 mm B.Cu track carried VREG_FB and the whole 1.1 V core supply. VREG_LX was a
4.4 mm track, 0.2 mm wide, and VREG_AVDD ran on the back. DRC was clean. It now has Raspberry Pi's reference copper, as on
rc_usb (`tools/regulator.py`), plus:
- the cut-out in In1 under VREG_LX (datasheet 6.3.8.1, Figure 27)
- a +1V1 strip on In2, from the regulator to the island under the MCU
- two vias that feed +3V3 to pin 64 and CIN, through a notch in the +1V1 island. rc_usb feeds them from a pour, which this board does not have

This replaced the USB data tracks between the series resistors and the MCU, including hand-routed MCU_DP. **MCU_DM no longer
uses vias.** QSPI_SS now goes round the inductor instead of under it. Ground vias beside C17 and the +3V3 via beside C18 moved slightly.

**2. Servo power** (a nerf_board lesson: a connected plane can still be too narrow). All the return current left the XT60
through four 0.4 mm spokes on 0.5 oz In1. Now:
- The XT60, bulk capacitors and TVS connect solidly to the copper.
- VSERVO and GND also have copper on F.Cu, and GND covers B.Cu. The hand-drawn 1.0 mm tracks are still there.
- There are 28 more vias: at the bulk capacitors, at the TVS and at the foot of each column.
- VSERVO's spokes on In2 are 0.8 mm wide.

Results with **1 A at each of the 20 headers (20 A in all)**:

| | Before | After |
|---|---:|---:|
| GND: highest current density | **942 A/mm2** (XT60's spokes on In1) | 87 A/mm2 |
| GND: worst drop, XT60 to a header | 29.9 mV | 7.9 mV |
| VSERVO: highest current density | **806 A/mm2** (XT60's spokes on In2) | 180 A/mm2 (a small spot between U2's vias and the XT60) |
| VSERVO: worst drop, XT60 to a header | 37.4 mV | 22.1 mV |
| Heat in the copper, both nets | 1.22 W | 0.52 W |

These come from a resistive model of the real copper: 0.1 mm grid, 35 um outer and 15.2 um inner copper, at 20 C. It leaves out
heating, contact resistance and the connectors. **It compares the two layouts. It is not a current rating.** Peak density
depends on the grid, so trust the drops and heat more. Twice the current gives four times the heat. **The board still has no stated
current rating:** choose one, then measure the temperature at that current. The solid XT60 pads need a powerful soldering iron.

**3. Silkscreen.** The back now has G, + and S beside the servo and S.BUS headers, + and - beside the XT60, and "8.4V MAX". The
front says BOOT, RESET and SBUS. The references have not changed. A check compares each mark with the nets of its pads.

## The BMI270

On 2026-11-29 the owner asked to replace the LIS3DH accelerometer with nerf_board's accelerometer and gyroscope. `tools/update_imu.py`
made the change **in place**, starting from the board committed at e751d50. Compared with that board, only U4, C28 and C29
changed. The zone outlines are the same, and the only tracks and vias that changed are those three parts' connections.
`labels` moved some printed references.

- **No MCU pin changed.** nerf_board uses I2C, but this board uses 4-wire SPI on the same SPI0 pins. U4's pins follow Table 22 and
  section 7.2.2 of Bosch's datasheet (BST-BMI270-DS000-08). ASDx and ASCx (pins 2 and 3) are open and must never be
  grounded. OCSB and OSDO (pins 10 and 11) are open too.
- **New symbol `parts:BMI270_SPI`,** in the shared library. The I2C symbol makes SDO an input, but here it is MISO. The
  footprint is the same as nerf_board's.
- **Capacitors:** C28 is 100 nF at VDDIO (pin 5), and C29 is 100 nF at VDD (pin 8), as section 7.2 asks. They are 1.34 mm
  from those pins, between pad centres. C29 was 10 uF in 0603.
- **Placement:** U4 has the LIS3DH's centre and is turned to 270 degrees. INT1, MISO, MOSI and SCK reach it on F.Cu. CS and
  INT2 were already on B.Cu and now pass U4 there. No F.Cu copper runs under the sensor. The three parts are now anchors.
- **Axes** (section 8.2), seen from the front with USB-C at the top: X right, Y up, Z out of the board.
- **Firmware:** LIS3DH code will not work. After every power-up or soft reset, the sensor starts in I2C mode. A rising edge on
  CSB switches it to SPI after 200 us, so start with a dummy read of CHIP_ID. Each SPI read also returns one dummy byte
  before the data. Then load Bosch's 8 KB configuration file and check that it loaded. Use SPI mode 0 or 3, at 10 MHz at most.
- **The servo power figures above were not recalculated.** The power copper has not changed, but CS and INT2 now cut about
  9 mm more through the GND pour on B.Cu, beside U4. In1 GND is still whole there apart from via holes.
- **Not measured:** how servo vibration and the buck's heat affect the gyroscope. Check both on the first boards.

## State

Checked on 2026-11-29, after the BMI270 change:
- **DRC:** 0 open connections, 0 parity issues and no clearance errors. The 132 findings are all expected: the header columns'
  overlapping courtyards (19) and outlines (108), and 5 silkscreen lines at the board edge on the XT60 and USB-C. The loose +3V3
  end beside U4 is gone.
- **Checks: 61 passed, 3 skipped and 2 failed.** The same two failed before the update, with the same values: 42 airwire crossings (limit 40)
  and 19 MCU escape crossings (limit 16). They came from moving the crystal and test pads by hand. These numbers measure how hard
  a board is to route, and this one is fully routed. **The limits are the owner's decision, so they have not been changed.**
- The new checks on the regulator copper and the XT60 fail on the old board, as they should.
- The order files are in `pcb/export/jlc/`. **Do not order yet:** see below.

## Before ordering

1. Review the routed board, especially the new copper, and decide about the two failing checks.
2. Choose the board's current rating.
3. Check the DNP choice and the part changes above.
4. Check the stock, starting with U2. Then check **every part** in JLC's placement preview.
5. Set `checks.release: true`. **It will fail** until two shared footprints have been compared with drawings:
   `abracon_aota-b201610s3r3-101-t` (L2) and `generic_capc1005x50_wide` (C25, C26).
6. Decide whether to accept the USB-C on a 1.6 mm board (decision 1).

## Not done

- **The USB ESD array still sits to the side of the data lines.** rc_usb has it in line between the connector and the resistors.
  Doing that here would move USB-C about 3.4 mm away from the MCU and need a taller board, or parts moved down. It would also
  undo much of the hand routing. Freerouting's short 0.15 mm pieces of USB_DM and CC1 are still there.
- **The pin map has not changed.** `pinmap --optimize` found one with fewer crossings on the unrouted board. Using it would mean
  firmware changes and rerouting.
- Not read yet: the PMEG4010CEJ's forward voltage curve. Its 0.57 V at 1 A is JLC's figure.
- RP2350 pin functions are checked against the parsed datasheet table (`mcu.py`). Read them against the datasheet before
  treating them as final.
- Test on the first boards: crystal start-up, 1.1 V ripple under a CPU load step, and the temperature of the servo copper.
