# Servo driver, rev A

A redesign of Riley's `bob_servo_control` board, generated with kicad_builder (`C:\Projects\AI_Design\kicad_builder`).
`design.py` holds the circuit, `board.yaml` the floor plan, `sch_layout.py` how each schematic block is drawn, `pcb_blocks.py` the drawn
blocks and `checks/` what the board
must do. Run commands from the kicad_builder folder:

```
.venv\Scripts\python.exe -m kicad_builder C:\Projects\AI_Design\servo_driver all      # build, ERC, DRC, checks
.venv\Scripts\python.exe -m kicad_builder C:\Projects\AI_Design\servo_driver view     # build/placement_*.png
```

## What it is

| | |
|---|---|
| MCU | RP2354B (2 MB flash in package), 12 MHz crystal, BOOT and RESET buttons, SWD pads on the back, status LED (GPIO3) |
| Servo outputs | 20, in two columns of ten down the long edges. G-V-S from the edge inward, 330 ohm series resistor at each header. Each output has its own hardware PWM slice and A/B output: CH1-10 = GPIO4-13, CH11-20 = GPIO30-39 |
| Servo power | XT60PW-M (male) at the bottom edge, 2 x 1000 uF 16 V polymer (KEMET A768MS108M1CLAE015, 12.7 mm tall), SMBJ9.0A TVS on the top beside the connector. Servo current never passes a diode. Designed for up to 8.4 V (2S LiPo or HV servos) |
| Receiver | S.BUS (or any UART receiver) on a G-V-S header, UART0 RX = GPIO1 through 1k. Inversion in the RP2354's GPIO input (INOVER), so no inverter. GPIO0 (UART0 TX) is free for telemetry. The receiver runs from VSERVO, as on a servo bus: it sees the servo battery voltage (up to 8.4 V) and is off on USB alone |
| USB | The rc_usb port: Molex 217179-0001 USB-C, USBLC6-2P6 ESD array, 5.1k CC, 27 ohm series. VBUS sense on GPIO2 |
| Logic supply | LMR33620C buck (2.1 MHz, TI Table 9-2 values, Bourns SRN4018BTA-1R2Y 1.2 uH) to 3.3 V, from VSYS: the servo supply and USB VBUS diode-ORed through two PMEG4010CEJ. USB never powers the servos, and the servo battery never reaches the PC |
| Other | LIS3DH accelerometer on SPI0 (kept from the old board), servo-supply sense on ADC0 (47k/10k), four M3 holes |
| Board | 54 x 60 mm, 1.6 mm, 4 layers (In1 GND, In2 VSERVO plane in the trial route). DRC uses JLCPCB's 4-layer limits (`rules` in board.yaml) |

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
5. **Accelerometer kept**, and **VBUS sense and servo-supply sense added**.
6. **Product positions** (XT60, USB-C, headers, buttons, holes) are first proposals.
7. **USB attach capacitance** is 10.22 uF nominal (the buck's 10 uF CIN + 220 nF charge through D_USB), against the USB
   2.0 limit of 10 uF. A 25 V 10 uF ceramic is below 10 uF at 5 V bias. The check allows 10.25 uF and says why.

## Not yet done

- No `mcu.py`, so `pinmap --optimize` cannot search. The pin map is hand-chosen and checked in
  `checks/test_servo_driver.py`, with the PWM, UART and SPI functions from the RP2350 datasheet's function table. Read it
  against the datasheet before treating it as final.
- Parts chosen without reading their datasheets are marked in their `note`. That covers the SMBJ9.0A, the PMEG4010CEJ
  drop at the logic load, the LIS3DH capacitor values, and the XT60's pin numbering and orientation.
- Buck inductor is the Bourns SRN4018BTA-1R2Y (owner's choice, 2026-11-25): Isat 3.7 A typical, above the LMR33620's
  3.5 A typical high-side limit but below its 4 A maximum.
- Passives, the headers and the LED have no MPN (`export bom`).
- `pcb/servo_driver.kicad_pcb` holds a Freerouting draft for clean-up by hand (2026-11-25, trial `adopt_v70`): GND on
  In1, VSERVO on In2 with +3V3 and +1V1 islands (`route.islands`), 98.7 % routed, no via in a pad. `build` now refuses
  to overwrite it (`--overwrite-copper` to force), so finish placement, pin and schematic changes first. To do by hand:
  R7 (R_FBT) +3V3 sense track from the output capacitors, on the back away from BUCK_SW; C28's GND pad; MCU_DP from pin
  67 to its via; ten 0.15 mm segments (USB_DM, CC1, SERVO4, +1V1) and three 0.2 mm VBUS segments to widen; and
  VREG_LX kept short on the top. The zones need a refill (B) after edits.
