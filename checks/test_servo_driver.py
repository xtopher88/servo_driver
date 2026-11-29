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
        assert (j.pins["1"], j.pins["2"], j.pins["3"]) == ("GND", "VSERVO", f"SERVO{c}_OUT"), (j.tag, j.pins)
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
    for tag, src in (("D_USB", "VBUS"), ("D_SERVO", "VSERVO")):
        d = by_tag[tag]
        assert d.lib == "Device:D_Schottky" and (d.pins["2"], d.pins["1"]) == (src, "VSYS"), (tag, d.pins)
    bridges = sorted(p.tag for p in design.parts if len({"VBUS", "VSERVO", "VSYS"} & set(p.pins.values())) >= 2)
    assert bridges == ["D_SERVO", "D_USB"], bridges


def test_servo_current_does_not_pass_a_diode(design):
    """XT60 straight to the headers: only connectors, capacitors, the TVS, the OR diode's anode and the sense divider
    are on VSERVO."""
    for p in on_net(design, "VSERVO"):
        assert p.tag.startswith(("J_", "C_BULK", "D_TVS", "D_SERVO", "R_VS_TOP")), p.tag


def test_buck_runs_from_usb_alone(by_tag):
    vsys = VBUS_MIN - SCHOTTKY_VF_MAX
    assert vsys >= BUCK_VIN_MIN, f"VSYS on USB alone {vsys:.2f} V, LMR33620 needs {BUCK_VIN_MIN} V"
    u = by_tag["U_BUCK"].pins
    assert u["2"] == u["3"] == "VSYS", "VIN and EN on VSYS (always on)"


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
        if p.lib.startswith("Device:C") and {"VSERVO", "VSYS"} & set(p.pins.values()):
            v = volts(p.value)
            assert v is not None and v >= 1.5 * SERVO_V_MAX, f"{p.tag} {p.value}: rate it for {1.5 * SERVO_V_MAX} V"
    standoff = float(re.search(r"SMBJ([\d.]+)", by_tag["D_TVS"].value).group(1))
    assert standoff >= SERVO_V_MAX, f"TVS standoff {standoff} V below the {SERVO_V_MAX} V supply"
    t = by_tag["D_TVS"]
    assert (t.pins["1"], t.pins["2"]) == ("VSERVO", "GND"), "TVS cathode on the supply"


def test_servo_sense_stays_inside_the_adc_range(by_tag, pin_names):
    assert "ADC" in pin_names[mcu_pin(by_tag, "VSERVO_SENSE")]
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
    plus = next(q for q in j["pads"] if q[1] == "VSERVO")
    bulk = placed["C_BULK1" if plus[2] < j["x"] else "C_BULK2"]["box"]
    lo, hi = (bulk[2], j["box"][0]) if plus[2] < j["x"] else (j["box"][2], bulk[0])
    assert lo <= tvs["box"][0] and tvs["box"][2] <= hi, "TVS is not in the gap beside the XT60's + pin"


def test_xt60_plus_is_the_pin_its_silkscreen_marks(by_tag):
    """The stock footprint marks pad 2 '+' and pad 1 '-'. The owner confirmed the marks (2026-11-24); pin 1 had been
    wired to VSERVO."""
    assert by_tag["J_PWR"].pins["2"] == "VSERVO" and by_tag["J_PWR"].pins["1"] == "GND"


# ---- receiver, USB, debug ---------------------------------------------------------------------------------------

def test_sbus_on_uart0_rx_with_tx_kept_free(by_tag, pin_names, design):
    assert pin_names[mcu_pin(by_tag, "SBUS")] == "GPIO1"                      # UART0 RX
    tx = next(n for n, v in pin_names.items() if v == "GPIO0")
    assert tx not in by_tag["U_MCU"].pins, "GPIO0 (UART0 TX) is kept free for telemetry"
    j = by_tag["J_SBUS"].pins
    assert (j["1"], j["2"], j["3"]) == ("GND", "VSERVO", "SBUS_IN"), j   # receiver on the servo supply (2026-11-25)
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
    assert by_tag["J_USB"].fp == "parts:2171790001_MOL" and by_tag["U_ESD"].lib == "Power_Protection:USBLC6-2P6"
    for cc in ("CC1", "CC2"):
        hits = [p for p in design.parts if set(p.pins.values()) == {cc, "GND"}]
        assert len(hits) == 1 and hits[0].value == "5.1k", cc
    for net in ("USB_DP", "USB_DM"):
        tags = sorted(p.tag for p in on_net(design, net))
        assert tags == sorted(["J_USB", "U_ESD", "R_DP" if net == "USB_DP" else "R_DM"]), (net, tags)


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
    want = {"J_PWR", "J_SBUS"} | {f"J_S{c}" for c in range(1, 21)}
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
    net = {"G": "GND", "+": "VSERVO", "-": "GND"}
    marks = [t for t in board.placement["texts"] if t["text"] in ("G", "+", "S", "-")]
    assert len(marks) == 11
    for t in marks:
        near = min((q for p in placed.values() if p["tag"].startswith("J_") and p["tag"] != "J_USB" for q in p["pads"]
                    if q[1]), key=lambda q: (q[2] - t["x"]) ** 2 + (q[3] - t["z"]) ** 2)
        ok = near[1] == net[t["text"]] if t["text"] in net else near[1].endswith(("_OUT", "SBUS_IN"))
        assert ok, (t, near[1])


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
        if kind in ("courtyards_overlap", "silk_overlap") and refs and refs <= headers:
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
    for net, layers in (("GND", ("F.Cu", "In1.Cu", "B.Cu")), ("VSERVO", ("F.Cu", "In2.Cu"))):
        q = next(q for q in placed["J_PWR"]["pads"] if q[1] == net)
        x, y = ox + q[2], oy - q[3]
        for la in layers:
            near = [filled(zones, net, la, x + dx, y + dy) for dx, dy in ((2.3, 0), (-2.3, 0), (0, 2.3), (0, -2.3))]
            assert sum(near) >= 3, (net, la, near)
        for p in placed.values():                 # and the column copper reaches each header
            if re.fullmatch(r"J_S\d+", p["tag"]):
                h = next(q for q in p["pads"] if q[1] == net)
                hx, hy = ox + h[2], oy - h[3]
                la = "B.Cu" if net == "GND" else "F.Cu"
                assert any(filled(zones, net, la, hx + dx, hy + dy) for dx in (-1.25, 1.25) for dy in (-0.9, 0.9)), \
                    (p["tag"], net, la)
