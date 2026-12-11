# Servo Driver Board

## Overview

The Servo Driver Board controls up to **20 hobby servos**. It can take commands from a USB connection, an S.BUS radio
receiver or an ESP32 module, and has a built-in motion sensor. Power comes from a battery or power supply connected to an XT60 connector. Two
built-in regulators turn it into **5 V for the servos**, one for each side of the board. Jumpers can power a side
straight from the battery instead. The control circuits run from the battery or from USB. This is revision A, a redesign of the earlier
`bob_servo_control` board.

| Feature | Details |
|---|---|
| **Processor** | Raspberry Pi RP2354B microcontroller with 2 MB of built-in flash |
| **Servo outputs** | 20 standard 3-pin headers, each with its own hardware PWM output and 3.3 V signals |
| **Input power** | XT60 connector, **8.4 V maximum** (such as a fully charged 2S LiPo) |
| **Servo power** | Two 5 V regulators, one for each side. Each chip is rated for 8 A, but **the board has no current rating yet**. Firmware turns each one on and off. Jumpers can select battery power instead |
| **Power switch** | Turns off the control circuits, the ESP32 and both 5 V regulators |
| **Receiver** | One S.BUS input |
| **ESP32** | 4-pin header with a 3.3 V UART and 3.3 V power. It has its own UART, so it can be used at the same time as S.BUS |
| **USB** | USB-C for data, programming and powering the control circuits and ESP32. **It does not power the servos** |
| **Motion** | Bosch BMI270 6-axis sensor: 3-axis accelerometer and 3-axis gyroscope |
| **Monitoring** | Firmware can measure the battery voltage, check each 5 V regulator and detect USB power |
| **Size** | 54 x 80 mm, 1.6 mm thick, 4 layers, with four M3 mounting holes. The tallest parts on the board, not counting plugs, are the capacitors at up to 10.5 mm |

> **⚠️ This board has not been tested and is not ready to order.** It is fully routed, but the latest layout and part
> changes have not been reviewed, and **it has no current rating yet**. Figures here come from datasheets and
> calculations, not measurements. **The firmware is only at bring-up** ([firmware/README.md](firmware/README.md)): it
> tests the motion sensor and the receiver input, but does not drive servos. Features that need firmware are described as
> what the hardware supports. See [engineering notes and status](docs/STATUS.md).

> **⚠️ Before connecting power:**
>
> - **Never connect more than 8.4 V to the XT60.**
> - **Check the jumpers.** The board is designed to be assembled with both sides on 5 V. A side set to **BAT** gets the full
>   battery voltage, so everything connected to it must be able to handle that. **The power switch does not turn off a
>   side set to BAT.** See [Servo power jumpers](#19-servo-power-jumpers).
> - **Check the polarity.** The board has no reverse-polarity protection, and reversed power can damage it.
> - **Use a suitable external fuse.** The board does not have one.
> - **Power the ESP32 only from its header, and unplug it there before connecting the ESP32's own USB.** See
>   [ESP32 header](#21-esp32-header).

## Board layout

The numbers in the pictures match the [descriptions below](#board-elements). Small supporting parts are covered in those
descriptions.

### Front

![Labelled front of the servo driver board. Top edge, left to right: S.BUS header, USB-C connector, BOOT button and RESET button. The ESP32 header is just below the two buttons. Servo headers 1 to 10 run down the left edge and 11 to 20 up the right edge. The MCU is in the upper middle, with the USB and core supply parts above it and the crystal below it. The motion sensor is to the lower left of the MCU, and the 3.3 V buck is below the crystal. Under each servo column are its power jumpers, and below them its 5 V regulator and large inductor. The XT60 is in the middle of the bottom edge, with a large capacitor on each side, the TVS diode on its left and the power switch on its right. There is a mounting hole in each corner.](docs/images/board-front.png)

### Back

![Labelled back of the servo driver board, with left and right swapped compared with the front. Servo headers 11 to 20 are on the left and 1 to 10 on the right. Four debug pads run down the board beside servo headers 11 to 20: SWCLK, SWDIO, GND and 3V3. The S.BUS pins are at the top right. The XT60 pins are in the lower middle, with minus on the left and plus on the right.](docs/images/board-back.png)

*These are computer renders, not photos. The XT60 and pin headers are shown fitted, but they must be soldered by hand.
The 5 V regulators (U5 and U6), Q1 and the power switch have no 3D model, so only their pads are shown.
Some parts use similar 3D models: the MCU's has 88 leads instead of 80, and the capacitors look about 2 mm too tall.*

## Board elements

| Group | Elements |
|---|---|
| **Servo power** | [1. XT60](#1-xt60-power-input), [2. Capacitors](#2-battery-capacitors), [3. TVS diode](#3-tvs-diode), [18. 5 V regulators](#18-5-v-servo-regulators), [19. Jumpers](#19-servo-power-jumpers) |
| **Inputs and outputs** | [4. Servo outputs](#4-servo-outputs), [5. S.BUS](#5-sbus-receiver-input), [6. USB-C](#6-usb-c-and-esd-protection), [21. ESP32](#21-esp32-header) |
| **Control power** | [7. Power diodes](#7-power-diodes), [8. 3.3 V buck](#8-33-v-buck-converter), [9. Battery voltage sensing](#9-battery-voltage-sensing), [20. Power switch](#20-power-switch) |
| **Processor** | [10. MCU](#10-mcu), [11. Core supply](#11-mcu-core-supply), [12. Crystal](#12-crystal) |
| **Controls, sensor and debugging** | [13. Buttons](#13-boot-and-reset-buttons), [14. Status LED](#14-status-led), [15. Motion sensor](#15-motion-sensor), [16. Debug pads](#16-debug-pads) |
| **Mechanical** | [17. Mounting holes](#17-mounting-holes) |

### How power flows

The battery feeds two 5 V regulators, one for each side of the board. A jumper on each side selects what powers its servos.
The control circuits use whichever source has the higher voltage, the XT60 or USB. The two power diodes stop either
source from feeding the other.

```mermaid
flowchart LR
    XT60["1: XT60<br/>8.4 V maximum"] --> VBAT["Battery supply (VBAT)<br/>2: capacitors, 3: TVS diode"]
    VBAT --> REGL["18: Left 5 V regulator"]
    VBAT --> REGR["18: Right 5 V regulator"]
    REGL -->|"JP1, fitted"| LEFT["4: Servos 1 to 10<br/>5: S.BUS receiver"]
    REGR -->|"JP3, fitted"| RIGHT["4: Servos 11 to 20"]
    VBAT -.->|"JP2, not fitted"| LEFT
    VBAT -.->|"JP4, not fitted"| RIGHT
    LEFT -.->|"JP5, not fitted"| RIGHT
    VBAT --> D3["7: Diode D3"]
    USB["6: USB-C<br/>5 V"] --> D2["7: Diode D2"]
    D3 --> VSYS["Buck input (VSYS)"]
    D2 --> VSYS
    VSYS --> BUCK["8: 3.3 V buck<br/>20: power switch"]
    BUCK --> LOGIC["10: MCU<br/>15: Motion sensor"]
    BUCK --> ESP["21: ESP32 header<br/>3.3 V"]
    LOGIC -.->|"turns on"| REGL
    LOGIC -.->|"turns on"| REGR
```

This table assumes both sides are on their 5 V regulators, as the board is designed to be assembled:

| Power switch | Connected power | Control circuits | Servos and receiver |
|---|---|---|---|
| **OFF** | Any | Off | Off |
| **ON** | **USB only** | On | **Off** |
| **ON** | **XT60 only** | On, with at least 4.4 V at the XT60 | Off until firmware turns on the regulators |
| **ON** | **USB and XT60** | On, from the higher-voltage source | Off until firmware turns on the regulators. They never run from USB |

**The ESP32 header has power whenever the control circuits do.**

**A side set to BAT always has power while the battery is connected**, whatever the switch or firmware does.

The 4.4 V figure is the buck converter's 3.8 V minimum input plus up to 0.57 V lost across diode D3.

### 1. XT60 power input

**J1: AMASS XT60PW-M, male**

All servo and receiver power enters through this connector. To carry the current, the board uses wide copper on several
layers.

- **Voltage:** 8.4 V maximum. TI's 5 V, 8 A design for this regulator needs at least 5.5 V. This board needs slightly more at full
  load (about 5.6 V by calculation), and its battery wiring also loses some voltage.
- **Polarity:** pin 1 is ground (**-**) and pin 2 is the battery supply (**+**). Both sides of the board are marked. The
  XT60's shape helps prevent reversed connections, but **a wrongly wired plug can still reverse the power**.
- **Current:** there is no rating yet. Choose a target current, then measure the board's temperature at that current. The
  XT60's own rating is not the board's rating.
- **Soldering:** its pads connect directly to large copper areas, so use a powerful soldering iron.

### 2. Battery capacitors

**C1 and C2: Panasonic 16SVF1000MX, 1000 uF, 16 V, polymer**

These capacitors sit on either side of the XT60 and help keep the battery supply steady when the load changes suddenly.
**Do not move them to the 5 V side or add large capacitors there.** The regulators are only designed for a limited
amount of output capacitance.

**They must be fitted the right way round,** with their **+** end at the **+** mark. A reversed capacitor can fail
violently.

### 3. TVS diode

**D1: SMBJ9.0A, 600 W**

This diode limits short voltage spikes on the battery supply, such as those from plugging in the battery. Each 5 V regulator
has its own smaller diode. It is designed not to conduct at normal supply voltages up to 9 V. During a 39 A surge, it limits the
voltage to 15.4 V at most.

**It does not protect against a supply that stays above 8.4 V.** Its cathode band must face the battery supply
(`VBAT`), because a reversed diode would short the battery.

### 4. Servo outputs

**J4 to J23: 20 headers, 3 pins each, 2.54 mm pitch. R17 to R36: 330 ohm**

CH1 to CH10 run down the left edge, and CH11 to CH20 run **up** the right edge. This continues the numbering round the
board, so CH11 is at the bottom right and CH20 at the top right. Channel numbers are printed on the front.

| Pin | Back marking | Function | Position |
|---:|:---:|---|---|
| 1 | **G** | Ground | Nearest the board edge |
| 2 | **+** | Servo supply for that side: 5 V, or battery voltage if set to **BAT** | Middle |
| 3 | **S** | Signal, 3.3 V logic | Nearest the middle of the board |

**Check each servo lead before plugging it in.** The headers do not stop a plug from going in backwards, and wire colours
vary between brands.

Each signal has a 330 ohm resistor beside its header. If a signal is shorted to servo power, the resistor limits the
current into the MCU, but **it does not guarantee that the MCU will survive**. Every channel has its own PWM output,
so the MCU does not need software timing to create the pulses.

| Channels | GPIO | GPIO formula | PWM slices |
|---|---|---|---|
| **CH1 to CH10** | GPIO4 to GPIO13 | Channel + 3 | 2 to 6 |
| **CH11 to CH20** | GPIO30 to GPIO39 | Channel + 19 | 7 to 11 |

Each PWM slice drives two neighbouring channels: CH1 and CH2, CH3 and CH4, and so on up to CH19 and CH20. The channels
in a pair share the same PWM frequency, but their pulse widths are independent. The odd channel uses output A and the
even channel uses output B.

### 5. S.BUS receiver input

**J3: 3-pin header, 2.54 mm pitch. R16: 1k**

S.BUS carries several radio control channels on one signal wire. The signal goes to **GPIO1 (UART0 RX)** through R16,
which limits the current into it.

| Pin | Back marking | Function | Position |
|---:|:---:|---|---|
| 1 | **G** | Ground | Nearest the top board edge |
| 2 | **+** | Receiver power, from the left servo supply | Middle |
| 3 | **S** | S.BUS signal | Farthest from the top board edge |

- **Receiver power:** the receiver uses the left servo supply, normally **5 V**. **It loses power whenever that supply turns
  off.** If the left side is set to **BAT**, the receiver gets the full battery voltage, up to 8.4 V. USB never powers it.
- **Signal voltage:** there is no level shifter, so check that the receiver's signal is suitable for a 3.3 V input.
- **Inverted signal:** S.BUS is an inverted serial signal. Firmware can correct this with the MCU's input inversion
  setting (`INOVER`), so the board does not need an inverter chip. For a receiver with a non-inverted UART signal,
  leave the setting off.
- **Telemetry:** GPIO0 (UART0 TX) is unused and reserved for sending data back to the receiver, but it
  **is not connected to a header or pad**.

### 6. USB-C and ESD protection

**J2: Molex 217179-0001 USB-C. U1: ST USBLC6-2P6 ESD protection. R1 to R6: supporting resistors**

USB-C provides full-speed USB 2.0 (12 Mbit/s) for data and programming. It also powers the control circuits, and an ESP32
on the [ESP32 header](#21-esp32-header), through diode D2. **USB never powers the servos or receiver.**

- **ESD protection:** U1 helps protect the USB data lines and 5 V line from static electricity. Each data line passes
  through U1 on its way from USB-C to R3 or R4, so a static discharge reaches U1 before anything else.
- **USB-C setup:** 5.1k resistors R1 and R2 identify the board as a USB device. R3 and R4 are 27 ohm resistors in the
  data lines.
- **Detecting USB power:** R5 (10k) and R6 (15k) reduce the USB voltage to 60 % for **GPIO2**. Firmware should turn on
  its USB connection only while USB power is present. This matters when the board runs from the XT60.

**Connector fit:** Molex recommends a 0.60 mm board for this connector, but this board is 1.6 mm thick. The connector's
shell legs therefore reach only about 38 % of the way through their holes. This has been accepted provisionally, and the
owner still needs to make a final decision.

### 7. Power diodes

**D2 and D3: Nexperia PMEG4010CEJ Schottky diodes, 40 V, 1 A**

D2 comes from USB and D3 comes from the battery. Both feed the buck converter's input (`VSYS`), so the control
circuits and ESP32 use the source with the higher voltage.

Each diode also blocks current from flowing back to its source. This keeps USB from powering the servos and keeps the
servo battery from feeding the computer. **Only power for the control circuits and ESP32 passes through these diodes.**

### 8. 3.3 V buck converter

**U2: TI LMR33620C. L1: 1.2 uH. C3 to C8, R7 and R8: supporting parts**

The buck converter efficiently reduces `VSYS` to 3.3 V for the MCU, motion sensor and
[ESP32 header](#21-esp32-header). It is rated for 2 A. It switches at 2.1 MHz, and its
supporting parts use the values in TI's datasheet. R7 and R8 set the output to about 3.31 V. The
[power switch](#20-power-switch) turns it on and off.

U2 can accept up to 36 V, but **the board's limit is still 8.4 V** because of the other parts on the battery supply. The A
and B versions of U2 switch at different speeds, so **they are not direct replacements**.

### 9. Battery voltage sensing

**R9: 47k. R10: 10k. C9: 100 nF. Q1: DMG1012T**

These parts let firmware measure the battery voltage, so it can turn off the 5 V regulators when the battery is low.
R9 and R10 reduce the voltage to a level the MCU can read, and C9 filters out noise. The result goes through Q1 to
**GPIO40 (ADC0)**. Q1 blocks it while the control circuits are off, because the MCU has no power then and this pin
could be damaged.

```text
Battery voltage = ADC0 voltage x 5.7
```

At 8.4 V, ADC0 reads about 1.47 V. A reading of 3.3 V would correspond to about 18.8 V, but **this does not raise the
board's 8.4 V limit**. The board does not measure current.

R9 and R10 alone can make the reading wrong by about 0.1 V at 6.6 V, so calibrate it. **It measures the whole battery, so it
cannot detect one weak cell.** See [5 V servo regulators](#18-5-v-servo-regulators) for the low-battery cutoff.

### 10. MCU

**U3: Raspberry Pi RP2354B, QFN-80. C10 to C21: 100 nF decoupling capacitors**

The MCU (microcontroller) runs the firmware. It can read USB, S.BUS, an ESP32 and the sensors, and generate the 20 servo signals. Its
2 MB of flash is built in, so the board does not need a separate flash chip. The nearby capacitors help keep its supplies
steady.

| Function | GPIO | Peripheral or direction |
|---|---|---|
| Reserved for telemetry, not connected | GPIO0 | UART0 TX |
| S.BUS | GPIO1 | UART0 RX |
| USB power detection | GPIO2 | Input |
| Status LED | GPIO3 | Output, high turns it on |
| Servos CH1 to CH10 | GPIO4 to GPIO13 | PWM slices 2 to 6 |
| Left 5 V regulator on/off | GPIO17 | Output, high turns it on |
| Motion sensor MISO, CS, SCK, MOSI | GPIO20, 21, 22, 23 | SPI0 RX, CSn, SCK, TX |
| Motion sensor INT1, INT2 | GPIO24, GPIO25 | Inputs |
| Left 5 V regulator power-good | GPIO27 | Input, high means good |
| Right 5 V regulator on/off | GPIO28 | Output, high turns it on |
| Right 5 V regulator power-good | GPIO29 | Input, high means good |
| Servos CH11 to CH20 | GPIO30 to GPIO39 | PWM slices 7 to 11 |
| Battery voltage | GPIO40 | ADC0 |
| ESP32 header TX, RX | GPIO42, GPIO43 | UART1 TX, RX (function F11) |

All other GPIOs are unused and are not connected to headers or pads. The full pin list is in `MCU_PINS` in
[design.py](design.py).

### 11. MCU core supply

**L2: Abracon AOTA-B201610S3R3-101-T, 3.3 uH. C22 and C25 to C27: 4.7 uF. R12: 33 ohm**

The MCU has a built-in switching regulator that makes 1.1 V for its core from the 3.3 V supply. L2 and the nearby parts
complete it. Their positions and the main copper shapes follow Raspberry Pi's minimal board design.

**L2 must be fitted the right way round.** Its orientation is part of the reference design, so check its polarity mark
during assembly. Keep this layout when changing the board, because the regulator is sensitive to it.

### 12. Crystal

**Y1: Abracon ABM8-272-T3, 12 MHz. C23 and C24: 15 pF. R11: 1k**

The crystal gives the MCU an accurate clock, which USB needs. This is the crystal used in Raspberry Pi's reference design.
C23 and C24 are its load capacitors, and R11 is in series with the MCU's crystal output. Crystal startup
still needs testing on the first boards.

### 13. BOOT and RESET buttons

**SW1 (BOOT) and SW2 (RESET): Omron B3U-1000P. R13 and R14: 1k**

**RESET** restarts the MCU. **BOOT** selects the USB bootloader when the MCU starts. R13 and R14 are in series with the
buttons.

To load firmware over USB:

1. Connect the board to a computer with a USB-C data cable.
2. Hold **BOOT**.
3. Press and release **RESET**.
4. Release **BOOT**.

### 14. Status LED

**D4: green, 0805. R15: 330 ohm**

Firmware controls this LED through **GPIO3**, where high turns it on. R15 limits its current to about 0.6 to 2 mA. **It is
not a power light,** so it can be off while the board has power.

### 15. Motion sensor

**U4: Bosch BMI270. C28 and C29: 100 nF**

The BMI270 has a 3-axis accelerometer and a 3-axis gyroscope, so it measures both acceleration and rotation. Firmware
could use it to detect movement, vibration, tilt or turning. It connects through **SPI0** (10 MHz at most), with two
interrupt signals so it can alert the MCU to events. C28 and C29 help keep its supplies steady.

Looking at the front of the board with the USB-C connector at the top:

| Axis | Points |
|---|---|
| **X** | Right, toward servo headers 11 to 20 |
| **Y** | Up, toward the USB-C connector |
| **Z** | Out of the front of the board, toward you |

Firmware needs to do two things after every power-up or soft reset:

1. **Switch the sensor to SPI.** It starts in I2C mode. Read its chip ID once and ignore the result, then wait at least
   200 us.
2. **Load Bosch's 8 KB configuration file** and check that it loaded correctly.

### 16. Debug pads

**TP1 to TP4: 1 mm pads on the back**

These pads are for programming and debugging the MCU with an SWD debug probe, such as a Raspberry Pi Debug Probe. Only the
reference is printed beside each pad, so use this table to identify the signals.

| Pad | Signal | Purpose |
|---|---|---|
| **TP1** | SWCLK | Debug clock |
| **TP2** | SWDIO | Debug data |
| **TP3** | GND | Ground |
| **TP4** | 3V3 | The board's 3.3 V supply, for reference or measurement |

**Do not power the board through TP4.** Use USB or the XT60.

### 17. Mounting holes

**H1 to H4: M3, 3.2 mm diameter**

There is one hole in each corner. Their centres are **47 mm apart across the board and 73 mm apart along it**.

**All four holes are plated and connected to ground.** Metal screws or standoffs can therefore connect board ground to
whatever the board is mounted on. Use insulating hardware if you do not want that connection.

### 18. 5 V servo regulators

**U5 (left) and U6 (right): TI TPS56837. L3 and L4: 3.3 uH. D5 and D6: SMBJ5.0A. C30 to C49, R37 to R48: supporting parts**

U5 makes 5 V for servos 1 to 10 and the receiver. U6 makes 5 V for servos 11 to 20. Each chip is rated for 8 A, but **the
board's real limit depends on heat and has not been tested**. If the servos draw too much, the output voltage drops, and the
regulator may keep turning off and restarting.

| | On/off (MCU output, high = on) | Power-good (MCU input, high = good) |
|---|---|---|
| **Left, U5** | GPIO17 | GPIO27 |
| **Right, U6** | GPIO28 | GPIO29 |

- **Off by default:** R41 and R47 keep the regulators off until firmware turns them on. They stay off during a reset and in
  the USB bootloader.
- **Power-good:** this signal goes low when the output voltage is wrong. **It can also read high when no battery is connected**,
  so firmware must check the battery voltage too.
- **Servos slowing down:** they can push the 5 V supply up. D5 and D6 limit short spikes. **This still needs testing.**
- **Never connect the two regulator outputs together.**

Firmware must provide the **low-battery cutoff**. These are untested starting points for a 2S LiPo. Adjust them for your
battery:

1. Turn the regulators off below 6.6 V for 1 second, or below 6.0 V for 100 ms. Set the servo signals low first, so they
   do not feed power into unpowered servos.
2. Keep them off until the battery is changed or the board is restarted, and only turn them on again at 7.4 V or more.
   Battery voltage rises again when the load is removed, so without this the servos would turn on and off repeatedly.

**The cutoff does not fully protect the battery.** The control circuits and ESP32 still use power, and so does any side set to
**BAT**.
Unplug the battery when it is low.

### 19. Servo power jumpers

**JP1 to JP5: 2512-size metal 0 ohm links, rated for up to 100 A**

Each side gets its power through **one** of these solder-on jumpers. The front of the board marks them **5V**, **BAT** and
**L-R**.

| Side | Jumper | Marking | Power comes from | Assembled? |
|---|---|:---:|---|---|
| **Left** (CH1 to CH10, receiver) | JP1 | **5V** | Left 5 V regulator | **Yes** |
| | JP2 | **BAT** | Battery, up to 8.4 V | No |
| **Right** (CH11 to CH20) | JP3 | **5V** | Right 5 V regulator | **Yes** |
| | JP4 | **BAT** | Battery, up to 8.4 V | No |
| | JP5 | **L-R** | Left side, whatever powers it | No |

All the jumpers for a side share one solder pad, so only one fits. This prevents the battery from being connected to a
regulator's output, and the two regulators from being connected together. **Never bridge these pads with wire or solder:**
that bypasses the protection.

To change a side:

1. **Disconnect the battery and USB.**
2. Remove that side's jumper. The pads connect to large copper areas, so use a powerful soldering iron.
3. Fit one jumper in the new position.
4. Check the voltage on that side's **+** pins before connecting any servos or the receiver.

**One regulator for both sides:** keep JP1, remove JP3 and fit JP5. All 20 servos and the receiver then share the left
regulator, so this only suits light loads. U6 can be left off the board. If JP2 is fitted instead of JP1, JP5 gives the right side battery
voltage too.

### 20. Power switch

**SW3: SHOU HAN MSK12C02 slide switch. R49: 100k**

With the board's XT60 edge facing you, slide left for **OFF** and right for **ON**. **Check this with a meter on the first
board.** OFF turns off the 3.3 V buck, so the MCU has no power. R41 and R47 then keep both 5 V regulators off. The ESP32 header loses power too. The switch works
on both battery and USB power and carries only about 0.1 mA. In the ON position its contact is open, so vibration cannot
turn the board off.

- **It does not turn off a side set to BAT.**
- **Turning it off removes servo power straight away.** Servos that are holding a load may let go.
- **It does not fully disconnect the battery.** With both sides on 5 V, the board is estimated to use about 0.25 mA when OFF.
  Unplug the battery for storage.

### 21. ESP32 header

**J24: CJT A1002WV-S-4P, 4 pins, 1.0 mm pitch (JST-SH type). R50 and R51: 1k. C50: 22 uF**

This header connects an ESP32 to **UART1** and gives it 3.3 V power. S.BUS uses UART0, so both can be connected at the
same time. Firmware must choose which one controls the servos, and what happens if either signal is lost.

The front is marked `<ESP32`, with the arrow pointing at the connector. Hold the board with USB-C at the top: pin 1 is the
**bottom** pin, farthest from the buttons. TX and RX are named from this board's side, so **each connects to the opposite
pin on the ESP32**.

| Pin | Function | MCU pin | Connect to the ESP32's |
|---:|---|---|---|
| 1 | Ground | - | GND |
| 2 | 3.3 V power output | - | 3.3 V supply pin (often marked **3V3**) |
| 3 | TX | GPIO42, through R50 | RX |
| 4 | RX | GPIO43, through R51 | TX |

> **⚠️ Before connecting an ESP32:**
>
> - **Use an ESP32 module or board that can be powered through its 3.3 V pin.** Never connect pin 2 to a 5 V or VIN pin.
> - **Power it only from this header.** The MCU's RX pin (GPIO43) can be damaged if the ESP32 is powered while this board is off.
> - **Unplug it from this header before connecting the ESP32's own USB or any other power source.**
> - **Check every wire in the cable with a meter.** Ready-made cables do not all use the same wire order, and swapping ground
>   and 3.3 V could destroy the ESP32.
> - **Do not connect Qwiic or STEMMA QT devices.** They use the same type of connector, with ground and 3.3 V in the same
>   places, but this header is a UART, not I2C.

- **Signals:** 3.3 V logic, not inverted. The MCU's UART inversion must be off for the ESP32, even when it is on for S.BUS.
- **Current:** Espressif recommends a 3.3 V supply of at least 500 mA for the ESP32-S3. With about 100 mA for the rest of the board, the total is
  about 0.6 A from the 2 A buck. These are estimates. **Heat and voltage dips while Wi-Fi is busy have not been tested.**
- **Running from USB:** the board could then draw about 0.5 A, around the limit of a USB 2.0 port. The ESP32 may restart if the port
  cannot supply enough.
- **Cable:** keep it short and use AWG 28 wire. JST rates this type of connector at 0.7 A with its AWG 30 plug, and CJT rates J24
  at 1 A.
- **Plug:** CJT only lists its own A1002 plug as compatible. **A JST SHR-04V-S plug still needs to be tested.** JST's
  BM04B-SRSS-TB header has the same solder pads, so it can be fitted instead.
- **Power off:** the [power switch](#20-power-switch) turns the ESP32 off. **The low-battery cutoff does not.**
- **Protection:** R50 and R51 limit the current if a signal is connected wrongly. They do not protect the power pins.

## Project files

| Location | Contents |
|---|---|
| [Schematic PDF](pcb/export/servo_driver.pdf) | The complete schematic |
| [pcb/](pcb/) | KiCad 10 project |
| [Bill of materials](pcb/export/servo_driver_bom.csv) | Every part, with its manufacturer and LCSC part numbers |
| [pcb/export/jlc/](pcb/export/jlc/) | JLCPCB order files. **Do not order yet.** See [Before ordering](docs/STATUS.md#before-ordering) |
| [design.py](design.py) and [board.yaml](board.yaml) | The circuit, and the board's size, placement and design rules |
| [checks/](checks/) | Automated design checks |
| [tools/power_check.py](tools/power_check.py) | Calculates voltage drop in the power copper |
| [tools/readme_image.py](tools/readme_image.py) | Makes the labelled pictures above. Run it again after changing the board |
| [docs/STATUS.md](docs/STATUS.md) | Design decisions, part choices, check results and open work |

> **⚠️ The board is routed by hand.** Do not use `kicad_builder`'s `build` or `all` commands, or its `--overwrite-copper`
> option. They would erase the routing. Read [docs/STATUS.md](docs/STATUS.md) before changing the board.

The project uses a separate tool, `kicad_builder`, and a shared KiCad parts library. Neither is included here. You can
still open the KiCad project without them, but some 3D models will be missing.

The core supply layout is based on Raspberry Pi's minimal board design. See its
[licence](lib/LICENSE-raspberrypi-minimal.txt).
