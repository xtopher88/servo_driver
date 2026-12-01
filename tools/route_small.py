"""Routed the small signals of the 2026-11-30 update, after tools/update_5v.py. Everything already on the board is fixed: this only ADDS copper.

  KiCad's Python:  route_small.py dump <board> <items.json>
  uv's Python:     route_small.py solve <items.json> <routes.json>      (needs numpy, numba and shapely)
  KiCad's Python:  route_small.py add <board> <routes.json> <out board>

A two-layer (F.Cu, B.Cu) maze router on a 0.05 mm grid. It keeps its clearance from every other net's pads, tracks, vias, holes
and power areas (the GND pours refill round new tracks). Extra cost keeps tracks away from the switching nodes,
inductors, crystal and motion sensor. KiCad's DRC afterwards is the real check.
"""
import json
import sys

G = 0.05
X0, Y0, X1, Y1 = 84.0, 80.0, 126.5, 149.5
W, CLR = 0.2, 0.155
VIA, DRILL = 0.45, 0.2              # 0.6 mm vias left two nets unrouted
VIA_COST = 45.0                        # in grid steps
# The new pads to connect. Every other piece of the net counts as already joined ("main").
NEW = {
    "REG_EN_L": ["U5.1", "R41.1", "R40.2"], "REG_FB_L": ["U5.2", "R38.1", "R37.2", "C38.2"],
    "REG_SS_L": ["U5.5", "C39.1"], "REG_MODE_L": ["U5.10", "R39.1"],
    "REG_EN_R": ["U6.1", "R47.1", "R46.2"], "REG_FB_R": ["U6.2", "R44.1", "R43.2", "C48.2"],
    "REG_SS_R": ["U6.5", "C49.1"], "REG_MODE_R": ["U6.10", "R45.1"],
    "VBAT_DIV": ["Q1.3"], "VBAT_SENSE": ["Q1.2"], "+3V3": ["Q1.1", "R42.1", "R48.1"], "VSYS": ["R49.1"],
    "+5V_L": ["R37.1", "C38.1"], "+5V_R": ["R43.1", "C48.1"],
    "SERVO_PG_L": ["U5.4", "R42.2", "U3.28"], "SERVO_EN_L": ["R40.1", "U3.17"],
    "SERVO_PG_R": ["U6.4", "R48.2", "U3.37"], "SERVO_EN_R": ["R46.1", "U3.36"],
    "BUCK_EN": ["U2.3", "R49.2", "SW3.2"],
}
MAIN = ("VBAT_DIV", "VBAT_SENSE", "+3V3", "VSYS", "+5V_L", "+5V_R")       # nets that already have copper to join
# (reference, extra cost per step on F.Cu, on B.Cu, margin in mm, whether vias are banned); None = no track at all
KEEP = [("L1", 6, 1, 0.0, True), ("L3", None, 3, 0.0, True), ("L4", None, 3, 0.0, True),
        ("U4", None, 4, 0.0, True), ("Y1", None, 6, 0.3, True), ("U5", 1, 2, 0.0, False), ("U6", 1, 2, 0.0, False)]
NO_VIA = [(101.0, 78.0, 104.6, 84.6)]                # over the core regulator and its In1 cut-out


def dump(path, out):
    import pcbnew
    T = pcbnew.ToMM
    b = pcbnew.LoadBoard(path)
    layers = {0: pcbnew.F_Cu, 1: pcbnew.B_Cu}
    items = []

    def rings(poly):
        res = []
        for k in range(poly.OutlineCount()):
            o = poly.Outline(k)
            ext = [(T(o.CPoint(i).x), T(o.CPoint(i).y)) for i in range(o.PointCount())]
            holes = []
            for h in range(poly.HoleCount(k)):
                q = poly.Hole(k, h)
                holes.append([(T(q.CPoint(i).x), T(q.CPoint(i).y)) for i in range(q.PointCount())])
            res.append([ext, holes])
        return res

    for f in b.GetFootprints():
        for p in f.Pads():
            for k, la in layers.items():
                if p.IsOnLayer(la) and p.IsOnCopperLayer():
                    s = pcbnew.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(s, la, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
                    items.append({"kind": "pad", "id": f"{f.GetReference()}.{p.GetNumber()}", "net": p.GetNetname(),
                                  "layer": k, "poly": rings(s)})
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                q = p.GetPosition()
                for k in layers:
                    items.append({"kind": "hole", "net": "", "layer": k, "seg": [T(q.x), T(q.y), T(q.x), T(q.y)],
                                  "r": T(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2 + 0.1})
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            q = t.GetPosition()
            for k in layers:
                items.append({"kind": "via", "net": t.GetNetname(), "layer": k, "seg": [T(q.x), T(q.y), T(q.x), T(q.y)],
                              "r": T(t.GetWidth(layers[k])) / 2})
        else:
            for k, la in layers.items():
                if t.GetLayer() == la:
                    s, e = t.GetStart(), t.GetEnd()
                    items.append({"kind": "track", "net": t.GetNetname(), "layer": k,
                                  "seg": [T(s.x), T(s.y), T(e.x), T(e.y)], "r": T(t.GetWidth()) / 2})
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() == "GND" and not z.GetZoneName().startswith("regulator"):
            continue
        for k, la in layers.items():
            if z.IsOnLayer(la):
                items.append({"kind": "zone", "net": z.GetNetname(), "layer": k,
                              "poly": rings(z.GetFilledPolysList(la))})
    keep = {}
    for ref, *_ in KEEP:
        f = b.FindFootprintByReference(ref)
        f.BuildCourtyardCaches()
        c = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
        keep[ref] = [T(c.GetLeft()), T(c.GetTop()), T(c.GetRight()), T(c.GetBottom())]
    json.dump({"items": items, "keep": keep}, open(out, "w"))
    print(len(items), "shapes")


def solve(path, out):
    import itertools
    import random

    import numpy as np
    import shapely
    from numba import njit
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union

    data = json.load(open(path))
    nx, ny = int(round((X1 - X0) / G)) + 1, int(round((Y1 - Y0) / G)) + 1
    xs, ys = X0 + np.arange(nx) * G, Y0 + np.arange(ny) * G
    plane = nx * ny

    def geom(it):
        if "poly" in it:
            ps = [Polygon(e, h).buffer(0) for e, h in it["poly"] if len(e) > 2]
            return unary_union(ps) if ps else None
        a, b, c, d = it["seg"]
        return (Point(a, b) if (a, b) == (c, d) else LineString([(a, b), (c, d)])).buffer(it["r"], 24)

    def cells(g, r):
        """Grid cells (y * nx + x) whose centre is within r of g."""
        a, b, c, d = g.bounds
        i0, i1 = max(0, int((a - r - X0) / G)), min(nx - 1, int((c + r - X0) / G) + 1)
        j0, j1 = max(0, int((b - r - Y0) / G)), min(ny - 1, int((d + r - Y0) / G) + 1)
        if i0 > i1 or j0 > j1:
            return np.empty(0, np.int64)
        xx, yy = np.meshgrid(xs[i0:i1 + 1], ys[j0:j1 + 1])
        shapely.prepare(g)
        m = shapely.dwithin(g, shapely.points(xx, yy), r + 1e-9)
        jj, ii = np.nonzero(m)
        return (jj + j0) * nx + ii + i0

    RT, RV = CLR + W / 2, CLR + VIA / 2
    obs = []                                   # (net, layer, track-blocked, via-blocked, via-blocked for its own net)
    own = {}                                   # net -> [(id, kind, layer, geometry)]

    def add(net, layer, kind, g, ident=None):
        bt, bv = cells(g, RT), cells(g, RV)
        # A via never goes in a surface pad, even its own net's, and holes stay apart.
        same = cells(g, VIA / 2 + 0.05) if kind == "pad" else cells(g, 0.5) if kind in ("via", "hole") else None
        obs.append((net, layer, bt, bv, same))
        if net in NEW:
            own.setdefault(net, []).append((ident, kind, layer, g))

    box = shapely.geometry.box(X0 - 1, Y0 - 1, X1 + 1, Y1 + 1)
    for it in data["items"]:
        g = geom(it)
        if g is not None and not g.is_empty and g.intersects(box):
            add(it["net"], it["layer"], it["kind"], g, it.get("id"))
    print(len(obs), "fixed shapes in the area", flush=True)

    extra = np.ones((2, plane))
    banned = np.zeros((2, plane), np.bool_)
    novia = np.zeros(plane, np.bool_)
    gx, gy = np.tile(xs, ny), np.repeat(ys, nx)
    for ref, cf, cb, m, nv in KEEP:
        a, b, c, d = data["keep"][ref]
        ins = (gx > a - m) & (gx < c + m) & (gy > b - m) & (gy < d + m)
        for k, cost in enumerate((cf, cb)):
            if cost is None:
                banned[k, ins] = True
            else:
                extra[k, ins] += cost
        if nv:
            novia |= ins
    for a, b, c, d in NO_VIA:
        novia |= (gx > a) & (gx < c) & (gy > b) & (gy < d)
    for it in data["items"]:
        if it["kind"] == "zone" and it["net"].startswith("REG_SW"):
            q = cells(geom(it), 1.2)
            extra[0, q] += 2
            extra[1, q] += 2
    edge = (gx < X0 + 0.0) | (gx > 127 - 0.5) | (gy > 150 - 0.5)

    @njit(cache=False)
    def search(bt, bv, cost, starts, goal, nx, ny, via_cost):
        plane = nx * ny
        n = 2 * plane
        dist = np.full(n, 1e18)
        prev = np.full(n, -1, np.int64)
        done = np.zeros(n, np.uint8)
        hk = np.empty(1 << 22, np.float64)
        hv = np.empty(1 << 22, np.int64)
        m = 0
        for s in starts:
            dist[s] = 0.0
            hk[m] = 0.0
            hv[m] = s
            m += 1
        dx = (1, -1, 0, 0, 1, 1, -1, -1, 0)
        dy = (0, 0, 1, -1, 1, -1, 1, -1, 0)
        while m > 0:
            u = hv[0]
            m -= 1
            lk, lv = hk[m], hv[m]
            i = 0
            while True:
                c = 2 * i + 1
                if c >= m:
                    break
                if c + 1 < m and hk[c + 1] < hk[c]:
                    c += 1
                if hk[c] >= lk:
                    break
                hk[i] = hk[c]
                hv[i] = hv[c]
                i = c
            hk[i] = lk
            hv[i] = lv
            if done[u]:
                continue
            done[u] = 1
            if goal[u]:
                return u, prev
            la = u // plane
            r = u - la * plane
            y = r // nx
            x = r - y * nx
            for k in range(9):
                if k < 8:
                    xx, yy = x + dx[k], y + dy[k]
                    if xx < 0 or yy < 0 or xx >= nx or yy >= ny:
                        continue
                    v = la * plane + yy * nx + xx
                    if bt[v]:
                        continue
                    step = (1.0 if k < 4 else 1.41421356) * cost[v]
                else:
                    if bv[r]:
                        continue
                    v = (1 - la) * plane + r
                    if bt[v]:
                        continue
                    step = via_cost
                d = dist[u] + step
                if d < dist[v] - 1e-9:
                    dist[v] = d
                    prev[v] = u
                    if m >= hk.size:
                        continue
                    i = m
                    m += 1
                    while i > 0:
                        p = (i - 1) // 2
                        if hk[p] <= d:
                            break
                        hk[i] = hk[p]
                        hv[i] = hv[p]
                        i = p
                    hk[i] = d
                    hv[i] = v
        return -1, prev

    def route_all(order):
        n_obs, n_own = len(obs), {k: len(v) for k, v in own.items()}
        result, total = {}, 0.0
        failed = []
        for net in order:
            bt = banned.copy().reshape(-1)
            bt[np.tile(edge, 2)] = True
            bv = novia | edge
            for onet, la, a, b, same in obs:
                if onet != net:
                    bt[la * plane + a] = True
                    bv[b] = True
                elif same is not None:
                    bv[same] = True
            new = NEW[net]
            ids = {}
            main_cells = []
            for ident, kind, la, g in own[net]:
                c = cells(g, 0.0)
                if kind == "zone":                    # well inside it, or the refilled pour may not reach the track
                    c = cells(g.buffer(-0.3), 0.0) if not g.buffer(-0.3).is_empty else c[:0]
                c = la * plane + c
                if ident in new:
                    ids.setdefault(ident, []).append(c)
                elif net in MAIN:
                    main_cells.append(c)
            assert set(ids) == set(new), (net, set(new) - set(ids))
            # A pad's own cells are free, even inside a banned area
            for cs in ids.values():
                for c in cs:
                    bt[c] = False
            groups = [np.concatenate(v) for v in ids.values()]
            if net in MAIN:
                m = np.concatenate(main_cells)
                groups.insert(0, m[~bt[m]])
            joined, rest = groups[0], groups[1:]
            while rest:
                goal = np.zeros(2 * plane, np.bool_)
                for r in rest:
                    goal[r] = True
                end, prev = search(bt, bv, extra.reshape(-1), joined.astype(np.int64), goal, nx, ny, VIA_COST)
                if end < 0:
                    failed.append(net)
                    break
                p = [end]
                while prev[p[-1]] >= 0:
                    p.append(prev[p[-1]])
                pts = [(int(v // plane), round(X0 + (v % plane % nx) * G, 3), round(Y0 + (v % plane // nx) * G, 3))
                       for v in p]
                result.setdefault(net, []).append(pts)
                for a, b in zip(pts, pts[1:]):
                    total += 2.0 if a[0] != b[0] else ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
                k = next(i for i, r in enumerate(rest) if end in set(r.tolist()))
                joined = np.concatenate([joined, np.array(p), rest.pop(k)])
            for pts in result.get(net, []):
                for la in (0, 1):
                    run = []
                    for q in [*pts, None]:
                        if q is not None and q[0] == la:
                            run.append((q[1], q[2]))
                        else:
                            if len(run) > 1:
                                add(net, la, "track", LineString(run).buffer(W / 2, 8))
                            run = []
                for a, b in zip(pts, pts[1:]):
                    if a[0] != b[0]:
                        for la in (0, 1):
                            add(net, la, "via", Point(a[1], a[2]).buffer(VIA / 2, 24))
        del obs[n_obs:]
        for k in own:
            del own[k][n_own[k]:]
        return result, failed, total

    nets = list(NEW)
    best = None
    rng = random.Random(1)
    for k in itertools.count():
        order = nets if k == 0 else sorted(nets, key=lambda n: (n not in hard, rng.random()))
        res, failed, total = route_all(order)
        hard = set(failed) | (hard if k else set())
        print(f"try {k + 1}: {len(failed)} failed {failed}, {total:.1f} mm", flush=True)
        if best is None or (len(failed), total) < best[:2]:
            best = (len(failed), total, res, failed)
        if k >= 11:
            break
    json.dump({"routes": best[2], "failed": best[3]}, open(out, "w"))
    print("best:", best[0], "failed", best[3], f"{best[1]:.1f} mm")


def add(path, routes, out):
    import pcbnew
    MM = pcbnew.FromMM
    b = pcbnew.LoadBoard(path)
    for z in b.Zones():
        z.UnFill()
    data = json.load(open(routes))
    assert not data["failed"], data["failed"]
    layer = (pcbnew.F_Cu, pcbnew.B_Cu)
    made = []
    for net, paths in data["routes"].items():
        n = b.FindNet(net)
        for pts in paths:
            keep = [pts[0]]
            for a, c, d in zip(pts, pts[1:], pts[2:]):
                if a[0] == c[0] == d[0] and abs((c[1] - a[1]) * (d[2] - c[2]) - (c[2] - a[2]) * (d[1] - c[1])) < 1e-7:
                    continue
                keep.append(c)
            keep.append(pts[-1])
            for a, c in zip(keep, keep[1:]):
                if a[0] != c[0]:
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(pcbnew.VECTOR2I(MM(a[1]), MM(a[2])))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetLayerPair(*layer)
                    v.SetWidth(MM(VIA))
                    v.SetDrill(MM(DRILL))
                else:
                    v = pcbnew.PCB_TRACK(b)
                    v.SetStart(pcbnew.VECTOR2I(MM(a[1]), MM(a[2])))
                    v.SetEnd(pcbnew.VECTOR2I(MM(c[1]), MM(c[2])))
                    v.SetWidth(MM(W))
                    v.SetLayer(layer[a[0]])
                v.SetNet(n)
                b.Add(v)
                made.append((net, v))
    # A one-step stub is left where a path stops inside copper it already touches
    spots = {}
    for _, v in made:
        for q in {(v.GetStart().x, v.GetStart().y), (v.GetEnd().x, v.GetEnd().y)}:
            spots[q] = spots.get(q, 0) + 1
    pads = [p for f in b.GetFootprints() for p in f.Pads()]
    for item in list(made):
        net, v = item
        if v.GetClass() == "PCB_TRACK" and v.GetLength() < MM(0.072):
            loose = [e for e in (v.GetStart(), v.GetEnd()) if spots[(e.x, e.y)] == 1
                     and not any(p.GetNetname() == net and p.HitTest(e) for p in pads)]
            if len(loose) == 1:
                made.remove(item)
                b.Delete(v)
                print("trimmed a stub of", net)
    b.BuildConnectivity()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    wrong = [(n, v.GetNetname()) for n, v in made if v.GetNetname() != n]
    assert not wrong, wrong
    print(len(made), "tracks and vias added, all on their own nets")
    pcbnew.SaveBoard(out, b)


if __name__ == "__main__":
    {"dump": dump, "solve": solve, "add": add}[sys.argv[1]](*sys.argv[2:])
