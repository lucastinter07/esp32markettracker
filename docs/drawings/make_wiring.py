"""Generates the wiring diagram: wiring.drawio (editable in draw.io) and wiring.svg.

Both files come from the one wire list below, so they always agree. GPIO numbers
match include/config.h. Run:  python docs/drawings/make_wiring.py
If you edit wiring.drawio by hand afterwards, export the SVG from draw.io instead
of re-running this script (it would overwrite your edits).
"""
import os
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1040, 1000
FONT = "Helvetica, Arial, sans-serif"

# ---- ESP32-S3-DevKitC-1 headers, top to bottom (J1 left, J3 right) ----
J1 = ["3V3", "3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15", "GPIO16", "GPIO17",
      "GPIO18", "GPIO8", "GPIO3", "GPIO46", "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13",
      "GPIO14", "5V", "GND"]
J3 = ["GND", "TX/43", "RX/44", "GPIO1", "GPIO2", "GPIO42", "GPIO41", "GPIO40", "GPIO39",
      "GPIO38", "GPIO37", "GPIO36", "GPIO35", "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21",
      "GPIO20", "GPIO19", "GND", "GND"]
BX, BY, BW, BH = 620, 60, 260, 700
ROW0, PITCH = 130, 26


def row_y(r):
    return ROW0 + PITCH * r


# ---- Display module pins (functional names), ordered like the J1 pins they meet ----
# (label, J1 row, color)
DISPLAY = [
    ("VCC", 0, "#d62728"),
    ("TOUCH INT", 3, "#e377c2"),
    ("TOUCH RST", 4, "#7f7f7f"),
    ("LCD DC", 7, "#8c564b"),
    ("LCD BL", 8, "#bcbd22"),
    ("LCD RST", 9, "#5d6d7e"),
    ("TOUCH SDA", 11, "#2ca02c"),
    ("TOUCH SCL", 14, "#17becf"),
    ("LCD CS", 15, "#16a085"),
    ("MOSI", 16, "#1f77b4"),
    ("SCK", 17, "#e67e22"),
    ("MISO", 18, "#8e44ad"),
    ("GND", 21, "#222222"),
]
DX, DW = 60, 240


def disp_y(k):   # half a pitch off the J1 rows, so no display wire shares a line with a J1 wire
    return row_y(k) + PITCH // 2

# Buttons + buzzer on the left (J1), BACK on the right (J3): (label, row, y, color, lane x)
PARTS = [
    ("Button SELECT", 5, 560, "#34495e", 340),
    ("Button PREV", 6, 620, "#34495e", 360),
    ("Passive buzzer", 10, 680, "#9a7d0a", 380),
    ("Button NEXT", 19, 740, "#34495e", 400),
]
BACK_Y = 800
PX, PW = 110, 190          # part boxes x 110..300
BUS_X, BUS_W, BUS_Y0, BUS_Y1 = 40, 24, 530, 830
GND_COLOR = "#222222"

# ---------------------------------------------------------------- model
boxes = []   # (id, x, y, w, h, title, subtitle, fill, stroke)
pins = []    # (id, cx, cy, label, side('L'/'R'), used)
wires = []   # (id, color, src pin id, dst pin id, [points])
texts = []   # (x, y, text, size, weight, anchor, color)

boxes.append(("board", BX, BY, BW, BH, "ESP32-S3-DevKitC-1", "N8R8 · 8 MB flash · 8 MB PSRAM", "#f4f6f7", "#2c3e50"))
boxes.append(("usb", BX + BW / 2 - 32, BY + BH - 12, 64, 24, "USB-C", "", "#d5d8dc", "#2c3e50"))
used_j1 = {r for _, r, _ in DISPLAY} | {p[1] for p in PARTS}
used_j3 = {17, 0}
for r, name in enumerate(J1):
    pins.append((f"j1_{r}", BX, row_y(r), name, "L", r in used_j1))
for r, name in enumerate(J3):
    pins.append((f"j3_{r}", BX + BW, row_y(r), name, "R", r in used_j3))

dy0 = disp_y(0) - 70
dy1 = disp_y(len(DISPLAY) - 1) + 30
boxes.append(("display", DX, dy0, DW, dy1 - dy0, "DFR1092 3.5\" display", "ST7365P (SPI) + GT911 touch (I²C)", "#eaf2f8", "#2c3e50"))
for k, (label, r, color) in enumerate(DISPLAY):
    pid = f"d_{k}"
    pins.append((pid, DX + DW, disp_y(k), label, "R", True))
    lane = 590 - k * 14
    pts = [(lane, disp_y(k)), (lane, row_y(r))]
    wires.append((f"w_d{k}", color, pid, f"j1_{r}", pts))

for i, (label, r, y, color, lane) in enumerate(PARTS + [("Button BACK", 17, BACK_Y, "#34495e", None)]):
    boxes.append((f"p_{i}", PX, y - 22, PW, 44, label, "", "#fdfefe", "#2c3e50"))
    pins.append((f"p_{i}_sig", PX + PW, y, "", "R", True))
    pins.append((f"p_{i}_gnd", PX, y, "", "L", True))
    if lane is not None:
        wires.append((f"w_p{i}", color, f"p_{i}_sig", f"j1_{r}", [(lane, y), (lane, row_y(r))]))
    else:   # BACK goes around the bottom of the board to J3
        wires.append((f"w_p{i}", color, f"p_{i}_sig", "j3_17",
                      [(330, y), (330, 860), (940, 860), (940, row_y(17))]))
    wires.append((f"w_g{i}", GND_COLOR, f"p_{i}_gnd", "bus", [(BUS_X + BUS_W, y)]))

boxes.append(("bus", BUS_X, BUS_Y0, BUS_W, BUS_Y1 - BUS_Y0, "", "", "#f9e79f", "#7d6608"))
texts.append((BUS_X + BUS_W / 2, BUS_Y0 - 22, "GND BUS", 11, "bold", "middle", "#7d6608"))
texts.append((BUS_X + BUS_W / 2, BUS_Y0 - 9, "(perfboard)", 10, "normal", "middle", "#7d6608"))
wires.append(("w_bus", GND_COLOR, "bus", "j3_0",
              [(BUS_X + BUS_W / 2, 900), (980, 900), (980, row_y(0))]))

texts.append((40, 30, "ESP32 Market Tracker: wiring", 20, "bold", "start", "#17202a"))
notes = [
    "Buttons are active-low: one leg to the GPIO, the other to the GND bus; the ESP32's internal pull-ups are used (no resistors).",
    "Passive buzzer driven with LEDC PWM (tone()). All peripheral grounds join on the perfboard bus, wired to one ESP32 GND pin;",
    "the display has its own GND pin. The display is wired pin-by-pin (not the GDI ribbon). Pin numbers as in include/config.h.",
]
for i, n in enumerate(notes):
    texts.append((40, 932 + i * 16, n, 11, "normal", "start", "#424949"))
texts.append((W - 40, 30, "Rev 1.0 · 2026-12-20 · Lucas Tinter & Brandon Fulk", 11, "normal", "end", "#566573"))

pin_pos = {p[0]: (p[1], p[2]) for p in pins}


def wire_path(src, dst, pts):
    a = pin_pos[src] if src != "bus" else None
    b = pin_pos[dst] if dst != "bus" else None
    path = []
    if a:
        path.append(a)
    path += pts
    if b:
        path.append(b)
    elif dst == "bus":
        pass
    return path


# ---------------------------------------------------------------- SVG
def svg():
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    for bid, x, y, w, h, title, sub, fill, stroke in boxes:
        rx = 3 if bid in ("bus", "usb") else 8
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
        if bid in ("board", "display"):
            o.append(f'<text x="{x + w / 2}" y="{y + 24}" font-size="15" font-weight="bold" text-anchor="middle" fill="#17202a">{escape(title)}</text>')
            o.append(f'<text x="{x + w / 2}" y="{y + 42}" font-size="11" text-anchor="middle" fill="#566573">{escape(sub)}</text>')
        elif bid == "usb":
            o.append(f'<text x="{x + w / 2}" y="{y + 16}" font-size="11" font-weight="bold" text-anchor="middle" fill="#17202a">{title}</text>')
        elif title:
            o.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 5}" font-size="13" text-anchor="middle" fill="#17202a">{escape(title)}</text>')
    for wid, color, src, dst, pts in wires:
        path = wire_path(src, dst, pts)
        d = " ".join(f"{x},{y}" for x, y in path)
        o.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>')
    for wid, color, src, dst, pts in wires:   # junction dots where wires land on the bus
        if dst == "bus":
            x, y = pts[-1]
            o.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{GND_COLOR}"/>')
        if src == "bus":
            x, y = pts[0]
            o.append(f'<line x1="{x}" y1="{BUS_Y1}" x2="{x}" y2="{y}" stroke="{color}" stroke-width="2.2"/>')
    for pid, cx, cy, label, side, used in pins:
        fill = "#2c3e50" if used else "#ffffff"
        o.append(f'<rect x="{cx - 5}" y="{cy - 5}" width="10" height="10" fill="{fill}" stroke="#2c3e50" stroke-width="1.2"/>')
        if not label:
            continue
        on_board = pid.startswith("j")
        color = "#17202a" if used else "#aab7b8"
        weight = "bold" if used else "normal"
        if side == "L":
            o.append(f'<text x="{cx + 12}" y="{cy + 4}" font-size="11" font-weight="{weight}" fill="{color}">{label}</text>')
        else:
            o.append(f'<text x="{cx - 12}" y="{cy + 4}" font-size="11" font-weight="{weight}" text-anchor="end" fill="{color}">{escape(label)}</text>')
        if on_board and not used:
            pass
    for x, y, t, size, weight, anchor, color in texts:
        o.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{escape(t)}</text>')
    o.append("</svg>")
    return "\n".join(o)


# ---------------------------------------------------------------- draw.io
def drawio():
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']

    def v(cid, value, x, y, w, h, style):
        cells.append(f'<mxCell id="{cid}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    for bid, x, y, w, h, title, sub, fill, stroke in boxes:
        label = title if not sub else f"<b>{escape(title)}</b><br><font style='font-size:11px' color='#566573'>{escape(sub)}</font>"
        valign = "top" if bid in ("board", "display") else "middle"
        html = "html=1;" if sub else ""
        v(bid, label, x, y, w, h, f"rounded=1;arcSize=3;whiteSpace=wrap;{html}fillColor={fill};strokeColor={stroke};"
          f"verticalAlign={valign};spacingTop=8;fontSize=13;fontFamily=Helvetica;")
    for pid, cx, cy, label, side, used in pins:
        fill = "#2c3e50" if used else "#ffffff"
        v(pid, "", cx - 5, cy - 5, 10, 10, f"rounded=0;fillColor={fill};strokeColor=#2c3e50;")
        if label:
            color = "#17202a" if used else "#aab7b8"
            bold = 1 if used else 0
            if side == "L":
                v(pid + "_t", label, cx + 10, cy - 8, 110, 16, f"text;align=left;verticalAlign=middle;fontSize=11;fontColor={color};fontStyle={bold};")
            else:
                v(pid + "_t", label, cx - 120, cy - 8, 110, 16, f"text;align=right;verticalAlign=middle;fontSize=11;fontColor={color};fontStyle={bold};")
    for x, y, t, size, weight, anchor, color in texts:
        align = {"start": "left", "middle": "center", "end": "right"}[anchor]
        w = 900 if anchor == "start" else 400
        x0 = x if anchor == "start" else (x - w / 2 if anchor == "middle" else x - w)
        v(f"t_{x}_{y}", t, x0, y - size, w, size + 6, f"text;align={align};verticalAlign=middle;fontSize={size};fontColor={color};fontStyle={1 if weight == 'bold' else 0};")
    for wid, color, src, dst, pts in wires:
        pts_xml = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts)
        cells.append(f'<mxCell id="{wid}" style="edgeStyle=none;endArrow=none;startArrow=none;strokeColor={color};strokeWidth=2;'
                     f'jumpStyle=arc;jumpSize=8;rounded=0;" edge="1" parent="1" source="{src}" target="{dst}">'
                     f'<mxGeometry relative="1" as="geometry"><Array as="points">{pts_xml}</Array></mxGeometry></mxCell>')
    body = "".join(cells)
    return ('<mxfile host="generated"><diagram id="wiring" name="Wiring">'
            f'<mxGraphModel dx="{W}" dy="{H}" grid="1" gridSize="10" page="1" pageWidth="{W}" pageHeight="{H}" background="#ffffff">'
            f'<root>{body}</root></mxGraphModel></diagram></mxfile>\n')


with open(os.path.join(HERE, "wiring.svg"), "w", encoding="utf-8") as f:
    f.write(svg())
with open(os.path.join(HERE, "wiring.drawio"), "w", encoding="utf-8") as f:
    f.write(drawio())
print("wrote wiring.svg and wiring.drawio")
