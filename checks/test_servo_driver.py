"""What this board must do, measured on the generated design, the placement (build/placement_report.json) and the routed
board (pcb/servo_driver.kicad_pcb)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import regulator  # noqa: E402  the core regulator's copper, in mm from the VREG_LX pad

# Servo supply this rev is designed for; design.py SERVO_V_MAX must agree.
SERVO_V_MAX = 8.4
VBUS_MIN = 4.75                 # USB 2.0 minimum at the device
SCHOTTKY_VF_MAX = 0.57          # PMEG4010CEJ at 1 A, more than the logic draws (JLC data for C50704)
BUCK_VIN_MIN = 3.8              # LMR33620 section 7.6, VOUT = 3.3 V regulation
ADC_FULL_SCALE = 3.3
TVS_CLAMP_V = 15.4              # SMBJ9.0A-TP at 39 A (MCC datasheet)
BUCK_ILIM_MAX = 4.0             # LMR33620 high-side current limit, maximum (TI 7.5)

LEFT = [f"SERVO{c}" for c in range(1, 11)]
RIGHT = [f"SERVO{c}" for c in range(11, 21)]


def gpio_of(name):
    m = re.match(r"GPIO(\d+)", name)
    return int(m.group(1)) if m else None


def pwm_channel(gpio):
    """RP2350 datasheet, GPIO function table: GPIO n drives PWM slice (n >> 1) & 7 below 32, 8 + ((n >> 1) & 3) from
    32, output A for even n."""
    sl = (gpio >> 1) & 7 if gpio < 32 else 8 + ((gpio >> 1) & 3)
    return sl, "AB"[gpio & 1]


@pytest.fixture(scope="module")
def design(board):
    return board.design.build()


@pytest.fixture(scope="module")
def by_tag(design):
    return {p.tag: p for p in design.parts}


@pytest.fixture(scope="module")
def placed(report):
    return {p["tag"]: p for p in report["parts"].values()}


@pytest.fixture(scope="module")
def pin_names():
    from kicad_builder import schematic
    node = schematic.lib_symbol("MCU_RaspberryPi:RP2354B")
    return {n: v[0] for n, v in schematic.SymInfo(node).pins.items()}


def mcu_pin(by_tag, net):
    hits = [n for n, v in by_tag["U_MCU"].pins.items() if v == net]
    assert len(hits) == 1, (net, hits)
    return hits[0]


def volts(value):
    m = re.search(r"([\d.]+)\s*V\b", value)
    return float(m.group(1)) if m else None


def ohms(value):
    m = re.fullmatch(r"([\d.]+)([kM]?)", value)
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6}[m.group(2)]


def on_net(design, net):
    return [p for p in design.parts if net in p.pins.values()]


# ---- design constants -------------------------------------------------------------------------------------------

def test_design_and_checks_agree_on_the_servo_supply(board):
    assert board.design.SERVO_V_MAX == SERVO_V_MAX


# ---- servo outputs ----------------------------------------------------------------------------------------------

def test_twenty_servo_outputs_each_on_its_own_pwm_channel(by_tag, pin_names):
    seen = {}
    for net in LEFT + RIGHT:
        g = gpio_of(pin_names[mcu_pin(by_tag, net)])
        assert g is not None, f"{net} is not on a GPIO"
        ch = pwm_channel(g)
        assert ch not in seen, f"{net} (GPIO{g}) shares PWM {ch} with {seen[ch]}"
        seen[ch] = net


def test_servo_gpios_are_contiguous_runs_in_channel_order(by_tag, pin_names):
    for nets in (LEFT, RIGHT):
        g = [gpio_of(pin_names[mcu_pin(by_tag, n)]) for n in nets]
        assert g == list(range(g[0], g[0] + 10)), g


def test_servo_headers_are_gvs_with_a_series_resistor_at_the_header(design, by_tag):
    for c in range(1, 21):
        j = by_tag[f"J_S{c}"]
        assert (j.pins["1"], j.pins["2"], j.pins["3"]) == ("GND", "VSERVO_L" if c <= 10 else "VSERVO_R", f"SERVO{c}_OUT"), (j.tag, j.pins)
        out = sorted(p.tag for p in on_net(design, f"SERVO{c}_OUT"))
        assert out == sorted([j.tag, f"R_S{c}"]), out
        r = by_tag[f"R_S{c}"]
        assert r.lib == "Device:R" and set(r.pins.values()) == {f"SERVO{c}_OUT", f"SERVO{c}"} and r.value == "330"
        assert sorted(p.tag for p in on_net(design, f"SERVO{c}")) == sorted(["U_MCU", r.tag])


def test_servo_columns_run_down_the_two_long_edges_in_channel_order(board, placed):
    half_w = board.outline["w"] / 2
    for nets, sign in ((range(1, 11), -1), (range(11, 21), 1)):
        zs = []
        for c in nets:
            pads = {q[0]: q for q in placed[f"J_S{c}"]["pads"]}
            g, v, s = pads["1"], pads["2"], pads["3"]
            assert abs(g[3] - v[3]) < 0.01 and abs(v[3] - s[3]) < 0.01, f"J_S{c} pins not in a row across the edge"
            assert sign * g[2] > sign * v[2] > sign * s[2], f"J_S{c}: ground must be outermost, signal innermost"
            # 5 mm: a 2 mm strip outside each column carries its header labels (owner, 2026-11-24)
            assert half_w - abs(g[2]) < 5.0, f"J_S{c} ground pin {half_w - abs(g[2]):.2f} mm from the edge"
            zs.append(s[3])
        steps = [b - a for a, b in zip(zs, zs[1:])]
        want = -2.54 if sign < 0 else 2.54        # left CH1 at the top; right numbered on round, CH11 at the bottom
        assert all(abs(d - want) < 0.01 for d in steps), steps


def test_series_resistors_sit_at_their_headers(placed):
    for c in range(1, 21):
        s = next(q for q in placed[f"J_S{c}"]["pads"] if q[0] == "3")
        r = next(q for q in placed[f"R_S{c}"]["pads"] if q[1] == f"SERVO{c}_OUT")
        d = ((s[2] - r[2]) ** 2 + (s[3] - r[3]) ** 2) ** 0.5
        assert d <= 4.0, f"R_S{c} is {d:.2f} mm from its header's signal pin"


# ---- power ------------------------------------------------------------------------------------------------------

def test_usb_never_powers_the_servos_and_the_servo_supply_never_reaches_usb(design, by_tag):
    """The only paths between the two sources are the two OR diodes, both pointing into VSYS."""
    for tag, src in (("D_USB", "VBUS"), ("D_SERVO", "VBAT")):
        d = by_tag[tag]
        assert d.lib == "Device:D_Schottky" and (d.pins["2"], d.pins["1"]) == (src, "VSYS"), (tag, d.pins)
    bridges = sorted(p.tag for p in design.parts if len({"VBUS", "VBAT", "VSYS"} & set(p.pins.values())) >= 2)
    assert bridges == ["D_SERVO", "D_USB"], bridges


def test_servo_current_does_not_pass_a_diode(design):
    """Only the links reach the servo rails, and D_SERVO feeds only the logic."""
    for s in "LR":
        for p in on_net(design, f"VSERVO_{s}"):
            assert p.tag.startswith(("J_S", "JP_")), p.tag
    for p in on_net(design, "VBAT"):
        assert p.tag.startswith(("J_PWR", "C_BULK", "D_TVS", "D_SERVO", "R_VS_TOP", "U_REG", "C_REG_HF", "C_REG_IN",
                                 "JP_BAT")), p.tag


def test_buck_runs_from_usb_alone(by_tag):
    vsys = VBUS_MIN - SCHOTTKY_VF_MAX
    assert vsys >= BUCK_VIN_MIN, f"VSYS on USB alone {vsys:.2f} V, LMR33620 needs {BUCK_VIN_MIN} V"
    u = by_tag["U_BUCK"].pins
    assert (u["2"], u["3"]) == ("VSYS", "BUCK_EN")


def test_buck_follows_ti_table_9_2_for_3v3_at_2_1_mhz(by_tag):
    u = by_tag["U_BUCK"]
    assert u.lib == "Regulator_Switching:LMR33620CDDA", u.lib          # "C": 2.1 MHz
    assert by_tag["L_BUCK"].value == "1.2uH"
    rt, rb = ohms(by_tag["R_FBT"].value), ohms(by_tag["R_FBB"].value)
    vout = 1.0 * (1 + rt / rb)
    assert abs(vout - 3.3) / 3.3 < 0.01, vout
    assert (by_tag["R_FBT"].pins["1"], by_tag["R_FBT"].pins["2"]) == ("+3V3", "BUCK_FB")
    assert [by_tag[t].value.split()[0] for t in ("C_BUCK_OUT1", "C_BUCK_OUT2", "C_BUCK_IN", "C_BUCK_HF", "C_BOOT",
                                                 "C_VCC")] == ["22uF", "22uF", "10uF", "220nF", "100nF", "1uF"]


def test_parts_on_the_servo_supply_are_rated_for_it(design, by_tag):
    for p in design.parts:
        if p.lib.startswith("Device:C") and {"VBAT", "VSYS"} & set(p.pins.values()):
            v = volts(p.value)
            assert v is not None and v >= 1.5 * SERVO_V_MAX, f"{p.tag} {p.value}: rate it for {1.5 * SERVO_V_MAX} V"
    standoff = float(re.search(r"SMBJ([\d.]+)", by_tag["D_TVS"].value).group(1))
    assert standoff >= SERVO_V_MAX, f"TVS standoff {standoff} V below the {SERVO_V_MAX} V supply"
    t = by_tag["D_TVS"]
    assert (t.pins["1"], t.pins["2"]) == ("VBAT", "GND"), "TVS cathode on the supply"


def test_servo_sense_stays_inside_the_adc_range(by_tag, pin_names):
    assert "ADC" in pin_names[mcu_pin(by_tag, "VBAT_SENSE")]
    rt, rb = ohms(by_tag["R_VS_TOP"].value), ohms(by_tag["R_VS_BOT"].value)
    assert TVS_CLAMP_V * rb / (rt + rb) < ADC_FULL_SCALE


def test_vbus_sense_stays_inside_the_io_supply(by_tag):
    rt, rb = ohms(by_tag["R_VBUS_TOP"].value), ohms(by_tag["R_VBUS_BOT"].value)
    assert 5.25 * rb / (rt + rb) <= 3.3


def test_xt60_at_the_bottom_edge_with_bulk_capacitors_beside_it(board, placed):
    half_h = board.outline["h"] / 2
    j = placed["J_PWR"]
    assert j["box"][1] <= -half_h + 0.5, f"XT60 body ends {j['box'][1] + half_h:.2f} mm inside the bottom edge"
    for tag in ("C_BULK1", "C_BULK2"):
        b = placed[tag]["box"]
        assert b[1] < j["box"][3] and b[3] > j["box"][1], f"{tag} is not beside the XT60"
    tvs = placed["D_TVS"]
    assert tvs["side"] == "F", "TVS on the top side (owner's request, 2026-11-24)"
    assert tvs["box"][1] < j["box"][3] and tvs["box"][3] > j["box"][1], "TVS is not beside the XT60"
    plus = next(q for q in j["pads"] if q[1] == "VBAT")
    bulk = placed["C_BULK1" if plus[2] < j["x"] else "C_BULK2"]["box"]
    lo, hi = (bulk[2], j["box"][0]) if plus[2] < j["x"] else (j["box"][2], bulk[0])
    assert lo <= tvs["box"][0] and tvs["box"][2] <= hi, "TVS is not in the gap beside the XT60's + pin"


def test_xt60_plus_is_the_pin_its_silkscreen_marks(by_tag):
    """The stock footprint marks pad 2 '+' and pad 1 '-'. The owner confirmed the marks (2026-11-24); pin 1 had been
    wired to the positive supply."""
    assert by_tag["J_PWR"].pins["2"] == "VBAT" and by_tag["J_PWR"].pins["1"] == "GND"


# ---- receiver, USB, debug ---------------------------------------------------------------------------------------

def test_sbus_on_uart0_rx_with_tx_kept_free(by_tag, pin_names, design):
    assert pin_names[mcu_pin(by_tag, "SBUS")] == "GPIO1"                      # UART0 RX
    tx = next(n for n, v in pin_names.items() if v == "GPIO0")
    assert tx not in by_tag["U_MCU"].pins, "GPIO0 (UART0 TX) is kept free for telemetry"
    j = by_tag["J_SBUS"].pins
    assert (j["1"], j["2"], j["3"]) == ("GND", "VSERVO_L", "SBUS_IN"), j   # receiver on the left rail (owner, 2026-11-30)
    assert by_tag["R_SBUS"].value == "1k"


def test_imu_on_spi0(by_tag, pin_names):
    want = {"IMU_MISO": 20, "IMU_CS": 21, "IMU_SCK": 22, "IMU_MOSI": 23}     # SPI0 RX, CSn, SCK, TX
    for net, g in want.items():
        assert gpio_of(pin_names[mcu_pin(by_tag, net)]) == g, net


def test_imu_pins_are_bosch_spi_4_wire(by_tag):
    """BST-BMI270-DS000-08 Table 22, SPI4W column, and section 7.2.2."""
    u = by_tag["U_IMU"]
    assert (u.value, u.lib, u.fp) == ("BMI270", "parts:BMI270_SPI", "parts:Bosch_BMI270_LGA-14_3x2.5mm_P0.5mm")
    want = {"1": "IMU_MISO", "4": "IMU_INT1", "5": "+3V3", "6": "GND", "7": "GND", "8": "+3V3", "9": "IMU_INT2",
            "12": "IMU_CS", "13": "IMU_SCK", "14": "IMU_MOSI"}
    assert {n: v for n, v in u.pins.items() if v != "NC"} == want


@pytest.mark.parametrize("pad, cap", [("5", "C_IMU_VDDIO"), ("8", "C_IMU_VDD")])
def test_imu_supply_pins_have_their_own_100nf(by_tag, placed, pad, cap):
    """Section 7.2: 100 nF at pin 5 (VDDIO) and at pin 8 (VDD)."""
    assert by_tag[cap].value == "100nF"
    u = next(q for q in placed["U_IMU"]["pads"] if q[0] == pad)
    c = next(q for q in placed[cap]["pads"] if q[1] == "+3V3")
    d = ((u[2] - c[2]) ** 2 + (u[3] - c[3]) ** 2) ** 0.5
    assert u[1] == "+3V3" and d <= 1.5, f"pin {pad} to {cap}: {d:.2f} mm"


def test_usb_port_is_the_rc_usb_one(design, by_tag):
    """rc_usb's port, with the ESD array drawn flow-through (2026-12-02): each line runs USB-C -> array -> series
    resistor, entering the array at one pin of an internal pair (1-6 or 3-4) and leaving at the other, on its own net."""
    from kicad_builder.design import PASS_THROUGH
    esd = by_tag["U_ESD"]
    assert by_tag["J_USB"].fp == "parts:2171790001_MOL" and esd.lib == "Power_Protection:USBLC6-2P6"
    assert esd.fp == "parts:ST_USBLC6-2P6_SOT-666", "ST's land pattern (Figure 20), not KiCad's SOT-666"
    for cc in ("CC1", "CC2"):
        hits = [p for p in design.parts if set(p.pins.values()) == {cc, "GND"}]
        assert len(hits) == 1 and hits[0].value == "5.1k", cc
    pairs = {frozenset(p) for p in PASS_THROUGH[esd.lib]}
    for line, res in (("DP", "R_DP"), ("DM", "R_DM")):
        conn, prot = f"USB_{line}", f"ESD_{line}"
        assert sorted(p.tag for p in on_net(design, conn)) == ["J_USB", "U_ESD"], conn
        assert sorted(p.tag for p in on_net(design, prot)) == [res, "U_ESD"], prot
        pins = frozenset(n for n, v in esd.pins.items() if v in (conn, prot))
        assert pins in pairs, f"{line}: U_ESD pins {sorted(pins)} are not one of its internal pairs"


def test_esd_array_sits_at_the_usb_connector(placed):
    data = [q for q in placed["J_USB"]["pads"] if q[1] in ("USB_DP", "USB_DM")]
    esd = [q for q in placed["U_ESD"]["pads"] if q[1] in ("USB_DP", "USB_DM")]
    d = min(((a[2] - b[2]) ** 2 + (a[3] - b[3]) ** 2) ** 0.5 for a in data for b in esd)
    assert d <= 2.0, f"ESD data pad {d:.2f} mm from the nearest connector data pad"


def test_capacitance_seen_by_usb_at_plug_in(design):
    """USB 2.0 allows 10 uF at attach. VSYS charges through D_USB too, so it counts. The buck's CIN + CHF (Table 9-2)
    make 10.22 uF nominal; a 25 V 10 uF ceramic is below 10 uF at 5 V bias. Recorded, not hidden: 10.25 uF limit."""
    uf = {"10uF": 10.0, "220nF": 0.22, "100nF": 0.1, "4.7uF": 4.7}
    total = sum(uf[p.value.split()[0]] for p in design.parts
                if p.lib == "Device:C" and {"VBUS", "VSYS"} & set(p.pins.values()))
    assert total <= 10.25, f"{total} uF charged from VBUS at plug-in"


def test_swd_pads_on_the_back(by_tag, pin_names, placed):
    assert (pin_names["33"], by_tag["U_MCU"].pins["33"]) == ("SWCLK", "SWCLK")
    assert (pin_names["34"], by_tag["U_MCU"].pins["34"]) == ("SWDIO", "SWDIO")
    for tag in ("TP_SWCLK", "TP_SWDIO", "TP_GND", "TP_3V3"):
        assert placed[tag]["side"] == "B", tag


def test_status_led(by_tag, pin_names):
    assert pin_names[mcu_pin(by_tag, "STATUS_LED")] == "GPIO3"
    led = by_tag["D_LED"]
    assert led.lib == "Device:LED" and (led.pins["2"], led.pins["1"]) == ("LED_A", "GND")


def test_four_mounting_holes_in_the_corners(board, placed):
    hw, hh = board.outline["w"] / 2, board.outline["h"] / 2
    for tag in ("H_NW", "H_NE", "H_SW", "H_SE"):
        p = placed[tag]
        assert hw - abs(p["x"]) < 4.0 and hh - abs(p["z"]) < 4.0, tag


# ---- parts (2026-11-29) -----------------------------------------------------------------------------------------

def test_every_part_has_a_jlc_number_and_through_hole_parts_are_dnp(design):
    missing = [p.tag for p in design.parts if p.in_bom and not (p.lcsc and p.mpn)]
    assert not missing, missing
    want = {"J_PWR", "J_SBUS", "JP_BAT_L", "JP_BAT_R", "JP_LR"} | {f"J_S{c}" for c in range(1, 21)}
    assert {p.tag for p in design.parts if p.dnp} == want       # as rc_usb: JLC fits SMD, the rest is soldered by hand


def test_buck_inductor_does_not_saturate_at_the_current_limit(by_tag):
    """TI 9.2.2.4. The Isat in the note is the datasheet's limit, not its typical figure (5.6 A)."""
    ind = by_tag["L_BUCK"]
    isat = float(re.search(r"Isat ([\d.]+) A", ind.note).group(1))
    assert ind.lcsc == "C167823" and isat >= BUCK_ILIM_MAX, (ind.mpn, isat)


def test_status_led_current(by_tag):
    """KENTO KT-0805G, 2.6 to 3.1 V forward, from 3.3 V."""
    r = ohms(by_tag["R_LED"].value)
    lo, hi = (3.3 - 3.1) / r * 1e3, (3.3 - 2.6) / r * 1e3
    assert by_tag["D_LED"].lcsc == "C2297" and lo >= 0.5 and hi <= 4.0, (lo, hi)


def test_polarity_marks_line_up_with_the_pads(board, report, placed):
    """Each G, + and S, and the XT60's + and -, is beside pads of the right net."""
    net = {"G": ("GND",), "+": ("VBAT", "VSERVO_L", "VSERVO_R"), "-": ("GND",)}
    marks = [t for t in board.placement["texts"] if t["text"] in ("G", "+", "S", "-")]
    assert len(marks) == 11
    for t in marks:
        near = min((q for p in placed.values() if p["tag"].startswith("J_") and p["tag"] != "J_USB" for q in p["pads"]
                    if q[1]), key=lambda q: (q[2] - t["x"]) ** 2 + (q[3] - t["z"]) ** 2)
        ok = near[1] in net[t["text"]] if t["text"] in net else near[1].endswith(("_OUT", "SBUS_IN"))
        assert ok, (t, near[1])


# ---- 5 V servo regulators, links and power switch (2026-11-30) -----------------------------------------

SOURCES = ("VBAT", "+5V_L", "+5V_R")
LINKS = {"JP_REG_L": ("+5V_L", "VSERVO_L"), "JP_BAT_L": ("VBAT", "VSERVO_L"), "JP_REG_R": ("+5V_R", "VSERVO_R"),
         "JP_BAT_R": ("VBAT", "VSERVO_R"), "JP_LR": ("VSERVO_L", "VSERVO_R")}
HUB = {"VSERVO_L": ("JP_REG_L", "JP_BAT_L"), "VSERVO_R": ("JP_REG_R", "JP_BAT_R", "JP_LR")}
EN_OFF_MIN, EN_ON_MAX, EN_ABS_MAX = 1.0, 1.26, 6.0        # TPS56837 5.1, 5.5
E9_LEAK = 120e-6                                          # RP2350-E9, about
EN_PULLUP = 4e-6                                          # 1 uA pull-up + 3 uA hysteresis, typical
VALLEY_LIMIT_MAX = 11.1                                   # TPS56837 5.5, RMODE 30.1k
IOVDD_OFF_PIN_MAX, FT_OFF_PIN_MAX = 0.5, 3.63             # RP2350 DS-4 14.9.1 with IOVDD at 0 V


def test_links_are_the_five_intended_ones_and_only_the_regulators_are_fitted(design, by_tag):
    links = {p.tag: tuple(p.pins.values()) for p in design.parts if p.tag.startswith("JP_")}
    assert links == LINKS
    assert {t for t in LINKS if not by_tag[t].dnp} == {"JP_REG_L", "JP_REG_R"}


def test_links_of_one_side_share_one_pad_so_only_one_fits(placed):
    """The interlock: every link of a side ends on the same pad centre, so a fitted link leaves no pad for another."""
    for rail, tags in HUB.items():
        ends = [next(q for q in placed[t]["pads"] if q[1] == rail) for t in tags]
        for e in ends[1:]:
            assert abs(e[2] - ends[0][2]) < 0.011 and abs(e[3] - ends[0][3]) < 0.011, (rail, tags, ends)


def test_no_allowed_set_of_links_joins_two_sources():
    """Every choice of at most one link per shared pad, including none."""
    import itertools
    for choice in itertools.product(*[(None, *tags) for tags in HUB.values()]):
        group = {n: n for n in (*SOURCES, *HUB)}

        def root(n):
            while group[n] != n:
                n = group[n]
            return n
        for tag in filter(None, choice):
            a, b = LINKS[tag]
            group[root(a)] = root(b)
        assert len({root(s) for s in SOURCES}) == len(SOURCES), choice


@pytest.mark.parametrize("s", "LR")
def test_regulator_is_off_until_the_mcu_turns_it_on(design, by_tag, s):
    u = by_tag[f"U_REG_{s}"]
    en = u.pins["1"]
    pd = by_tag[f"R_REG_PD_{s}"]
    rs = by_tag[f"R_REG_EN_{s}"]
    assert set(pd.pins.values()) == {en, "GND"} and set(rs.pins.values()) == {en, f"SERVO_EN_{s}"}
    assert sorted(p.tag for p in on_net(design, en)) == sorted([u.tag, pd.tag, rs.tag])
    low = (E9_LEAK + EN_PULLUP) * ohms(pd.value)
    high = 3.3 * ohms(pd.value) / (ohms(pd.value) + ohms(rs.value))
    assert low < EN_OFF_MIN, f"EN floats at up to {low:.2f} V"
    assert EN_ON_MAX < high < EN_ABS_MAX, f"EN driven to {high:.2f} V"


@pytest.mark.parametrize("s", "LR")
def test_regulator_follows_ti_table_7_2_for_5v_at_500_khz(design, by_tag, s):
    u = by_tag[f"U_REG_{s}"]
    out = f"+5V_{s}"
    assert (u.value, u.pins["8"], u.pins["9"], u.pins["3"]) == ("TPS56837RPAR", "VBAT", "GND", "GND")
    rt, rb = by_tag[f"R_REG_FBT_{s}"], by_tag[f"R_REG_FBB_{s}"]
    assert (rt.value, rb.value) == ("73.2k", "10k") and set(rt.pins.values()) == {out, u.pins["2"]}
    assert 4.95 < 0.6 * (1 + ohms(rt.value) / ohms(rb.value)) < 5.05
    assert by_tag[f"R_REG_MODE_{s}"].value == "30.1k" and by_tag[f"C_REG_FF_{s}"].value == "150pF"
    ind = by_tag[f"L_REG_{s}"]
    assert ind.value == "3.3uH" and set(ind.pins.values()) == {u.pins["6"], out}
    caps = [p for p in design.parts if p.lib.startswith("Device:C") and set(p.pins.values()) == {out, "GND"}]
    assert all(p.lib == "Device:C" and p.value.startswith("22uF") for p in caps), [p.tag for p in caps]
    assert 2 <= len(caps) <= 10, len(caps)
    assert not [p.tag for p in on_net(design, f"VSERVO_{s}") if p.lib.startswith("Device:C")]


@pytest.mark.parametrize("s", "LR")
def test_regulator_inductor_stays_above_the_current_limit(by_tag, s):
    isat = float(re.search(r"([\d.]+) A saturation", by_tag[f"L_REG_{s}"].note).group(1))
    ripple = 5.0 * (SERVO_V_MAX - 5.0) / (SERVO_V_MAX * 3.3e-6 * 500e3)
    assert isat >= VALLEY_LIMIT_MAX + ripple, (isat, VALLEY_LIMIT_MAX + ripple)


@pytest.mark.parametrize("s", "LR")
def test_5v_tvs_is_on_the_regulator_side_of_the_link(by_tag, s):
    """On the servo rail, it would short the battery when that side is linked to it."""
    d = by_tag[f"D_REG_{s}"]
    assert (d.pins["1"], d.pins["2"]) == (f"+5V_{s}", "GND") and d.value == "SMBJ5.0A"


def test_power_switch_turns_the_buck_off_and_its_marks_match(board, design, by_tag, placed):
    sw = by_tag["SW_PWR"].pins
    assert (sw["1"], sw["2"], sw["3"]) == ("GND", "BUCK_EN", "NC")
    r = by_tag["R_EN"]
    assert set(r.pins.values()) == {"VSYS", "BUCK_EN"} and r.value == "100k"
    assert sorted(p.tag for p in on_net(design, "BUCK_EN")) == ["R_EN", "SW_PWR", "U_BUCK"]
    text = {t["text"]: t["x"] for t in board.placement["texts"]}
    pad = {q[0]: q[2] for q in placed["SW_PWR"]["pads"]}
    assert text["OFF"] < placed["SW_PWR"]["x"] < text["ON"] and pad["1"] < pad["2"] < pad["3"]
    q = next(q for q in placed["R_EN"]["pads"] if q[1] == "BUCK_EN")
    p3 = next(q for q in placed["U_BUCK"]["pads"] if q[0] == "3")
    d = ((q[2] - p3[2]) ** 2 + (q[3] - p3[3]) ** 2) ** 0.5
    assert d <= 3.0, f"EN pull-up {d:.2f} mm from pin 3"


def test_no_mcu_pin_is_overdriven_when_the_power_switch_is_off(design, by_tag):
    """The battery or USB can be present while the MCU has no power."""
    rt, rb = ohms(by_tag["R_VS_TOP"].value), ohms(by_tag["R_VS_BOT"].value)
    assert SERVO_V_MAX * rb / (rt + rb) > IOVDD_OFF_PIN_MAX, "the isolation FET would no longer be needed"
    q = by_tag["Q_VS"].pins
    assert (q["1"], q["2"], q["3"]) == ("+3V3", "VBAT_SENSE", "VBAT_DIV")
    assert sorted(p.tag for p in on_net(design, "VBAT_SENSE")) == ["Q_VS", "U_MCU"]
    rt, rb = ohms(by_tag["R_VBUS_TOP"].value), ohms(by_tag["R_VBUS_BOT"].value)
    assert 5.25 * rb / (rt + rb) <= FT_OFF_PIN_MAX
    for s in "LR":                              # power-good is pulled up to the MCU's own supply
        assert set(by_tag[f"R_REG_PG_{s}"].pins.values()) == {"+3V3", f"SERVO_PG_{s}"}


# ---- the routed board -------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def pcb(board):
    return board.pcb.read_text(encoding="utf-8")


def _blocks(pcb, kind):
    """Top-level items of one kind, each cut off at its own closing bracket."""
    return [b.split("\n\t)", 1)[0] for b in pcb.split(f"\n\t({kind}\n")[1:]]


@pytest.fixture(scope="module")
def zones(pcb):
    """(net, layer, name, filled polygons) of each copper zone and rule area."""
    out = []
    for b in _blocks(pcb, "zone"):
        head = b.split("(polygon", 1)[0]
        get = lambda k: (re.search(rf'\({k} "([^"]*)"\)', head) or [None, ""])[1]   # noqa: E731
        fills = [[(float(x), float(y)) for x, y in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", part)]
                 for part in b.split("(filled_polygon")[1:]]
        out.append((get("net"), get("layer"), get("name"), fills))
    return out


def filled(zones, net, layer, x, y):
    def inside(pts):
        hit = False
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                hit = not hit
        return hit
    return any(inside(f) for n, la, _, fills in zones if n == net and la == layer for f in fills)


@pytest.fixture(scope="module")
def lx(board, placed):
    """(u, v) from the VREG_LX pad -> KiCad (x, y)."""
    q = next(q for q in placed["U_MCU"]["pads"] if q[1] == "VREG_LX")
    ox, oy = board.outline["kicad_origin"]
    return lambda u, v: (ox + q[2] + u, oy - q[3] - v)


def test_routed_board_has_no_opens_and_only_the_accepted_findings(board):
    """Accepted: the header columns' overlapping courtyards and outlines, and the XT60's and USB-C's silkscreen at the
    edge. Everything else fails."""
    text = (board.export_dir / "drc.rpt").read_text(encoding="utf-8", errors="replace")
    assert "** Found 0 unconnected pads **" in text
    assert "** Found 0 Footprint errors **" in text
    bad = []
    for block in re.split(r"\n(?=\[[a-z_]+\]: )", text)[1:]:
        block = block.split("\n\n")[0]
        kind = re.match(r"\[([a-z_]+)\]", block)[1]
        refs = set(re.findall(r"(?:Footprint|Segment of) (\w+)", block)) - {"on"}
        headers = {f"J{n}" for n in range(3, 24)}
        links = {f"JP{n}" for n in range(1, 6)}
        if kind in ("courtyards_overlap", "silk_overlap") and refs and (refs <= headers or refs <= links):
            continue
        if kind == "silk_edge_clearance" and refs and refs <= {"J1", "J2"}:
            continue
        bad.append((kind, sorted(refs)))
    assert not bad, bad


def test_core_regulator_parts_are_at_the_reference_offsets(placed):
    q = next(q for q in placed["U_MCU"]["pads"] if q[1] == "VREG_LX")
    for tag, (du, dv, rot) in regulator.PARTS.items():
        p = placed[tag]
        assert abs(p["x"] - q[2] - du) < 0.011 and abs(p["z"] - q[3] - dv) < 0.011 and (p["rot"] - rot) % 360 < 0.01, tag


def test_core_regulator_copper(pcb, zones, lx):
    """RP2350 datasheet 6.3.8.1. On the trial route, a 0.2 mm B.Cu track carried VREG_FB and the whole core supply, and
    DRC was clean."""
    back = [b for b in _blocks(pcb, "segment") if '(layer "B.Cu")' in b]
    on_back = {m for b in back for m in re.findall(r'\(net "([^"]*)"\)', b)}
    assert not on_back & {"+1V1", "VREG_LX", "VREG_AVDD", "MCU_DP", "MCU_DM"}, on_back
    assert any(n == "VREG_LX" and la == "F.Cu" and f for n, la, _, f in zones), "VREG_LX has no copper area"
    assert any(name == "regulator_lx_cutout" and la == "In1.Cu" for _, la, name, _ in zones)
    for u, v in ((0.0, 0.0), (0.0, 1.6), (0.65, 3.75), (-0.65, 3.75), (-1.5, 2.06)):
        assert not filled(zones, "GND", "In1.Cu", *lx(u, v)), ("In1 copper under the regulator", u, v)
    for net, u, v in regulator.VIAS:
        if net == "+1V1":
            assert filled(zones, "+1V1", "In2.Cu", *lx(u, v)), ("+1V1 via off the In2 island", u, v)
    for u in (0.0, 0.7):                          # pin 64 and CIN are fed through these two vias
        assert filled(zones, "+3V3", "In2.Cu", *lx(u, -1.1)), ("+3V3 feed via off the In2 plane", u)


def test_servo_current_has_copper_on_every_layer_it_needs(board, pcb, zones, placed):
    """Until 2026-11-29 all the servo return current left the XT60 through four 0.4 mm spokes on In1, and DRC was clean.
    The XT60's pads are now joined solidly to copper on these layers, close to the pad on all four sides."""
    j1 = next(b for b in pcb.split("\n\t(footprint ")[1:] if '(property "Reference" "J1"' in b)
    pads = {m[1]: p for p in j1.split("\n\t\t(pad ")[1:] for m in [re.match(r'()"(\d*)"', p)] if m and m[2]
            for m in [(None, m[2])]}
    assert set(pads) >= {"1", "2"}, sorted(pads)
    for n in ("1", "2"):
        assert "(zone_connect 2)" in pads[n].split("\n\t\t)", 1)[0], f"XT60 pad {n} is not solid"
    ox, oy = board.outline["kicad_origin"]
    for net, layers in (("GND", ("F.Cu", "In1.Cu", "B.Cu")), ("VBAT", ("F.Cu", "In2.Cu"))):
        q = next(q for q in placed["J_PWR"]["pads"] if q[1] == net)
        x, y = ox + q[2], oy - q[3]
        for la in layers:
            near = [filled(zones, net, la, x + dx, y + dy) for dx, dy in ((2.3, 0), (-2.3, 0), (0, 2.3), (0, -2.3))]
            assert sum(near) >= 3, (net, la, near)
    for net in ("GND", "VSERVO_L", "VSERVO_R"):
        for p in placed.values():                 # and the column copper reaches each header
            if re.fullmatch(r"J_S\d+", p["tag"]) and any(q[1] == net for q in p["pads"]):
                h = next(q for q in p["pads"] if q[1] == net)
                hx, hy = ox + h[2], oy - h[3]
                la = "B.Cu" if net == "GND" else "F.Cu"
                assert any(filled(zones, net, la, hx + dx, hy + dy) for dx in (-1.25, 1.25) for dy in (-0.9, 0.9)), \
                    (p["tag"], net, la)


# ---- the two-regulator copper (2026-11-30) -----------------------------------------------------------------------

@pytest.mark.parametrize("s", "LR")
def test_regulator_power_pads_join_their_copper_solidly(pcb, by_tag, s):
    want = {f"U_REG_{s}": ("8", "9"), "JP_LR": ("1", "2")}
    want.update({f"{k}_{s}": ("1", "2") for k in ("L_REG", "JP_REG", "JP_BAT", "D_REG", "C_REG_IN1", "C_REG_IN2",
                                                  "C_REG_OUT1", "C_REG_OUT2", "C_REG_OUT3", "C_REG_OUT4")})
    for tag, nums in want.items():
        ref = by_tag[tag].ref
        fp = next(b for b in pcb.split("\n\t(footprint ")[1:] if f'(property "Reference" "{ref}"' in b)
        seen = 0
        for part in fp.split("\n\t\t(pad ")[1:]:
            if part.split('"')[1] in nums:
                seen += 1
                assert "(zone_connect 2)" in part.split("\n\t\t)", 1)[0], (tag, part.split('"')[1])
        assert seen >= len(nums), (tag, seen)


@pytest.mark.parametrize("s", "LR")
def test_no_via_in_a_regulator_pad(board, pcb, placed, s):
    """An open via in a pad would draw the solder away from this leadless part."""
    ox, oy = board.outline["kicad_origin"]
    vias = [tuple(map(float, re.search(r"\(at ([-\d.]+) ([-\d.]+)\)", b).groups())) for b in _blocks(pcb, "via")]
    assert len(vias) > 100
    for q in placed[f"U_REG_{s}"]["pads"]:
        x, y = ox + q[2], oy - q[3]
        for vx, vy in vias:
            assert abs(vx - x) > q[4] / 2 + 0.1 or abs(vy - y) > q[5] / 2 + 0.1, (s, q[0], vx, vy)


def test_switching_and_boot_nodes_stay_on_the_front(pcb, zones):
    for kind in ("segment", "via"):
        for b in _blocks(pcb, kind):
            n = re.search(r'\(net "([^"]*)"\)', b)[1]
            assert not n.startswith("REG_SW_"), n
            assert not (n.startswith("REG_BOOT_") and (kind == "via" or '"B.Cu"' in b)), n
    for s in "LR":
        assert [la for n, la, _, f in zones if n == f"REG_SW_{s}" and f] == ["F.Cu"], s


def test_link_marks_are_beside_the_links_they_name(board, placed, pcb):
    """BAT, 5V and L-R, each on the same side of the board as its link, and nearest to a link of that kind. The routed
    board has the same five texts."""
    kind = {"BAT": ("JP_BAT_L", "JP_BAT_R"), "5V": ("JP_REG_L", "JP_REG_R"), "L-R": ("JP_LR",)}
    marks = [m for m in board.placement["texts"] if m["text"] in kind]
    assert sorted(m["text"] for m in marks) == ["5V", "5V", "BAT", "BAT", "L-R"]
    ox, oy = board.outline["kicad_origin"]
    drawn = [(b.split('"')[1], *map(float, re.search(r"\(at ([-\d.]+) ([-\d.]+)", b).groups()))
             for b in pcb.split("\n\t(gr_text ")[1:] for b in [b.split("\n\t)", 1)[0]]]
    used = set()
    for m in marks:
        def gap(tag):
            x0, z0, x1, z1 = placed[tag]["box"]
            dx, dz = max(x0 - m["x"], 0, m["x"] - x1), max(z0 - m["z"], 0, m["z"] - z1)
            return (dx * dx + dz * dz) ** 0.5
        best = min((t for t in kind[m["text"]] if placed[t]["x"] * m["x"] > 0), key=gap)
        assert best not in used and gap(best) < 2.5, (m, best, gap(best))
        used.add(best)
        assert any(s == m["text"] and abs(x - ox - m["x"]) < 0.6 and abs(oy - y - m["z"]) < 0.6 for s, x, y in drawn), m
    assert used == {"JP_BAT_L", "JP_BAT_R", "JP_REG_L", "JP_REG_R", "JP_LR"}


def test_board_size_and_hole_pattern(board, placed):
    assert (board.outline["w"], board.outline["h"]) == (54.0, 80.0)          # owner, 2026-11-30
    assert abs(placed["H_NE"]["x"] - placed["H_NW"]["x"] - 47.0) < 0.01
    assert abs(placed["H_NW"]["z"] - placed["H_SW"]["z"] - 73.0) < 0.01


# ---- the ESP32 header (2026-11-30) ------------------------------------------------------------------------------

BUCK_IOUT_MAX = 2.0             # LMR33620
DIODE_IF_MAX = 1.0              # PMEG4010CEJ
ESP_SUPPLY = 0.5                # ESP32-S3 datasheet: a supply of 500 mA or more. The S3 module's Wi-Fi peak is 355 mA
BOARD_3V3 = 0.1                 # estimate for the MCU, IMU and LED
SH_CONTACT_MAX = 0.7            # the lower rating for this header: JST SR plug, AWG 30 (SH and CJT plugs: 1 A)


def test_esp32_header_is_uart1_through_series_resistors(design, by_tag, pin_names):
    j = by_tag["J_ESP"]
    assert dict(j.pins) == {"1": "GND", "2": "+3V3", "3": "ESP_TX_OUT", "4": "ESP_RX_IN", "MP": "GND"}
    for net, pad, gpio in (("ESP_TX", "ESP_TX_OUT", "GPIO42"), ("ESP_RX", "ESP_RX_IN", "GPIO43")):   # UART1 TX, RX (F11)
        assert pin_names[mcu_pin(by_tag, net)].startswith(gpio), net
        r = by_tag[f"R_{net}"]
        assert r.lib == "Device:R" and r.value == "1k" and set(r.pins.values()) == {net, pad}
        assert sorted(p.tag for p in on_net(design, net)) == sorted(["U_MCU", r.tag])
        assert sorted(p.tag for p in on_net(design, pad)) == sorted(["J_ESP", r.tag])
    assert gpio_of(pin_names[mcu_pin(by_tag, "SBUS")]) == 1         # S.BUS stays on UART0, so both work at once


def test_esp32_and_the_mcu_share_one_supply(by_tag, pin_names):
    """GPIO43's limit is 0.5 V with no IOVDD. The ESP32 can only drive it while its own supply, the MCU's IOVDD, is on."""
    iovdd = {by_tag["U_MCU"].pins[n] for n, v in pin_names.items() if v == "IOVDD"}
    assert iovdd == {by_tag["J_ESP"].pins["2"]} == {"+3V3"}


def test_3v3_supply_can_feed_the_esp32(design, by_tag):
    total = ESP_SUPPLY + BOARD_3V3
    assert total <= 0.5 * BUCK_IOUT_MAX and ESP_SUPPLY <= SH_CONTACT_MAX
    for vin in (VBUS_MIN, 6.0):                                  # USB, and an empty 2S battery
        amps = total * 3.3 / 0.85 / (vin - SCHOTTKY_VF_MAX)      # 85 % efficiency is an estimate
        assert amps <= 0.6 * DIODE_IF_MAX, (vin, amps)
    big = [p for p in on_net(design, "+3V3") if p.lib == "Device:C" and p.value.startswith("22uF")]
    assert sorted(p.tag for p in big) == ["C_BUCK_OUT1", "C_BUCK_OUT2", "C_ESP"]
    assert 22 * len(big) <= 10 * 44                              # TI SNVSAW1E: at most about 10 times the design value


def test_esp32_header_fits_either_maker_and_its_capacitor_is_close(by_tag, placed):
    j = by_tag["J_ESP"]
    assert not j.dnp and j.lcsc == "C239513" and j.fp.endswith("JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical")
    # The pattern shared by JST's SR/SZ sheet and CJT's A1002 sheet: 0.6 x 1.55 at 1 mm, tabs 1.2 x 1.8, 4.2 mm overall, and
    # 0.7 mm from an end contact's centre to its tab. The header is turned by 90 degrees.
    pads = placed["J_ESP"]["pads"]
    pins = {q[0]: q for q in pads if q[0] != "MP"}
    tabs = [q for q in pads if q[0] == "MP"]
    assert sorted(pins) == ["1", "2", "3", "4"] and len(tabs) == 2
    for a, b in zip("123", "234"):
        assert abs(pins[b][3] - pins[a][3] - 1.0) < 0.01 and abs(pins[b][2] - pins[a][2]) < 0.01      # pin 1 lowest
    for q in pins.values():
        assert abs(q[4] - 1.55) < 0.02 and abs(q[5] - 0.6) < 0.02, q
    for q in tabs:
        assert abs(q[4] - 1.8) < 0.02 and abs(q[5] - 1.2) < 0.02, q
        assert abs((pins["1"][2] + 1.55 / 2) - (q[2] - 0.9) - 4.2) < 0.02, q
        assert abs(min(abs(q[3] - p[3]) for p in pins.values()) - 0.6 - 0.7) < 0.02, q
    cap = next(q for q in placed["C_ESP"]["pads"] if q[1] == "+3V3")
    d = ((cap[2] - pins["2"][2]) ** 2 + (cap[3] - pins["2"][3]) ** 2) ** 0.5
    assert d <= 5.0, f"C_ESP is {d:.2f} mm from pin 2"


def test_esp32_supply_copper_and_button_labels(board, pcb, zones, placed):
    ox, oy = board.outline["kicad_origin"]
    pin = next(q for q in placed["J_ESP"]["pads"] if q[0] == "2")
    px, py = ox + pin[2], oy - pin[3]
    wide = []
    for b in _blocks(pcb, "segment"):
        if '(net "+3V3")' in b and '(layer "F.Cu")' in b:
            x0, y0, x1, y1, w = map(float, re.search(
                r"\(start ([-\d.]+) ([-\d.]+)\)\s*\(end ([-\d.]+) ([-\d.]+)\)\s*\(width ([\d.]+)\)", b).groups())
            if min(abs(x0 - px) + abs(y0 - py), abs(x1 - px) + abs(y1 - py)) < 0.05:
                wide.append((w, min(x0, x1), y0))
    assert wide and max(wide)[0] >= 0.5, wide
    _, fx, fy = max(wide)
    feed = [(x, y) for b in _blocks(pcb, "via") if '(net "+3V3")' in b
            for x, y in [tuple(map(float, re.search(r"\(at ([-\d.]+) ([-\d.]+)\)", b).groups()))]
            if abs(x - fx) < 0.05 and abs(y - fy) < 1.0]
    assert len(feed) >= 3 and all(filled(zones, "+3V3", "In2.Cu", x - 0.35, y) for x, y in feed), feed
    # BOOT, RESET and <ESP32 are printed on the front, once each, beside their own part
    drawn = {}
    for b in pcb.split("\n\t(gr_text ")[1:]:
        b = b.split("\n\t)", 1)[0]
        if '(layer "F.SilkS")' in b:
            drawn.setdefault(b.split('"')[1], []).append(tuple(map(float, re.search(r"\(at ([-\d.]+) ([-\d.]+)", b).groups())))
    for tag, text in (("SW_BOOT", "BOOT"), ("SW_RST", "RESET"), ("J_ESP", "<ESP32")):
        m = next(t for t in board.placement["texts"] if t["text"] == text)
        assert len(drawn.get(text, [])) == 1, (text, drawn.get(text))
        x, y = drawn[text][0]
        assert abs(x - ox - m["x"]) < 0.7 and abs(oy - y - m["z"]) < 0.7, (text, x, y)
        x0, z0, x1, z1 = placed[tag]["box"]
        long = 0.48 * len(text)                                  # half the printed length: 3.67, 4.34 and 5.72 mm
        half = (0.6, long) if m.get("rot") == 90 else (long, 0.6)
        gap = [max(lo - c - h, c - h - hi, 0) for lo, hi, c, h in ((x0, x1, m["x"], half[0]), (z0, z1, m["z"], half[1]))]
        assert max(gap) < 0.5, (text, gap)


def test_only_the_5v_regulators_use_the_wider_capacitor_limit(report):
    """board.yaml allows 2.2 mm because U5 and U6 have a long VIN pad. Every other supply pin still has the old 1.6 mm limit."""
    from kicad_builder import metrics as M
    tags = {ref: p["tag"] for ref, p in report["parts"].items()}
    found = M.decoupling(report)
    assert {"U_MCU", "U_IMU"} <= {tags[ref] for _, ref, *_ in found}
    far = [(round(d, 2), ref, pad, net) for d, ref, pad, net, _ in found
           if d > 1.6 and (tags[ref], net) not in {("U_REG_L", "VBAT"), ("U_REG_R", "VBAT")}]
    assert not far, far
