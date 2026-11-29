"""The 2026-11-29 update of the hand-routed board, made in place (never `build`, which would erase the routing).

Runs under KiCad's Python, on the board as committed at 5baafcc, after `kicad_builder <board> sync` and, with KICAD_BOARD
set to this folder, `python -m kicad_builder.placement` (which writes build/placement.json and changes no board):

    & "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B tools\\update_board.py <in.kicad_pcb> <out.kicad_pcb>

It stops if the board already has the update. Everything it does not name is left as it was. What it does, and why
(docs/STATUS.md "The 2026-11-29 update"):

1. JLC parts: the values from design.py, and new footprints for L1 (moved 0.2, 0.25 mm) and D4.
2. Core regulator: the Raspberry Pi reference copper (tools/regulator.py, as rc_usb), the In1 cut-out under VREG_LX, and
   the In2 +1V1 strip. It replaces a 0.2 mm B.Cu track that carried the whole core supply and VREG_FB together.
3. Servo power: solid XT60, bulk capacitor and TVS connections, VSERVO and GND on F.Cu, GND on B.Cu, and more vias. Until
   then, all the servo return current left the XT60 through four 0.4 mm spokes on the 0.5 oz In1 layer.
4. The board text from board.yaml placement.texts. `kicad_builder <board> labels` places the references afterwards.
"""
import json
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import regulator as R  # noqa: E402

MM, T = pcbnew.FromMM, pcbnew.ToMM
F, B_, IN1, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu
ORIGIN = (100.0, 100.0)
EDGE = (73.5, 70.5, 126.5, 129.5)                 # the planes' outline, 0.5 mm inside the board edge
MARK = "regulator_lx_cutout"                      # this rule area shows that the update is done

# In2 +1V1: the square under the MCU, the strip up to the regulator's two +1V1 vias (regulator.IN2_STRIP), and a notch at
# the top right corner, where the +3V3 plane reaches in under the package to the two vias that feed pin 64 and CIN. CIN's
# pad has no other way out: VREG_FB, LX and the +1V1 copper surround it. Coordinates are KiCad's.
CORE = [(95.7, 84.2), (100.9, 84.2), (100.9, 80.588), (102.1, 80.588), (102.1, 85.65), (104.3, 85.65), (104.3, 92.8),
        (95.7, 92.8)]
CORE_HOLE = [(95.2, 83.7), (100.4, 83.7), (100.4, 80.088), (102.6, 80.088), (102.6, 85.15), (104.8, 85.15),
             (104.8, 93.3), (95.2, 93.3)]         # CORE grown by route.island_gap_mm (0.5)
P3V3 = (86.5, 78.0, 108.0, 105.5)

# Servo power copper on F.Cu. VSERVO: a strip over each column's middle pins, a riser from the XT60 band to each strip,
# and the band itself, which takes in both bulk capacitors' and the TVS's + pads.
VSERVO = [(78.5, 77.6), (81.5, 77.6), (81.5, 104.0), (86.9, 106.6), (86.9, 116.9), (91.5, 116.9), (91.5, 111.0),
          (99.6, 111.0), (99.6, 116.9), (112.4, 116.9), (112.4, 106.6), (118.5, 104.0), (118.5, 77.6), (121.5, 77.6),
          (121.5, 104.6), (116.7, 107.2), (116.7, 117.0), (121.2, 117.0), (121.2, 123.0), (78.8, 123.0),
          (78.8, 117.0), (83.3, 117.0), (83.3, 107.2), (78.5, 104.6)]
# The row of vias at the foot of each column takes current from In2 up to F.Cu. Without it, that current went through the
# In2 spokes of the bottom header pins.
# GND on F.Cu, under VSERVO in priority: the lower part of the board and a strip over each column's outer pins. It
# stays away from the MCU, where it would join the regulator's single-point ground.
GND_F = [(73.5, 77.6), (78.6, 77.6), (78.6, 105.8), (121.4, 105.8), (121.4, 77.6), (126.5, 77.6), (126.5, 129.5),
         (73.5, 129.5)]
VIAS = [("GND", x, y) for x in (79.5, 120.5) for y in (109.5, 111.0, 112.5)] \
    + [("VSERVO", x, y) for x in (79.5, 120.5) for y in (118.7, 120.0, 121.3)] \
    + [("VSERVO", x, y) for k, y in ((82.9, 105.9), (83.7, 106.5), (84.5, 107.1), (85.3, 107.7), (84.1, 108.9),
                                     (85.9, 108.9)) for x in (k, 200 - k)]     + [("GND", 90.95, 113.8), ("GND", 90.95, 115.1), ("VSERVO", 88.5, 120.6), ("VSERVO", 89.9, 120.6)]
SOLID = {"J1": ("1", "2"), "C1": ("1", "2"), "C2": ("1", "2"), "D1": ("1", "2"), "U2": ("1",)}


def vec(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


class Board:
    def __init__(self, path):
        self.b = pcbnew.LoadBoard(str(path))
        for z in self.b.Zones():                  # or BuildConnectivity gives a new via the net of an old fill it touches
            z.UnFill()
        self.placed = []                          # (net, item) for everything added, checked before saving
        self.fp = {f.GetReference(): f for f in self.b.GetFootprints()}
        p = next(q for q in self.fp["U3"].Pads() if q.GetNetname() == "VREG_LX").GetPosition()
        self.lx = (T(p.x), T(p.y))

    def at(self, u, v):
        return self.lx[0] + u, self.lx[1] - v

    def net(self, name):
        n = self.b.FindNet(name)
        assert n is not None, name
        return n

    def track(self, net, pts, w, layer=F):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(vec(x0, y0))
            t.SetEnd(vec(x1, y1))
            t.SetWidth(MM(w))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)
            self.placed.append((net, t))

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(vec(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(F, B_)
        v.SetWidth(MM(0.6))
        v.SetDrill(MM(0.3))
        v.SetNet(self.net(net))
        self.b.Add(v)
        self.placed.append((net, v))

    def zone(self, net, layer, pts, prio=0, clearance=0.25, min_w=0.25, solid=False, name="", holes=()):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(MM(clearance))
        z.SetMinThickness(MM(min_w))
        z.SetThermalReliefGap(MM(0.25))
        z.SetThermalReliefSpokeWidth(MM(0.4))
        if solid:
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        if name:
            z.SetZoneName(name)
        o = z.Outline()
        o.NewOutline()
        for x, y in pts:
            o.Append(MM(x), MM(y))
        for h in holes:
            k = o.NewHole()
            for x, y in h:
                o.Append(MM(x), MM(y), -1, k)
        self.b.Add(z)
        return z

    def near(self, t, pts, tol=0.03):
        ends = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
        return all(any(abs(T(e.x) - x) < tol and abs(T(e.y) - y) < tol for x, y in pts) for e in ends)

    def drop(self, test):
        gone = [t for t in self.b.GetTracks() if test(t)]
        for t in gone:
            self.b.Delete(t)
        return len(gone)


def swap(bd, ref, name, x=None, y=None, rot=None, nets=None):
    """A new footprint for a part: same place (or x, y), angle (or rot), nets (or {pad: net}), schematic link, flags and
    fields."""
    old = bd.fp[ref]
    new = pcbnew.FootprintLoad(str(ROOT / "pcb" / "servo_driver.pretty"), name)
    assert new is not None, name
    new.SetFPID(pcbnew.LIB_ID("servo_driver", name))
    new.SetReference(ref)
    new.SetValue(old.GetValue())
    new.SetPath(old.GetPath())
    new.SetSheetname(old.GetSheetname())
    new.SetSheetfile(old.GetSheetfile())
    new.SetDNP(old.IsDNP())
    new.SetExcludedFromBOM(old.IsExcludedFromBOM())
    new.SetExcludedFromPosFiles(old.IsExcludedFromPosFiles())
    nets = nets or {p.GetNumber(): p.GetNetname() for p in old.Pads()}
    for f in old.GetFields():
        if not f.IsMandatory():
            g = pcbnew.PCB_FIELD(new, pcbnew.FIELD_T_USER, f.GetName())
            g.SetText(f.GetText())
            g.SetVisible(False)
            new.Add(g)
    pos = old.GetPosition() if x is None else vec(x, y)
    rot = old.GetOrientationDegrees() if rot is None else rot
    bd.b.Add(new)
    new.SetPosition(pos)
    new.SetOrientationDegrees(rot)
    assert {p.GetNumber() for p in new.Pads()} == set(nets), (ref, nets)
    for p in new.Pads():
        if bd.b.FindNet(nets[p.GetNumber()]) is None:          # a new part's unconnected pin
            assert nets[p.GetNumber()].startswith("unconnected-"), nets[p.GetNumber()]
            bd.b.Add(pcbnew.NETINFO_ITEM(bd.b, nets[p.GetNumber()]))
        p.SetNet(bd.net(nets[p.GetNumber()]))
    bd.b.Delete(old)
    bd.fp[ref] = new


def parts(bd):
    data = {p["ref"]: p["value"] for p in json.loads((ROOT / "build" / "placement.json").read_text())["parts"]}
    changed = [r for r, v in data.items() if bd.fp[r].GetValue() != v]
    for r in changed:
        bd.fp[r].SetValue(data[r])
    swap(bd, "L1", "L_Changjiang_FNR4020S", 104.5, 102.9)
    swap(bd, "D4", "LED_0805_2012Metric")
    # D4's larger GND pad reaches the old ground via: move the via clear of the pad.
    n = bd.drop(lambda t: t.GetNetname() == "GND" and t.GetClass() == "PCB_VIA" and bd.near(t, [(90.5, 80.65)], 0.06))
    n += bd.drop(lambda t: t.GetNetname() == "GND" and t.GetClass() == "PCB_TRACK"
                 and bd.near(t, [(90.5, 80.65), (89.55, 80.66)], 0.06))
    assert n == 2, n
    d4 = next(p for p in bd.fp["D4"].Pads() if p.GetNetname() == "GND").GetPosition()
    bd.track("GND", [(T(d4.x), T(d4.y)), (90.95, T(d4.y))], 0.25)
    bd.via("GND", 90.95, T(d4.y))
    # two leftover pieces under the +3V3 track beside U4, one of them a 0.013 mm loose end
    n = bd.drop(lambda t: t.GetNetname() == "+3V3" and bd.near(t, [(88.25, 100.48), (88.8379, 100.48)], 0.005))
    n += bd.drop(lambda t: t.GetNetname() == "+3V3" and bd.near(t, [(88.8379, 100.48), (88.8473, 100.4894)], 0.005))
    assert n == 2, n
    print("values:", changed, "| footprints: L1, D4")


def core_regulator(bd):
    uv = bd.at
    old = {"VREG_LX", "VREG_AVDD", "MCU_DM", "MCU_DP"}
    ends = {                                      # old links and vias of the shared nets, by their ends (u, v)
        "+1V1": [(-0.8, 0.0), (-0.8, -1.2), (-0.52, 2.1), (-0.52, 2.63), (-1.21, 1.92), (-1.18, 1.92), (-1.0, 2.1),
                 (-0.7, 2.65), (-0.68, 2.63), (-0.7, 3.75), (-1.17, 1.92), (-0.64, 1.39), (-0.64, -1.04)],
        "+3V3": [(-2.4, 0.0), (-2.4, 0.4), (-2.4, 0.9), (-2.0, 0.0), (-2.0, 0.5), (-0.52, 1.16), (-1.19, 1.16),
                 (-0.4, 0.0), (3.17, -0.15), (2.44, 0.25)],
        "GND": [(0.4, 0.0), (0.4, -0.9), (0.52, 2.1), (1.2, 2.1), (0.52, 1.16), (1.2, 1.16), (2.2, 1.12),
                (2.96, 1.12)]}
    pts = {n: [uv(*q) for q in qs] for n, qs in ends.items()}
    n = bd.drop(lambda t: t.GetNetname() in old or (t.GetNetname() in pts and bd.near(t, pts[t.GetNetname()], 0.02)))
    for net, prio, poly in R.ZONES:
        bd.zone(net, F, [uv(*q) for q in poly], prio, 0.15, 0.15, solid=True, name=f"regulator_{net}")
    for net, w, poly in R.TRACKS:
        bd.track(net, [uv(*q) for q in poly], w)
    for net, u, v in R.VIAS:
        bd.via(net, *uv(u, v))
    # +3V3 into pin 64 and CIN, from the In2 plane through CORE's notch
    bd.track("+3V3", [uv(-0.4, 0.0), uv(-0.4, -0.7), uv(0.0, -1.1)], 0.2)
    bd.track("+3V3", [uv(0.0, -1.1), uv(0.7, -1.1)], 0.3)
    bd.via("+3V3", *uv(0.0, -1.1))
    bd.via("+3V3", *uv(0.7, -1.1))
    # C18's +3V3 via moves from where CFILT's own ground via goes now
    c18 = next(p for p in bd.fp["C18"].Pads() if p.GetNetname() == "+3V3").GetPosition()
    bd.track("+3V3", [(T(c18.x), T(c18.y)), (T(c18.x), 82.85)], 0.25)
    bd.via("+3V3", T(c18.x), 82.85)
    # C17's ground via was 0.136 mm from the new USB_OTP_VDD track: 0.04 mm down
    c17 = [(98.56, 81.37), (97.8, 81.37)]
    m = bd.drop(lambda t: t.GetNetname() == "GND" and bd.near(t, c17, 0.06))
    assert m == 2, m
    bd.track("GND", [(97.8, 81.37), (98.56, 81.41)], 0.25)
    bd.via("GND", 98.56, 81.41)
    # QSPI_SS on B.Cu passed under the inductor: take it round, outside the In1 cut-out
    q = [uv(*p) for p in ((2.18, 7.53), (-1.59, 3.77), (-3.66, 3.77))]
    m = bd.drop(lambda t: t.GetNetname() == "QSPI_SS" and t.GetLayer() == B_ and t.GetClass() == "PCB_TRACK"
                and bd.near(t, q, 0.02))
    assert m == 2, m
    bd.track("QSPI_SS", [q[0], uv(-0.15, 5.2), uv(-1.45, 5.2), uv(-2.88, 3.77), q[2]], 0.2, B_)
    k = pcbnew.ZONE(bd.b)                         # datasheet 6.3.8.1, Figure 27: no layer-2 copper under LX
    k.SetIsRuleArea(True)
    k.SetLayer(IN1)
    k.SetDoNotAllowZoneFills(True)
    k.SetDoNotAllowTracks(True)
    k.SetDoNotAllowVias(False)
    k.SetDoNotAllowPads(False)
    k.SetDoNotAllowFootprints(False)
    k.SetZoneName(MARK)
    o = k.Outline()
    o.NewOutline()
    for u, v in R.IN1_CUTOUT:
        x, y = uv(u, v)
        o.Append(MM(x), MM(y))
    bd.b.Add(k)
    gone = [z for z in bd.b.Zones() if not z.GetIsRuleArea() and z.GetLayer() == IN2
            and z.GetNetname() in ("+1V1", "+3V3")]
    prio = {z.GetNetname(): z.GetAssignedPriority() for z in gone}
    assert len(gone) == 2, len(gone)
    for z in gone:
        bd.b.Delete(z)
    x0, y0, x1, y1 = P3V3
    bd.zone("+3V3", IN2, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], prio["+3V3"], holes=[CORE_HOLE])
    bd.zone("+1V1", IN2, CORE, prio["+1V1"])
    print(f"core regulator: {n} old tracks and vias replaced")


def servo_power(bd):
    x0, y0, x1, y1 = EDGE
    bd.zone("VSERVO", F, VSERVO, 2, name="VSERVO_top")
    bd.zone("GND", F, GND_F, 1, name="GND_top")
    bd.zone("GND", B_, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 0, name="GND_bottom")
    plane = [z for z in bd.b.Zones() if z.GetLayer() == IN2 and z.GetNetname() == "VSERVO"]
    assert len(plane) == 1
    plane[0].SetThermalReliefSpokeWidth(MM(0.8))  # the header pins carry current from 0.5 oz In2 to F.Cu
    for ref, nums in SOLID.items():
        for p in bd.fp[ref].Pads():
            if p.GetNumber() in nums:
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    for net, x, y in VIAS:
        bd.via(net, x, y)
    print(f"servo power: 3 pours, {len(VIAS)} vias, solid pads on {', '.join(SOLID)}")


def texts(bd):
    """As kicad_builder's pcb_build.py prints placement.texts."""
    for s in json.loads((ROOT / "build" / "placement.json").read_text())["texts"]:
        assert "at" not in s, s
        side, size = s.get("side", "F"), s.get("size", 1.0)
        x, y = ORIGIN[0] + s["x"], ORIGIN[1] - s["z"]
        t = pcbnew.PCB_TEXT(bd.b)
        t.SetText(s["text"])
        t.SetLayer(pcbnew.B_SilkS if side == "B" else pcbnew.F_SilkS)
        t.SetMirrored(side == "B")
        t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
        t.SetTextThickness(MM(s.get("thickness", max(0.15, round(0.15 * size, 3)))))
        t.SetPosition(vec(x, y))
        c = t.GetEffectiveTextShape().BBox().Centre()
        t.SetPosition(vec(2 * x - T(c.x), 2 * y - T(c.y)))
        bd.b.Add(t)


def main(src, dst):
    bd = Board(src)
    if any(z.GetZoneName() == MARK for z in bd.b.Zones()):
        raise SystemExit("this board already has the update")
    parts(bd)
    core_regulator(bd)
    servo_power(bd)
    texts(bd)
    bd.b.BuildConnectivity()
    pcbnew.ZONE_FILLER(bd.b).Fill(bd.b.Zones())
    wrong = [(net, t.GetNetname(), T(t.GetStart().x), T(t.GetStart().y)) for net, t in bd.placed if t.GetNetname() != net]
    assert not wrong, f"net changed on new copper: {wrong}"
    print(f"{len(bd.placed)} new tracks and vias, all on their own nets")
    pcbnew.SaveBoard(str(dst), bd.b)


if __name__ == "__main__":
    main(*sys.argv[1:3])
