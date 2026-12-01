"""Resistance and voltage drop of the servo power paths, from the routed board's real copper.

  KiCad's Python:  power_check.py dump <board> <out.json>
  uv's Python:     power_check.py solve <out.json>        (numpy, scipy, shapely)

Each net's pads, tracks, vias and filled pours become a grid, solved as a resistor network. 35 um copper outside, 15.2 um
inside, 25 C (hot copper is about 20 to 30 % worse), 20 um via barrels. Heating is not modelled.
"""
import json
import math
import sys

# label, net, from, to, amps. 3.5 A = three servos holding (700 mA) and seven moving (200 mA). 7 A = all ten stalled.
PATHS = [
    ("XT60 + to the left regulator", "VBAT", ["J1.2"], ["U5.8"], 6.0),
    ("XT60 + to the right regulator", "VBAT", ["J1.2"], ["U6.8"], 6.0),
    ("Left switching node", "REG_SW_L", ["U5.6"], ["L3.1"], 7.0),
    ("Right switching node", "REG_SW_R", ["U6.6"], ["L4.1"], 7.0),
    ("Left 5 V: inductor to JP1", "+5V_L", ["L3.2"], ["JP1.1"], 7.0),
    ("Right 5 V: inductor to JP3", "+5V_R", ["L4.2"], ["JP3.1"], 7.0),
    ("JP1 to all ten left headers", "VSERVO_L", ["JP1.2"], [f"J{n}.2" for n in range(4, 14)], 7.0),
    ("JP3 to all ten right headers", "VSERVO_R", ["JP3.2"], [f"J{n}.2" for n in range(14, 24)], 7.0),
    ("JP1 to the farthest header, CH1", "VSERVO_L", ["JP1.2"], ["J4.2"], 1.0),
    ("JP1 to JP5 (one regulator for both)", "VSERVO_L", ["JP1.2"], ["JP5.1"], 4.0),
    ("Left headers' return to the regulator", "GND", [f"J{n}.1" for n in range(4, 14)], ["U5.9"], 7.0),
    ("Right headers' return to the regulator", "GND", [f"J{n}.1" for n in range(14, 24)], ["U6.9"], 7.0),
    ("Left regulator's return to XT60 -", "GND", ["U5.9"], ["J1.1"], 6.0),
    ("Right regulator's return to XT60 -", "GND", ["U6.9"], ["J1.1"], 6.0),
    ("XT60 + to JP2 (left side on battery)", "VBAT", ["J1.2"], ["JP2.1"], 10.0),
    ("XT60 + to JP4 (right side on battery)", "VBAT", ["J1.2"], ["JP4.1"], 10.0),
]


def dump(path, out):
    import pcbnew
    T = pcbnew.ToMM
    b = pcbnew.LoadBoard(path)
    layers = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
    nets = sorted({p[1] for p in PATHS})

    def rings(poly):
        res = []
        for k in range(poly.OutlineCount()):
            o = poly.Outline(k)
            holes = []
            for h in range(poly.HoleCount(k)):
                q = poly.Hole(k, h)
                holes.append([(T(q.CPoint(i).x), T(q.CPoint(i).y)) for i in range(q.PointCount())])
            res.append([[(T(o.CPoint(i).x), T(o.CPoint(i).y)) for i in range(o.PointCount())], holes])
        return res

    shapes, vias = [], []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() in nets:
                for k, la in enumerate(layers):
                    if p.IsOnLayer(la) and p.IsOnCopperLayer():
                        s = pcbnew.SHAPE_POLY_SET()
                        p.TransformShapeToPolygon(s, la, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
                        shapes.append([p.GetNetname(), k, rings(s), f"{f.GetReference()}.{p.GetNumber()}"])
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    q = p.GetPosition()
                    r = (T(min(p.GetSize().x, p.GetSize().y)) + T(p.GetDrillSize().x)) / 4
                    for a in range(8):                 # the barrel, joined to each layer all round the hole
                        vias.append([p.GetNetname(), T(q.x) + r * math.cos(a * math.pi / 4),
                                     T(q.y) + r * math.sin(a * math.pi / 4), T(p.GetDrillSize().x), 8])
    for t in b.GetTracks():
        if t.GetNetname() in nets:
            for k, la in enumerate(layers):
                if t.IsOnLayer(la):
                    s = pcbnew.SHAPE_POLY_SET()
                    t.TransformShapeToPolygon(s, la, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
                    shapes.append([t.GetNetname(), k, rings(s), ""])
            if t.GetClass() == "PCB_VIA":
                q = t.GetPosition()
                vias.append([t.GetNetname(), T(q.x), T(q.y), T(t.GetDrill()), 1])
    for z in b.Zones():
        if z.GetNetname() in nets and not z.GetIsRuleArea():
            for k, la in enumerate(layers):
                if z.IsOnLayer(la):
                    shapes.append([z.GetNetname(), k, rings(z.GetFilledPolysList(la)), ""])
    json.dump({"shapes": shapes, "vias": vias}, open(out, "w"))
    print(len(shapes), "copper shapes,", len(vias), "via joins")


def solve(path):
    import numpy as np
    import shapely
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import spsolve
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    d = json.load(open(path))
    X0, Y0, X1, Y1 = 73.0, 70.0, 127.0, 150.0
    rho, thick, depth = 1.72e-5, [0.035, 0.0152, 0.0152, 0.035], [0.0, 0.21, 1.39, 1.6]
    cache = {}

    def grid(net):
        if net in cache:
            return cache[net]
        g = 0.2 if net == "GND" else 0.1
        nx, ny = int((X1 - X0) / g), int((Y1 - Y0) / g)
        xx, yy = np.meshgrid(X0 + (np.arange(nx) + 0.5) * g, Y0 + (np.arange(ny) + 0.5) * g)
        m = np.zeros((4, ny, nx), bool)
        pads = {}
        for n, k, rs, ident in d["shapes"]:
            if n != net:
                continue
            geo = unary_union([Polygon(e, h).buffer(0) for e, h in rs if len(e) > 2])
            if geo.is_empty:
                continue
            a, b, c, e = geo.bounds
            i0, i1 = max(0, int((a - X0) / g) - 1), min(nx, int((c - X0) / g) + 2)
            j0, j1 = max(0, int((b - Y0) / g) - 1), min(ny, int((e - Y0) / g) + 2)
            shapely.prepare(geo)
            q = shapely.contains_xy(geo, xx[j0:j1, i0:i1], yy[j0:j1, i0:i1])
            m[k, j0:j1, i0:i1] |= q
            if ident:
                jj, ii = np.nonzero(q)
                pads.setdefault(ident, []).extend((k, j + j0, i + i0) for j, i in zip(jj.tolist(), ii.tolist()))
        idx = np.full(m.shape, -1, np.int64)
        idx[m] = np.arange(m.sum())
        I, J, C = [], [], []
        for k in range(4):
            for a, b in ((idx[k, :, :-1], idx[k, :, 1:]), (idx[k, :-1], idx[k, 1:])):
                ok = (a >= 0) & (b >= 0)
                I.append(a[ok]), J.append(b[ok]), C.append(np.full(ok.sum(), thick[k] / rho))
        first = sum(len(x) for x in I)
        vi, vj, vc = [], [], []
        for n, x, y, drill, share in d["vias"]:
            if n != net:
                continue
            i, j = int((x - X0) / g), int((y - Y0) / g)
            on = [k for k in range(4) if idx[k, j, i] >= 0]
            area = math.pi * ((drill / 2 + 0.02) ** 2 - (drill / 2) ** 2) / share
            for u, v in zip(on, on[1:]):
                vi.append(idx[u, j, i]), vj.append(idx[v, j, i]), vc.append(area / (rho * (depth[v] - depth[u])))
        I, J, C = np.concatenate([*I, np.array(vi, int)]), np.concatenate([*J, np.array(vj, int)]), \
            np.concatenate([*C, np.array(vc, float)])
        N = int(m.sum())
        L = coo_matrix((np.r_[C, C, -C, -C], (np.r_[I, J, I, J], np.r_[I, J, J, I])), shape=(N, N)).tocsr()
        _, lab = connected_components(L, directed=False)
        cache[net] = (idx, pads, I, J, C, L, lab, first)
        return cache[net]

    bad = 0
    for label, net, a, c, amps in PATHS:
        idx, pads, I, J, C, L, lab, first = grid(net)
        src = np.unique([idx[q] for p in a for q in pads[p]])
        dst = np.unique([idx[q] for p in c for q in pads[p]])
        # Every pad named must be on one piece of copper
        each = [set(lab[[idx[q] for q in pads[p]]].tolist()) for p in (*a, *c)]
        common = set.intersection(*each)
        if not common:
            print(f"{label:<40} NOT ALL CONNECTED")
            bad += 1
            continue
        comp = common.pop()
        V = np.full(len(lab), np.nan)
        V[src], V[dst] = 1.0, 0.0
        inside = lab == comp
        free, fixed = np.flatnonzero(inside & np.isnan(V)), np.flatnonzero(inside & ~np.isnan(V))
        V[free] = spsolve(L[free][:, free].tocsc(), -(L[free][:, fixed] @ V[fixed]))
        V = np.nan_to_num(V)
        total = abs((L @ V)[src].sum())
        r = 1000 / total
        via = np.abs(C[first:] * (V[I[first:]] - V[J[first:]])).max(initial=0.0) * amps / total
        print(f"{label:<40} {r:6.2f} mohm | at {amps:4.1f} A: {r * amps:5.1f} mV, {r * amps * amps / 1000:5.2f} W | "
              f"busiest via {via:4.2f} A", flush=True)
    sys.exit(bad)


if __name__ == "__main__":
    {"dump": dump, "solve": solve}[sys.argv[1]](*sys.argv[2:])
