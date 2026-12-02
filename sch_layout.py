"""Servo driver: how each schematic block is drawn.

A script says what is wired to what. Parts are found by the nets they join, or by tag, so nothing here states a pin
coordinate. Supply paths run left to right with loads hanging to ground. Every signal that stays inside a block is wired;
labels are used only where a signal leaves its block. The USB, MCU, core regulator, buttons, LED and debug blocks are
rc_usb's drawings.
"""
from kicad_builder.sch_blocks import Trunk, bank, chip, column, divider, drop
from kicad_builder.schematic import U, mv

SHEETS = {"power": ["input", "usb", "buck", "sense", "flags"],
          "mcu": ["mcu", "vreg", "buttons", "led", "imu", "debug", "mounting", "flags"],
          "io": ["sbus", "esp32", "servo_left", "servo_right", "flags"],
          "servo5": ["reg_l", "reg_r", "links", "power_sw", "sense_iso", "flags"]}


# ---------------------------------------------------------------------------------------
# power
# ---------------------------------------------------------------------------------------
def input(c):                                                     # noqa: A001 (the block's name in design.py)
    """XT60 to the servo rail: TVS and bulk capacitors across it, in the order the current meets them."""
    j = c.ic("J_PWR", orient=(180, None))                         # pins facing right, the + pin (2) on top
    c.gnd(c.w(j.pn("GND"), mv(j.pn("GND"), "R", 1)))
    t = Trunk(c, j.pn("VBAT")).go(4)
    t.drop("VBAT", "GND")                                       # D_TVS, cathode on the rail
    t.drop("VBAT", "GND")
    t.drop("VBAT", "GND")
    t.rail("VBAT")


def usb(c):
    def port(c):
        j = c.ic("J_USB")

        # Host side: both VBUS pins to the rail; ground pins and the shell to 0 V; one 5.1k from each CC pin to 0 V.
        v = c.w(j.p("A4/B9"), mv(j.p("A4/B9"), "L", 1))
        c.w(j.p("B4/A9"), mv(j.p("B4/A9"), "L", 1), v)
        c.rail("VBUS", v)
        g = c.w(j.p("A1/B12"), mv(j.p("A1/B12"), "L", 1))
        b = c.w(j.p("B1/A12"), mv(j.p("B1/A12"), "L", 1))
        s = c.w(j.p("S"), mv(j.p("S"), "L", 1))
        c.w(g, b, s)
        c.gnd(s)

        cc2 = c.w(j.p("B5"), mv(j.p("B5"), "L", 4))
        cc1 = c.w(j.p("A5"), mv(j.p("A5"), "L", 9))
        drop(c, cc2, "CC2", "GND", lead=1)
        drop(c, cc1, "CC1", "GND", lead=2)
        c.anon("CC2", cc2, "L", 1)
        c.anon("CC1", cc1, "L", 1)

        # Device side: the two plug orientations joined, through the ESD array, then the series resistors to the MCU.
        # Flow-through: each line goes in at one pin of the array and out at the opposite one, on its own net. USB-C feeds
        # pins 6 and 4 (design.py says why), so the symbol is mirrored to put them on the connector's side.
        for top, bottom in (("A6", "B6"), ("A7", "B7")):
            c.w(j.p(top), mv(j.p(top), "R", 1), mv(j.p(bottom), "R", 1), j.p(bottom))
        dp, dm = mv(j.p("B6"), "R", 1), mv(j.p("A7"), "R", 1)
        esd = c.ic("U_ESD", at=mv(dp, "R", 7), anchor=6, face={6: "L"}, f="TA")
        c.w(dp, esd.p(6))
        c.w(dm, esd.p(4))
        c.anon("USB_DP", mv(dp, "R", 2), "U", 2, "U")
        c.anon("USB_DM", mv(dm, "R", 3), "D", 2, "D")
        for pin, net, mcu_net, d in ((1, "ESD_DP", "MCU_DP", "U"), (3, "ESD_DM", "MCU_DM", "D")):
            k = mv(esd.p(pin), "R", 5)
            r = c.w(esd.p(pin), k, mv(k, d, 3))
            c.anon(net, r, d, 1, d)
            e = c.two(net, mcu_net, c.w(r, mv(r, "R", 1)), "R")
            c.lab(mcu_net, c.w(e, mv(e, "R", 1)), "R")

    def vbus(c):
        """VBUS: the attach-sense divider, then D_USB onto VSYS."""
        c.rail("VBUS", (0.0, 0.0))
        t = Trunk(c, (0.0, 0.0)).go(2)
        t.pend = divider(c, t.node(), "VBUS", "VBUS_SENSE") + 1
        t.ser("VBUS", "VSYS")
        t.rail("VSYS")
    c.grid([[port, vbus]], gx=8)


def buck(c):
    """D_SERVO onto VSYS, input capacitors (the 220 nF nearest the IC), the LMR33620 with EN on the power switch, CVCC on the
    left; CBOOT across BOOT and SW above the switch node, the inductor, the feedback divider wired back to FB, and the
    output capacitors."""
    c.rail("VBAT", (0.0, 0.0))
    t = Trunk(c, (0.0, 0.0)).go(1).ser("VBAT", "VSYS")          # D_SERVO
    t.rail("VSYS")
    t.drop("VSYS", "GND")                                         # C_BUCK_IN
    t.drop("VSYS", "GND")                                         # C_BUCK_HF
    t.go(4)
    u = c.ic("U_BUCK", at=t.node(), anchor=2, face={2: "L"})
    c.lab("BUCK_EN", c.w(u.p(3), mv(u.p(3), "L", 1)), "L")        # EN: the power switch
    k = c.w(u.p(6), mv(u.p(6), "L", 4))                           # CVCC
    drop(c, k, "BUCK_VCC", "GND")
    c.anon("BUCK_VCC", k, "L")

    s = Trunk(c, u.p(8)).go(4)
    n = s.node()
    corner = c.w(u.p(7), mv(u.p(7), "R", 1), mv(mv(u.p(7), "R", 1), "U", 2))
    e = c.two("BUCK_BOOT", "BUCK_SW", corner, "R", f="T")         # CBOOT drawn across, above the switch node
    c.w(e, n)
    c.anon("BUCK_BOOT", corner, "U", 1, "U")
    s.go(3)
    c.anon("BUCK_SW", s.node(), "U", 1, "U")
    s.ser("BUCK_SW", "+3V3")                                      # L_BUCK
    s.go(2)
    fb = s.drop("+3V3", "BUCK_FB")                                # RFBT down to the FB node
    f = u.p(5)
    c.w(f, (fb[0] - 2 * U, f[1]), (fb[0] - 2 * U, fb[1]), fb)     # FB wired back under the switch node
    drop(c, fb, "BUCK_FB", "GND")                                 # RFBB
    c.anon("BUCK_FB", fb, "R", 1)
    s.pend = max(s.pend, 6)                                       # clear of the BUCK_FB label
    s.drop("+3V3", "GND")
    s.drop("+3V3", "GND")
    s.rail("+3V3")


def sense(c):
    c.rail("VBAT", (0.0, 0.0))
    divider(c, (0.0, 0.0), "VBAT", "VBAT_DIV")


def flags(c):
    def one(part):
        def draw(c):
            u = c.ic(part, face={"1": "D"})
            c.lab(part.pins["1"], c.w(u.p(1), mv(u.p(1), "D", 1)), "R")
        return draw
    c.grid([[one(p) for p in c.parts]], gx=1)


# ---------------------------------------------------------------------------------------
# MCU
# ---------------------------------------------------------------------------------------
def mcu(c):
    def core(c):
        u = c.ic("U_MCU")
        fb, dvdd = c.w(u.p(65), mv(u.p(65), "U", 1)), c.w(u.p(10), mv(u.p(10), "U", 1))   # +1V1 clear of VREG_LX
        c.w(fb, dvdd)
        c.rail("+1V1", dvdd)
        c.tag("VREG_AVDD", u.p(61), "U", 1, "L")
        pin_in, pin_out = u.p(30), u.p(31)
        x = mv(pin_in, "L", 14)
        c.w(pin_in, x)
        c.anon("XIN", mv(pin_in, "L", 2), "U", 1, "L")

        y = c.ic("Y_XTAL", at=x, anchor=1, face={1: "U", 2: "R"})
        node = (x[0], pin_out[1])
        c.w(y.p(3), node)
        drop(c, node, "XTAL_OUT", "GND")
        c.anon("XTAL_OUT", mv(node, "R", 1), "D", 1, "R")
        e = c.two("XTAL_OUT", "XOUT", c.w(node, mv(node, "R", 6)), "R")
        c.w(e, pin_out)
        c.anon("XOUT", mv(pin_out, "L", 1), "U", 1, "L")

        load = c.w(x, mv(x, "L", 8))
        drop(c, load, "XIN", "GND")

    c.grid([[core, column(lambda c: bank(c, "+3V3", 5), lambda c: bank(c, "+3V3", 5), lambda c: bank(c, "+1V1"),
                          gy=6)]], gx=6)


def vreg(c):
    def vin(c):
        c.rail("+3V3", (0.0, 0.0))
        drop(c, (0.0, 0.0), "+3V3", "GND")

    def switch(c):
        t = Trunk(c, c.lab("VREG_LX", (0.0, 0.0), "L")).go(1).ser("VREG_LX", "+1V1")
        t.drop("+1V1", "GND")
        t.rail("+1V1")

    def avdd(c):
        c.rail("+3V3", (0.0, 0.0))
        t = Trunk(c, (0.0, 0.0)).ser("+3V3", "VREG_AVDD")
        t.drop("VREG_AVDD", "GND")
        t.lab("VREG_AVDD")
    c.grid([[vin, switch, avdd]], gx=3)


def buttons(c):
    def boot(c):
        t = Trunk(c, c.lab("QSPI_SS", (0.0, 0.0), "L")).ser("QSPI_SS", "BOOT_N")
        t.tag("BOOT_N", anon=True)
        t.go(3).ser("BOOT_N", "GND")
        c.gnd(t.go(1).node())

    def reset(c):
        t = Trunk(c, c.lab("RUN", (0.0, 0.0), "L")).ser("RUN", "RST_R")
        t.tag("RST_R", anon=True)
        t.go(3).ser("RST_R", "GND")
        c.gnd(t.go(1).node())
    c.grid([[boot], [reset]], gy=5)


def led(c):
    t = Trunk(c, c.lab("STATUS_LED", (0.0, 0.0), "L")).ser("STATUS_LED", "LED_A")
    t.tag("LED_A", anon=True)
    t.ser("LED_A", "GND")
    c.gnd(t.go(1).node())


def imu(c):
    """The BMI270 with its SPI and interrupt pins labelled, and its VDDIO and VDD capacitors beside it."""
    c.grid([[chip("U_IMU"), lambda c: bank(c, "+3V3")]], gx=6)


def debug(c):
    def pad(tag):
        def draw(c):
            part = c.part(tag)
            u = c.ic(part, face={"1": "D"})
            net = part.pins["1"]
            p = c.w(u.p(1), mv(u.p(1), "D", 1))
            if net == "GND":
                c.gnd(p, lead=0)
            elif net == "+3V3":                                   # rail symbols point up: step aside, away from the text
                c.rail(net, c.w(p, mv(p, "D", 1), mv(mv(p, "D", 1), "L", 3)), lead=2)
            else:
                c.lab(net, p, "R")
        return draw
    c.grid([[pad(t) for t in ("TP_SWCLK", "TP_SWDIO", "TP_GND", "TP_3V3")]], gx=4)


def mounting(c):
    c.grid([[chip(f"H_{k}", face={"1": "D"}) for k in ("NW", "NE", "SW", "SE")]], gx=3)


# ---------------------------------------------------------------------------------------
# receiver and servo outputs
# ---------------------------------------------------------------------------------------
def header(tag, out, rail):
    """A G-V-S header, pins facing left: ground, the supply rail, then the signal through its series resistor to the
    label that leaves the block."""
    def draw(c):
        j = c.ic(tag)
        c.pw("GND", c.w(j.p(1), mv(j.p(1), "L", 1)), "L")
        v = c.w(j.p(2), mv(j.p(2), "L", 4))
        c.rail(rail, c.w(v, (v[0], j.p(1)[1] - U)))
        sig = j.part.pins["3"]
        t = Trunk(c, j.p(3), "L").go(6)
        c.anon(sig, t.node(), "D", 1, "D")
        t.ser(sig, out)
        t.lab(out)
    return draw


def sbus(c):
    header("J_SBUS", "SBUS", "VSERVO_L")(c)


def esp32(c):
    """The ESP32 header, pins facing left: ground and 3.3 V, then each signal through its resistor, RX one row below TX.
    Its capacitor is beside it."""
    def port(c):
        j = c.ic("J_ESP")
        c.pw("GND", c.w(j.p(1), mv(j.p(1), "L", 1)), "L")
        v = c.w(j.p(2), mv(j.p(2), "L", 4))
        c.rail("+3V3", c.w(v, (v[0], j.p(1)[1] - U)))
        k = mv(j.p(4), "L", 3)
        down = c.w(j.p(4), k, mv(k, "D", 4))
        for p, go, out, side in ((j.p(3), 6, "ESP_TX", "U"), (down, 3, "ESP_RX", "D")):
            sig = "ESP_TX_OUT" if out == "ESP_TX" else "ESP_RX_IN"
            t = Trunk(c, p, "L").go(go)
            c.anon(sig, t.node(), side, 1, side)
            t.ser(sig, out)
            t.lab(out)
        c.gnd(c.w(j.p("MP"), mv(j.p("MP"), "D", 1)))
    c.grid([[port, lambda c: bank(c, "+3V3")]], gx=6)


def servos(first):
    """Ten channels, two rows of five in channel order."""
    def draw(c):
        rows = [range(first, first + 5), range(first + 5, first + 10)]
        c.grid([[header(f"J_S{ch}", f"SERVO{ch}", "VSERVO_L" if first == 1 else "VSERVO_R") for ch in row] for row in rows], gx=4, gy=3)
    return draw


# ---------------------------------------------------------------------------------------
# 5 V servo regulators, links, power switch
# ---------------------------------------------------------------------------------------
def regulator(s):
    """VBAT and its capacitors into VIN; EN network, MODE and SS on the left; BOOT capacitor over the switch node, the
    inductor, the TVS and output capacitors, and the feedback divider with its feedforward capacitor wired back to FB."""
    n = lambda name: f"{name}_{s}"                                                        # noqa: E731

    def draw(c):
        c.rail("VBAT", (0.0, 0.0))
        t = Trunk(c, (0.0, 0.0)).go(1)
        for _ in range(3):
            t.drop("VBAT", "GND")
        t.go(42)
        u = c.ic(n("U_REG"), at=t.node(), anchor=8, face={8: "L"})
        k = c.w(u.p(5), mv(u.p(5), "L", 2))                       # soft start
        drop(c, k, n("REG_SS"), "GND")
        c.anon(n("REG_SS"), k, "L", 1)
        k = c.w(u.p(10), mv(u.p(10), "L", 11))                    # MODE
        drop(c, k, n("REG_MODE"), "GND")
        c.anon(n("REG_MODE"), k, "L", 1)
        k = c.w(u.p(1), mv(u.p(1), "L", 21))                     # EN: pull-down, then 1k to the MCU
        drop(c, k, n("REG_EN"), "GND")
        c.anon(n("REG_EN"), k, "U", 1, "R")
        e = c.two(n("REG_EN"), n("SERVO_EN"), c.w(k, mv(k, "L", 2)), "L")
        c.lab(n("SERVO_EN"), c.w(e, mv(e, "L", 1)), "L")

        w = Trunk(c, u.p(6)).go(4)
        node = w.node()
        corner = c.w(u.p(7), mv(u.p(7), "R", 1), mv(mv(u.p(7), "R", 1), "U", 2))
        e = c.two(n("REG_BOOT"), n("REG_SW"), corner, "R", f="T")
        c.w(e, (max(e[0], node[0]), e[1]), (max(e[0], node[0]), node[1]))
        c.anon(n("REG_BOOT"), corner, "U", 1, "U")
        w.go(5)
        c.anon(n("REG_SW"), w.node(), "U", 1, "U")
        w.ser(n("REG_SW"), n("+5V"))                              # L_REG
        w.go(3)
        top = w.node()
        fb = w.drop(n("+5V"), n("REG_FB"))                        # RFBT; CFF beside it
        f = u.p(2)
        c.w(f, (fb[0] - 3 * U, f[1]), (fb[0] - 3 * U, fb[1]), fb)
        drop(c, fb, n("REG_FB"), "GND")                           # RFBB
        w.go(0)
        ff = w.drop(n("+5V"), n("REG_FB"))
        c.w(fb, ff)
        c.anon(n("REG_FB"), ff, "R", 1)
        w.pend = max(w.pend, 7)
        w.drop(n("+5V"), "GND")                                   # output capacitors and the TVS, in design order
        for _ in range(4):
            w.drop(n("+5V"), "GND")
        w.rail(n("+5V"))

        pg = c.w(u.p(4), mv(u.p(4), "R", 3))                      # power-good, pulled up beside the IC
        c.lab(n("SERVO_PG"), c.w(pg, mv(pg, "D", 5), mv(mv(pg, "D", 5), "R", 4)), "R")
        q = mv(pg, "D", 5)
        e = c.two(n("SERVO_PG"), "+3V3", c.w(q, mv(q, "D", 1)), "D")
        return top, e
    return draw


def links(c):
    """Each link between its source and the side it feeds."""
    def one(tag):
        def draw(c):
            part = c.part(tag)
            a, b = part.pins["1"], part.pins["2"]
            c.rail(a, (0.0, 0.0))
            e = c.two(a, b, c.w((0.0, 0.0), (3 * U, 0.0)), "R", part=part)
            c.rail(b, c.w(e, mv(e, "R", 3)))
        return draw
    c.grid([[one("JP_REG_L"), one("JP_BAT_L")], [one("JP_REG_R"), one("JP_BAT_R"), one("JP_LR")]], gx=8, gy=5)


def power_sw(c):
    """VSYS through the pull-up to EN; the switch takes it to ground when OFF."""
    c.rail("VSYS", (0.0, 0.0))
    t = Trunk(c, (0.0, 0.0)).go(1).ser("VSYS", "BUCK_EN")
    t.go(4)
    k = t.node()
    c.lab("BUCK_EN", c.w(k, mv(k, "U", 3)), "L")
    sw = c.ic("SW_PWR", at=c.w(k, mv(k, "R", 2)), anchor=2, face={2: "L"})
    g = c.w(sw.p(1), mv(sw.p(1), "R", 2))
    c.gnd(g)


def sense_iso(c):
    """The FET in series between the divider and the ADC pin, its gate on +3V3."""
    q = c.ic("Q_VS", face={1: "D", 3: "L"})
    c.lab("VBAT_DIV", c.w(q.p(3), mv(q.p(3), "L", 1)), "L")
    c.lab("VBAT_SENSE", c.w(q.p(2), mv(q.p(2), "R", 1)), "R")
    g = c.w(q.p(1), mv(q.p(1), "D", 1), mv(mv(q.p(1), "D", 1), "L", 5))
    c.rail("+3V3", g)


BLOCKS = {"reg_l": regulator("L"), "reg_r": regulator("R"), "links": links, "power_sw": power_sw,
          "sense_iso": sense_iso,
          "input": input, "usb": usb, "buck": buck, "sense": sense, "flags": flags,
          "mcu": mcu, "vreg": vreg, "buttons": buttons, "led": led, "imu": imu, "debug": debug, "mounting": mounting,
          "sbus": sbus, "esp32": esp32, "servo_left": servos(1), "servo_right": servos(11)}
