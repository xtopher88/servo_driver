"""LIS3DH to BMI270 on the hand-routed board, made in place on 2026-11-29 (never `build`, which would erase the routing).

Runs under KiCad's Python, on the board as committed at e751d50, after `kicad_builder <board> sync` and, with KICAD_BOARD
set to this folder, `python -m kicad_builder.placement` (which writes build/placement.json and changes no board):

    & "C:/Program Files/KiCad/10.0/bin/python.exe" -B tools/update_imu.py <in.kicad_pcb> <out.kicad_pcb>

It stops if U4 is not the LIS3DH, or if the old copper is not what it expects. Everything it does not name is left as it
was. What it does (docs/STATUS.md "The BMI270"):

1. U4, C28 and C29: new footprints, values and nets, at board.yaml's anchors.
2. Near U4, it replaces the ends of the six IMU tracks and the +3V3 and GND connections of the three parts. INT1, MISO,
   MOSI and SCK stay on F.Cu. CS and INT2 were already on B.Cu and now continue there past U4, to its right and lower
   sides. No copper runs under the BMI270 on F.Cu.
"""
import json
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from update_board import B_, F, ORIGIN, Board, T, swap  # noqa: E402

PARTS = ("U4", "C28", "C29")

# Old copper: (net, [points]). Every track or via of the net whose ends are all on these points goes, and the number of
# items must match. KiCad coordinates, mm.
OLD = [
    ("IMU_INT1", 2, [(90.75, 99.775), (90.75, 97.3017), (94.5712, 93.4805)]),
    ("IMU_MISO", 4, [(91.975, 101.0), (92.2446, 101.0), (94.6852, 98.5594), (94.6852, 94.2134)]),
    ("IMU_MOSI", 2, [(91.975, 101.5), (92.2664, 101.5), (95.0369, 98.7295)]),
    ("IMU_SCK", 4, [(91.25, 102.225), (91.25, 102.5267), (91.5692, 102.8459), (92.6145, 102.8459), (95.5886, 99.8718)]),
    ("IMU_CS", 4, [(91.975, 100.5), (92.8, 99.675), (92.8, 98.6), (92.2112, 98.0112)]),
    ("IMU_INT2", 3, [(91.75, 99.775), (91.75, 98.85), (93.0, 97.6)]),
    ("+3V3", 10, [(89.525, 100.5), (88.27, 100.5), (88.25, 100.48), (88.27, 101.2298), (88.4, 101.3598), (88.4, 101.8),
                 (88.825, 102.225), (89.75, 102.225), (89.775, 103.75), (89.775, 104.675)]),
    ("GND", 13, [(88.25, 99.52), (88.25, 98.95), (88.4, 98.8), (90.25, 99.775), (90.25, 99.05), (89.8, 98.6),
                 (91.25, 99.775), (91.25, 98.55), (91.4, 98.4), (91.75, 102.225), (92.375, 102.225),
                 (91.325, 103.75), (91.325, 104.675)]),
]

# New copper: (net, layer, width, [points])
TRACKS = [
    ("IMU_INT1", F, 0.2, [(94.5712, 93.4805), (90.0, 98.0517), (90.0, 99.8375)]),
    ("IMU_MISO", F, 0.2, [(94.6852, 94.2134), (94.6852, 96.3148), (91.5, 99.5), (91.5, 99.8375)]),
    ("IMU_MOSI", F, 0.2, [(95.0369, 98.7295), (93.2664, 100.5), (91.6625, 100.5)]),
    ("IMU_SCK", F, 0.2, [(95.5886, 99.8718), (94.4604, 101.0), (91.6625, 101.0)]),
    ("IMU_CS", B_, 0.2, [(92.2112, 98.0112), (92.2112, 101.7112), (92.35, 101.85)]),
    ("IMU_CS", F, 0.2, [(92.35, 101.85), (92.0, 101.5), (91.6625, 101.5)]),
    ("IMU_INT2", B_, 0.2, [(93.0, 97.6), (93.0, 102.4), (92.2, 103.2), (91.1, 103.2)]),
    ("IMU_INT2", F, 0.2, [(91.1, 103.2), (90.5, 102.6), (90.5, 102.1625)]),
    ("+3V3", F, 0.2, [(89.8375, 100.5), (88.5, 100.5)]),                      # VDDIO to C28
    ("+3V3", F, 0.25, [(88.5, 100.5), (88.5, 101.3), (88.3, 101.5)]),
    ("+3V3", F, 0.2, [(90.0, 102.1625), (90.0, 103.5)]),                      # VDD to C29
    ("+3V3", F, 0.25, [(90.0, 103.5), (90.0, 104.4)]),
    ("GND", F, 0.25, [(88.5, 99.54), (88.5, 98.7)]),
    ("GND", F, 0.25, [(89.04, 103.5), (89.04, 104.4)]),
    ("GND", F, 0.2, [(89.8375, 101.0), (89.35, 101.0), (89.2, 101.15), (89.2, 102.0)]),    # GNDIO
    ("GND", F, 0.2, [(89.8375, 101.5), (89.2, 101.5)]),
]
VIAS = [("IMU_MISO", 94.6852, 94.2134),                        # the old one, back where it was
        ("IMU_CS", 92.35, 101.85), ("IMU_INT2", 91.1, 103.2), ("+3V3", 88.3, 101.5), ("+3V3", 90.0, 104.4),
        ("GND", 88.5, 98.7), ("GND", 89.04, 104.4), ("GND", 89.2, 102.0)]


def parts(bd):
    data = json.loads((ROOT / "build" / "placement.json").read_text())
    spec = {p["ref"]: p for p in data["parts"]}
    for ref in PARTS:
        p, a = spec[ref], data["anchors"][spec[ref]["tag"]]
        assert a["mode"] == "origin" and a["side"] == "F", (ref, a)
        swap(bd, ref, p["fp"], ORIGIN[0] + a["x"], ORIGIN[1] - a["z"], a["rot"], p["pins"])
        bd.fp[ref].SetValue(p["value"])


def copper(bd):
    for net, want, pts in OLD:
        n = bd.drop(lambda t: t.GetNetname() == net and bd.near(t, pts, 0.005))
        assert n == want, (net, n, want)
    for net, layer, w, pts in TRACKS:
        bd.track(net, pts, w, layer)
    for net, x, y in VIAS:
        bd.via(net, x, y)


def main(src, dst):
    bd = Board(src)
    if bd.fp["U4"].GetFPID().GetUniStringLibItemName() != "LGA-16_3x3mm_P0.5mm_LayoutBorder3x5y":
        raise SystemExit("U4 is not the LIS3DH: this board already has the update, or is not the board it was made for")
    copper(bd)
    parts(bd)
    bd.b.BuildConnectivity()
    pcbnew.ZONE_FILLER(bd.b).Fill(bd.b.Zones())
    wrong = [(net, t.GetNetname(), T(t.GetStart().x), T(t.GetStart().y)) for net, t in bd.placed if t.GetNetname() != net]
    assert not wrong, f"net changed on new copper: {wrong}"
    print(f"{', '.join(PARTS)} replaced; {len(bd.placed)} new tracks and vias, all on their own nets")
    pcbnew.SaveBoard(str(dst), bd.b)


if __name__ == "__main__":
    main(*sys.argv[1:3])
