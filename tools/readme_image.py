"""Makes the two README pictures, docs/images/board-front.png and board-back.png, with every element named.

Run from the project folder with kicad_builder's Python (it has Pillow):
    C:\\Projects\\AI_Design\\kicad_builder\\.venv\\Scripts\\python.exe -B -m tools.readme_image

It renders a temporary copy of the board and never changes the board itself. In that copy:
- the DNP connectors (the XT60 and the headers) are shown, because they are soldered on by hand. The DNP links
  stay hidden: they share their pads with the fitted ones, so they cannot be fitted as well
- STAND_INS replaces 3D models that KiCad does not have, and NO_MODEL lists those with no stand-in, whose parts show only
  their pads. Any other model that cannot be found is an error. U5 and U6 have no model at all.

The numbers are the README's section numbers, so change both together. Part positions come from the board file, so labels
follow parts that move. Each label lists its references and the value they must have, so a renumbered part is an error.
The picture's scale is measured from a second render without parts, where the board's edges are the picture's edges.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "pcb" / "servo_driver.kicad_pcb"
IMAGES = ROOT / "docs" / "images"
KICAD = Path(r"C:\Program Files\KiCad\10.0")
PARTS = Path(r"C:\Projects\KiCad\parts")
FONTS = Path(r"C:\Windows\Fonts")
MODELS = "${KICAD10_3DMODEL_DIR}"

# Picture only: each stand-in has the real part's body size. KiCad has no 80-pin 10 x 10 mm QFN, so the MCU's has 88 leads.
STAND_INS = {
    f"{MODELS}/Package_DFN_QFN.3dshapes/QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm.step":
        f"{MODELS}/Package_DFN_QFN.3dshapes/ArtInChip_QFN-88-1EP_10x10mm_P0.4mm_EP6.74x6.74mm.step",
    f"{MODELS}/Package_SO.3dshapes/HTSOP-8-1EP_3.9x4.9mm_Pitch1.27mm.step":
        f"{MODELS}/Package_SO.3dshapes/HTSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.4x3.2mm.step",
    "kicad-embed://abracon_aota-b201610s3r3-101-t.step": f"{MODELS}/Inductor_SMD.3dshapes/L_Cenker_CKCS201610.step",
    "kicad-embed://generic_capc1005x50.step": f"{MODELS}/Capacitor_SMD.3dshapes/C_0402_1005Metric.step",
}

NO_MODEL = {f"{MODELS}/Button_Switch_SMD.3dshapes/SW_SPDT_Shouhan_MSK12C02.step",      # SW3
            f"{MODELS}/Package_TO_SOT_SMD.3dshapes/SOT-523.step"}                           # Q1

# (section number, name, detail, references, value, side of the picture). The line starts at the middle of the
# references' pads, or at one pad ("J1.2" is J1's pin 2). A header column (more than 3 headers) gets a box, and its line
# starts at the box.
LEFT_COLUMN = [f"J{n}" for n in range(4, 14)]        # CH1 to CH10
RIGHT_COLUMN = [f"J{n}" for n in range(14, 24)]      # CH11 to CH20
FRONT = [
    (5, "S.BUS", "J3: receiver input", ["J3"], "SBUS", "top"),
    (7, "POWER DIODE", "D2: from USB", ["D2"], "PMEG4010CEJ", "top"),
    (6, "USB-C", "J2: data and logic power", ["J2"], "2171790001", "top"),
    (13, "BOOT", "SW1: button", ["SW1"], "BOOT", "top"),
    (13, "RESET", "SW2: button", ["SW2"], "RESET", "top"),
    (6, "USB ESD", "U1: protects USB data", ["U1"], "USBLC6-2P6", "left"),
    (14, "STATUS LED", "D4: green", ["D4"], "green", "left"),
    (10, "MCU", "U3: RP2354B", ["U3"], "RP2354B", "left"),
    (4, "SERVOS 1 TO 10", "J4 to J13: CH1 at the top", LEFT_COLUMN, "SERVO", "left"),
    (15, "MOTION SENSOR", "U4: BMI270", ["U4"], "BMI270", "left"),
    (7, "POWER DIODE", "D3: from the battery", ["D3"], "PMEG4010CEJ", "left"),
    (19, "LEFT JUMPERS", "JP1 (5V), JP2 (BAT)", ["JP1", "JP2"], "0R 100A", "left"),
    (18, "LEFT 5 V INDUCTOR", "L3: servos 1 to 10", ["L3"], "3.3uH", "left"),
    (18, "LEFT 5 V REGULATOR", "U5: TPS56837", ["U5"], "TPS56837RPAR", "left"),
    (2, "CAPACITOR", "C1: 1000 uF", ["C1"], "1000uF 16V", "left"),
    (21, "ESP32 HEADER", "J24: 3.3 V power and UART", ["J24"], "ESP32", "right"),
    (11, "CORE INDUCTOR", "L2: 1.1 V supply", ["L2"], "3.3uH", "right"),
    (9, "BATTERY VOLTAGE", "R9, R10, C9, Q1: sensing", ["R9", "R10", "C9"], "", "right"),
    (4, "SERVOS 11 TO 20", "J14 to J23: CH11 at the bottom", RIGHT_COLUMN, "SERVO", "right"),
    (12, "CRYSTAL", "Y1: 12 MHz", ["Y1"], "12MHz", "right"),
    (8, "BUCK INDUCTOR", "L1: 3.3 V supply", ["L1"], "1.2uH", "right"),
    (8, "3.3 V BUCK", "U2: LMR33620C", ["U2"], "LMR33620CDDAR", "right"),
    (19, "RIGHT JUMPERS", "JP3 (5V), JP4 (BAT), JP5 (L-R)", ["JP3", "JP4"], "0R 100A", "right"),
    (18, "RIGHT 5 V INDUCTOR", "L4: servos 11 to 20", ["L4"], "3.3uH", "right"),
    (18, "RIGHT 5 V REGULATOR", "U6: TPS56837", ["U6"], "TPS56837RPAR", "right"),
    (2, "CAPACITOR", "C2: 1000 uF", ["C2"], "1000uF 16V", "right"),
    (17, "MOUNTING", "H1 to H4: M3 holes", ["H4"], "M3", "right"),
    (3, "TVS", "D1: limits voltage spikes", ["D1"], "SMBJ9.0A", "bottom"),
    (1, "XT60", "J1: battery in", ["J1"], "XT60PW-M", "bottom"),
    (20, "POWER SWITCH", "SW3: left is OFF", ["SW3"], "POWER", "bottom"),
]
BACK = [
    (5, "S.BUS", "J3: G at the board edge", ["J3.1"], "SBUS", "top"),
    (4, "SERVOS 1 TO 10", "J4 to J13: CH1 at the top", LEFT_COLUMN, "SERVO", "right"),
    (4, "SERVOS 11 TO 20", "J14 to J23: CH20 at the top", RIGHT_COLUMN, "SERVO", "left"),
    (16, "SWCLK", "TP1: debug clock", ["TP1"], "SWCLK", "left"),
    (16, "SWDIO", "TP2: debug data", ["TP2"], "SWDIO", "left"),
    (16, "GND", "TP3: debug ground", ["TP3"], "GND", "left"),
    (16, "3V3", "TP4: 3.3 V supply", ["TP4"], "3V3", "left"),
    (17, "MOUNTING", "H1 to H4: M3 holes", ["H3"], "M3", "right"),
    (1, "XT60 -", "J1 pin 1: ground", ["J1.1"], "XT60PW-M", "left"),
    (1, "XT60 +", "J1 pin 2: battery +", ["J1.2"], "XT60PW-M", "right"),
]

SCALE = 20                                   # picture pixels per mm
SIDE, END = 560, 200                         # space beside the board, and above and below it, in pixels
LEADER = 64
GAP, WIDE = 92, 330                          # least distance between labels: one above another, and side by side
BG, INK, MUTED, LINE = (228, 233, 239), (31, 35, 40), (89, 99, 110), (9, 105, 218)

DUMP = """
import json, sys, pcbnew
board = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM
parts = {f.GetReference(): {"value": f.GetValue(), "pads": [[p.GetNumber(), mm(p.GetPosition().x), mm(p.GetPosition().y)]
         for p in f.Pads()]} for f in board.GetFootprints()}
open(sys.argv[2], "w").write(json.dumps(parts))
"""


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def picture_copy(text):
    """The board as text, with the DNP parts shown and every model one that exists."""
    for missing, stand_in in STAND_INS.items():
        assert f'"{missing}"' in text, f"{missing} is not on the board any more: remove its stand-in"
        text = text.replace(f'"{missing}"', f'"{stand_in}"')
    head, *parts = text.split("\n\t(footprint ")
    shown = 0
    for i, part in enumerate(parts):
        if re.search(r'\(property "Reference" "J\d+"', part):
            parts[i], n = re.subn(r"(\n\t\t\(attr [^)]*?) dnp\)", r"\1)", part, count=1)
            shown += n
    assert shown == 22, f"expected the XT60 and 21 headers, found {shown} DNP connectors"
    text = "\n\t(footprint ".join([head, *parts])
    for model in sorted(set(re.findall(r'\(model "([^"]*)"', text))):
        if model in NO_MODEL:
            continue
        path = model.replace(MODELS, str(KICAD / "share/kicad/3dmodels")).replace("${KICAD_PARTS_DIR}", str(PARTS))
        assert Path(path).is_file(), f"no 3D model at {path}: add a stand-in"
    return text


def render(folder, name, text, quality, side):
    board = folder / f"{name}.kicad_pcb"
    board.write_text(text, encoding="utf-8", newline="")
    shutil.copy(BOARD.with_suffix(".kicad_pro"), folder / f"{name}.kicad_pro")
    png = folder / f"{name}.png"
    subprocess.run([str(KICAD / "bin/kicad-cli.exe"), "pcb", "render", "--side", side, "-w", "2400", "-h", "2400",
                    "--zoom", "0.8", "--quality", quality, "--background", "transparent", "-D",
                    f"KICAD_PARTS_DIR={PARTS.as_posix()}", "-o", str(png), str(board)],
                   check=True, stdout=subprocess.DEVNULL)
    return Image.open(png).convert("RGBA")


def solid_box(image):
    return image.getchannel("A").point(lambda a: 255 if a > 128 else 0).getbbox()


def spread(places, gap):
    """Moves sorted places at least gap apart. Each crowded group stays centred on the places it started from."""
    groups = []
    for place in places:
        groups.append([[place], place])
        while len(groups) > 1:
            (before, a), (after, b) = groups[-2:]
            if b - a >= gap * (len(before) + len(after)) / 2:
                break
            joined = before + after
            groups[-2:] = [[joined, sum(joined) / len(joined)]]
    return [centre + (i - (len(group) - 1) / 2) * gap for group, centre in groups for i in range(len(group))]


def picture(text, parts, side, labels, out):
    front = side == "top"
    outline = yaml.safe_load((ROOT / "board.yaml").read_text(encoding="utf-8"))["outline"]
    width, height, (ox, oy) = outline["w"], outline["h"], outline["kicad_origin"]
    bare = re.sub(r'\n\t\t\(model ".*?\n\t\t\)', "", text, flags=re.S)
    assert "(model " not in bare, "could not remove every 3D model for the measuring picture"

    with tempfile.TemporaryDirectory() as tmp:
        full = render(Path(tmp), "full", text, "high", side)
        x0, y0, x1, y1 = solid_box(render(Path(tmp), "bare", bare, "basic", side))
    px, py = (x1 - x0) / width, (y1 - y0) / height
    assert abs(px / py - 1) < 0.005, f"the measured scales disagree: {px:.3f} and {py:.3f} px/mm"

    # Keep the solid pixels. The rest is the floor shadow KiCad draws around the board.
    full.putalpha(full.getchannel("A").point(lambda a: max(0, (a - 200) * 255 // 55)))
    bx0, by0, bx1, by1 = solid_box(full)
    assert min(bx0, by0) > 0 and bx1 < full.width and by1 < full.height, "the board is cut off: lower the zoom"

    k = SCALE / px
    cut = full.crop((bx0, by0, bx1, by1))
    cut = cut.resize((round(cut.width * k), round(cut.height * k)), Image.LANCZOS)
    top = END if any(label[5] == "top" for label in labels) else 60
    bottom = END if any(label[5] == "bottom" for label in labels) else 60
    page = Image.new("RGBA", (cut.width + 2 * SIDE, cut.height + top + bottom), BG + (255,))
    page.alpha_composite(cut, (SIDE, top))
    draw = ImageDraw.Draw(page)
    big, small, digits = font("segoeuib.ttf", 34), font("segoeui.ttf", 26), font("segoeuib.ttf", 27)

    def to_page(x, y):
        """Board file millimetres to picture pixels. The back is seen mirrored, so its X counts from the right edge."""
        across = x - (ox - width / 2) if front else (ox + width / 2) - x
        return (SIDE + (across * px + x0 - bx0) * k, top + ((y - (oy - height / 2)) * py + y0 - by0) * k)

    def pads(refs, value):
        found = []
        for name in refs:
            ref, _, pin = name.partition(".")
            assert ref in parts, f"{ref} is not on the board"
            assert parts[ref]["value"].startswith(value), f"{ref} is {parts[ref]['value']!r}, expected {value!r}"
            found += [to_page(x, y) for number, x, y in parts[ref]["pads"] if number and pin in ("", number)]
        assert found, f"no pads for {refs}"
        return found

    def middle(refs, value):
        xs, ys = zip(*pads(refs, value))
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    def column(refs):
        """The box around a header column, and the heights between its headers, where lines can cross it."""
        rows = sorted(middle([ref], "SERVO")[1] for ref in refs)
        xs = [x for x, _ in pads(refs, "SERVO")]
        half = (rows[1] - rows[0]) / 2
        return ((min(xs) - half, rows[0] - half, max(xs) + half, rows[-1] + half),
                [rows[0] - half] + [row + half for row in rows])

    def leader(line, start=True):
        draw.line(line, fill=BG, width=8, joint="curve")            # a pale edge, so the line shows up on the board
        if start:
            x, y = line[0]
            draw.ellipse((x - 9, y - 9, x + 9, y + 9), fill=BG)
        draw.line(line, fill=LINE, width=3, joint="curve")
        if start:
            draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=LINE)

    def badge(x, y, number):
        draw.ellipse((x - 23, y - 23, x + 23, y + 23), fill=LINE)
        draw.text((x, y), str(number), font=digits, fill="white", anchor="mm")

    columns = {"left": column(LEFT_COLUMN if front else RIGHT_COLUMN),
               "right": column(RIGHT_COLUMN if front else LEFT_COLUMN)}
    for box, _ in columns.values():
        draw.rounded_rectangle(box, radius=10, outline=BG, width=8)
        draw.rounded_rectangle([box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2], radius=8, outline=LINE, width=4)

    for where in ("left", "right"):
        left = where == "left"
        box, crossings = columns[where]
        inner, outer = (box[2], box[0]) if left else (box[0], box[2])
        edge = SIDE - 12 if left else page.width - SIDE + 12
        free, rows = list(crossings), []
        for number, name, detail, refs, value, on in labels:
            if on != where:
                continue
            x, y = middle(refs, value)
            if len(refs) > 3:                                       # a header column: the line starts at its box
                line = [(outer, y), (edge, y)]
            elif box[1] - 60 <= y <= box[3] + 30 and (x > inner if left else x < inner):
                row = min(free, key=lambda r: abs(r - y))           # behind a column: cross it between two headers
                free.remove(row)
                step = 14 if left else -14
                line = [(x, y), (inner + step, row), (edge, row)]
            else:
                line = [(x, y), (edge, y)]
            rows.append((line, number, name, detail))
        rows.sort(key=lambda row: row[0][-1][1])
        for (line, number, name, detail), y in zip(rows, spread([row[0][-1][1] for row in rows], GAP)):
            end = SIDE - LEADER if left else page.width - SIDE + LEADER
            leader([*line, (end, y)])
            out_by = -1 if left else 1
            badge(end + out_by * 23, y, number)
            tx, anchor = end + out_by * 58, "r" if left else "l"
            draw.text((tx, y + 1), name, font=big, fill=INK, anchor=anchor + "s")
            draw.text((tx, y + 7), detail, font=small, fill=MUTED, anchor=anchor + "a")

    for where in ("top", "bottom"):
        above = where == "top"
        rows = sorted((*middle(refs, value), number, name, detail)
                      for number, name, detail, refs, value, on in labels if on == where)
        edge = top - 10 if above else page.height - bottom + 10
        end = top - LEADER if above else page.height - bottom + LEADER
        for (x, y, number, name, detail), cx in zip(rows, spread([row[0] for row in rows], WIDE)):
            leader([(x, y), (x, edge), (cx, end)])
            badge(cx, end - 23 if above else end + 23, number)
            first, second = (end - 92, end - 56) if above else (end + 52, end + 90)
            draw.text((cx, first), name, font=big, fill=INK, anchor="ms" if above else "ma")
            draw.text((cx, second), detail, font=small, fill=MUTED, anchor="ms" if above else "ma")

    out.parent.mkdir(parents=True, exist_ok=True)
    page.convert("RGB").save(out, optimize=True)
    print(f"{out.relative_to(ROOT)}: {page.width} x {page.height}, {out.stat().st_size / 1e6:.2f} MB, "
          f"measured {px:.2f} x {py:.2f} px/mm")


def main():
    text = picture_copy(BOARD.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        copy, dump, found = Path(tmp) / "board.kicad_pcb", Path(tmp) / "dump.py", Path(tmp) / "parts.json"
        shutil.copy(BOARD, copy)
        dump.write_text(DUMP, encoding="utf-8")
        subprocess.run([str(KICAD / "bin/python.exe"), "-B", str(dump), str(copy), str(found)], check=True)
        parts = json.loads(found.read_text())
    picture(text, parts, "top", FRONT, IMAGES / "board-front.png")
    picture(text, parts, "bottom", BACK, IMAGES / "board-back.png")


if __name__ == "__main__":
    main()
