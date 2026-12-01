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
| Servo power | XT60PW-M (male) at the bottom edge, 2 x 1000 uF 16 V polymer (Panasonic 16SVF1000MX, 10.5 mm tall), SMBJ9.0A TVS on the top beside the connector. These are on VBAT, for up to 8.4 V (2S LiPo). Servo current never passes a diode. Each column has an 8 A TPS56837 5 V regulator (U5 left, U6 right) and links that choose its supply: see "The 5 V regulators" |
| Power switch | SW3 grounds the LMR33620's EN. The MCU then has no power, and pull-downs keep U5 and U6 off |
| Receiver | S.BUS (or any UART receiver) on a G-V-S header, UART0 RX = GPIO1 through 1k. Inversion in the RP2354's GPIO input (INOVER), so no inverter. GPIO0 (UART0 TX) is free for telemetry. The receiver runs from VSERVO_L, the left servo supply: normally 5 V, or the battery (up to 8.4 V) if the left side is linked to it. It is off when that supply is off (the owner accepted this on 2026-11-30) |
| USB | The rc_usb port: Molex 217179-0001 USB-C, USBLC6-2P6 ESD array, 5.1k CC, 27 ohm series. VBUS sense on GPIO2 |
| Logic supply | LMR33620C buck (2.1 MHz, TI Table 9-2 values, Changjiang FNR4020S1R2NT 1.2 uH) to 3.3 V, from VSYS: the battery (VBAT) and USB VBUS diode-ORed through two PMEG4010CEJ. USB never powers the servos, and the servo battery never reaches the PC |
| Other | Bosch BMI270 accelerometer and gyroscope on SPI0 (replaces the old board's LIS3DH), battery sense on ADC0 (47k/10k, through Q1), four M3 holes, 47 x 73 mm apart |
| Board | 54 x 80 mm, 1.6 mm, 4 layers: F.Cu signals, power and GND; In1 GND; In2 VBAT, with VSERVO_L, VSERVO_R, +3V3 and +1V1 islands; B.Cu signals, GND and the VSERVO_L strip to JP5. DRC uses JLCPCB's 4-layer limits (`rules` in board.yaml) |

## Decisions for the owner

These are defaults I chose. Each one is easy to change in `design.py` or `board.yaml`.

1. **USB-C on a 1.6 mm board.** Molex recommends 0.60 mm for the 217179-0001, so its shell legs reach about 38 % of the
   hole, as on rc_usb rev A. Accepted provisionally in `checks.thickness_accepted`.
2. **Battery range: up to 8.4 V.** This sets D1 (9 V standoff), the 16 V bulk capacitors and the sense divider. The 3.3 V
   buck accepts up to 36 V and the 5 V regulators up to 28 V. A higher voltage would also mean checking L3 and L4's ripple
   current, and the battery links would put that voltage on the servos.
3. **No reverse-polarity FET** on the battery input: the XT60 is keyed. The TVS would conduct and probably fail short if
   the supply were reversed. The OR diode protects the logic side, but **nothing protects U5 and U6**.
4. **Channel count and numbering:** 2 x 10. The right column is numbered on round the board (CH11 at the bottom), so the
   GPIOs ascend with the channel number on both sides.
5. **VBUS sense and servo-supply sense added.** The LIS3DH was kept at first. The owner then chose the BMI270 (2026-11-29).
6. **Product positions** (XT60, USB-C, headers, buttons) are first proposals. The owner approved the 54 x 80 mm size and the
   hole pattern on 2026-11-30.
7. **USB attach capacitance** is 10.22 uF nominal (the buck's 10 uF CIN + 220 nF charge through D_USB), against the USB
   2.0 limit of 10 uF. A 25 V 10 uF ceramic is below 10 uF at 5 V bias. The check allows 10.25 uF and says why.

## JLCPCB parts

Every part has an MPN and an LCSC number, checked live on 2026-11-30 (`build/jlc_sourcing.md`). No line needs a footprint
change. JLC fits 122 parts (41 lines in the order file, where the two buttons share one). **23 different parts are
extended,** and each adds a loading fee. Nine of them are new: U5/U6, L3/L4, D5/D6, the links, SW3, Q1, 73.2k, 30.1k and
150 pF. Every other resistor and ceramic capacitor is basic, except the 27 ohm and 43.2k.

**JP2, JP4 and JP5 are DNP on purpose:** they are the alternatives to JP1 and JP3, and share their pads. **Never have JLC fit
them as well.** **The XT60 and all 21 headers are DNP too,** soldered by hand as on rc_usb. They keep their LCSC numbers, so they can be bought with
the order. To have JLC fit the XT60 and headers, remove their `dnp=True` in `design.py`, then run `sync` and `export jlc`.

| Part | Now | Why |
|---|---|---|
| C1, C2 | Panasonic 16SVF1000MX (C3274494) | JLC had 3 of the KEMET part. 16 mOhm and 4.3 A rms ripple (KEMET: 15 mOhm, 2.7 A). The base and terminals are the same, so the footprint stays. KEMET's pads are 2.2 mm wide with a 4.5 mm gap, and Panasonic's are 1.9 and 4.3. KEMET's still cover Panasonic's terminals. The 3D model is still KEMET's, 2 mm too tall |
| L1 | Changjiang FNR4020S1R2NT (C167823) | JLC does not stock the Bourns part. **Isat is at least 5.1 A** (5.6 typical), above the buck's 4 A maximum limit. Bourns was 3.7 A typical, below it. The stock footprint matches the land pattern. L1 moved 0.2 and 0.25 mm |
| D1 | MCC SMBJ9.0A-TP (C914407) | Had no MPN. The datasheet confirms 9.0 V standoff and 15.4 V clamp at 39 A |
| C3 | 10 uF **50 V** X5R (C13585) | Basic, unlike the 25 V X7R part. Same 1206 size |
| D4, R15 | Green 0805 KT-0805G (C2297) and 330 ohm | As on rc_usb. The green LED was dim at 1k. D4's ground via moved clear of the larger pad |
| U4 | Bosch BMI270 (C2836813) | Replaces the LIS3DH. JLC had 16,598, against 961 of the LIS3DH. $2.39 each for one, against $1.86. See "The BMI270" |
| Y1, L2 | Unchanged: Abracon ABM8-272-T3 and AOTA-B201610S3R3-101-T | Raspberry Pi's reference parts. rc_usb replaced both because JLC did not have them, but it does now. L2 is polarity-marked, as the RP2350 datasheet asks |
| U2 | Unchanged: TI LMR33620CDDAR (C2070921) | **JLC had 64 on 2026-11-29 and 214 on 2026-11-30, the lowest stock of any part. Check this one first.** Do not swap in an A or B version: they switch at 400 kHz and 1.4 MHz and need different parts around them |

**Check in JLC's placement preview before paying.** `export.jlc_corrections` has only the two corrections confirmed in
rc_usb's preview, for U1 and J2, and one for U4. **U4's 180 degrees comes from nerf_board,** which compared the same part and
footprint with JLC's. It has never been in a preview, and nerf_board's part is on the back. EasyEDA refused automated requests (HTTP 403), so **U2, Y1, L1, L2, D1, C1 and C2, and all the parts added on 2026-11-30 (U5, U6, L3, L4, D5, D6, Q1, SW3, JP1 and JP3), have not been
compared with JLC's footprints, and have never been in a preview.** Check these most carefully:
- **C1 and C2:** + at the end marked + on the board. **Backwards, they can fail violently.**
- **D1:** cathode band toward VBAT. Backwards, it shorts the battery.
- **D5 and D6:** cathode band toward the top of the board (+5V_L and +5V_R). Backwards, each shorts its regulator's output.
- **U5 and U6:** pin 1. They are turned 180 degrees from each other. **Q1 and SW3:** rotation.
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

**These results are for the 60 mm board.** The 2026-11-30 update replaced this copper: see "The 5 V regulators". The names here are the
old ones too: VSERVO is now VBAT, VSERVO_L and VSERVO_R.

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

## The 5 V regulators

On 2026-11-30 the owner asked for 5 V servos from the battery, with regulators that the MCU can turn off when it is low. **The owner chose:**
two TPS56837 circuits, one for each column, both fitted; DNI links to bypass each regulator and to join the two sides; every part on
one side; and a bigger board. The owner also asked about a power switch on the 3.3 V buck, and approved the size, hole pattern
and receiver supply. The routed board became the real one on the owner's go-ahead.

**Expected load (from the owner):** 100 to 200 mA for each servo normally, and 600 to 700 mA stalled, with about 3 servos a side holding a load.

| Case | Load, plus the receiver on the left |
|---|---:|
| One side: 3 at 700 mA and 7 at 200 mA | 3.5 A |
| One side: all 10 stalled | 7.0 A |
| JP5, one regulator for both sides: 6 holding and 14 moving | 7.0 A |
| JP5: all 20 stalled | 14 A, **above the regulator's limit** |

### Circuit

- **Why the TPS56837:** it supports up to 98 % duty, and TI's 5 V, 8 A design works from 5.5 V (SLVSGM3B). With our parts, the
  calculated minimum for 8 A is about 5.6 V. The TPS56637's 300 ns maximum off time limits it to about 85 % duty, too close for a
  sagging 2S pack.
- **Values:** TI Table 7-2 for 5 V at 500 kHz: 3.3 uH, 73.2k/10k (4.99 V) and 150 pF feedforward. MODE is 30.1k, for 500 kHz and the
  higher current limit (valley 8 A minimum, 9.6 A typical). The lower limit only guarantees about 6.6 A of output, too little for JP5.
  Soft start is 10 ms (100 nF).
- **Output capacitors:** 4 x 22 uF a side. Table 7-2 allows 10 x 22 uF without retuning, so **C1 and C2 stay on VBAT, and no
  bulk capacitor may go on +5V_x or VSERVO_x.** These are not TI's recommended capacitors, and their DC-bias curve has not been read.
- **EN turns the regulator ON if left floating.** The 5.1k pull-downs (R41, R47) keep EN below its 1.0 V minimum off threshold: about 0.6 V even
  with RP2350-E9 leakage of about 120 uA. Through 1k, the MCU drives it to 2.76 V (1.26 V needed). **EN's absolute maximum is 6 V:
  never tie it to VBAT.**
- **Power-good** is pulled up to +3V3. With VIN below 2 V it is high impedance and so reads high (Table 6-2): check the battery voltage too.
- **TVS:** D5 and D6 (SMBJ5.0A) are on the regulator side of the links. On VSERVO_x, they would short the battery when a side is linked to it.
  The TPS56837 is an Eco-mode part and cannot absorb energy from servos slowing down. The TPS56838 (same pins) can sink
  some, but JLC had only 37.
- **Inductor:** the worst-case peak is 12.3 A (11.1 A maximum valley limit plus 1.23 A ripple at 8.4 V). L3 and L4 are rated for 16 A,
  **but that is JLC's figure. Check it in the maker's datasheet,** because JLC's can be typical (see L1).

### Links

JP1 to JP5 are 2512 metal links (100 A maximum, from the maker's datasheet). **Each side's links all end on the same pad, so only one fits.**
Left: JP1 (+5V_L) or JP2 (VBAT). Right: JP3 (+5V_R), JP4 (VBAT) or JP5 (VSERVO_L). Checks confirm that the pads coincide,
that no allowed set of links joins two sources, and that only JP1 and JP3 are fitted. The board is marked 5V, BAT and L-R. Four link
references (JP2 to JP5) did not fit on the silkscreen. **Wire or solder across the pads would defeat the interlock.**

### Power switch

SW3 grounds the LMR33620's EN, which R49 (100k) otherwise pulls up to VSYS. OFF removes the MCU's power, and the pull-downs then keep U5 and
U6 off, on battery or USB. The ON contact is open, so vibration cannot turn the board off. Estimated off current at 8.4 V with both sides on 5 V:
about 0.25 mA (R49 0.08 mA, R9/R10 0.15 mA, regulators about 0.01 mA). **A side on BAT stays live.** This is not a battery cutoff.

- **ON and OFF:** the maker's contact diagram shows pins 2 and 3 connected with the slider on the pin 3 side. Pin 1 (OFF) is grounded and pin 3 (ON) is open.
  **Check this with a meter on the first board.**
- **Q1 (DMG1012T) isolates GPIO40.** The battery can now be connected while the MCU has no power, and this pin's limit is then IOVDD + 0.5 V, so
  0.5 V (RP2350 DS-4 14.9.1). R9/R10 would put 1.47 V on it. The gate is on +3V3, and the body diode points away from the MCU.
- The other GPIOs involved are 5 V tolerant (FT) pins, rated for up to 3.63 V with no IOVDD. VBUS_SENSE reaches 3.15 V.

### Pins

| Signal | Pin |
|---|---|
| SERVO_EN_L | GPIO17 (pin 17) |
| SERVO_PG_L | GPIO27 (pin 28) |
| SERVO_EN_R | GPIO28 (pin 36) |
| SERVO_PG_R | GPIO29 (pin 37) |

No existing signal moved to another pin. SERVO_EN_L was first on GPIO26 (pin 27), but two existing vias and C13 leave room for only one of
pins 27 and 28 to get out. Each spare pin was tried with the router. Of the pin pairs that routed every net, this one used the fewest vias.

### Layout

`tools/update_5v.py` made the change **in place** on the hand-routed board committed at 1b48b43. `tools/route_small.py` then routed
the small signals, only adding copper. The board is 20 mm taller at the bottom. `kicad_origin` moved down 10 mm with the board centre, so the upper
part keeps its KiCad coordinates, but **z values in `board.yaml` are 10 mm higher than before** (10 mm lower for the XT60 group). Existing
references did not change, because the new parts come last in `design.py`. Only J1, C1, C2, D1, H3 and H4 moved, each 20 mm down.

| The 725 hand-routed tracks and vias | |
|---|---:|
| Unchanged | 640 |
| Same place, new net name | 23 |
| Moved 20 mm down with the XT60 group | 39 |
| Removed: 12 vias, the five old power risers, the two GND runs at the column feet (4 pieces), U2's EN link to VIN, and one sense track | 23 |

- **Nets:** VSERVO became VBAT (battery), VSERVO_L and VSERVO_R (one for each column). VSERVO_SENSE became VBAT_DIV (R9, R10, C9) and
  VBAT_SENSE (Q1 to GPIO40).
- **Regulators:** based on TI's Figure 7-18. U6 is turned 180 degrees from U5, but L4 is not turned from L3. U5's input comes straight from the XT60 on F.Cu, and
  U6's comes from In2 through 15 vias. The switching and boot nodes stay on F.Cu. There are no vias in U5's or U6's pads: they have no plugged vias,
  so an open via would draw the solder away. Their PGND vias are beside the pads. In1 GND is whole under both regulators, apart from
  via clearances. The small signals' new vias are 0.45/0.2 mm, because two nets failed with 0.6 mm vias.
- **Power pads are solid** (no thermal spokes), including the links: use a powerful soldering iron.
- **JP5's supply** crosses the board on a 4.2 mm wide VSERVO_L strip on B.Cu, which cuts the B.Cu GND pour there. In1 GND is unbroken below it.

**Copper resistance** (`tools/power_check.py`): a resistive model on a 0.1 mm grid (0.2 mm for GND) with 35 um outer and 15.2 um inner copper at 25 C. It leaves out heating,
contacts, the links and the parts. Hot copper is about 20 to 30 % worse. **It is not a current rating.**
Run on the installed board on 2026-11-30:

| Path | | Drop |
|---|---:|---:|
| XT60 to U5 / U6 | 0.72 / 1.53 mohm | 4.3 / 9.2 mV at 6 A |
| L3 / L4 to its link | 0.71 / 0.76 mohm | 5.0 / 5.3 mV at 7 A |
| Link to all ten headers, either side | 0.34 mohm | 2.4 mV at 7 A |
| Headers' return to U5 / U6 | 1.53 / 1.16 mohm | 10.7 / 8.1 mV at 7 A |
| JP1 to JP5 | 5.99 mohm | 24 mV at 4 A |
| XT60 to JP2 / JP4 (side on BAT) | 2.82 / 3.22 mohm | 28 / 32 mV at 10 A |

The busiest via in any of these cases carries 1.6 A.

### Firmware

- Turn on one regulator at a time and wait for power-good before starting its servo signals. Start the servos a few at a time.
- **Before turning a regulator off, set its servo signals low.** Otherwise they feed unpowered servos through the 330 ohm resistors.
- **Low-battery cutoff (untested starting points):** off below 6.6 V for 1 s or below 6.0 V for 100 ms. Stay off until a battery change or restart, then
  turn on only at 7.4 V or more. Calibrate the reading: R9 and R10 alone can make it wrong by about 0.1 V at 6.6 V. It cannot see one weak cell.
- The cutoff does not turn off the logic or a side on BAT.
- Never turn the regulators on without a battery. On USB alone, power-good can still read high.

### Not tested

U5 and U6 heat at real loads. TI's curves show about 97 % efficiency at 5 A and 95 % at 8 A (6 to 8 V in), so about 0.8 W and 2.1 W
of heat for each regulator. Also not tested: stalled servos and restarts, starting many servos at once, 5 V rise when servos brake, noise on the
gyroscope and S.BUS, control loop stability, the switch direction, and the off current.

## State

Checked on 2026-11-30, with the two-regulator board installed:
- **ERC:** 0 findings. **DRC:** 0 open connections, 0 parity issues, and no clearance errors or shorts. The 138 findings are all expected:
  overlapping courtyards (23) and outlines (110) on the headers and the links' shared pads, and 5 silkscreen lines at the board edge on the
  XT60 and USB-C.
- **Checks: 77 passed, 3 skipped and 6 failed.** All the circuit, safety and routed-copper checks pass. The six failures are placement limits. **The
  limits are the owner's decision, so they have not been changed.** The first three estimate how hard a board is to route, and this
  one is fully routed:

  | Check | Now | Limit | 60 mm board |
  |---|---:|---:|---:|
  | Airwire length | 754 mm | 530 | 525 |
  | Airwire crossings | 68 | 40 | 42 |
  | MCU escape crossings | 30 | 16 | 19 |
  | Labels with no room | 58 | 34 | passed |
  | Supply pin to its capacitor | 2.16 mm | 1.6 | 1.34 |
  | Parts over 7 mm from the part they serve | 6 | 0 | 0 |

  2.16 mm is measured to the middle of U5's and U6's long VIN pad; the gap is about 0.6 mm. The last row is R42 and R48 (power-good
  pull-ups, about 18 mm away, where +3V3 already was), and C34, C44, C47 and L4 (7.1 to 7.6 mm).
- An early version of the new safety checks caught all five faults put in on purpose: a link pad moved off the shared pad, the DNP links marked as
  fitted, a weaker EN pull-down, a 5 V TVS moved to the servo rail, and Q1 reversed. The routed-copper checks added later have not been tested this way.
- `pcb/servo_driver.kicad_pro` is unchanged. **KiCad's scripts can replace it with default settings when they save a board:** after using one,
  compare it with the committed file.
- The order files are in `pcb/export/jlc/`. **Do not order yet:** see below.

## Before ordering

1. Review the routed board, especially the 5 V regulators, and decide about the six failing limits.
2. Check L3 and L4's saturation rating, and choose the board's current rating.
3. Check the DNP choice and the part changes above.
4. Check the stock, starting with U2. Then check **every part** in JLC's placement preview, especially D5, D6, U5 and U6.
5. Set `checks.release: true`. **It will fail** until two shared footprints have been compared with drawings:
   `abracon_aota-b201610s3r3-101-t` (L2) and `generic_capc1005x50_wide` (C25, C26).
6. Decide whether to accept the USB-C on a 1.6 mm board (decision 1).

## Not done

- **The USB ESD array still sits to the side of the data lines.** rc_usb has it in line between the connector and the resistors.
  Doing that here would move USB-C about 3.4 mm away from the MCU and need a taller board, or parts moved down. It would also
  undo much of the hand routing. Freerouting's short 0.15 mm pieces of USB_DM and CC1 are still there.
- **The existing signals' pins have not changed.** `pinmap --optimize` found one with fewer crossings on the unrouted board. Using it would mean
  firmware changes and rerouting.
- Not read yet: the PMEG4010CEJ's forward voltage curve. Its 0.57 V at 1 A is JLC's figure.
- RP2350 pin functions are checked against the parsed datasheet table (`mcu.py`). Read them against the datasheet before
  treating them as final.
- Test on the first boards: crystal start-up, 1.1 V ripple under a CPU load step, the temperature of the servo copper, and everything
  under "Not tested" in "The 5 V regulators".
