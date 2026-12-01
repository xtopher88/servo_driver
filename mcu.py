"""Servo driver rev A: RP2354B QFN-80. What each MCU signal needs, and which pins are restricted.

KiCad's RP2354B symbol has no alternate pin functions, so kicad_builder's pinmap reads them from the component profile
(PROFILE, PACKAGE), parsed from the RP2350 datasheet DS-4; the profile directory is the KiCad path variable
PART_PROFILES_DIR.
"""
from kicad_builder.pin_rules import signal as _s

SYMBOL = "RP2354B"
PROFILE = "RP2354B"
PACKAGE = "QFN-80"
PACKAGE_PINS = 80
IO_PORT = r"GPIO\d+(_ADC\d+)?"
PORT_PREFIX = "GPIO"
ADC_PREFIX = "ADC"

# PWM outputs, written as the datasheet's function table writes them: "PWM8 A" is slice 8, output A.
CHANNEL = r"PWM(\d+) ([AB])"
CHANNEL_NAME = "PWM{n} {c}"
CHANNEL_IDS = ("A", "B")
TIMERS = tuple(range(12))                 # PWM slices 0..11

# Pin limits, DS-4 Table 1674 (14.8.2.2): GPIO0..39 are Digital IO (FT), 5 V tolerant with IOVDD at 3.3 V; the ADC pins
# GPIO40..47 are Digital IO / Analogue and are not.
WEAK = set()
INPUT_ONLY = set()
NOT_5V = {f"GPIO{40 + i}_ADC{i}" for i in range(8)}
PIN_NOTE = {port: "not 5 V tolerant (DS-4 Table 1674)" for port in NOT_5V}

# ---- what each signal needs (kicad_builder/pin_rules.py) --------------------------------------------------------
SIGNALS = {
    # Twenty servo outputs, each a PWM output of its own. Slices may be shared: every servo runs at the same 50 Hz.
    **{f"SERVO{k}": _s("pwm") for k in range(1, 21)},
    # S.BUS in on a UART RX; the pad inverts it (GPIO_CTRL.INOVER), so any UART RX pin will do.
    "SBUS": _s("grp", light=True, grp="sbus", role="UART{n} RX"),
    # ESP32 header. It shares +3V3 with the MCU, so it never drives a pin whose IOVDD is off: any UART pin will do.
    "ESP_TX": _s("grp", grp="esp", role="UART{n} TX"), "ESP_RX": _s("grp", light=True, grp="esp", role="UART{n} RX"),
    # BMI270 on one SPI instance, chip select on that instance's CSn as design.py has it.
    "IMU_MISO": _s("grp", light=True, grp="imu", role="SPI{n} RX"),
    "IMU_MOSI": _s("grp", light=True, grp="imu", role="SPI{n} TX"),
    "IMU_SCK": _s("grp", light=True, grp="imu", role="SPI{n} SCK"),
    "IMU_CS": _s("grp", light=True, grp="imu", role="SPI{n} CSn"),
    "IMU_INT1": _s("in", light=True), "IMU_INT2": _s("in", light=True),
    # VBUS (5 V) through 10k / 15k: keep it on a 5 V tolerant pin.
    "VBUS_SENSE": _s("in", light=True, hv=True),
    # Battery through 47k / 10k and Q1. Every RP2350 ADC input is outside the 5 V tolerant set, so hv cannot be asked
    # for here: the divider is what protects the pin.
    "VBAT_SENSE": _s("adc", light=True),
    **{f"SERVO_EN_{s}": _s("out", light=True) for s in "LR"},
    **{f"SERVO_PG_{s}": _s("in", light=True) for s in "LR"},
    "STATUS_LED": _s("out"),
}
# group -> (peripheral family, instances it may use)
GROUPS = {"imu": ("spi", (0, 1)), "sbus": ("uart", (0, 1)), "esp": ("uart", (0, 1))}
