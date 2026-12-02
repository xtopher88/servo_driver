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
| ESP32 | J24, a 4-pin JST-SH type header: GND, 3.3 V, TX and RX. UART1 on GPIO42 and GPIO43, each through 1k, so it works at the same time as S.BUS. See "The ESP32 header" |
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

Every part has an MPN and an LCSC number, checked live on 2026-12-01 (`build/jlc_sourcing.md`). No line needs a footprint
change, but JLC's tool cannot judge some of the footprints, including J24's: see "The ESP32 header". JLC fits 126 parts (43 lines
in the order file, where the two buttons share one). **24 different parts are extended,** and each adds a loading fee. Nine
came with the 5 V regulators: U5/U6, L3/L4, D5/D6, the links, SW3, Q1, 73.2k, 30.1k and 150 pF. The ESP32 header adds J24. Every other resistor and ceramic capacitor is basic, except the 27 ohm and 43.2k.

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
| U2 | Unchanged: TI LMR33620CDDAR (C2070921) | **JLC had 64 on 2026-11-29 and 214 on 2026-11-30 and 2026-12-01, the lowest stock of any part. Check this one first.** Do not swap in an A or B version: they switch at 400 kHz and 1.4 MHz and need different parts around them |

**Check in JLC's placement preview before paying.** `export.jlc_corrections` has only the two corrections confirmed in
rc_usb's preview, for U1 and J2, and one for U4. **U4's 180 degrees comes from nerf_board,** which compared the same part and
footprint with JLC's. It has never been in a preview, and nerf_board's part is on the back. EasyEDA refused automated requests (HTTP 403), so **U2, Y1, L1, L2, D1, C1 and C2, and all the parts added since 2026-11-30 (U5, U6, L3, L4, D5, D6, Q1, SW3, JP1, JP3 and J24), have not been
compared with JLC's footprints, and have never been in a preview.** Check these most carefully:
- **C1 and C2:** + at the end marked + on the board. **Backwards, they can fail violently.**
- **D1:** cathode band toward VBAT. Backwards, it shorts the battery.
- **D5 and D6:** cathode band toward the top of the board (+5V_L and +5V_R). Backwards, each shorts its regulator's output.
- **U5 and U6:** pin 1. They are turned 180 degrees from each other. **Q1 and SW3:** rotation.
- **J24:** rotation and pin 1, which is the bottom pin with USB-C at the top. **Turned round, the cable's ground and 3.3 V wires
  would no longer match.**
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
- The cutoff does not turn off the logic, the ESP32 or a side on BAT.
- Never turn the regulators on without a battery. On USB alone, power-good can still read high.

### Not tested

U5 and U6 heat at real loads. TI's curves show about 97 % efficiency at 5 A and 95 % at 8 A (6 to 8 V in), so about 0.8 W and 2.1 W
of heat for each regulator. Also not tested: stalled servos and restarts, starting many servos at once, 5 V rise when servos brake, noise on the
gyroscope and S.BUS, control loop stability, the switch direction, and the off current.

## The ESP32 header

On 2026-11-30 the owner asked for a UART connection to a controller. The first idea was a TX pin beside the S.BUS signal. The
owner then chose a separate header instead. It was routed on a copy, and the owner approved making it the real board on 2026-12-01.

**The owner chose:** a separate 4-pin JST-SH header with ground, TX, RX and 3.3 V, and no TX at the S.BUS header. Only ESP32s that can
be powered from 3.3 V will be used, and never with the ESP32's USB and battery power at the same time. **Claude chose** the exact connector, its
position and pin order, the MCU pins, R50, R51 and C50, the moved RESET track, and the labels.

### Circuit

| J24 pin | Net | Goes to |
|---:|---|---|
| 1 and the solder tabs | GND | |
| 2 | +3V3 | C50 (22 uF 25 V 0805, basic), beside the header |
| 3 | ESP_TX_OUT | R50 (1k), then ESP_TX, GPIO42 (pin 53) |
| 4 | ESP_RX_IN | R51 (1k), then ESP_RX, GPIO43 (pin 54) |

- **Pins:** UART1, function F11. S.BUS stays on GPIO1 (UART0 RX), so both work in hardware at once without a PIO receiver.
  GPIO0 is still free, and no existing signal moved.
- **Why the ESP32 must be powered only from J24:** GPIO40 to GPIO47 are not 5 V tolerant. Their limit is IOVDD + 0.5 V, so 0.5 V when the board is off
  (RP2350 DS-4 14.9.1). Sharing +3V3 keeps the ESP32 off whenever the MCU is off. A separately powered ESP32 could drive
  GPIO43 above that limit, and R51 only limits the current. **Unplug J24 before using the ESP32's USB,** which could also
  feed this board's +3V3.
- **3.3 V budget (estimate):** Espressif recommends a supply of at least 500 mA for the ESP32-S3. The module's Wi-Fi peak is 355 mA. With 100 mA for the rest
  of the board, that is 0.6 A of the buck's 2 A. D2 and D3 (1 A) carry about 0.5 A from USB and 0.4 A from a 6 V
  battery. Wi-Fi peaks could reach a USB 2.0 port's 500 mA limit.
- **Output capacitance:** the buck now has 3 x 22 uF. TI allows about 10 times the design value (2 x 22 uF here), at most 1000 uF
  (SNVSAW1E).
- **Power switch:** SW3 turns the ESP32 off. The low-battery cutoff does not.

### Connector

- **J24 is CJT's A1002WV-S-4P (C239513),** fitted by JLC. JLC had 59,655, but only 0 of JST's BM04B-SRSS-TB (C160390) and 3 of the -TBT version (C495539).
- **Either part can be soldered on.** CJT's recommended pads, body size (6.0 x 2.9 x 4.25 mm) and pin 1 end match JST's part and
  KiCad's JST footprint. JST's SR/SZ sheet does not mark pin 1 on the surface-mount version, so the pin 1 match is CJT's drawing
  against KiCad's footprint.
- **CJT names only its own A1002 plug. A JST SHR-04V-S plug must be tested.**
- **Current:** JST's SR/SZ sheet, which covers this header, gives 0.7 A with its AWG 30 insulation-displacement plug. CJT gives 1 A. Listings give 1 A for
  the JST header too, but JST's own SH datasheet has not been read.
- Ground and 3.3 V are in the same order as on Qwiic, but this is a UART, not I2C. **Ready-made cables vary: check the wire order.**

### Layout

`tools/update_esp32.py` made the change **in place** on the hand-routed board committed at 93ad8fc, and `route_small.py` routed the
four signal nets. **Do not run it again:** it is kept as a record, and stops if the parts are already there.

- **1,181 of the 1,182 tracks and vias are unchanged.** The other is a RESET (RUN) track, which moved 0.92 mm to the right with the same
  ends, to make room for J24 and the BOOT label.
- No existing part moved. The only existing pads with new nets are U3's 53 and 54. All 25 zones have the same outlines and
  settings. Their fills changed slightly round the new copper.
- **Power:** three vias connect the In2 +3V3 island to a 0.6 mm track to pin 2, with a 0.5 mm branch to C50. There are four new ground vias.
- **Signals:** 37.6 mm of track and 8 vias for the four nets.
- **Labels:** BOOT, RESET and `<ESP32` are now fixed board text. The "20" label moved to the board edge, in line with the others
  on that side. C27, R1, R9, R34, R35 and R36 are no longer printed, and C50, R50 and R51 are not printed either.

### Firmware

- Use UART1 on GPIO42 and GPIO43 with function F11. Keep inversion off for the ESP32 and on for S.BUS. Turn on RX's internal
  pull-up, so it does not float when no ESP32 is connected.
- Choose which input controls the servos, and a safe response if S.BUS, the ESP32 or both are lost.
- TX is not driven high until firmware starts the UART, so the ESP32 must ignore any bad data before that.

### Not tested

U2's temperature and 3.3 V dips during Wi-Fi bursts, running from a USB port with Wi-Fi on, the fit of a JST plug, whether BOOT and RESET can be
reached with the cable plugged in, and the ESP32's effect on the motion sensor and S.BUS.

## The USB ESD array

On 2026-12-02 the owner asked to bring the board up to kicad_builder's newest rule: draw the USBLC6-2 flow-through
(`Design.usb_esd`, kicad_builder commit 0f22d8f). kicad_builder's `checks/test_design_rules.py` now fails an array whose in and out pins
share a net. The owner then asked to reroute, moving or turning U1 as needed.

**Before,** U1 hung to the side of the data lines on KiCad's SOT-666 pads. D+ ran from USB-C's A6 straight to R3, and reached U1
from B6 over the back (2 vias), with pin 1 a dead end. D- reached R4 from B7, with U1 on a loop through the back (2 vias). ST's land
pattern did not fit that copper: a ground via sat between the pad rows and a VBUS via touched pin 1 (6 DRC errors in a trial).

### Circuit

Each line now runs USB-C → U1 → its 27 ohm resistor, with a separate net on each side of U1:

| U1 pin | Net | Goes to |
|---:|---|---|
| 6 | USB_DP | USB-C A6 and B6 |
| 1 | ESD_DP | R3, then MCU_DP |
| 4 | USB_DM | USB-C A7 and B7 |
| 3 | ESD_DM | R4, then MCU_DM |
| 5 | VBUS | R5 and a via to the VBUS track |
| 2 | GND | its own via |

- **USB-C feeds pins 6 and 4, the mirror of ST's figure and of `usb_esd`** (pins 1 and 3). The part joins 1-6 and 3-4 inside, so
  the two ends of a line are interchangeable. The reason is the layout: see below. `design.py` adds the part directly, with a comment,
  because `usb_esd` always puts USB-C on 1 and 3.
- **Footprint:** `parts:ST_USBLC6-2P6_SOT-666`, ST's Figure 20 pads, as on nerf_board. KiCad's pads covered only about half of each lead.
- `checks/test_servo_driver.py` now requires USB-C → U1 → resistor, with both ends of each line on one of U1's internal pairs and ST's footprint.
  The schematic draws the array in line, so `schematic.label_joins_max` is back to 0.

### Layout

Made **in place** on the hand-routed board committed at d9b517a, with the scripts in `build/esd_scripts` (`prep.py`, then `route.py`,
which drives `tools/route_small.py` unchanged, then `tidy.py`). **Do not run them again:** they are kept as a record.

- **U1 did not move.** Only its footprint changed, at the same place and angle (97.05, 79.15, 90 degrees), so its anchor and its
  JLC placement line are unchanged. It has almost no room: R3, R4 and C19 sit at Raspberry Pi's reference offsets (checked), J2 is
  an anchor, and ST's 3.1 x 2.2 mm courtyard must fit between J2, R2, R5, C17 and C19. That leaves about 0.5 mm of travel
  and only this angle. C17 cannot give way: its courtyard is 0.05 mm from the MCU's.
- **USB-C to U1 on the front, with no vias.** D+ leaves B6 under the connector's pins into pin 6. D- leaves A7 into pin 4. The
  A7-B7 join runs just below the pins, and the D+ join stays behind them.
- **U1 to R3 and R4 on the back, through a via beside each output pin and one above each resistor:** 4 vias, as before, but now all
  after the array. The 1.6 mm strip between USB-C and the resistors cannot carry both inputs, both outputs and C19's ground via.
  The back-side tracks run over the In2 +3V3 plane, with In1 ground below the front.
- **Ground and VBUS:** pin 2 drops straight to its own via, the shortest return for the clamp. Pin 5 faces USB-C, where both
  inputs pass above it, so VBUS leaves through the gap between the pad rows to a new via beside R5, and on to R5. On the back, that
  via joins the VBUS track that R5 used before. This is why USB-C feeds 6 and 4: with 1 and 3 toward USB-C, ground would be the
  boxed-in middle pin, and the via above it would not fit.
- **Also moved:** CC2's via (now just above R2) and CC1's dip under USB-C (now straight).
- **Track:** all of D+'s copper up to R3 (both nets, with the join behind USB-C's pins) is 9.7 mm, down from 13.8. D-'s is 6.6 mm,
  down from 10.2.
- **55 tracks and vias removed and 43 added, all round U1. The other 1,226 are unchanged.** All 25 zones keep their outlines.
  No other part moved, and only U1, R3 and R4 changed nets. U1's reference label keeps its old place on F.Fab.
- The old board is in git (d9b517a) and `build/before_esd`, with the old placement report.

### Not tested

- U1's JLC rotation correction (180 degrees) was found in rc_usb's preview with KiCad's footprint. ST's footprint has pin 1 in the
  same corner and the same origin, but **check U1 in JLC's preview.**

## State

Checked on 2026-12-02, with the flow-through ESD array installed:
- **ERC:** 0 findings. **DRC:** the same 138 expected findings as on 2026-12-01, 0 open connections and 0 parity issues.
- **Checks: 90 passed, 3 skipped and none failed** (one more than before: kicad_builder's flow-through check).

Checked on 2026-12-01, with the ESP32 header installed:
- **ERC:** 0 findings. **DRC:** 0 open connections, 0 parity issues, and no clearance errors or shorts. The 138 findings are all expected:
  overlapping courtyards (23) and outlines (110) on the headers and the links' shared pads, and 5 silkscreen lines at the board edge on the
  XT60 and USB-C.
- **Checks: 89 passed, 3 skipped and none failed.** The owner agreed on 2026-12-01 to raise the placement limits that failed, to match this
  board. The old limits were set for the first 60 mm board. The airwire and crossing rows estimate how hard a board is to route,
  and this one is fully routed:

  | Check | Now | Limit | Old limit | 93ad8fc |
  |---|---:|---:|---:|---:|
  | Airwire length | 785 mm | 790 | 530 | 754 |
  | Airwire crossings | 71 | 71 | 40 | 68 |
  | MCU escape crossings | 31 | 31 | 16 | 30 |
  | MCU pins facing away from their target | 2 | 2 | 1 | 2 |
  | Labels with no room | 67 | 67 | 34 | 58 |
  | Supply pin to its capacitor | 2.16 mm | 2.2 | 1.6 | 2.16 |
  | Parts over 7 mm from the part they serve | 6 | 6 | 0 | 6 |

  - **Six checks failed, but seven limits changed.** The escape crossings and the pins facing away are in the same check, so the
    first failure hid the second. The two pins are RUN, which was already allowed, and SWCLK, which goes to its pad on the back. The
    ESP32 header did not add either of them.
  - 2.16 mm is measured to the middle of U5's and U6's long VIN pad; the gap is about 0.6 mm. **Only those two pins may use the new limit.** A new
    check keeps every other supply pin at 1.6 mm (the worst is 1.34).
  - The six distant parts are R42 and R48 (power-good pull-ups, about 18 mm away, where +3V3 already was), and C34, C44, C47 and L4
    (7.1 to 7.6 mm).
- The five ESP32 checks caught all nine faults put in on purpose, and the new capacitor check caught a U3 capacitor moved 0.9 mm away.
- An early version of the new safety checks caught all five faults put in on purpose: a link pad moved off the shared pad, the DNP links marked as
  fitted, a weaker EN pull-down, a 5 V TVS moved to the servo rail, and Q1 reversed. The routed-copper checks added later have not been tested this way.
- `pcb/servo_driver.kicad_pro` is unchanged. **KiCad's scripts can replace it with default settings when they save a board:** after using one,
  compare it with the committed file.
- The order files are in `pcb/export/jlc/`. **Do not order yet:** see below.

## Before ordering

1. Review the routed board, especially the 5 V regulators.
2. Check L3 and L4's saturation rating, and choose the board's current rating.
3. Check the DNP choice and the part changes above.
4. Check the stock, starting with U2. Then check **every part** in JLC's placement preview, especially D5, D6, U5, U6, J24 and U1.
5. Set `checks.release: true`. **It will fail** until two shared footprints have been compared with drawings:
   `abracon_aota-b201610s3r3-101-t` (L2) and `generic_capc1005x50_wide` (C25, C26).
6. Decide whether to accept the USB-C on a 1.6 mm board (decision 1).
7. Test the ESP32 cable's plug in a CJT A1002WV-S-4P, and check its wire order.

## Not done

- **The existing signals' pins have not changed.** `pinmap --optimize` found one with fewer crossings on the unrouted board. Using it would mean
  firmware changes and rerouting.
- Not read yet: the PMEG4010CEJ's forward voltage curve. Its 0.57 V at 1 A is JLC's figure.
- RP2350 pin functions are checked against the parsed datasheet table (`mcu.py`). Read them against the datasheet before
  treating them as final.
- Test on the first boards: crystal start-up, 1.1 V ripple under a CPU load step, the temperature of the servo copper, and everything
  under "Not tested" in "The 5 V regulators" and "The ESP32 header".
