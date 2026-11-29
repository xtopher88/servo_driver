# Servo Driver Board

## Overview

The Servo Driver Board controls up to **20 hobby servos**. It can take commands from a USB connection or an S.BUS radio
receiver, and has a built-in motion sensor. The servos run from a battery or power supply connected to an XT60 connector.
The control circuits run from that same supply or from USB. This is revision A, a redesign of the earlier
`bob_servo_control` board.

| Feature | Details |
|---|---|
| **Processor** | Raspberry Pi RP2354B microcontroller with 2 MB of built-in flash |
| **Servo outputs** | 20 standard 3-pin headers, each with its own hardware PWM output and 3.3 V signals |
| **Servo power** | XT60 connector, **8.4 V maximum** (such as a fully charged 2S LiPo) |
| **Receiver** | One S.BUS input |
| **USB** | USB-C for data, programming and powering the control circuits. **It does not power the servos** |
| **Motion** | Bosch BMI270 6-axis sensor: 3-axis accelerometer and 3-axis gyroscope |
| **Monitoring** | Firmware can measure the servo supply voltage and detect USB power |
| **Size** | 54 x 60 mm, 1.6 mm thick, 4 layers, with four M3 mounting holes. The tallest parts on the board, not counting plugs, are the capacitors at up to 10.5 mm |

> **⚠️ This board has not been tested and is not ready to order.** It is fully routed, but the latest layout and part
> changes have not been reviewed, and **it has no current rating yet**. Figures here come from datasheets and
> calculations, not measurements. **This repository does not include firmware**, so features that need it are described
> as what the hardware supports. See [engineering notes and status](docs/STATUS.md).

> **⚠️ Before connecting power:**
>
> - **Never connect more than 8.4 V to the XT60.** The servos and receiver get this voltage directly, so check that
>   they can all handle it.
> - **Check the polarity.** The board has no reverse-polarity protection, and reversed power can damage it.
> - **Use a suitable external fuse.** The board does not have one.

## Board layout

The numbers in the pictures match the [descriptions below](#board-elements). Small supporting parts are covered in those
descriptions.

### Front

![Labelled front of the servo driver board. Top edge, left to right: S.BUS header, USB-C connector, BOOT button and RESET button. Servo headers 1 to 10 run down the left edge and 11 to 20 up the right edge. The MCU is in the upper middle, with the USB and core supply parts above it and the crystal below it. The motion sensor is to the lower left of the MCU, and the 3.3 V buck is below the crystal. The XT60 is in the middle of the bottom edge, with a large capacitor on each side and the TVS diode on its left. There is a mounting hole in each corner.](docs/images/board-front.png)

### Back

![Labelled back of the servo driver board, with left and right swapped compared with the front. Servo headers 11 to 20 are on the left and 1 to 10 on the right. Four debug pads run down the board beside servo headers 11 to 20: SWCLK, SWDIO, GND and 3V3. The S.BUS pins are at the top right. The XT60 pins are in the lower middle, with minus on the left and plus on the right.](docs/images/board-back.png)

*These are computer renders, not photos. The XT60 and pin headers are shown fitted, but they must be soldered by hand.
Some parts use similar 3D models: the MCU's has 88 leads instead of 80, and the capacitors look about 2 mm too tall.*

## Board elements

| Group | Elements |
|---|---|
| **Servo power** | [1. XT60](#1-xt60-servo-power-input), [2. Capacitors](#2-servo-power-capacitors), [3. TVS diode](#3-tvs-diode) |
| **Inputs and outputs** | [4. Servo outputs](#4-servo-outputs), [5. S.BUS](#5-sbus-receiver-input), [6. USB-C](#6-usb-c-and-esd-protection) |
| **Control power** | [7. Power diodes](#7-power-diodes), [8. 3.3 V buck](#8-33-v-buck-converter), [9. Servo voltage sensing](#9-servo-voltage-sensing) |
| **Processor** | [10. MCU](#10-mcu), [11. Core supply](#11-mcu-core-supply), [12. Crystal](#12-crystal) |
| **Controls, sensor and debugging** | [13. Buttons](#13-boot-and-reset-buttons), [14. Status LED](#14-status-led), [15. Motion sensor](#15-motion-sensor), [16. Debug pads](#16-debug-pads) |
| **Mechanical** | [17. Mounting holes](#17-mounting-holes) |

### How power flows

Servo power goes straight from the XT60 to the servo headers. The control circuits use whichever source has the higher
voltage, the XT60 or USB. The two power diodes stop either source from feeding the other.

```mermaid
flowchart LR
    XT60["1: XT60<br/>8.4 V maximum"] --> VSERVO["Servo supply (VSERVO)<br/>2: capacitors, 3: TVS diode"]
    VSERVO --> SERVOS["4: Servo outputs"]
    VSERVO --> RX["5: S.BUS receiver"]
    VSERVO --> D3["7: Diode D3"]
    USB["6: USB-C<br/>5 V"] --> D2["7: Diode D2"]
    D3 --> VSYS["Buck input (VSYS)"]
    D2 --> VSYS
    VSYS --> BUCK["8: 3.3 V buck"]
    BUCK --> LOGIC["10: MCU<br/>15: Motion sensor"]
```

| Connected power | Control circuits | Servos and receiver |
|---|---|---|
| **USB only** | On | **Off** |
| **XT60 only** | On, with at least 4.4 V at the XT60 | On |
| **USB and XT60** | On, from the higher-voltage source | On, from the XT60 only |

The 4.4 V figure is the buck converter's 3.8 V minimum input plus up to 0.57 V lost across diode D3.

### 1. XT60 servo power input

**J1: AMASS XT60PW-M, male**

All servo and receiver power enters through this connector. The current does not pass through a diode or switch on its
way to the headers. To carry it, the board uses wide copper on several layers.

- **Voltage:** 8.4 V maximum. The supply must also suit the connected servos and receiver.
- **Polarity:** pin 1 is ground (**-**) and pin 2 is the servo supply (**+**). Both sides of the board are marked. The
  XT60's shape helps prevent reversed connections, but **a wrongly wired plug can still reverse the power**.
- **Current:** there is no rating yet. Choose a target current, then measure the board's temperature at that current. The
  XT60's own rating is not the board's rating.
- **Soldering:** its pads connect directly to large copper areas, so use a powerful soldering iron.

### 2. Servo power capacitors

**C1 and C2: Panasonic 16SVF1000MX, 1000 uF, 16 V, polymer**

These capacitors sit on either side of the XT60. They supply short bursts of current when servos start or change
direction, which helps keep the servo supply steady.

**They must be fitted the right way round,** with their **+** end at the **+** mark. A reversed capacitor can fail
violently.

### 3. TVS diode

**D1: SMBJ9.0A, 600 W**

This diode limits short voltage spikes on the servo supply, such as those from plugging in the battery or from servos
slowing down. It is designed not to conduct at normal supply voltages up to 9 V. During a 39 A surge, it limits the
voltage to 15.4 V at most.

**It does not protect against a supply that stays above 8.4 V.** Its cathode band must face the servo supply
(`VSERVO`), because a reversed diode would short the supply.

### 4. Servo outputs

**J4 to J23: 20 headers, 3 pins each, 2.54 mm pitch. R17 to R36: 330 ohm**

CH1 to CH10 run down the left edge, and CH11 to CH20 run **up** the right edge. This continues the numbering round the
board, so CH11 is at the bottom right and CH20 at the top right. Channel numbers are printed on the front.

| Pin | Back marking | Function | Position |
|---:|:---:|---|---|
| 1 | **G** | Ground | Nearest the board edge |
| 2 | **+** | Servo supply, at the XT60 voltage | Middle |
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
| 2 | **+** | Receiver power, at the XT60 voltage | Middle |
| 3 | **S** | S.BUS signal | Farthest from the top board edge |

- **Receiver power:** the receiver gets the full XT60 voltage, up to 8.4 V, **not a regulated 5 V**. It is off when only
  USB is connected.
- **Signal voltage:** there is no level shifter, so check that the receiver's signal is suitable for a 3.3 V input.
- **Inverted signal:** S.BUS is an inverted serial signal. Firmware can correct this with the MCU's input inversion
  setting (`INOVER`), so the board does not need an inverter chip. For a receiver with a non-inverted UART signal,
  leave the setting off.
- **Telemetry:** GPIO0 (UART0 TX) is unused and reserved for sending data back to the receiver, but it
  **is not connected to a header or pad**.

### 6. USB-C and ESD protection

**J2: Molex 217179-0001 USB-C. U1: ST USBLC6-2P6 ESD protection. R1 to R6: supporting resistors**

USB-C provides full-speed USB 2.0 (12 Mbit/s) for data and programming. It also powers the control circuits through diode
D2. **USB never powers the servos or receiver.**

- **ESD protection:** U1 helps protect the USB data lines and 5 V line from static electricity.
- **USB-C setup:** 5.1k resistors R1 and R2 identify the board as a USB device. R3 and R4 are 27 ohm resistors in the
  data lines.
- **Detecting USB power:** R5 (10k) and R6 (15k) reduce the USB voltage to 60 % for **GPIO2**. Firmware should turn on
  its USB connection only while USB power is present. This matters when the board runs from the XT60.

**Connector fit:** Molex recommends a 0.60 mm board for this connector, but this board is 1.6 mm thick. The connector's
shell legs therefore reach only about 38 % of the way through their holes. This has been accepted provisionally, and the
owner still needs to make a final decision.

### 7. Power diodes

**D2 and D3: Nexperia PMEG4010CEJ Schottky diodes, 40 V, 1 A**

D2 comes from USB and D3 comes from the servo supply. Both feed the buck converter's input (`VSYS`), so the control
circuits use the source with the higher voltage.

Each diode also blocks current from flowing back to its source. This keeps USB from powering the servos and keeps the
servo battery from feeding the computer. **Only power for the control circuits passes through these diodes.**

### 8. 3.3 V buck converter

**U2: TI LMR33620C. L1: 1.2 uH. C3 to C8, R7 and R8: supporting parts**

The buck converter efficiently reduces `VSYS` to 3.3 V for the MCU and motion sensor. It switches at 2.1 MHz, and its
supporting parts use the values in TI's datasheet. R7 and R8 set the output to about 3.31 V. It is always on
when `VSYS` has enough voltage.

U2 can accept up to 36 V, but **the board's limit is still 8.4 V** because of the other parts on the servo supply. The A
and B versions of U2 switch at different speeds, so **they are not direct replacements**.

### 9. Servo voltage sensing

**R9: 47k. R10: 10k. C9: 100 nF**

These parts let firmware measure the servo supply voltage, for example to warn when the battery is low. R9 and R10
reduce the voltage to a level the MCU can read, and C9 filters out noise. The result goes to **GPIO40 (ADC0)**.

```text
Servo supply voltage = ADC0 voltage x 5.7
```

At 8.4 V, ADC0 reads about 1.47 V. A reading of 3.3 V would correspond to about 18.8 V, but **this does not raise the
board's 8.4 V limit**. The board does not measure current.

### 10. MCU

**U3: Raspberry Pi RP2354B, QFN-80. C10 to C21: 100 nF decoupling capacitors**

The MCU (microcontroller) runs the firmware. It can read USB, S.BUS and the sensors, and generate the 20 servo signals. Its
2 MB of flash is built in, so the board does not need a separate flash chip. The nearby capacitors help keep its supplies
steady.

| Function | GPIO | Peripheral or direction |
|---|---|---|
| Reserved for telemetry, not connected | GPIO0 | UART0 TX |
| S.BUS | GPIO1 | UART0 RX |
| USB power detection | GPIO2 | Input |
| Status LED | GPIO3 | Output, high turns it on |
| Servos CH1 to CH10 | GPIO4 to GPIO13 | PWM slices 2 to 6 |
| Motion sensor MISO, CS, SCK, MOSI | GPIO20, 21, 22, 23 | SPI0 RX, CSn, SCK, TX |
| Motion sensor INT1, INT2 | GPIO24, GPIO25 | Inputs |
| Servos CH11 to CH20 | GPIO30 to GPIO39 | PWM slices 7 to 11 |
| Servo supply voltage | GPIO40 | ADC0 |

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

There is one hole in each corner. Their centres are **47 mm apart across the board and 53 mm apart along it**.

**All four holes are plated and connected to ground.** Metal screws or standoffs can therefore connect board ground to
whatever the board is mounted on. Use insulating hardware if you do not want that connection.

## Project files

| Location | Contents |
|---|---|
| [Schematic PDF](pcb/export/servo_driver.pdf) | The complete schematic |
| [pcb/](pcb/) | KiCad 10 project |
| [Bill of materials](pcb/export/servo_driver_bom.csv) | Every part, with its manufacturer and LCSC part numbers |
| [pcb/export/jlc/](pcb/export/jlc/) | JLCPCB order files. **Do not order yet.** See [Before ordering](docs/STATUS.md#before-ordering) |
| [design.py](design.py) and [board.yaml](board.yaml) | The circuit, and the board's size, placement and design rules |
| [checks/](checks/) | Automated design checks |
| [tools/readme_image.py](tools/readme_image.py) | Makes the labelled pictures above. Run it again after changing the board |
| [docs/STATUS.md](docs/STATUS.md) | Design decisions, part choices, check results and open work |

> **⚠️ The board is routed by hand.** Do not use `kicad_builder`'s `build` or `all` commands, or its `--overwrite-copper`
> option. They would erase the routing. Read [docs/STATUS.md](docs/STATUS.md) before changing the board.

The project uses a separate tool, `kicad_builder`, and a shared KiCad parts library. Neither is included here. You can
still open the KiCad project without them, but some 3D models will be missing.

The core supply layout is based on Raspberry Pi's minimal board design. See its
[licence](lib/LICENSE-raspberrypi-minimal.txt).
