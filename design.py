"""Servo driver, rev A: RP2354B, 20 servo outputs, S.BUS input, USB-C, XT60 servo power.

Re-envisioned from Riley's bob_servo_control board (RP2354B, 19 servo headers, LIS3DH, LM3940 LDO). Changes:
- The LIS3DH accelerometer is now a Bosch BMI270 accelerometer and gyroscope, as on nerf_board (owner, 2026-11-29).
- Servo power enters on an XT60 instead of two solder holes, with a TVS and bulk capacitance at the input and at each
  servo column.
- Twenty servo outputs in two columns of ten, one down each long edge. Every output is a hardware PWM channel on its own
  slice and A/B output.
- S.BUS (or any UART receiver) on a servo-style G-V-S header, UART0 RX. S.BUS is inverted: the RP2354's per-pin input
  inversion (GPIO_CTRL.INOVER) handles it, so there is no inverter.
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

POWER_FLAG_NETS = ["GND", "VSERVO", "VBUS", "VSYS", "+3V3", "+1V1", "VREG_AVDD"]   # +3V3 comes through the buck inductor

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
    (17, "GPIO17", "NC", "", "spare"),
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
    (28, "GPIO27", "NC", "", "spare"),
    (29, "IOVDD", "+3V3", "", ""),
    (30, "XIN", "XIN", "", ""),
    (31, "XOUT", "XOUT", "", ""),
    (32, "DVDD", "+1V1", "", ""),
    (33, "SWCLK", "SWCLK", "", ""),
    (34, "SWDIO", "SWDIO", "", ""),
    (35, "RUN", "RUN", "", ""),
    (36, "GPIO28", "NC", "", "spare"),
    (37, "GPIO29", "NC", "", "spare"),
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
    (49, "GPIO40_ADC0", "VSERVO_SENSE", "ADC0", "servo supply through 47k / 10k: 1.48 V at 8.4 V"),
    (50, "IOVDD", "+3V3", "", ""),
    (51, "DVDD", "+1V1", "", ""),
    (52, "GPIO41_ADC1", "NC", "", "spare"),
    (53, "GPIO42_ADC2", "NC", "", "spare"),
    (54, "GPIO43_ADC3", "NC", "", "spare"),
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

# JLC part of every resistor and ceramic capacitor: (footprint key, value) -> (MPN, LCSC). A value that is not here stops
# the build, so a new one cannot be added without choosing its part. All are JLC basic parts except the 27 and 43.2k.
JLC = {
    ("R0402", "27"): ("UNI-ROYAL 0402WGF270JTCE", "C25100"), ("R0402", "33"): ("UNI-ROYAL 0402WGF330JTCE", "C25105"),
    ("R0402", "330"): ("UNI-ROYAL 0402WGF3300TCE", "C25104"), ("R0402", "1k"): ("UNI-ROYAL 0402WGF1001TCE", "C11702"),
    ("R0402", "5.1k"): ("UNI-ROYAL 0402WGF5101TCE", "C25905"), ("R0402", "10k"): ("UNI-ROYAL 0402WGF1002TCE", "C25744"),
    ("R0402", "15k"): ("UNI-ROYAL 0402WGF1502TCE", "C25756"), ("R0402", "43.2k"): ("UNI-ROYAL 0402WGF4322TCE", "C25894"),
    ("R0402", "47k"): ("UNI-ROYAL 0402WGF4702TCE", "C25792"), ("R0402", "100k"): ("UNI-ROYAL 0402WGF1003TCE", "C25741"),
    ("C0402", "15pF"): ("FH 0402CG150J500NT", "C1548"),                 # C0G 50 V
    ("C0402", "100nF"): ("Samsung CL05B104KO5NNNC", "C1525"),           # X7R 16 V
    ("C0402", "4.7uF"): ("Samsung CL05A475MP5NRNC", "C23733"),          # X5R 10 V, on 3.3 V and 1.1 V only
    ("C0402W", "4.7uF"): ("Samsung CL05A475MP5NRNC", "C23733"),
    ("C0603", "100nF 50V"): ("YAGEO CC0603KRX7R9BB104", "C14663"),      # X7R
    ("C0603", "220nF 25V"): ("Samsung CL10B224KA8NNNC", "C21120"),      # X7R
    ("C0603", "1uF 50V"): ("Samsung CL10A105KB8NNNC", "C15849"),        # X5R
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
          "SOT666": "Package_TO_SOT_SMD:SOT-666",
          "SOD323F": "Diode_SMD:D_SOD-323F",
          "TPD1": "TestPoint:TestPoint_Pad_D1.0mm",
          "XT60": "parts:AMASS_XT60PW-M",
          "A768MS": "parts:KEMET_A768_MS",
          "HSOP8": "Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias",
          "FNR4020": "Inductor_SMD:L_Changjiang_FNR4020S",
          "LGA14": "parts:Bosch_BMI270_LGA-14_3x2.5mm_P0.5mm",
          "HOLE_M3": "MountingHole:MountingHole_3.2mm_M3_Pad"}
    HEIGHT = {**BaseDesign.HEIGHT, "USBC": 3.3, "L2016": 1.0, "C0402W": 0.55, "QFN80": 0.9, "XTAL3225": 0.8,
              "B3U": 1.6, "HDR3": 8.6, "SOT666": 0.6, "SOD323F": 0.8, "TPD1": 0.0, "XT60": 8.4, "A768MS": 10.5,
              "HSOP8": 1.7, "FNR4020": 2.0, "LGA14": 0.87, "HOLE_M3": 0.0}
    NO_BOM = (*BaseDesign.NO_BOM, "TPD1", "HOLE_M3")

    def R(self, a, b, value, fp="R0402", **kw):
        mpn, lcsc = JLC[(fp, value)]
        return super().R(a, b, value, fp, mpn=mpn, lcsc=lcsc, **kw)

    def C(self, a, b, value, fp="C0402", **kw):
        mpn, lcsc = JLC[(fp, value)]
        return super().C(a, b, value, fp, mpn=mpn, lcsc=lcsc, **kw)


def build():
    d = Design()

    # =====================================================================================
    d.sheet("power", "Servo power, USB and the 3.3 V buck")
    # =====================================================================================
    d.group("input", "Servo power input",
            f"XT60, servo supply up to {SERVO_V_MAX} V (2S LiPo or HV servos). The servo current runs straight from the "
            "connector to the two header columns on wide copper and never passes a diode. The TVS clamps the "
            "servos' back-EMF and plug-in transients. The XT60 is keyed; there is no reverse-polarity FET.")
    d.add("J", "Connector_Generic:Conn_01x02", "XT60PW-M", "XT60", {1: "GND", 2: "VSERVO"}, tag="J_PWR",
          mpn="AMASS XT60PW-M", lcsc="C98732", dnp=True, note=f"{HAND}. Male, as on an ESC: the battery's female plug keeps its live contacts covered. "
          "Pin 2 is + and pin 1 is -, as the footprint's silkscreen marks them (owner, 2026-11-24: pin 1 had been wired +). "
          "The housing's chamfered end is over pin 1")
    d.D("GND", "VSERVO", "SMBJ9.0A", "SMB", lib="Device:D_Zener", tag="D_TVS",
        mpn="MCC SMBJ9.0A-TP", lcsc="C914407",
        note="Unidirectional TVS, 600 W. MCC datasheet: 9.0 V standoff (above the 8.4 V maximum), 15.4 V clamp at 39 A. "
        "Cathode band on VSERVO")
    d.CP("VSERVO", "GND", "1000uF 16V", "A768MS", tag="C_BULK1", mpn="Panasonic 16SVF1000MX", lcsc="C3274494",
         note="OS-CON polymer, size F10, 10.5 mm tall at most. Panasonic SVF: 16 V, ESR 16 mOhm, ripple 4.3 A rms at "
         "100 kHz. Same base and terminals as the KEMET A768MS108M1CLAE015 it replaces (JLC had 3), which also fits "
         "these pads. Pad 1 (+) is the end with the chamfered base")
    d.CP("VSERVO", "GND", "1000uF 16V", "A768MS", tag="C_BULK2", mpn="Panasonic 16SVF1000MX", lcsc="C3274494",
         note="Second bulk capacitor, other side of the XT60")

    d.group("usb", "USB-C device port", "As rc_usb: USB 2.0 full speed, 5.1k on each CC pin, ESD array at the "
            "connector, the shell soldered and grounded. VBUS feeds only the logic supply, through D_USB.")
    d.add("J", "parts:USB_C_2171790001", "2171790001", "USBC",
          {"A4/B9": "VBUS", "B4/A9": "VBUS", "A5": "CC1", "B5": "CC2", "A1/B12": "GND", "B1/A12": "GND",
           "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM", "S": "GND"},
          tag="J_USB", mpn="Molex 217179-0001", lcsc="C3197684")
    d.add("U", "Power_Protection:USBLC6-2P6", "USBLC6-2P6", "SOT666",
          {1: "USB_DP", 6: "USB_DP", 3: "USB_DM", 4: "USB_DM", 5: "VBUS", 2: "GND"},
          tag="U_ESD", mpn="ST USBLC6-2P6", lcsc="C15999", note="Place at the connector, before the series resistors")
    d.R("CC1", "GND", "5.1k", "R0402")
    d.R("CC2", "GND", "5.1k", "R0402")
    d.R("USB_DP", "MCU_DP", "27", "R0402", tag="R_DP", note="Place at the MCU")
    d.R("USB_DM", "MCU_DM", "27", "R0402", tag="R_DM", note="Place at the MCU")
    d.R("VBUS", "VBUS_SENSE", "10k", "R0402", tag="R_VBUS_TOP",
        note="USB attached: 5.25 V reads 3.15 V. A self-powered device connects its D+ pull-up only while VBUS is present")
    d.R("VBUS_SENSE", "GND", "15k", "R0402", tag="R_VBUS_BOT")
    # VSYS is the higher of the servo supply and USB VBUS, less one Schottky drop. It feeds the buck.
    # Each diode blocks the other source: no servo current from USB, no servo battery on the PC.
    d.D("VBUS", "VSYS", "PMEG4010CEJ", "SOD323F", lib="Device:D_Schottky", tag="D_USB",
        mpn="Nexperia PMEG4010CEJ", lcsc="C50704", note="1 A 40 V Schottky, as rc_usb. Anode on USB VBUS, cathode on VSYS. "
        "VSYS is about 4.6 V on USB alone")

    d.group("buck", "3.3 V buck: LMR33620C (2.1 MHz), TI SNVSAW1E Table 9-2 row 2100 kHz / 3.3 V",
            "Input VSYS: the servo supply through D_SERVO, ORed with USB through D_USB. "
            "L 1.2 uH, COUT 2 x 22 uF, RFBT 100k, RFBB 43.2k, CIN 10 uF + CHF 220 nF, CBOOT 100 nF, CVCC 1 uF, CFF "
            "open. Regulates 3.3 V from 3.8 V to 36 V (section 7.6), so from USB alone or any servo battery. EN tied "
            "to VIN; PG unused. Same part as the kiln controller V2.")
    d.D("VSERVO", "VSYS", "PMEG4010CEJ", "SOD323F", lib="Device:D_Schottky", tag="D_SERVO",
        mpn="Nexperia PMEG4010CEJ", lcsc="C50704", note="Anode on the servo supply, cathode on VSYS")
    d.add("U", "Regulator_Switching:LMR33620CDDA", "LMR33620CDDAR", "HSOP8",
          {1: "GND", 2: "VSYS", 3: "VSYS", 4: "NC", 5: "BUCK_FB", 6: "BUCK_VCC", 7: "BUCK_BOOT", 8: "BUCK_SW",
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

    d.group("sense", "Servo supply sense", "47k / 10k into ADC0: 18.8 V full scale, 1.48 V at 8.4 V.")
    d.R("VSERVO", "VSERVO_SENSE", "47k", "R0402", tag="R_VS_TOP")
    d.R("VSERVO_SENSE", "GND", "10k", "R0402", tag="R_VS_BOT")
    d.C("VSERVO_SENSE", "GND", "100nF", "C0402", tag="C_VS")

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
    d.sheet("io", "Receiver and servo outputs")
    # =====================================================================================
    d.group("sbus", "S.BUS receiver input",
            "G-V-S, power in the middle as on a servo lead. The receiver runs from VSERVO, as on an ordinary servo "
            "bus (owner, 2026-11-25): it sees the servo battery voltage (up to 8.4 V) and is off on USB alone. "
            "1k series resistor at the header, which also limits the current into an unpowered receiver's output.")
    d.add("J", "Connector_Generic:Conn_01x03", "SBUS", "HDR3", {1: "GND", 2: "VSERVO", 3: "SBUS_IN"}, tag="J_SBUS",
          mpn="BOOMELE 2.54-1*3P", lcsc="C49257", dnp=True, note=HAND)
    d.R("SBUS_IN", "SBUS", SBUS_SERIES, "R0402", tag="R_SBUS")

    for side, first, title in (("servo_left", 1, "Servo outputs 1 to 10, left edge"),
                               ("servo_right", 11, "Servo outputs 11 to 20, right edge")):
        d.group(side, title, f"Each header is G-V-S from the board edge inward: ground outermost, the servo supply in "
                f"the middle, the signal innermost. {SERVO_SERIES} ohm in series at each header. The servo supply "
                f"reaches the column from the XT60 on F.Cu and In2, and returns on B.Cu, In1 and F.Cu.")
        for ch in range(first, first + 10):
            d.add("J", "Connector_Generic:Conn_01x03", f"SERVO{ch}", "HDR3",
                  {1: "GND", 2: "VSERVO", 3: f"SERVO{ch}_OUT"}, tag=f"J_S{ch}",
                  mpn="BOOMELE 2.54-1*3P", lcsc="C49257", dnp=True, note=HAND)
            d.R(f"SERVO{ch}_OUT", f"SERVO{ch}", SERVO_SERIES, "R0402", tag=f"R_S{ch}")
    return d
