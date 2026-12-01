"""Where a small part fits on the routed board without touching existing copper. KiCad's Python.

    python.exe find_spot.py <board> <ref> <x> <y> <radius>      candidates nearest (x, y), KiCad coordinates
"""
import sys

import pcbnew

MM, T = pcbnew.FromMM, pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
ref, cx, cy, rad = sys.argv[2], *map(float, sys.argv[3:6])
part = b.FindFootprintByReference(ref)
CLR, GAP = MM(0.16), MM(0.05)
net = {p.GetNumber(): p.GetNetname() for p in part.Pads()}

others = [f for f in b.GetFootprints() if f.GetReference() != ref and not f.IsFlipped()]
for f in [*others, part]:
    f.BuildCourtyardCaches()
yards = [f.GetCourtyard(pcbnew.F_CrtYd) for f in others]
copper = [t for t in b.GetTracks() if t.IsOnLayer(pcbnew.F_Cu)] + \
         [p for f in others for p in f.Pads() if p.IsOnLayer(pcbnew.F_Cu) or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]
near = MM(rad + 4)
copper = [c for c in copper if c.GetBoundingBox().GetInflated(0).Intersects(
    pcbnew.BOX2I(pcbnew.VECTOR2I(MM(cx) - near, MM(cy) - near), pcbnew.VECTOR2I(2 * near, 2 * near)))] \
    if hasattr(pcbnew.BOX2I, "GetInflated") else copper

out = []
n = int(rad / 0.1)
for rot in (0, 90, 180, 270):
    part.SetOrientationDegrees(rot)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = cx + i * 0.1, cy + j * 0.1
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if d > rad:
                continue
            part.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
            ok = True
            for p in part.Pads():
                s = p.GetEffectiveShape(pcbnew.F_Cu)
                for c in copper:
                    if c.GetNetname() == net[p.GetNumber()] and c.GetClass() != "PCB_VIA":
                        continue
                    if not c.GetBoundingBox().Intersects(p.GetBoundingBox().Inflate(CLR)):
                        continue
                    if c.GetEffectiveShape(pcbnew.F_Cu).Collide(s, CLR):
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                continue
            part.BuildCourtyardCaches()
            me = part.GetCourtyard(pcbnew.F_CrtYd)
            if any(y_.OutlineCount() and me.Collide(y_, GAP) for y_ in yards):
                continue
            out.append((round(d, 2), round(x, 2), round(y, 2), rot))
for c in sorted(out)[:14]:
    print(c)
print(len(out), "free positions")
