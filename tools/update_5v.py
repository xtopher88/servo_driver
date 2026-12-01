"""The 2026-11-30 update: two 5 V servo regulators, made in place on the hand-routed board as committed at 1b48b43
(never `build` on the real board, which would erase the routing). docs/STATUS.md "The 5 V regulators".

Runs under KiCad's Python:
    python.exe -B update_5v.py <hand-routed.kicad_pcb> <trial.kicad_pcb> <out.kicad_pcb> <project .pretty folder>

The trial board comes from `build` in a THROWAWAY copy of this project. It gives the new parts' positions, nets and schematic links, and every existing
pad's new net. It stops if the hand-routed board is not the one expected. Everything it does not name is left as it was.
It does not route the small signals: route_small.py does that next.

1. The board is 20 mm taller at the bottom. J1, C1, C2, D1, H3, H4 and their copper move down 20 mm.
2. VSERVO becomes VBAT (battery), VSERVO_L and VSERVO_R (one for each column). VSERVO_SENSE becomes VBAT_DIV and VBAT_SENSE.
3. The new parts, and the power copper.
"""
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_board import B_, F, IN1, IN2, MM, T, Board, vec  # noqa: E402

DY = 20.0
MOVED = ("J1", "C1", "C2", "D1", "H3", "H4")
TOL = 0.02

# ---- copper that goes: 1.0 mm risers from the old XT60 band to the columns, and the via rows at the columns' feet
DROP = [
    ("VSERVO", 5, [(80.0, 103.0), (85.0, 108.0), (85.0, 119.0), (120.0, 103.0), (115.0, 108.0), (115.0, 116.15),
                   (115.85, 117.0)]),
    ("VSERVO", 12, [(x, y) for k, y in ((82.9, 105.9), (83.7, 106.5), (84.5, 107.1), (85.3, 107.7), (84.1, 108.9),
                                        (85.9, 108.9)) for x in (k, round(200 - k, 3))]),
    ("GND", 4, [(77.46, 79.57), (77.46, 107.31), (81.2, 111.05), (122.54, 79.57), (122.54, 107.31), (118.8, 111.05)]),
    ("VSYS", 1, [(99.8, 108.635), (99.8, 107.365)]),                    # U2 EN was tied to VIN
]
# GND copper above the line that belongs to C1, C2 and D1, and moves with them
GND_MOVES = [(81.2, 111.05), (82.75, 111.05), (118.8, 111.05), (117.25, 111.05), (89.22, 112.75), (89.22, 114.45),
             (90.95, 113.8), (90.95, 115.1)] + [(x, y) for x in (79.5, 120.5) for y in (109.5, 111.0, 112.5)]
MOVES_Y = 113.0                                       # VSERVO copper wholly below this moves with the XT60

# ---- new copper. KiCad coordinates, mm.
EDGE = (73.5, 70.5, 126.5, 149.5)
PLANE = [(75.0, 70.5), (125.0, 70.5), (126.5, 72.0), (126.5, 148.0), (125.0, 149.5), (75.0, 149.5), (73.5, 148.0),
         (73.5, 72.0)]
ISLAND_HOLE = [(86.0, 77.5), (108.5, 77.5), (108.5, 106.0), (86.0, 106.0)]       # round the +3V3 island, as before
GND_F = [(73.5, 77.6), (78.6, 77.6), (78.6, 105.8), (121.4, 105.8), (121.4, 77.6), (126.5, 77.6), (126.5, 149.5),
         (73.5, 149.5)]


def mirror(pts):
    return [(round(200 - x, 4), y) for x, y in pts]


# net, layer, priority, clearance, name, polygon
POWER = [
    # Battery: XT60, C1, C2, D1 and the left regulator's input; then the right regulator's input, fed from In2
    ("VBAT", F, 3, 0.25, "VBAT_main",
     [(90.95, 125.35), (93.4, 125.35), (93.4, 124.8), (99.75, 124.8), (99.75, 136.9), (121.2, 137.0), (121.2, 143.0),
      (78.8, 143.0), (78.8, 137.0), (91.5, 137.0), (91.5, 126.6), (90.95, 126.6)]),
    ("VBAT", F, 3, 0.25, "VBAT_reg_R",
     [(100.3, 116.6), (107.7, 116.6), (107.7, 121.0), (109.05, 121.0), (109.05, 122.27), (106.7, 122.27),
      (106.7, 122.75), (105.2, 122.75), (105.2, 122.2), (100.3, 122.2)]),
    ("VBAT", F, 3, 0.25, "VBAT_JP2", [(73.8, 104.4), (76.6, 104.4), (76.6, 111.05), (73.8, 111.05)]),
    ("VBAT", F, 3, 0.25, "VBAT_JP4", mirror([(73.8, 104.4), (76.6, 104.4), (76.6, 111.05), (73.8, 111.05)])),
    # Servo rails: each column's strip, opening out round its shared pad
    ("VSERVO_L", F, 3, 0.25, "VSERVO_L_top",
     [(78.5, 77.6), (81.5, 77.6), (81.5, 104.0), (82.6, 104.3), (82.6, 108.7), (77.1, 108.7), (77.1, 104.0),
      (78.5, 104.0)]),
    ("VSERVO_R", F, 3, 0.25, "VSERVO_R_top",
     [(118.5, 77.6), (121.5, 77.6), (121.5, 104.0), (122.9, 104.0), (122.9, 108.7), (116.9, 108.7), (116.9, 104.3),
      (118.5, 104.0)]),
    # Left rail to JP5, across the board on B.Cu
    ("VSERVO_L", F, 4, 0.25, "VSERVO_L_JP5", [(116.9, 109.2), (120.9, 109.2), (120.9, 113.1), (116.9, 113.1)]),
    ("VSERVO_L", B_, 2, 0.25, "VSERVO_L_bottom",
     [(77.1, 104.2), (82.4, 104.2), (82.4, 111.4), (116.9, 111.4), (116.9, 109.2), (120.9, 109.2), (120.9, 115.6),
      (77.1, 115.6)]),
    # 5 V: inductor, output capacitors, TVS and link
    ("+5V_L", F, 3, 0.25, "5V_L",
     [(83.2, 104.4), (88.0, 104.4), (88.0, 118.7), (79.5, 118.7), (78.5, 120.7), (77.6, 121.0), (77.6, 123.7),
      (75.0, 123.7), (75.0, 121.0), (76.9, 120.7), (76.9, 111.0), (83.2, 111.0)]),
    ("+5V_R", F, 3, 0.25, "5V_R",
     [(112.1, 104.4), (116.5, 104.4), (116.5, 113.4), (121.2, 113.4), (121.2, 111.1), (123.1, 111.1), (123.1, 120.8),
      (125.0, 121.0), (125.0, 123.7), (122.5, 123.7), (120.5, 120.7), (118.5, 118.2), (112.1, 118.2)]),
    # Switching nodes: from pin 6 to the inductor and the boot capacitor, as small as the pads allow
    ("REG_SW_L", F, 10, 0.2, "SW_L",
     [(81.8, 124.0), (86.2, 124.0), (89.3, 124.2), (89.3, 124.84), (91.4, 124.84), (91.4, 125.09), (89.4, 125.09),
      (89.4, 126.92), (90.38, 126.92), (90.38, 127.88), (86.0, 128.1), (81.8, 128.1)]),
    ("REG_SW_R", F, 10, 0.2, "SW_R",
     [(108.6, 122.5), (110.6, 122.5), (110.6, 120.67), (109.62, 120.67), (109.62, 119.72), (110.9, 119.72),
      (114.0, 122.9), (118.2, 123.1), (118.2, 127.2), (114.1, 127.2), (110.7, 123.5), (110.4, 122.75),
      (108.6, 122.75)]),
]
PLANES_IN2 = [
    ("VSERVO_L", [(75.0, 70.5), (108.0, 70.5), (108.0, 77.5), (86.0, 77.5), (86.0, 109.0), (77.1, 109.0),
                  (77.1, 107.9), (73.5, 107.9), (73.5, 72.0)]),
    ("VSERVO_R", [(113.0, 70.5), (125.0, 70.5), (126.5, 72.0), (126.5, 107.9), (122.9, 107.9), (122.9, 109.0),
                  (113.0, 109.0)]),
]
LEFT_VIAS = (
    [("VSERVO", x, y) for x in (77.5, 78.9) for y in (104.8, 106.2, 107.6)]           # F.Cu and B.Cu to In2
    + [("VBAT", x, y) for x in (74.1, 75.1, 76.1) for y in (108.7, 109.7, 110.6)]       # battery link
    + [("GND", x, y) for x in (74.2, 75.4) for y in (101.6, 102.9)]                     # foot of the column
    + [("GND", 76.1, y) for y in (112.2, 114.65, 117.1, 119.55)]                        # output capacitors
    + [("GND", 75.2, 128.6), ("GND", 77.0, 128.6)])                                     # TVS
VIAS = [(n if n != "VSERVO" else "VSERVO_L", x, y, 0.6, 0.3) for n, x, y in LEFT_VIAS]
VIAS += [(n if n != "VSERVO" else "VSERVO_R", round(200 - x, 3), y, 0.6, 0.3) for n, x, y in LEFT_VIAS]
VIAS += [("VSERVO_L", x, y, 0.6, 0.3) for x in (117.5, 118.9, 120.3) for y in (109.7, 110.95)]
VIAS += [("VBAT", x, y, 0.6, 0.3) for x in (101.0, 102.4, 103.8, 105.2, 106.6) for y in (117.4, 118.8, 120.2)]
VIAS += [("GND", x, y, 0.6, 0.3) for x in (95.4, 96.8, 98.2, 99.6) for y in (121.9, 120.5)]
VIAS += [("GND", x, y, 0.6, 0.3) for x in (100.8, 102.2, 103.6) for y in (125.7, 127.1)]
# PGND and AGND vias beside the pads, never in them: an open via in a pad would draw the solder away
PGND = [(93.41, 124.40), (92.05, 123.94), (91.50, 123.94), (90.95, 123.94)]
PGND_TRACKS = [([(93.1, 124.39), (93.41, 124.40)], 0.3), ([(90.95, 123.94), (92.05, 123.94)], 0.3)] \
    + [([(x, 123.94), (x if x > 91.2 else 91.2, 124.39)], 0.3) for x in (92.05, 91.50, 90.95)] \
    + [([(91.155, 123.2), (91.155, 123.94)], 0.25)]
BOOT = [(90.0, 125.465), (90.0, 125.9), (90.65, 126.55), (91.3, 127.2)]


def turned(pts):
    """The left regulator turned by 180 degrees onto the right one: U5 at (91.4, 124.6), U6 at (108.6, 123.0)."""
    return [(round(200 - x, 4), round(247.6 - y, 4)) for x, y in pts]


TRACKS = [("GND", [(77.46, 79.57), (77.46, 102.43)], 1.0), ("GND", [(122.54, 79.57), (122.54, 102.43)], 1.0),
          ("REG_BOOT_L", BOOT, 0.25), ("REG_BOOT_R", turned(BOOT), 0.25)]
for pts_, w_ in PGND_TRACKS:
    TRACKS += [("GND", pts_, w_), ("GND", turned(pts_), w_)]
for q_ in (PGND, turned(PGND)):
    VIAS += [("GND", x, y, 0.45, 0.2) for x, y in q_]

# Ground for the small parts, straight to In1: one via between R38 and R41 (the gaps on either side carry FB and EN), one
# beside C39 and one beside R39. The same on the right.
ANALOG = [([(91.15, 120.24), (92.65, 120.24)], (91.90, 120.24)), ([(89.70, 120.27), (88.90, 120.27)], (88.90, 120.27)),
          ([(94.15, 120.24), (94.95, 120.24)], (94.95, 120.24))]
for pts_, v_ in ANALOG:
    TRACKS += [("GND", pts_, 0.25), ("GND", turned(pts_), 0.25)]
    VIAS += [("GND", *v_, 0.45, 0.2), ("GND", *turned([v_])[0], 0.45, 0.2)]

SOLID = {"U5": ("8", "9"), "U6": ("8", "9")}
SOLID.update({r: ("1", "2") for r in ["L3", "L4", "D5", "D6"] + [f"JP{k}" for k in range(1, 6)]
              + [f"C{k}" for k in (30, 31, 32, 34, 35, 36, 37, 40, 41, 42, 44, 45, 46, 47)]})


def at(p):
    return T(p.x), T(p.y)


def ends(t):
    return [at(t.GetPosition())] if t.GetClass() == "PCB_VIA" else [at(t.GetStart()), at(t.GetEnd())]


def on(t, pts):
    return all(any(abs(x - a) < TOL and abs(y - b) < TOL for a, b in pts) for x, y in ends(t))


def main(src, trial, dst, pretty):
    bd = Board(src)
    b = bd.b
    tr = {f.GetReference(): f for f in pcbnew.LoadBoard(trial).GetFootprints()}
    if "U5" in bd.fp:
        raise SystemExit("this board already has the update")
    down = pcbnew.VECTOR2I(0, MM(DY))

    def net(name):
        n = b.FindNet(name)
        if n is None:
            b.Add(pcbnew.NETINFO_ITEM(b, name))
            n = b.FindNet(name)
        return n

    # ---- every part of the old board must be where the trial has it, apart from the six that move
    for r, f in bd.fp.items():
        dx, dy = (T(tr[r].GetPosition().x - f.GetPosition().x), T(tr[r].GetPosition().y - f.GetPosition().y))
        want = DY if r in MOVED else 0.0
        assert abs(dx) < 0.001 and abs(dy - want) < 0.001, (r, dx, dy)
        assert f.GetPath().AsString() == tr[r].GetPath().AsString(), r

    # ---- old copper
    for name, want, pts in DROP:
        n = bd.drop(lambda t: t.GetNetname() == name and on(t, pts))
        assert n == want, (name, pts[:2], n, want)
    moved = renamed = 0
    for t in b.GetTracks():
        e = ends(t)
        if t.GetNetname() == "VSERVO":
            if min(y for _, y in e) > MOVES_Y:
                t.Move(down)
                moved += 1
                new = "VBAT"
            elif all(108 < x < 111 and 84 < y < 87 for x, y in e) or all(91 < x < 92 and 108 < y < 110 for x, y in e):
                new = "VBAT"                                                # R9's and D3's feeds
            else:
                assert all(y < 104 for _, y in e) and (max(x for x, _ in e) < 90 or min(x for x, _ in e) > 112), e
                new = "VSERVO_L" if e[0][0] < 100 else "VSERVO_R"
            t.SetNet(net(new))
            renamed += 1
        elif t.GetNetname() == "GND" and on(t, GND_MOVES):
            t.Move(down)
            moved += 1
        elif t.GetNetname() == "VSERVO_SENSE":
            t.SetNet(net("VBAT_DIV" if min(x for x, _ in e) > 107.9 else "VBAT_SENSE"))
            renamed += 1
    # The old sense track joined R10 to pin 49. Its first piece goes: Q1 is now in between.
    n = bd.drop(lambda t: t.GetNetname() == "VBAT_SENSE" and on(t, [(107.731, 87.099), (108.3, 86.531)])
                and t.GetClass() == "PCB_TRACK")
    assert n == 1, n
    print(f"old copper: {moved} pieces moved down {DY:.0f} mm, {renamed} moved to a new net")

    # ---- board outline, the six parts and board text
    for d in b.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            if d.GetShape() == pcbnew.SHAPE_T_ARC:
                if T(d.GetStart().y) > 100:
                    d.Move(down)
            else:
                for get, put in ((d.GetStart, d.SetStart), (d.GetEnd, d.SetEnd)):
                    p = get()
                    if T(p.y) > 100:
                        put(pcbnew.VECTOR2I(p.x, p.y + MM(DY)))
        elif T(d.GetPosition().y) > 110:
            d.Move(down)
    for r in MOVED:
        bd.fp[r].Move(down)
    for s, x, y in (("POWER", 114.15, 143.35), ("OFF", 110.9, 144.7), ("ON", 117.4, 144.7),
                    ("BAT", 78.2, 109.2), ("5V", 84.1, 109.2), ("5V", 114.6, 109.2), ("BAT", 123.0, 109.3),
                    ("L-R", 115.2, 111.0)):
        t = pcbnew.PCB_TEXT(b)
        t.SetText(s)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(1.0), MM(1.0)))
        t.SetTextThickness(MM(0.15))
        t.SetPosition(vec(x, y))
        c = t.GetEffectiveTextShape().BBox().Centre()
        t.SetPosition(vec(2 * x - T(c.x), 2 * y - T(c.y)))
        b.Add(t)

    # ---- nets of the existing pads, then the new parts
    changed = []
    for r, f in bd.fp.items():
        want = {}
        for p in tr[r].Pads():
            want.setdefault(p.GetNumber(), p.GetNetname())
        for p in f.Pads():
            if p.GetNetname() != want[p.GetNumber()]:
                changed.append((r, p.GetNumber()))
                p.SetNet(net(want[p.GetNumber()]))
    print(f"{len(changed)} existing pads on {len({r for r, _ in changed})} parts have a new net")
    fresh = sorted(set(tr) - set(bd.fp))
    for r in fresh:
        o = tr[r]
        name = o.GetFPID().GetUniStringLibItemName()
        f = pcbnew.FootprintLoad(str(pretty), name)
        assert f is not None, name
        f.SetFPID(pcbnew.LIB_ID("servo_driver", name))
        f.SetReference(r)
        f.SetValue(o.GetValue())
        f.SetPath(o.GetPath())
        f.SetDNP(o.IsDNP())
        f.SetExcludedFromBOM(o.IsExcludedFromBOM())
        f.SetExcludedFromPosFiles(o.IsExcludedFromPosFiles())
        assert not o.IsFlipped(), r
        b.Add(f)
        f.SetPosition(o.GetPosition())
        f.SetOrientationDegrees(o.GetOrientationDegrees())
        want = {(p.GetNumber(), p.GetPosition().x, p.GetPosition().y): p.GetNetname() for p in o.Pads()}
        for p in f.Pads():
            k = (p.GetNumber(), p.GetPosition().x, p.GetPosition().y)
            assert k in want, (r, k)
            if want[k]:
                p.SetNet(net(want[k]))
        bd.fp[r] = f
    print(f"{len(fresh)} new parts")

    # ---- copper areas
    gone = [z for z in b.Zones() if not z.GetIsRuleArea() and
            (z.GetZoneName() in ("GND_top", "GND_bottom", "VSERVO_top") or
             (z.GetNetname(), z.GetLayer()) in (("GND", IN1), ("VSERVO", IN2)))]
    assert len(gone) == 5, len(gone)
    for z in gone:
        b.Delete(z)
    x0, y0, x1, y1 = EDGE
    bd.zone("GND", F, GND_F, 1, name="GND_top")
    bd.zone("GND", B_, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 0, name="GND_bottom")
    bd.zone("GND", IN1, PLANE, 0)
    for z in [bd.zone("VBAT", IN2, PLANE, 0, holes=[ISLAND_HOLE], name="VBAT_plane")] + \
             [bd.zone(n, IN2, pts, 3, name=f"{n}_plane") for n, pts in PLANES_IN2]:
        z.SetThermalReliefSpokeWidth(MM(0.8))
    for name, layer, prio, clr, label, pts in POWER:
        bd.zone(name, layer, pts, prio, clr, 0.2, solid=label.startswith(("SW_", "5V_")), name=label)
    for r, nums in SOLID.items():
        for p in bd.fp[r].Pads():
            if p.GetNumber() in nums:
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    for r in ("R38", "R39", "R41", "C39", "R44", "R45", "R47", "C49"):      # joined by ANALOG's tracks and vias only
        for p in bd.fp[r].Pads():
            if p.GetNetname() == "GND":
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
    for name, pts, w in TRACKS:
        bd.track(name, pts, w)
    for name, x, y, size, drill in VIAS:
        bd.via(name, x, y)
        v = bd.placed[-1][1]
        v.SetWidth(MM(size))
        v.SetDrill(MM(drill))

    assert not [t for t in b.GetTracks() if t.GetNetname() in ("VSERVO", "VSERVO_SENSE")]
    assert not [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() in ("VSERVO", "VSERVO_SENSE")]
    b.BuildConnectivity()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    wrong = [(n, t.GetNetname(), ends(t)) for n, t in bd.placed if t.GetNetname() != n]
    assert not wrong, f"net changed on new copper: {wrong}"
    print(f"{len(POWER)} power areas, {len(bd.placed)} new tracks and vias, all on their own nets")
    pcbnew.SaveBoard(dst, b)


if __name__ == "__main__":
    main(*sys.argv[1:5])
