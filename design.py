"""Servo driver, rev A: RP2354B, 20 servo outputs, S.BUS input, USB-C, XT60 servo power.

Re-envisioned from Riley's bob_servo_control board (RP2354B, 19 servo headers, LIS3DH, LM3940 LDO). Changes:
- The LIS3DH accelerometer is now a Bosch BMI270 accelerometer and gyroscope, as on nerf_board (owner, 2026-11-29).
- Two 8 A 5 V regulators, one for each servo column, and a power switch (owner, 2026-11-30). Links choose each column's
  supply. A column's links share one pad, so only one fits. VBAT is the XT60's supply, +5V_L and +5V_R are
  the regulators' outputs, and VSERVO_L and VSERVO_R are what the two columns get.
- Servo power enters on an XT60 instead of two solder holes, with a TVS and bulk capacitance at the input and at each
  servo column.
- Twenty servo outputs in two columns of ten, one down each long edge. Every output is a hardware PWM channel on its own
  slice and A/B output.
- S.BUS (or any UART receiver) on a servo-style G-V-S header, UART0 RX. S.BUS is inverted: the RP2354's per-pin input
  inversion (GPIO_CTRL.INOVER) handles it, so there is no inverter.
- An ESP32 header (2026-11-30, owner): 4-pin keyed JST-SH type, UART1 and 3.3 V. The ESP32 must run from 3.3 V and take
  its power only from this header.
- The logic runs from an LMR33620C buck (3.8 V to 36 V in) instead of the LM3940 LDO. Its input is diode-ORed from the
  servo supply and USB VBUS, so the MCU runs from either. Neither source can feed the other: USB never powers the servos,
  and a servo battery never reaches the PC.
- USB-C, its ESD array, the RP2354B core regulator, crystal, buttons, SWD pads and status LED are the rc_usb board's.

Parts are chosen for JLCPCB assembly, and each carries its LCSC number (checked live 2026-11-29;
docs/STATUS.md "JLCPCB parts"). JLC fits the SMD parts and the USB-C port. The XT60 and the pin headers are DNP,
soldered by hand, as on rc_usb.

Support parts follow the part they serve, because the order here is a placement input.
"""
from kicad_builder.design import Design as BaseDesign

POWER_FLAG_NETS = ["GND", "VBAT", "VBUS", "VSYS", "+3V3", "+1V1", "VREG_AVDD", "+5V_L", "+5V_R", "VSERVO_L", "VSERVO_R"]   # +3V3 comes through the buck inductor

# Servo supply this rev is designed for (2S LiPo / HV servos). It sets the TVS, the bulk capacitor ratings and the sense
# divider; checks/test_servo_driver.py holds the same numbers.
SERVO_V_MAX = 8.4

# ---- MCU pin map: (package pin, datasheet pin name, net, function used, note), every QFN-80 pin. Pin names are the RP2350
# datasheet's (DS-4 section 14.8); kicad_builder's pinmap checks them against the RP2354B component profile, which is
# also where it learns what each pin can do. Change this table with `pinmap --apply`, not by hand (mcu.py says what each
# signal needs).
# Every servo output is a hardware PWM output of its own: left column CH1 at the top on GPIO4..13 on the west side
# (slices 2..6); right column, numbered on round the board (CH11 at the bottom), GPIO30..39 on the south-east corner and
# east side (slices 7..11).
MCU_PINS = [
    (1, "GPIO4", "SERVO1", "PWM2 A", "servo CH1, left column"),
    (2, "GPIO5", "SERVO2", "PWM2 B", "servo CH2, left column"),
    (3, "GPIO6", "SERVO3", "PWM3 A", "servo CH3, left column"),
    (4, "GPIO7", "SERVO4", "PWM3 B", "servo CH4, left column"),
    (5, "IOVDD", "+3V3", "", ""),
    (6, "GPIO8", "SERVO5", "PWM4 A", "servo CH5, left column"),
    (7, "GPIO9", "SERVO6", "PWM4 B", "servo CH6, left column"),
    (8, "GPIO10", "SERVO7", "PWM5 A", "servo CH7, left column"),
    (9, "GPIO11", "SERVO8", "PWM5 B", "servo CH8, left column"),
    (10, "DVDD", "+1V1", "", ""),
    (11, "GPIO12", "SERVO9", "PWM6 A", "servo CH9, left column"),
    (12, "GPIO13", "SERVO10", "PWM6 B", "servo CH10, left column"),
    (13, "GPIO14", "NC", "", "spare"),
    (14, "GPIO15", "NC", "", "spare"),
    (15, "IOVDD", "+3V3", "", ""),
    (16, "GPIO16", "NC", "", "spare"),
    (17, "GPIO17", "SERVO_EN_L", "GPIO out", "high turns the left 5 V regulator on"),
    (18, "GPIO18", "NC", "", "spare"),
    (19, "GPIO19", "NC", "", "spare"),
    (20, "GPIO20", "IMU_MISO", "SPI0 RX", "BMI270 SDO"),
    (21, "GPIO21", "IMU_CS", "SPI0 CSn", "BMI270 CSB"),
    (22, "GPIO22", "IMU_SCK", "SPI0 SCK", "BMI270 SCx"),
    (23, "GPIO23", "IMU_MOSI", "SPI0 TX", "BMI270 SDx"),
    (24, "IOVDD", "+3V3", "", ""),
    (25, "GPIO24", "IMU_INT1", "GPIO in", "BMI270 INT1"),
    (26, "GPIO25", "IMU_INT2", "GPIO in", "BMI270 INT2"),
    (27, "GPIO26", "NC", "", "spare"),
    (28, "GPIO27", "SERVO_PG_L", "GPIO in", "left 5 V power-good"),
    (29, "IOVDD", "+3V3", "", ""),
    (30, "XIN", "XIN", "", ""),
    (31, "XOUT", "XOUT", "", ""),
    (32, "DVDD", "+1V1", "", ""),
    (33, "SWCLK", "SWCLK", "", ""),
    (34, "SWDIO", "SWDIO", "", ""),
    (35, "RUN", "RUN", "", ""),
    (36, "GPIO28", "SERVO_EN_R", "GPIO out", "high turns the right 5 V regulator on"),
    (37, "GPIO29", "SERVO_PG_R", "GPIO in", "right 5 V power-good"),
    (38, "GPIO30", "SERVO11", "PWM7 A", "servo CH11, right column"),
    (39, "GPIO31", "SERVO12", "PWM7 B", "servo CH12, right column"),
    (40, "GPIO32", "SERVO13", "PWM8 A", "servo CH13, right column"),
    (41, "IOVDD", "+3V3", "", ""),
    (42, "GPIO33", "SERVO14", "PWM8 B", "servo CH14, right column"),
    (43, "GPIO34", "SERVO15", "PWM9 A", "servo CH15, right column"),
    (44, "GPIO35", "SERVO16", "PWM9 B", "servo CH16, right column"),
    (45, "GPIO36", "SERVO17", "PWM10 A", "servo CH17, right column"),
    (46, "GPIO37", "SERVO18", "PWM10 B", "servo CH18, right column"),
    (47, "GPIO38", "SERVO19", "PWM11 A", "servo CH19, right column"),
    (48, "GPIO39", "SERVO20", "PWM11 B", "servo CH20, right column"),
    (49, "GPIO40_ADC0", "VBAT_SENSE", "ADC0", "battery through 47k / 10k and Q1: 1.47 V at 8.4 V"),
    (50, "IOVDD", "+3V3", "", ""),
    (51, "DVDD", "+1V1", "", ""),
    (52, "GPIO41_ADC1", "NC", "", "spare"),
    (53, "GPIO42_ADC2", "ESP_TX", "UART1 TX", "to the ESP32's RX (function F11)"),
    (54, "GPIO43_ADC3", "ESP_RX", "UART1 RX", "from the ESP32's TX (function F11); not 5 V tolerant"),
    (55, "GPIO44_ADC4", "NC", "", "spare"),
    (56, "GPIO45_ADC5", "NC", "", "spare"),
    (57, "GPIO46_ADC6", "NC", "", "spare"),
    (58, "GPIO47_ADC7", "NC", "", "spare"),
    (59, "ADC_AVDD", "+3V3", "", ""),
    (60, "IOVDD", "+3V3", "", ""),
    (61, "VREG_AVDD", "VREG_AVDD", "", ""),
    (62, "VREG_PGND", "GND", "", ""),
    (63, "VREG_LX", "VREG_LX", "", ""),
    (64, "VREG_VIN", "+3V3", "", ""),
    (65, "VREG_FB", "+1V1", "", ""),
    (66, "USB_DM", "MCU_DM", "", ""),
    (67, "USB_DP", "MCU_DP", "", ""),
    (68, "USB_OTP_VDD", "+3V3", "", ""),
    (69, "QSPI_IOVDD", "+3V3", "", ""),
    (70, "QSPI_SD3", "NC", "", "left open"),
    (71, "QSPI_SCLK", "NC", "", "left open"),
    (72, "QSPI_SD0", "NC", "", "left open"),
    (73, "QSPI_SD2", "NC", "", "left open"),
    (74, "QSPI_SD1", "NC", "", "left open"),
    (75, "QSPI_SS", "QSPI_SS", "", ""),
    (76, "IOVDD", "+3V3", "", ""),
    (77, "GPIO0", "NC", "", "spare; UART0 TX, kept free for telemetry"),
    (78, "GPIO1", "SBUS", "UART0 RX", "S.BUS receiver; inverted in the pad (GPIO_CTRL.INOVER)"),
    (79, "GPIO2", "VBUS_SENSE", "GPIO in", "USB attached: VBUS through 10k / 15k"),
    (80, "GPIO3", "STATUS_LED", "GPIO out", "high lights it"),
    (81, "GND", "GND", "", ""),
]

SERVO_SERIES = "330"     # at each servo header: limits current if a signal is shorted to the servo supply
SBUS_SERIES = "1k"       # at the receiver header, as on rc_usb
ESP_SERIES = "1k"        # on both ESP32 signals: limits the current if a cable is wired wrongly

# JLC part of every resistor and ceramic capacitor: (footprint key, value) -> (MPN, LCSC). A value that is not here stops
# the build, so a new one cannot be added without choosing its part. All are JLC basic parts except the 27 and 43.2k.
JLC = {
    ("R0402", "27"): ("UNI-ROYAL 0402WGF270JTCE", "C25100"), ("R0402", "33"): ("UNI-ROYAL 0402WGF330JTCE", "C25105"),
    ("R0402", "330"): ("UNI-ROYAL 0402WGF3300TCE", "C25104"), ("R0402", "1k"): ("UNI-ROYAL 0402WGF1001TCE", "C11702"),
    ("R0402", "5.1k"): ("UNI-ROYAL 0402WGF5101TCE", "C25905"), ("R0402", "10k"): ("UNI-ROYAL 0402WGF1002TCE", "C25744"),
    ("R0402", "15k"): ("UNI-ROYAL 0402WGF1502TCE", "C25756"), ("R0402", "43.2k"): ("UNI-ROYAL 0402WGF4322TCE", "C25894"),
    ("R0402", "30.1k"): ("UNI-ROYAL 0402WGF3012TCE", "C29402"), ("R0402", "73.2k"): ("UNI-ROYAL 0402WGF7322TCE", "C26986"),
    ("R0402", "47k"): ("UNI-ROYAL 0402WGF4702TCE", "C25792"), ("R0402", "100k"): ("UNI-ROYAL 0402WGF1003TCE", "C25741"),
    ("C0402", "150pF"): ("Murata GRM1555C1H151JA01D", "C76951"),        # C0G 50 V
    ("C0402", "15pF"): ("FH 0402CG150J500NT", "C1548"),                 # C0G 50 V
    ("C0402", "100nF"): ("Samsung CL05B104KO5NNNC", "C1525"),           # X7R 16 V
    ("C0402", "4.7uF"): ("Samsung CL05A475MP5NRNC", "C23733"),          # X5R 10 V, on 3.3 V and 1.1 V only
    ("C0402W", "4.7uF"): ("Samsung CL05A475MP5NRNC", "C23733"),
    ("C0603", "100nF 50V"): ("YAGEO CC0603KRX7R9BB104", "C14663"),      # X7R
    ("C0603", "220nF 25V"): ("Samsung CL10B224KA8NNNC", "C21120"),      # X7R
    ("C0603", "1uF 50V"): ("Samsung CL10A105KB8NNNC", "C15849"),        # X5R
    ("C0805", "22uF 25V"): ("Samsung CL21A226MAQNNNE", "C45783"),       # X5R
    ("C1206", "10uF 50V"): ("Samsung CL31A106KBHNNNE", "C13585"),       # X5R; the 25 V X7R part is extended
    ("C1206", "22uF 25V"): ("Samsung CL31A226KAHNNNE", "C12891"),       # X5R
}
HAND = "Through-hole, DNP: not fitted by JLC, soldered by hand"


class Design(BaseDesign):
    # "parts:" is the shared library (C:\Projects\KiCad\parts, records in its parts.yaml).
    FP = {**BaseDesign.FP,
          "USBC": "parts:2171790001_MOL",
          "L2016": "parts:abracon_aota-b201610s3r3-101-t",
          "C0402W": "parts:generic_capc1005x50_wide",
          "QFN80": "Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm_ThermalVias",
          "XTAL3225": "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
          "B3U": "Button_Switch_SMD:SW_SPST_B3U-1000P",
          "HDR3": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
          "SOD323F": "Diode_SMD:D_SOD-323F",
          "TPD1": "TestPoint:TestPoint_Pad_D1.0mm",
          "XT60": "parts:AMASS_XT60PW-M",
          "A768MS": "parts:KEMET_A768_MS",
          "HSOP8": "Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias",
          "FNR4020": "Inductor_SMD:L_Changjiang_FNR4020S",
          "LGA14": "parts:Bosch_BMI270_LGA-14_3x2.5mm_P0.5mm",
          "RPA10": "parts:Texas_RPA0010A_VQFN-HR-10_3x3mm", "FXL1040": "Inductor_SMD:L_Changjiang_FXL1040",
          "R2512": "Resistor_SMD:R_2512_6332Metric", "SOT523": "Package_TO_SOT_SMD:SOT-523",
          "MSK12C02": "Button_Switch_SMD:SW_SPDT_Shouhan_MSK12C02",
          "SH4": "Connector_JST:JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical",
          "HOLE_M3": "MountingHole:MountingHole_3.2mm_M3_Pad"}
    HEIGHT = {**BaseDesign.HEIGHT, "USBC": 3.3, "L2016": 1.0, "C0402W": 0.55, "QFN80": 0.9, "XTAL3225": 0.8,
              "B3U": 1.6, "HDR3": 8.6, "SOD323F": 0.8, "TPD1": 0.0, "XT60": 8.4, "A768MS": 10.5,
              "HSOP8": 1.7, "FNR4020": 2.0, "LGA14": 0.87, "HOLE_M3": 0.0, "RPA10": 1.0, "FXL1040": 4.0, "R2512": 1.0, "SOT523": 0.9,
              "MSK12C02": 1.5, "SH4": 4.9}
    NO_BOM = (*BaseDesign.NO_BOM, "TPD1", "HOLE_M3")

    def R(self, a, b, value, fp="R0402", **kw):
        mpn, lcsc = JLC[(fp, value)]
        return super().R(a, b, value, fp, mpn=mpn, lcsc=lcsc, **kw)

    def C(self, a, b, value, fp="C0402", **kw):
        mpn, lcsc = JLC[(fp, value)]
        return super().C(a, b, value, fp, mpn=mpn, lcsc=lcsc, **kw)


# 5 V servo regulators. TI SLVSGM3B Table 7-2, 500 kHz / 5 V: L 3.3 uH, COUT 2 x 22 uF typical and 10 x 22 uF at most, so
# the 1000 uF capacitors stay on the battery side. RMODE 30.1k: 500 kHz with the higher current limit (Table 6-1).
def servo_regulator(d, s, side):
    n = lambda name: f"{name}_{s}"                                                        # noqa: E731
    d.group(f"reg_{s.lower()}", f"5 V servo regulator, {side} side: TPS56837, 8 A",
            "TI SLVSGM3B Figure 7-1 and Table 7-2, 500 kHz, 5 V. Supports up to 98 % duty, for a nearly empty 2S battery. "
            "A floating EN turns it ON, so 5.1k holds it off until the MCU drives it high. Power-good also reads "
            "high with no battery (Table 6-2), so firmware must check the battery voltage too. Never join the two outputs.")
    d.add("U", "parts:TPS56837RPA", "TPS56837RPAR", "RPA10",
          {1: n("REG_EN"), 2: n("REG_FB"), 3: "GND", 4: n("SERVO_PG"), 5: n("REG_SS"), 6: n("REG_SW"),
           7: n("REG_BOOT"), 8: "VBAT", 9: "GND", 10: n("REG_MODE")},
          tag=n("U_REG"), mpn="TI TPS56837RPAR", lcsc="C22428366")
    d.C("VBAT", "GND", "100nF 50V", "C0603", tag=n("C_REG_HF"), note="At VIN and PGND, closest to the IC")
    d.C("VBAT", "GND", "10uF 50V", "C1206", tag=n("C_REG_IN1"))
    d.C("VBAT", "GND", "10uF 50V", "C1206", tag=n("C_REG_IN2"))
    d.C(n("REG_BOOT"), n("REG_SW"), "100nF 50V", "C0603", tag=n("C_REG_BOOT"))
    d.add("L", "Device:L", "3.3uH", "FXL1040", {1: n("REG_SW"), 2: n("+5V")}, tag=n("L_REG"),
          mpn="Changjiang FXL1040-3R3-M", lcsc="C167229",
          note="JLC: 16 A saturation, 11 A, 11.8 mOhm. The worst-case peak is 12.3 A (11.1 A maximum valley limit plus "
          "1.23 A ripple at 8.4 V). Check the maker's datasheet limits: JLC's Isat can be typical")
    for k in range(1, 5):
        d.C(n("+5V"), "GND", "22uF 25V", "C1206", tag=n(f"C_REG_OUT{k}"))
    d.D("GND", n("+5V"), "SMBJ5.0A", "SMB", lib="Device:D_Zener", tag=n("D_REG"), mpn="MCC SMBJ5.0A-TP",
        lcsc="C129528", note="Limits the voltage when servos feed energy back. It is on the regulator side of the link, so it "
        "is disconnected when the side runs from the battery. Cathode band on 5 V")
    d.R(n("+5V"), n("REG_FB"), "73.2k", "R0402", tag=n("R_REG_FBT"), note="0.6 V x (1 + 73.2/10) = 4.99 V")
    d.C(n("+5V"), n("REG_FB"), "150pF", "C0402", tag=n("C_REG_FF"), note="Feedforward, Table 7-2: 100 to 200 pF. C0G")
    d.R(n("REG_FB"), "GND", "10k", "R0402", tag=n("R_REG_FBB"))
    d.R(n("REG_MODE"), "GND", "30.1k", "R0402", tag=n("R_REG_MODE"), note="500 kHz, 9.6 A typical valley limit")
    d.C(n("REG_SS"), "GND", "100nF", "C0402", tag=n("C_REG_SS"), note="10 ms soft start: 100 nF x 0.6 V / 6 uA")
    d.R(n("SERVO_EN"), n("REG_EN"), "1k", "R0402", tag=n("R_REG_EN"))
    d.R(n("REG_EN"), "GND", "5.1k", "R0402", tag=n("R_REG_PD"),
        note="Off by default. Below EN's 1.0 V minimum off threshold even with RP2350-E9 leakage (about 0.6 V at "
        "120 uA). High: 2.76 V, against 1.26 V needed")
    d.R("+3V3", n("SERVO_PG"), "10k", "R0402", tag=n("R_REG_PG"), note="Power-good pull-up")


def build():
    d = Design()

    # =====================================================================================
    d.sheet("power", "Servo power, USB and the 3.3 V buck")
    # =====================================================================================
    d.group("input", "Servo power input",
            f"XT60, servo supply up to {SERVO_V_MAX} V (2S LiPo or HV servos). The battery feeds both "
            "5 V servo regulators and the 3.3 V buck. The TVS clamps the "
            "servos' back-EMF and plug-in transients. The XT60 is keyed; there is no reverse-polarity FET.")
    d.add("J", "Connector_Generic:Conn_01x02", "XT60PW-M", "XT60", {1: "GND", 2: "VBAT"}, tag="J_PWR",
          mpn="AMASS XT60PW-M", lcsc="C98732", dnp=True, note=f"{HAND}. Male, as on an ESC: the battery's female plug keeps its live contacts covered. "
          "Pin 2 is + and pin 1 is -, as the footprint's silkscreen marks them (owner, 2026-11-24: pin 1 had been wired +). "
          "The housing's chamfered end is over pin 1")
    d.D("GND", "VBAT", "SMBJ9.0A", "SMB", lib="Device:D_Zener", tag="D_TVS",
        mpn="MCC SMBJ9.0A-TP", lcsc="C914407",
        note="Unidirectional TVS, 600 W. MCC datasheet: 9.0 V standoff (above the 8.4 V maximum), 15.4 V clamp at 39 A. "
        "Cathode band on VBAT")
    d.CP("VBAT", "GND", "1000uF 16V", "A768MS", tag="C_BULK1", mpn="Panasonic 16SVF1000MX", lcsc="C3274494",
         note="OS-CON polymer, size F10, 10.5 mm tall at most. Panasonic SVF: 16 V, ESR 16 mOhm, ripple 4.3 A rms at "
         "100 kHz. Same base and terminals as the KEMET A768MS108M1CLAE015 it replaces (JLC had 3), which also fits "
         "these pads. Pad 1 (+) is the end with the chamfered base")
    d.CP("VBAT", "GND", "1000uF 16V", "A768MS", tag="C_BULK2", mpn="Panasonic 16SVF1000MX", lcsc="C3274494",
         note="Second bulk capacitor, other side of the XT60")

    d.group("usb", "USB-C device port", "As rc_usb: USB 2.0 full speed, 5.1k on each CC pin, ESD array at the "
            "connector, the shell soldered and grounded. VBUS feeds only the logic supply, through D_USB.")
    d.add("J", "parts:USB_C_2171790001", "2171790001", "USBC",
          {"A4/B9": "VBUS", "B4/A9": "VBUS", "A5": "CC1", "B5": "CC2", "A1/B12": "GND", "B1/A12": "GND",
           "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM", "S": "GND"},
          tag="J_USB", mpn="Molex 217179-0001", lcsc="C3197684")
    # Flow-through, with ST's land pattern (kicad_builder Design.usb_esd; ST DS4260 rev 7, Figures 15 and 17): each line
    # comes in from USB-C at one pin and leaves for its series resistor at the opposite one, on its own net. The part joins
    # pins 1-6 and 3-4 inside, so the two ends of a line are interchangeable. Here USB-C feeds pins 6 and 4, the mirror of
    # usb_esd's 1 and 3: with VBUS (pin 5) in the row facing USB-C, VBUS leaves between the pad rows to R_VBUS_TOP's side
    # and GND drops to its own via, which this corner has room for only that way round (2026-12-02).
    d.add("U", "Power_Protection:USBLC6-2P6", "USBLC6-2P6", "USBLC6_P6",
          {6: "USB_DP", 1: "ESD_DP", 4: "USB_DM", 3: "ESD_DM", 5: "VBUS", 2: "GND"},
          tag="U_ESD", mpn="ST USBLC6-2P6", lcsc="C15999", note="Place at the connector, before the series resistors")
    d.R("CC1", "GND", "5.1k", "R0402")
    d.R("CC2", "GND", "5.1k", "R0402")
    d.R("ESD_DP", "MCU_DP", "27", "R0402", tag="R_DP", note="Place at the MCU")
    d.R("ESD_DM", "MCU_DM", "27", "R0402", tag="R_DM", note="Place at the MCU")
    d.R("VBUS", "VBUS_SENSE", "10k", "R0402", tag="R_VBUS_TOP",
        note="USB attached: 5.25 V reads 3.15 V. A self-powered device connects its D+ pull-up only while VBUS is present")
    d.R("VBUS_SENSE", "GND", "15k", "R0402", tag="R_VBUS_BOT")
    # VSYS is the higher of the battery (VBAT) and USB VBUS, less one Schottky drop. It feeds the buck.
    # Each diode blocks the other source: no servo current from USB, no servo battery on the PC.
    d.D("VBUS", "VSYS", "PMEG4010CEJ", "SOD323F", lib="Device:D_Schottky", tag="D_USB",
        mpn="Nexperia PMEG4010CEJ", lcsc="C50704", note="1 A 40 V Schottky, as rc_usb. Anode on USB VBUS, cathode on VSYS. "
        "VSYS is about 4.6 V on USB alone")

    d.group("buck", "3.3 V buck: LMR33620C (2.1 MHz), TI SNVSAW1E Table 9-2 row 2100 kHz / 3.3 V",
            "Input VSYS: the battery through D_SERVO, ORed with USB through D_USB. "
            "L 1.2 uH, COUT 2 x 22 uF, RFBT 100k, RFBB 43.2k, CIN 10 uF + CHF 220 nF, CBOOT 100 nF, CVCC 1 uF, CFF "
            "open. Regulates 3.3 V from 3.8 V to 36 V (section 7.6), so from USB alone or any servo battery. EN is the power "
            "switch; PG unused. Same part as the kiln controller V2.")
    d.D("VBAT", "VSYS", "PMEG4010CEJ", "SOD323F", lib="Device:D_Schottky", tag="D_SERVO",
        mpn="Nexperia PMEG4010CEJ", lcsc="C50704", note="Anode on the battery (VBAT), cathode on VSYS")
    d.add("U", "Regulator_Switching:LMR33620CDDA", "LMR33620CDDAR", "HSOP8",
          {1: "GND", 2: "VSYS", 3: "BUCK_EN", 4: "NC", 5: "BUCK_FB", 6: "BUCK_VCC", 7: "BUCK_BOOT", 8: "BUCK_SW",
           9: "GND"}, tag="U_BUCK", mpn="TI LMR33620CDDAR", lcsc="C2070921",
          note="JLC had only 64 on 2026-11-29: check its stock before ordering")
    d.C("VSYS", "GND", "10uF 50V", "C1206", tag="C_BUCK_IN", note="CIN, Table 9-2")
    d.C("VSYS", "GND", "220nF 25V", "C0603", tag="C_BUCK_HF", note="CHF, Table 9-2: at the VIN pin")
    d.C("BUCK_BOOT", "BUCK_SW", "100nF 50V", "C0603", tag="C_BOOT", note="CBOOT, Table 9-2")
    d.C("BUCK_VCC", "GND", "1uF 50V", "C0603", tag="C_VCC", note="CVCC, Table 9-2")
    d.add("L", "Device:L", "1.2uH", "FNR4020", {1: "BUCK_SW", 2: "+3V3"}, tag="L_BUCK",
          mpn="Changjiang FNR4020S1R2NT", lcsc="C167823",
          note="Table 9-2, 2100 kHz / 3.3 V. 1.2 uH +-30 %, DCR 38 mOhm max, Isat 5.1 A and Irms 2.15 A (the datasheet's "
          "limits, not its typical figures). Isat is above the LMR33620's 4 A maximum high-side limit (TI 7.5, 9.2.2.4). "
          "The Bourns SRN4018BTA-1R2Y it replaces was not (3.7 A typ), and JLC does not stock it")
    d.R("+3V3", "BUCK_FB", "100k", "R0402", tag="R_FBT", note="RFBT, Table 9-2")
    d.R("BUCK_FB", "GND", "43.2k", "R0402", tag="R_FBB", note="RFBB, Table 9-2: 1 V x (1 + 100/43.2) = 3.31 V")
    d.C("+3V3", "GND", "22uF 25V", "C1206", tag="C_BUCK_OUT1", note="COUT, Table 9-2: 2 x 22 uF rated")
    d.C("+3V3", "GND", "22uF 25V", "C1206", tag="C_BUCK_OUT2", note="COUT, Table 9-2")

    d.group("sense", "Battery sense", "47k / 10k, then Q1 (isolation) into ADC0: 1.47 V at 8.4 V.")
    d.R("VBAT", "VBAT_DIV", "47k", "R0402", tag="R_VS_TOP")
    d.R("VBAT_DIV", "GND", "10k", "R0402", tag="R_VS_BOT")
    d.C("VBAT_DIV", "GND", "100nF", "C0402", tag="C_VS")

    # =====================================================================================
    d.sheet("mcu", "RP2354B")
    # =====================================================================================
    d.group("mcu", "RP2354B", "2 MB flash in package. As rc_usb. Unused GPIO, QSPI data pins are left open.")
    pins = {n: net for n, _, net, _, _ in MCU_PINS if net != "NC"}
    d.add("U", "MCU_RaspberryPi:RP2354B", "RP2354B", "QFN80", pins, tag="U_MCU", mpn="Raspberry Pi RP2354B",
          lcsc="C39843328")
    for _ in range(9):                                    # IOVDD x8, ADC_AVDD
        d.C("+3V3", "GND", "100nF", "C0402")
    d.C("+3V3", "GND", "100nF", "C0402", tag="C_USBVDD", note="Shared by USB_OTP_VDD and QSPI_IOVDD, as Raspberry Pi does")
    d.C("+1V1", "GND", "100nF", "C0402")
    d.C("+1V1", "GND", "100nF", "C0402")
    d.C("+1V1", "GND", "4.7uF", "C0402", tag="C_DVDD2", note="Second VOUT capacitor, datasheet 6.3.8.1")
    d.add("Y", "Device:Crystal_GND24", "12MHz", "XTAL3225", {1: "XIN", 2: "GND", 3: "XTAL_OUT", 4: "GND"},
          tag="Y_XTAL", mpn="Abracon ABM8-272-T3", lcsc="C20625731",
          note="10 pF load, 50 ohm ESR: Raspberry Pi's reference crystal, now at JLC. rc_usb's 20 pF basic part (C9002) "
          "has less start-up margin")
    d.R("XOUT", "XTAL_OUT", "1k", "R0402", tag="R_XOUT")
    d.C("XIN", "GND", "15pF", "C0402", note="C0G")
    d.C("XTAL_OUT", "GND", "15pF", "C0402", note="C0G")

    d.group("vreg", "RP2354 core regulator", "Parts, positions and copper copied from the Raspberry Pi minimal board, "
            "as rc_usb.")
    d.add("L", "Device:L", "3.3uH", "L2016", {1: "+1V1", 2: "VREG_LX"}, tag="L_VREG",
          mpn="Abracon AOTA-B201610S3R3-101-T", lcsc="C42411119",
          note="Polarity-marked: orientation is part of the design, so check the mark in JLC's preview. Raspberry Pi's "
          "reference part, now at JLC (rc_usb has an unmarked substitute)")
    d.C("+3V3", "GND", "4.7uF", "C0402W", tag="C_VIN")
    d.C("+1V1", "GND", "4.7uF", "C0402W", tag="C_VOUT")
    d.C("VREG_AVDD", "GND", "4.7uF", "C0402", tag="C_AVDD")
    d.R("+3V3", "VREG_AVDD", "33", "R0402", tag="R_AVDD")

    d.group("buttons", "BOOT and RESET", "Hold BOOT and press RESET for the USB bootloader.")
    d.R("QSPI_SS", "BOOT_N", "1k", "R0402", tag="R_BOOT")
    d.add("SW", "Switch:SW_Push", "BOOT", "B3U", {1: "BOOT_N", 2: "GND"}, tag="SW_BOOT", mpn="Omron B3U-1000P", lcsc="C231329")
    d.add("SW", "Switch:SW_Push", "RESET", "B3U", {1: "RUN", 2: "RST_R"}, tag="SW_RST", mpn="Omron B3U-1000P", lcsc="C231329")
    d.R("RST_R", "GND", "1k", "R0402", tag="R_RST")

    d.group("led", "Status LED", "GPIO3 high lights it.")
    # KT-0805G drops 2.6 to 3.1 V: (3.3 - 2.6..3.1) / 330 = 0.6 to 2 mA, as rc_usb. 1k gave 0.2 to 0.7 mA.
    d.R("STATUS_LED", "LED_A", "330", "R0402", tag="R_LED")
    d.LED("LED_A", "GND", "green", "LED0805", tag="D_LED", mpn="KENTO KT-0805G", lcsc="C2297",
          note="JLC basic. Cathode is the end with the green mark: KENTO's pin 2, KiCad's pad 1")

    # Pins: BST-BMI270-DS000-08 Table 22 (SPI4W) and section 7.2.2. OCSB and OSDO serve only the unused OIS interface.
    d.group("imu", "IMU (BMI270)",
            "On SPI0, 4-wire, 10 MHz at most. ASDx and ASCx are left open: Bosch says never to connect them to ground. "
            "It starts in I2C mode, and a rising edge on CSB selects SPI, so firmware starts with a dummy read. "
            "Firmware must load Bosch's 8 KB configuration file after every power-up or soft reset.")
    d.add("U", "parts:BMI270_SPI", "BMI270", "LGA14",
          {1: "IMU_MISO", 2: "NC", 3: "NC", 4: "IMU_INT1", 5: "+3V3", 6: "GND", 7: "GND", 8: "+3V3", 9: "IMU_INT2",
           10: "NC", 11: "NC", 12: "IMU_CS", 13: "IMU_SCK", 14: "IMU_MOSI"}, tag="U_IMU", mpn="Bosch BMI270",
          lcsc="C2836813")
    d.C("+3V3", "GND", "100nF", "C0402", tag="C_IMU_VDDIO", note="VDDIO (pin 5), section 7.2")
    d.C("+3V3", "GND", "100nF", "C0402", tag="C_IMU_VDD", note="VDD (pin 8), section 7.2")

    d.group("debug", "SWD debug pads", "Bottom side, 1 mm pads, as rc_usb.")
    for net, name in (("SWCLK", "SWCLK"), ("SWDIO", "SWDIO"), ("GND", "GND"), ("+3V3", "3V3")):
        d.add("TP", "Connector:TestPoint", name, "TPD1", {1: net}, tag=f"TP_{name}")

    d.group("mounting", "M3 mounting holes", "Plated, on ground.")
    for corner in ("NW", "NE", "SW", "SE"):
        d.add("H", "Mechanical:MountingHole_Pad", "M3", "HOLE_M3", {1: "GND"}, tag=f"H_{corner}")

    # =====================================================================================
    d.sheet("io", "Receiver, ESP32 and servo outputs")
    # =====================================================================================
    d.group("sbus", "S.BUS receiver input",
            "G-V-S, power in the middle as on a servo lead. The receiver runs from VSERVO_L, the left servo rail "
            "(servo bus, owner 2026-11-25): 5 V, or the battery if the left side is linked to it. It is off when that rail is off. "
            "1k series resistor at the header, which also limits the current into an unpowered receiver's output.")
    d.add("J", "Connector_Generic:Conn_01x03", "SBUS", "HDR3", {1: "GND", 2: "VSERVO_L", 3: "SBUS_IN"}, tag="J_SBUS",
          mpn="BOOMELE 2.54-1*3P", lcsc="C49257", dnp=True, note=HAND)
    d.R("SBUS_IN", "SBUS", SBUS_SERIES, "R0402", tag="R_SBUS")

    for side, first, title in (("servo_left", 1, "Servo outputs 1 to 10, left edge"),
                               ("servo_right", 11, "Servo outputs 11 to 20, right edge")):
        d.group(side, title, f"Each header is G-V-S from the board edge inward: ground outermost, the servo supply in "
                f"the middle, the signal innermost. {SERVO_SERIES} ohm in series at each header. The servo supply "
                f"reaches the column from its link (sheet 5) on F.Cu and In2, and returns on B.Cu, In1 and F.Cu.")
        for ch in range(first, first + 10):
            d.add("J", "Connector_Generic:Conn_01x03", f"SERVO{ch}", "HDR3",
                  {1: "GND", 2: "VSERVO_L" if side == "servo_left" else "VSERVO_R", 3: f"SERVO{ch}_OUT"}, tag=f"J_S{ch}",
                  mpn="BOOMELE 2.54-1*3P", lcsc="C49257", dnp=True, note=HAND)
            d.R(f"SERVO{ch}_OUT", f"SERVO{ch}", SERVO_SERIES, "R0402", tag=f"R_S{ch}")

    # =====================================================================================
    d.sheet("servo5", "5 V servo regulators, servo power links and the power switch")
    # =====================================================================================
    # Last, so that every earlier part keeps its reference number.
    for s, side in (("L", "left"), ("R", "right")):
        servo_regulator(d, s, side)

    d.group("links", "Servo power links: one source for each side",
            "Each side has one shared solder pad (its VSERVO rail), and every link position for that side ends on that pad, so "
            "only one link fits. Left: 5 V regulator or battery. Right: 5 V regulator, battery or the left side. "
            "No combination joins two sources. Fitted: JP1 and JP3. To change a side, REMOVE its link before "
            "fitting another. Never bridge the pads with wire or solder.")
    for a, b, tag, fitted, note in (
            ("+5V_L", "VSERVO_L", "JP_REG_L", True, "Left side from its own 5 V regulator"),
            ("VBAT", "VSERVO_L", "JP_BAT_L", False, "Left side from the battery, bypassing the regulator"),
            ("+5V_R", "VSERVO_R", "JP_REG_R", True, "Right side from its own 5 V regulator"),
            ("VBAT", "VSERVO_R", "JP_BAT_R", False, "Right side from the battery, bypassing the regulator"),
            ("VSERVO_L", "VSERVO_R", "JP_LR", False, "Right side from the left side: one regulator for all 20 servos, "
             "8 A in total. If the left side is on the battery, so is the right")):
        d.add("JP", "Device:R", "0R 100A", "R2512", {1: a, 2: b}, tag=tag, mpn="Milliohm HoT2512D-2W-0R",
              lcsc="C556650", dnp=not fitted,
              note=note + (". Metal link, 100 A maximum (datasheet)" if fitted else ". DNP: fit only after removing "
                           "the side's fitted link"))

    d.group("power_sw", "Power switch",
            "OFF grounds the 3.3 V buck's EN pin. The MCU then has no power, and the pull-downs turn off both 5 V "
            "regulators. It works on battery and on USB. The switch carries only about 0.1 mA. ON leaves the contact "
            "open, so vibration cannot turn the board off. Battery-fed sides stay live. OFF still draws a little current, so "
            "unplug the battery for storage.")
    d.R("VSYS", "BUCK_EN", "100k", "R0402", tag="R_EN", note="Place at the buck's EN pin")
    d.add("SW", "Switch:SW_SPDT", "POWER", "MSK12C02", {1: "GND", 2: "BUCK_EN", 3: "NC"}, tag="SW_PWR",
          mpn="SHOU HAN MSK12C02", lcsc="C431540",
          note="12 V 50 mA. Datasheet contact diagram: with the slider on the pin 3 side, pins 2 and 3 connect (ON). On "
          "the pin 1 side, 2 and 1 connect (OFF). Check with a meter on the first board")

    d.group("sense_iso", "Battery sense isolation",
            "GPIO40 is not 5 V tolerant. With no IOVDD its limit is 0.5 V (RP2350 DS-4 14.9.1), but the divider gives "
            "1.47 V when the battery is connected and the board is off. The FET passes it only while +3V3 is on.")
    d.add("Q", "Transistor_FET:DMG1012T", "DMG1012T", "SOT523", {1: "+3V3", 2: "VBAT_SENSE", 3: "VBAT_DIV"},
          tag="Q_VS", mpn="Diodes DMG1012T-7", lcsc="C20512",
          note="VGS(th) 1 V max. The gate is at least 1.8 V above the source at 8.4 V. Its body diode blocks current from the "
          "divider to the ADC pin when off")

    # =====================================================================================
    d.sheet("io", "Receiver, ESP32 and servo outputs")
    # =====================================================================================
    # Back on the io sheet, but still last: the references above stay as they are.
    d.group("esp32", "ESP32 header: 3.3 V power and UART1",
            "For an ESP32 that runs from 3.3 V, powered ONLY from this header. GPIO42 and GPIO43 are not 5 V tolerant, and "
            "with no IOVDD their limit is 0.5 V (RP2350 DS-4 14.9.1). Sharing +3V3 keeps the ESP32 off whenever the MCU "
            "is off. Unplug it before using the ESP32's own USB. TX and RX are this board's names. GND and 3.3 V are in the same "
            "order as on Qwiic, but this is a UART, not I2C. The low-battery cutoff does not turn the ESP32 off.")
    d.add("J", "Connector_Generic_MountingPin:Conn_01x04_MountingPin", "ESP32", "SH4",
          {1: "GND", 2: "+3V3", 3: "ESP_TX_OUT", 4: "ESP_RX_IN", "MP": "GND"}, tag="J_ESP",
          mpn="CJT A1002WV-S-4P", lcsc="C239513",
          note="JST-SH type, vertical, 1 A per contact (CJT). Its drawing has the same pads, body size and pin 1 end as "
          "JST's BM04B-SRSS-TB (JLC had 0 on 2026-11-30), which fits too. CJT names only its own A1002 plug: test a JST SHR-04V-S plug")
    d.C("+3V3", "GND", "22uF 25V", "C0805", tag="C_ESP", note="At the header, for Wi-Fi current bursts. The buck then has 3 x 22 uF. "
        "TI allows about 10 times the design value, at most 1000 uF (SNVSAW1E)")
    d.R("ESP_TX", "ESP_TX_OUT", ESP_SERIES, "R0402", tag="R_ESP_TX")
    d.R("ESP_RX_IN", "ESP_RX", ESP_SERIES, "R0402", tag="R_ESP_RX")
    return d
