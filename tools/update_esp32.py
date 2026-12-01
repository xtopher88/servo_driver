"""The ESP32 header, made in place on the hand-routed board as committed at 93ad8fc (never `build` on the real board, which
would erase the routing). docs/STATUS.md "The ESP32 header".

  KiCad's Python:  update_esp32.py parts <board> <trial board> <out board> <project .pretty folder>
  KiCad's Python:  update_esp32.py dump <board> <items.json>
  uv's Python:     update_esp32.py solve <items.json> <routes.json>      (needs numpy, numba and shapely)
  KiCad's Python:  update_esp32.py add <board> <routes.json> <out board>

`parts` adds J24, C50, R50 and R51 and their power copper, and gives U3's pins 53 and 54 their new nets. The trial board comes
from `build` in a THROWAWAY copy of this project: it gives the new parts' positions, nets and schematic links. It stops if
anything else differs. It also moves one piece of the RESET track. The other three route the four signal nets with
route_small.py, and only add copper.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

NEW_PARTS = {"J24", "C50", "R50", "R51"}
NEW_NETS = {("U3", "53"): "ESP_TX", ("U3", "54"): "ESP_RX"}

# KiCad coordinates, mm. J24 is at (110.25, 78.65), 90 degrees: pins 1 to 4 at x 111.575, y 80.15, 79.15, 78.15 and 77.15.
# The RESET track ran straight down at x 111.8, where J24's pads now are. It moves 0.92 mm to the right, with the same ends.
RUN_OLD = [(111.8, 73.0), (111.8, 84.0196)]
RUN_NEW = [(111.8, 73.0), (111.8, 74.7), (112.72, 75.62), (112.72, 82.3), (111.8, 83.22), (111.8, 84.0196)]
TRACKS = [
    ("RUN", RUN_NEW, 0.2),
    ("+3V3", [(107.55, 78.35), (107.55, 79.95)], 0.6), ("+3V3", [(107.55, 79.15), (111.575, 79.15)], 0.6),
    ("+3V3", [(110.37, 79.15), (110.37, 82.8), (110.75, 83.2)], 0.5),                         # to C50
    ("GND", [(111.575, 80.15), (111.575, 82.2)], 0.5),                                       # pin 1
    ("GND", [(107.7, 81.45), (109.05, 81.45)], 0.5), ("GND", [(109.05, 75.85), (110.4, 75.85)], 0.5),    # solder tabs
    ("GND", [(109.05, 81.45), (108.85, 83.3)], 0.5),                                          # C50 to the lower tab
    ("GND", [(108.85, 83.6), (108.49, 84.0), (108.49, 84.77)], 0.4),                            # and to R10's ground via
]
VIAS = [("+3V3", 107.55, 78.35), ("+3V3", 107.55, 79.15), ("+3V3", 107.55, 79.95),       # to the In2 +3V3 island
        ("GND", 111.575, 81.4), ("GND", 111.575, 82.2), ("GND", 107.7, 81.45), ("GND", 110.4, 75.85)]


# Board text. BOOT and RESET were labels of SW1 and SW2. `text` labels are a footprint field, now turned off.
TEXTS = [("BOOT", 106.99, 76.6, 90), ("RESET", 115.1, 75.35, 0), ("<ESP32", 115.81, 76.7, 0)]


def parts(src, trial, dst, pretty):
    import pcbnew
    from update_board import Board, T, vec

    bd = Board(src)
    b = bd.b
    if NEW_PARTS & set(bd.fp):
        raise SystemExit("this board already has the update")
    tr = {f.GetReference(): f for f in pcbnew.LoadBoard(trial).GetFootprints()}
    assert set(tr) - set(bd.fp) == NEW_PARTS and not set(bd.fp) - set(tr), set(tr) ^ set(bd.fp)

    def net(name):
        n = b.FindNet(name)
        if n is None:
            b.Add(pcbnew.NETINFO_ITEM(b, name))
            n = b.FindNet(name)
        return n

    changed = {}
    for r, f in bd.fp.items():
        o = tr[r]
        assert f.GetPath().AsString() == o.GetPath().AsString(), r
        d = f.GetPosition() - o.GetPosition()
        assert abs(T(d.x)) < 0.001 and abs(T(d.y)) < 0.001, (r, T(d.x), T(d.y))
        want = {}
        for p in o.Pads():
            want.setdefault(p.GetNumber(), p.GetNetname())
        for p in f.Pads():
            if p.GetNetname() != want[p.GetNumber()]:
                changed[(r, p.GetNumber())] = want[p.GetNumber()]
                p.SetNet(net(want[p.GetNumber()]))
    assert changed == NEW_NETS, changed

    for r in sorted(NEW_PARTS):
        o = tr[r]
        name = o.GetFPID().GetUniStringLibItemName()
        f = pcbnew.FootprintLoad(str(pretty), name)
        assert f is not None and not o.IsFlipped(), (r, name)
        f.SetFPID(pcbnew.LIB_ID("servo_driver", name))
        f.SetReference(r)
        f.SetValue(o.GetValue())
        f.SetPath(o.GetPath())
        f.SetDNP(o.IsDNP())
        f.SetExcludedFromBOM(o.IsExcludedFromBOM())
        f.SetExcludedFromPosFiles(o.IsExcludedFromPosFiles())
        b.Add(f)
        f.SetPosition(o.GetPosition())
        f.SetOrientationDegrees(o.GetOrientationDegrees())
        want = {(p.GetNumber(), p.GetPosition().x, p.GetPosition().y): p.GetNetname() for p in o.Pads()}
        for p in f.Pads():
            p.SetNet(net(want[(p.GetNumber(), p.GetPosition().x, p.GetPosition().y)]))
        bd.fp[r] = f
    n = bd.drop(lambda q: q.GetNetname() == "RUN" and q.GetClass() == "PCB_TRACK" and bd.near(q, RUN_OLD, 0.005))
    assert n == 1, n
    for name, pts, w in TRACKS:
        bd.track(name, pts, w)
    for name, x, y in VIAS:
        bd.via(name, x, y)
    for s, x, y, rot in TEXTS:
        t = pcbnew.PCB_TEXT(b)
        t.SetText(s)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.0), pcbnew.FromMM(1.0)))
        t.SetTextThickness(pcbnew.FromMM(0.15))
        t.SetTextAngle(pcbnew.EDA_ANGLE(float(rot), pcbnew.DEGREES_T))
        t.SetPosition(vec(x, y))
        c = t.GetEffectiveTextShape().BBox().Centre()
        t.SetPosition(vec(2 * x - T(c.x), 2 * y - T(c.y)))
        b.Add(t)
    b.BuildConnectivity()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    wrong = [(n, t.GetNetname()) for n, t in bd.placed if t.GetNetname() != n]
    assert not wrong, f"net changed on new copper: {wrong}"
    print(f"{len(NEW_PARTS)} new parts, {len(changed)} pads with a new net, {len(bd.placed)} tracks and vias")
    pcbnew.SaveBoard(dst, b)


def router():
    import route_small as rs
    rs.X0, rs.Y0, rs.X1, rs.Y1 = 98.0, 70.6, 116.0, 96.0
    rs.NEW = {"ESP_TX": ["R50.1", "U3.53"], "ESP_TX_OUT": ["R50.2", "J24.3"],
              "ESP_RX": ["R51.2", "U3.54"], "ESP_RX_IN": ["R51.1", "J24.4"]}
    rs.MAIN = ()
    return rs


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    parts(*args) if cmd == "parts" else getattr(router(), cmd)(*args)
