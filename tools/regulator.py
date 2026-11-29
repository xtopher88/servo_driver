"""RP2354 core regulator copper for 0402 parts, round the VREG_LX pad. A copy of rc_usb/tools/regulator.py (release 1.0),
used by tools/update_board.py and the checks. Only this docstring differs. On servo_driver, In2 is VSERVO, so +3V3 reaches
pin 64 and CIN by two vias through a notch in the In2 +1V1 island (update_board.py CORE), not from an F.Cu pour. "rc_usb"
notes below that name rc_usb's files and dates are kept as its record.

Since 2026-11-28 the parts are 0402 again and the copper is the Raspberry Pi minimal board's (lib/rp_regulator.json, MIT,
lib/LICENSE-raspberrypi-minimal.txt; RP2350 datasheet 6.3.8 Figure 26), moved into this frame: u = x - 2.0,
v = -y - 3.438 (the reference's VREG_LX pin is at x 2.0, its pad row at y -3.438). The parts sit at the reference's
offsets (board.yaml anchors). Changes from the reference, each for a stated reason:

- VREG_FB, MCU_DM and MCU_DP leave their pins with the reference's 45-degree fan, with their bends 0.05 to 0.1 mm
  lower so that every gap is 0.15 mm: the reference runs FB 0.12 mm from CIN's +3V3 copper, and a 0.12 mm +1V1/+3V3
  rule also let the F.Cu +3V3 pour fill to 0.12 mm against its own 0.2 mm clearance (2026-11-28 route, 21 errors).
- FB ends on the first +1V1 via, not inside the +1V1 copper: Freerouting counts a track that ends inside copper away
  from a pad centre or vertex as unconnected and then skips its optimiser (2026-11-27).
- Track ends at the series resistors, CFILT, RFILT and C_USBVDD are their pad centres, for the same reason.
- 4 layers: +1V1 leaves through the reference's two vias into the In2 +1V1 island (IN2_STRIP, IN2_SQUARE), which the
  core pins reach by vias inward (route_kicad.core_vias). In1 is solid ground except where Figure 27 cuts it away
  (IN1_CUTOUT). The 2-layer board ran a B.Cu spoke instead.

Topology, as in the reference:
- CIN across VREG_VIN (pin 64) and VREG_PGND (pin 62); COUT above it; the inductor above COUT. VREG_LX (pin 63) runs up
  between their pads to the inductor's right pad. CIN, LX and COUT are all on the top side.
- CIN and COUT share one ground island, returned to the QFN ground pad at one point through two adjacent vias.
- CFILT (C_AVDD) has its own ground via, shared with nothing.
- VREG_FB (pin 65) is fed from COUT's output: it runs up the left of CIN into the +1V1 copper, never under LX.

Coordinates are millimetres from the centre of the VREG_LX pad: u to the right, v up (away from the package), seen from
the front. Pin tops are at v = 0.4; pins sit every 0.4 mm along u (pin 61 at u = 0.8 ... pin 69 at u = -2.4).
This file is plain Python: KiCad's Python (route_kicad.py) and the checks both import it.
"""

W = 0.15                                     # signal track width

# Part centres from the VREG_LX pad (u, v, rotation): the Raspberry Pi minimal board's L1, C6, C7, C9, R3, R7, R8, C12.
# board.yaml anchors these; checks/test_rc_usb.py compares the placement with them.
PARTS = {"L_VREG": (0.0, 3.75, 0), "C_VIN": (0.0, 1.16, 0), "C_VOUT": (0.0, 2.10, 0),
         "C_AVDD": (2.2, 1.60, 270), "R_AVDD": (2.2, 3.45, 270),
         "R_DP": (-3.1, 3.95, 270), "R_DM": (-2.1, 3.95, 270), "C_USBVDD": (-4.1, 3.95, 90)}

# Pad centres the tracks end on (0402: resistor pads at +-0.51, capacitor pads at +-0.48 along the part).
_R_LOW = 3.95 - 0.51                         # R_DP, R_DM: MCU-side pad
_C_LOW = 3.95 - 0.48                         # C_USBVDD: +3V3 pad
_CFILT_GND, _CFILT_AVDD = 1.60 - 0.48, 1.60 + 0.48
_RFILT_AVDD = 3.45 - 0.51

# (net, priority, [(u, v), ...]) on F.Cu, from the reference. Zone clearance 0.15, minimum width 0.15.
ZONES = [
    # VREG_VIN (pin 64) down to CIN's +3V3 pad.
    ("+3V3", 7, [(-0.5, -0.738), (-0.5, 0.612), (-0.75, 0.862), (-0.75, 1.412), (-0.3, 1.412), (-0.3, -0.738)]),
    # High-current ground: PGND pin up to the CIN and COUT ground pads and the two vias beside them.
    ("GND", 4, [(0.3, -0.288), (0.3, 1.412), (0.45, 1.412), (0.45, 1.862), (0.3, 1.862), (0.3, 2.362), (1.1, 2.362),
                (1.4, 2.062), (1.4, 1.312), (0.5, 0.412), (0.5, -0.288)]),
    # LX: a strip between the CIN and COUT pads, turning right into the inductor pad.
    ("VREG_LX", 5, [(-0.1, -0.288), (-0.1, 0.512), (-0.15, 0.562), (-0.15, 2.712), (0.35, 3.212), (0.35, 4.612),
                    (1.05, 4.612), (1.05, 2.912), (0.75, 2.612), (0.3, 2.612), (0.15, 2.462), (0.15, 0.562),
                    (0.1, 0.512), (0.1, -0.288)]),
    # +1V1: COUT's output pad, the inductor's left pad and the two vias.
    ("+1V1", 6, [(-0.35, 1.862), (-0.35, 4.612), (-1.05, 4.612), (-1.05, 2.762), (-0.75, 2.462), (-0.75, 2.312),
                 (-0.95, 2.312), (-1.3, 2.662), (-1.5, 2.662), (-1.8, 2.362), (-1.8, 1.762), (-1.5, 1.462),
                 (-1.0, 1.462), (-1.0, 1.662), (-0.45, 1.662), (-0.45, 1.862)]),
]

# (net, width, [(u, v), ...]) polylines on F.Cu. Every end is a pad centre (pins at v = 0), a via or another track's
# vertex. 45-degree lines u + v = c, each 0.15 mm clear of the next: VIN copper c = 0.112, FB c = -0.21, DM c = -0.64,
# DP c = -1.07, USB/QSPI supply c = -1.538.
TRACKS = [
    ("+1V1", W, [(-0.8, 0.0), (-0.8, 0.59), (-1.075, 0.865), (-1.075, 1.337), (-1.5, 1.762)]),   # VREG_FB from COUT
    ("VREG_AVDD", 0.2, [(0.8, 0.0), (0.8, 0.162)]),
    ("VREG_AVDD", W, [(0.8, 0.162), (1.64, 1.002), (1.64, 1.52), (2.2, _CFILT_AVDD)]),
    ("VREG_AVDD", 0.2, [(2.2, _CFILT_AVDD), (2.2, _RFILT_AVDD)]),                                 # CFILT to RFILT
    ("GND", 0.4, [(2.2, _CFILT_GND), (2.2, 0.762), (1.85, 0.412)]),                                # CFILT to its via
    ("MCU_DM", W, [(-1.2, 0.0), (-1.2, 0.56), (-2.1, 1.46), (-2.1, _R_LOW)]),                        # to R_DM
    ("MCU_DP", W, [(-1.6, 0.0), (-1.6, 0.53), (-3.1, 2.03), (-3.1, _R_LOW)]),                      # to R_DP
    ("+3V3", W, [(-2.0, 0.0), (-2.0, 0.462), (-2.4, 0.862)]),                                    # USB_OTP_VDD
    ("+3V3", W, [(-2.4, 0.0), (-2.4, 0.862), (-4.1, 2.562), (-4.1, _C_LOW)]),                    # QSPI_IOVDD, C_USBVDD
]

# (net, u, v): 0.6 mm vias, 0.3 mm drill
VIAS = [
    ("GND", 1.1, 1.462), ("GND", 1.1, 2.062),        # CIN/COUT ground: one point, two adjacent vias
    ("GND", 1.85, 0.412),                            # CFILT's own ground via
    ("+1V1", -1.5, 1.762), ("+1V1", -1.5, 2.362),    # +1V1 down to the In2 island
]

# In1 (GND) cut away under the LX node, the inductor, CIN's +3V3 pad, COUT's +1V1 pad and the VOUT vias, as datasheet
# 6.3.8.1 Figure 27 asks of a board with 4 or more layers. The CIN/COUT ground island (u >= 0.28) and CFILT keep ground
# below them; the cut stops at v 2.41, clear of the island's top via (v 2.362).
IN1_CUTOUT = [(-0.9, -0.5), (0.22, -0.5), (0.22, 2.41), (1.2, 2.41), (1.2, 4.8), (-1.2, 4.8), (-1.2, 2.75),
              (-2.0, 2.75), (-2.0, 1.3), (-0.9, 1.3)]

# In2 +1V1: a strip from the island under the MCU to the two +1V1 vias above, (u0, u1) and its top v. Its edges are
# 0.6 mm from the via centres (via radius 0.3, island zone clearance 0.25, 0.05 spare).
IN2_STRIP = (-2.1, -0.9, 2.962)
# Half-size of the +1V1 square under the MCU, from the package centre; core pins drop a via this far in (CORE_VIA_IN).
IN2_SQUARE = 4.3
CORE_VIA_IN = 3.7

# Hole in the F.Cu +3V3 pour round the inductor: no extra copper under or beside it (datasheet 6.3.8.1).
POUR_HOLE = (-1.35, 2.75, 1.35, 4.95)
