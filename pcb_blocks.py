"""Blocks whose arrangement matters: MCU decoupling and the crystal.

Every position comes from a real pad. A capacitor's rail pad faces its pin and its ground pad faces away, leaving the
pins that carry signals free to escape. Offsets (`shift`) move a capacitor clear of the neighbouring signal pin.
"""
GND = "GND"
MCU = "U_MCU"
XTAL_GAP_BELOW_DVDD = 0.8    # mm, crystal courtyard below C_DVDD2's (owner's placement, 2026-11-25)
XTAL_SIDE_GAP = 0.4          # mm, load capacitor and 1k courtyards beside the crystal's

# (pin, rail, side of the package, shift along the edge in mm)
DECAPS = [
    (5, "+3V3", "W", 0.0), (15, "+3V3", "W", 0.45), (24, "+3V3", "S", 0.0), (29, "+3V3", "S", -0.4),
    (41, "+3V3", "E", -0.2), (50, "+3V3", "E", -0.75), (59, "+3V3", "E", 0.0), (76, "+3V3", "N", 0.0),
    (60, "+3V3", "E", 1.0),                        # pins 68 and 69 share C_USBVDD, anchored in board.yaml
    (10, "+1V1", "W", 0.0), (51, "+1V1", "E", 0.3),
]


def _cap(L, cap, pin, rail, side, shift):
    x, z = L.pad(MCU, pin)
    if side == "W":
        r = L.put(cap, face={rail: "E", GND: "W"}, pad=rail, z=z + shift, left_of=MCU)
    elif side == "E":
        r = L.put(cap, face={rail: "W", GND: "E"}, pad=rail, z=z + shift, right_of=MCU)
    elif side == "S":
        r = L.put(cap, face={rail: "N", GND: "S"}, pad=rail, x=x + shift, below=MCU)
    else:
        r = L.put(cap, face={rail: "S", GND: "N"}, pad=rail, x=x + shift, above=MCU)
    if r:
        L.host(r, MCU, rail)
    return r


def mcu_decoupling(L):
    for pin, rail, side, shift in DECAPS:
        _cap(L, L.c(rail, GND, value="100nF"), pin, rail, side, shift)
    # Datasheet 6.3.8.1: the second 4.7 uF core capacitor goes at the DVDD pin on the edge away from the regulator.
    _cap(L, "C_DVDD2", 32, "+1V1", "S", 0.4)


def crystal(L):
    """Owner's arrangement (hand-placed 2026-11-25). The crystal lies flat (rot 0) centred under the MCU's XIN/XOUT
    pins, XIN (pad 1) bottom left and XTAL_OUT (pad 3) top right. Its two load capacitors and the XOUT 1k stand upright
    either side of it, their crystal-net pads at the top, in one row level with the crystal's upper pads: the XIN
    capacitor on the west, the 1k then the XTAL_OUT capacitor on the east."""
    (xin_x, _), (xout_x, _) = L.pad(MCU, net="XIN"), L.pad(MCU, net="XOUT")
    y = L.put("Y_XTAL", rot=0, x=(xin_x + xout_x) / 2, below="C_DVDD2", gap=XTAL_GAP_BELOW_DVDD)
    if not y:
        return
    row = L.pad("Y_XTAL", net="XTAL_OUT")[1]
    L.put(L.c("XIN", GND), face={"XIN": "N", GND: "S"}, pad="XIN", z=row, left_of=y, gap=XTAL_SIDE_GAP)
    r = L.put("R_XOUT", face={"XOUT": "N", "XTAL_OUT": "S"}, pad="XTAL_OUT", z=row, right_of=y, gap=XTAL_SIDE_GAP)
    L.put(L.c("XTAL_OUT", GND), face={"XTAL_OUT": "N", GND: "S"}, pad="XTAL_OUT", z=row, right_of=r, gap=0.45)


def buck(L):
    """TI SNVSAW1E Figure 10-2, as on the kiln controller V2: CHF then CIN at pins 1-2 (PGND, VIN), the inductor over
    the IC with its SW pad above pin 8, CBOOT at pins 7-8, CVCC at pin 6, RFBB and RFBT beside pin 5, COUT over CIN
    with their 0 V on the input capacitors' 0 V so the two high-current loops share one short return. The servo OR
    diode feeds the input capacitors."""
    from kicad_builder.block_layout import BL
    at = BL["buck"]
    u = L.ref("U_BUCK")
    L.put(u, x=at["x"], z=at["z"], rot=0)
    p1, p2 = L.pad(u, "1"), L.pad(u, "2")
    chf = L.put("C_BUCK_HF", face={"GND": "N", "VSYS": "S"}, left_of=u, z=(p1[1] + p2[1]) / 2)
    cin = L.put("C_BUCK_IN", face={"GND": "N", "VSYS": "S"}, left_of=chf, pad="GND", z=L.pad(chf, net="GND")[1])
    # The inductor stands just right of the crystal, which puts its SW pad about 1 mm east of pin 8 (directly over
    # pin 8 its body would cover the crystal).
    ind = L.put("L_BUCK", face={"BUCK_SW": "E", "+3V3": "W"}, right_of="Y_XTAL", above=u)
    p7, p8 = L.pad(u, "7"), L.pad(u, "8")
    boot = L.put("C_BOOT", face={"BUCK_SW": "N", "BUCK_BOOT": "S"}, right_of=u, z=(p7[1] + p8[1]) / 2)
    vcc = L.put("C_VCC", face={"BUCK_VCC": "W", "GND": "E"}, right_of=u, below=boot)
    # Feedback divider beside pin 5 rather than under the IC (the XT60 is there): RFBB level with FB, RFBT under it.
    fb = L.pad(u, "5")
    rbb = L.put("R_FBB", face={"BUCK_FB": "W", "GND": "E"}, pad="BUCK_FB", right_of=vcc, z=fb[1])
    L.put("R_FBT", face={"BUCK_FB": "N", "+3V3": "S"}, pad="BUCK_FB", x=L.pad(rbb, net="BUCK_FB")[0], below=rbb)
    # COUT lies flat under the crystal (no room to stand it up): +3V3 toward the inductor's output pad, 0 V over CIN's
    # 0 V. The second is turned the same way, beside the first.
    f = {"GND": "W", "+3V3": "E"}
    c1 = L.put("C_BUCK_OUT1", face=f, left_of=ind, above=cin)
    L.put("C_BUCK_OUT2", face=f, left_of=c1, z=L.placed[c1][1])
    d = L.put("D_SERVO", face={"VSERVO": "W", "VSYS": "E"}, left_of=cin, pad="VSYS", z=L.pad(cin, net="VSYS")[1])
    L.host(d, cin, "VSYS")


mcu_decoupling.groups = {"mcu"}
crystal.groups = {"mcu"}
buck.groups = {"buck"}
BLOCKS = [mcu_decoupling, crystal, buck]
