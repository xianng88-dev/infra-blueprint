#!/usr/bin/env python3
"""Render a plan.json into portable drawings.

Usage: python render_svg.py plan.json --out out/ [--width 1640]

Writes:
  floorplan.svg  scaled layout: rooms, walls, doors, furniture, IT symbols, dimensions,
                 legend with counts, equipment schedule, notes
  wifi.svg       predicted Wi-Fi signal over the same floor plan
  physical-network.svg, logical.svg, rack.svg
  preview.html   all of them on one page

Every coordinate is snapped to a whole pixel so lines that meet line up exactly when the
SVG is imported into Figma, Visio, draw.io, Illustrator or Inkscape. Standard library only.
"""
import argparse, html, json, math, os, sys, textwrap
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calc, design, netlib  # noqa: E402
from collections import Counter, OrderedDict, defaultdict

C = {  # keep in sync with references/symbols.md
    "wall": "#1F2328", "new": "#2F6FDE", "door": "#2F6FDE", "column": "#4B5563",
    "data": "#D31900", "power": "#15803D", "ap": "#0F766E", "cam": "#B45309", "access": "#7C3AED",
    "rack": "#7A4FD0", "tray_f": "#CFFAFE", "tray_s": "#0E7490", "dim": "#6B7280",
    "text": "#1F2328", "muted": "#4B5563", "bg": "#F7F7F5", "panel": "#FFFFFF", "line": "#E5E7EB",
    "rated": "#7F1D1D", "glass": "#0EA5E9", "power_tray_f": "#FEF3C7", "power_tray_s": "#B45309", "cool": "#0369A1", "floor": "#C4B5E8",
}
ROOM_FILL = {"office": "#E6EEFB", "meeting": "#FDF0E1", "boardroom": "#FDF0E1", "open": "#F1F5EE",
             "server": "#EDE7F6", "pantry": "#FFF6DA", "store": "#F3F4F6", "print": "#F3F4F6",
             "reception": "#F1F5EE", "corridor": "#ECEBE6", "other": "#F3F4F6"}
ROOM_TEXT = {"office": "#1E3A8A", "meeting": "#9A4F0B", "boardroom": "#9A4F0B", "open": "#2F5D3A",
             "server": "#5B34B0", "pantry": "#8A5A00", "reception": "#2F5D3A"}
SENSOR = {"smoke": ("S", "#B91C1C"), "temp": ("T", "#0369A1"), "leak": ("L", "#0369A1"), "extinguisher": ("FE", "#B91C1C")}
FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"

CREDIT = "Made with Infra Blueprint by Alvin Ng (Ng Hong Xian) · github.com/xianng88-dev/infra-blueprint"
show_credit = True  # off with --no-credit, or "credit": false under project in plan.json


def esc(s):
    return html.escape(str(s), quote=True)


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.title, self.parts = int(w), int(h), title, []
        self.ids = Counter()

    def nid(self, base):
        base = "".join(ch for ch in str(base) if ch.isalnum() or ch in " -_.·/&()×").strip()[:48] or "shape"
        self.ids[base] += 1
        return esc(base if self.ids[base] == 1 else f"{base} {self.ids[base]}")

    def add(self, s):
        self.parts.append(s)

    def group(self, name, items):
        if items:
            self.add(f'<g id="{self.nid(name)}">' + "".join(items) + "</g>")

    def text(self, x, y, s, size=10, weight=400, fill=None, anchor="start", rotate=None, name=None, ls=None, italic=False):
        tr = f' transform="rotate({rotate} {x} {y})"' if rotate else ""
        extra = (f' letter-spacing="{ls}"' if ls else "") + (' font-style="italic"' if italic else "")
        return (f'<text id="{self.nid(name or s)}" x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
                f'font-weight="{weight}" fill="{fill or C["text"]}" text-anchor="{anchor}"{tr}{extra}>{esc(s)}</text>')

    def save(self, path):
        if show_credit:
            self.add(self.text(self.w - 70, self.h - 14, CREDIT, 9, 400, C["muted"], "end", name="Credit"))
        body = "\n".join(self.parts)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                    f'viewBox="0 0 {self.w} {self.h}"><g id="{esc(self.title)}">'
                    f'<rect id="Background" x="0" y="0" width="{self.w}" height="{self.h}" fill="{C["bg"]}"/>\n{body}</g></svg>')


def rect(x, y, w, h, fill="none", stroke=None, sw=1, rx=0, name=None, svg=None, dash=None, op=None):
    a = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    if dash:
        a += f' stroke-dasharray="{dash}"'
    if op is not None:
        a += f' fill-opacity="{op}"'
    if rx:
        a += f' rx="{rx}"'
    idp = f' id="{svg.nid(name)}"' if (svg and name) else ""
    return f'<rect{idp} x="{x}" y="{y}" width="{max(1, w)}" height="{max(1, h)}" fill="{fill}"{a}/>'


# ------------------------------------------------------------------ floor plan
def openings(svg, plan, X, Y, L):
    """Doors and windows, drawn the way architects draw them. Returns svg strings."""
    items = []
    t_out, t_in = max(5, L(200)), max(3, L(100))
    for d in plan.get("windows", []) + plan.get("doors", []):
        is_window = d in plan.get("windows", [])
        kind = "window" if is_window else d.get("kind", "hinged")
        (x1, y1), _ = design.span(d)
        h = d.get("wall") == "h"
        px, py, n = X(x1), Y(y1), L(d.get("width", 900))
        if design.on_perimeter(plan, d):  # the outside wall is drawn outside the boundary line
            out_side = next((k for k, v in design.sides(plan, d).items() if v == "outside"), "down")
            lo, hi = (-t_out, 0) if out_side in ("up", "left") else (0, t_out)
        else:
            th = next((max(3, L(w.get("thickness", 150 if w.get("kind") == "rated" else 100))) for w in plan.get("walls", [])
                       if design.on_line((w["from"], w["to"]), (x1, y1))), t_in)
            lo, hi = -(th // 2), th - th // 2
        P = lambda u, v: (px + u, py + v) if h else (px + v, py + u)
        def box(u1, v1, u2, v2, fill, stroke=None, sw=1, dash=None):
            (ax, ay), (bx, by) = P(min(u1, u2), min(v1, v2)), P(max(u1, u2), max(v1, v2))
            return rect(ax, ay, bx - ax, by - ay, fill, stroke, sw, dash=dash)
        nm = d.get("id") or f"{kind} {x1:.0f},{y1:.0f}"
        g = [box(0, lo - 1, n, hi + 1, "#FFFFFF")]
        if is_window:
            g = [box(0, lo, n, hi, "#FFFFFF", C["wall"], 1), box(0, (lo + hi) // 2 - 1, n, (lo + hi) // 2 + 1, C["glass"])]
        elif kind == "opening":
            g += [box(0, lo, n, lo + 1, "none", C["door"], 1, "4 3"), box(0, hi - 1, n, hi, "none", C["door"], 1, "4 3")]
        elif kind in ("sliding", "double_sliding"):
            sg = 1 if d.get("side", "down" if h else "right") in ("down", "right") else -1
            v0 = hi + 1 if sg > 0 else lo - 5
            back = d.get("swing") in ("left", "up")
            for u, w, dr in ([(0, n, -1 if back else 1)] if kind == "sliding" else [(0, n // 2, -1), (n - n // 2, n // 2, 1)]):
                g.append(box(u, v0, u + w, v0 + 4, C["door"]))                                         # leaf, closed
                g.append(box(u + dr * w, v0, u + dr * w + w, v0 + 4, "#FFFFFF", C["door"], 1, "3 2"))  # leaf, parked open
                va = v0 + (10 if sg > 0 else -6)
                tip, tail = (u + w - 2, u + 4) if dr > 0 else (u + 2, u + w - 4)
                (ax, ay), (bx, by) = P(tail, va), P(tip, va)
                g.append(f'<line x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" stroke="{C["door"]}" stroke-width="1.2"/>')
                pts = " ".join("%d,%d" % P(*q) for q in ((tip, va), (tip - 6 * dr, va - 3), (tip - 6 * dr, va + 3)))
                g.append(f'<polygon points="{pts}" fill="{C["door"]}"/>')
        else:  # hinged leaf or a pair: solid leaf at 90 degrees plus its swing
            sg = 1 if d.get("swing", "down") in ("down", "right") else -1
            v0 = hi if sg > 0 else lo
            pair = [(0, n // 2), (n, n // 2)] if kind == "double" else [((n, 0)[d.get("hinge") != "end"], n)]
            for hu, w in pair:
                dr = 1 if hu == 0 else -1
                hinge, tip, shut = P(hu, v0), P(hu, v0 + sg * w), P(hu + dr * w, v0)
                cross = (tip[0] - hinge[0]) * (shut[1] - hinge[1]) - (tip[1] - hinge[1]) * (shut[0] - hinge[0])
                g.append(f'<path d="M{hinge[0]},{hinge[1]} L{tip[0]},{tip[1]} A{w},{w} 0 0 {1 if cross > 0 else 0} {shut[0]},{shut[1]} Z" fill="{C["door"]}" fill-opacity="0.07"/>')
                g.append(f'<path d="M{tip[0]},{tip[1]} A{w},{w} 0 0 {1 if cross > 0 else 0} {shut[0]},{shut[1]}" fill="none" stroke="{C["door"]}" stroke-width="1"/>')
                g.append(box(hu, v0, hu + dr * 3, v0 + sg * w, C["door"]))
        if not is_window:  # jambs
            g += [box(-1, lo, 1, hi, C["wall"]), box(n - 1, lo, n + 1, hi, C["wall"])]
        items.append(f'<g id="{svg.nid(nm)}">' + "".join(g) + "</g>")
    return items


def signal_colour(dbm):
    for limit, col in ((-55, "#15803D"), (-61, "#65A30D"), (-67, "#D9E021"), (-73, "#F59E0B")):
        if dbm >= limit:
            return col
    return "#DC2626"


SIGNAL_BANDS = [(-55, "-55 dBm or better: excellent"), (-61, "-55 to -61: very good"), (-67, "-61 to -67: good (design target)"),
                (-73, "-67 to -73: weak"), (-99, "below -73: poor")]


def floorplan(plan, out, W=1640, wifi=False):
    proj = plan.get("project", {})
    it = plan.get("it", {})
    b = plan["boundary"]
    minx, miny = min(p[0] for p in b), min(p[1] for p in b)
    maxx, maxy = max(p[0] for p in b), max(p[1] for p in b)
    PANEL_W, M, TOP = 420, 70, 150
    avail_w, avail_h = W - PANEL_W - M * 2 - 40, 1000
    s = min(avail_w / (maxx - minx), avail_h / (maxy - miny))
    OX, OY = M + 40, TOP + 40
    X = lambda v: int(round(OX + (v - minx) * s))
    Y = lambda v: int(round(OY + (v - miny) * s))
    L = lambda v: max(1, int(round(v * s)))
    plan_h = Y(maxy) - OY
    H = TOP + 40 + plan_h + 110
    svg = Svg(W, H, f'{"Wi-Fi coverage" if wifi else "Floor plan"} – {proj.get("site", "")}')

    # title block
    svg.add(svg.text(M, 46, "WI-FI COVERAGE · 5 GHZ ESTIMATE · CONFIRM WITH A SITE SURVEY" if wifi else "DRAFT FOR DISCUSSION · VERIFY ON SITE · NOT FOR CONSTRUCTION", 11, 600, C["muted"], ls="1.2"))
    svg.add(svg.text(M, 84, proj.get("name", "IT infrastructure plan"), 28, 700))
    svg.add(svg.text(W - M, 46, f'{proj.get("site", "")} · Rev {proj.get("revision", "")} · {proj.get("date", "")}', 11, 400, C["muted"], "end"))
    svg.add(svg.text(W - M, 64, f'Source: {proj.get("source", "")}', 11, 400, C["muted"], "end"))
    svg.add(svg.text(W - M, 82, "Dimensions in mm", 11, 400, C["muted"], "end"))

    # outside wall: true thickness, outside the boundary line, so inside dimensions stay correct
    poly = " ".join(f"{X(x)},{Y(y)}" for x, y in b)
    svg.add(f'<polygon id="Outside wall" points="{poly}" fill="{C["wall"]}" stroke="{C["wall"]}" stroke-width="{2 * max(5, L(200))}" stroke-linejoin="miter"/>')
    svg.add(f'<polygon id="Floor" points="{poly}" fill="#FFFFFF"/>')

    # rooms
    items = []
    for r in plan.get("rooms", []):
        if "rect" not in r:
            continue
        x, y, w, h = r["rect"]
        items.append(rect(X(x), Y(y), X(x + w) - X(x), Y(y + h) - Y(y), ROOM_FILL.get(r.get("type"), "#F3F4F6"), name=r["name"], svg=svg))
        if r.get("raised_floor_mm") and not wifi:  # 600 mm floor tiles
            items += [rect(X(x + k), Y(y), 1, Y(y + h) - Y(y), C["floor"]) for k in range(600, int(w), 600)]
            items += [rect(X(x), Y(y + k), X(x + w) - X(x), 1, C["floor"]) for k in range(600, int(h), 600)]
            if r.get("ramp"):
                rx, ry, rw, rh = r["ramp"]["rect"]
                items.append(rect(X(rx), Y(ry), L(rw), L(rh), "#FFFFFF", ROOM_TEXT["server"], 1, name=r["name"] + " ramp", svg=svg))
                up = r["ramp"].get("up", "down")
                cx, cy, dx, dy = X(rx + rw / 2), Y(ry + rh / 2), *design.SIDE[up]
                k = (L(rh) if dy else L(rw)) // 2 - 6
                items.append(f'<line x1="{cx - dx * k}" y1="{cy - dy * k}" x2="{cx + dx * k}" y2="{cy + dy * k}" stroke="{ROOM_TEXT["server"]}" stroke-width="1.2"/>')
                ex, ey = cx + dx * k, cy + dy * k
                items.append(f'<polygon points="{ex + dx * 3},{ey + dy * 3} {ex - dx * 4 - dy * 3},{ey - dy * 4 - dx * 3} {ex - dx * 4 + dy * 3},{ey - dy * 4 + dx * 3}" fill="{ROOM_TEXT["server"]}"/>')
                items.append(svg.text(cx + (0 if dx else 8), cy + (-5 if dx else 0), "RAMP UP 1:12" if max(rw, rh) >= 11.9 * r["raised_floor_mm"] else "RAMP UP", 6, 700, ROOM_TEXT["server"], "middle", rotate=None if dx else 90))
    svg.group("Rooms", items)

    if wifi:
        step = 500
        items = []
        for cx_, cy_, best, second, counts in design.wifi_survey(plan, step):
            x_, y_ = X(cx_ - step / 2), Y(cy_ - step / 2)
            items.append(rect(x_, y_, X(cx_ + step / 2) - x_, Y(cy_ + step / 2) - y_, signal_colour(best), op=0.5 if counts else 0.15))
        svg.group("Signal", items)

    # containment (under furniture and symbols): data and power are always separate runs
    items = []
    tw = max(4, L(150))
    for t in [] if wifi else it.get("trays", []):
        pw_ = t.get("service") == "power"
        fill, line = (C["power_tray_f"], C["power_tray_s"]) if pw_ else (C["tray_f"], C["tray_s"])
        dash = "4 3" if t.get("kind") in ("underfloor", "floor") else None
        pts = [(X(x), Y(y)) for x, y in t["path"]]
        d_ = "M" + " L".join(f"{x},{y}" for x, y in pts)
        items.append((pw_, 0, f'<path d="{d_}" fill="none" stroke="{line}" stroke-width="{tw + 2}"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>"))
        items.append((pw_, 1, f'<path d="{d_}" fill="none" stroke="{fill}" stroke-width="{tw}"/>'))
    svg.group("Containment", [x[2] for x in sorted(items, key=lambda x: x[:2])])  # outlines first, so that joints merge

    # furniture
    items = []
    for f in plan.get("furniture", []):
        x, y, w, h = f["rect"]
        px, py, pw, ph = X(x), Y(y), X(x + w) - X(x), Y(y + h) - Y(y)
        t = f.get("type")
        if t == "chair":
            items.append(rect(px, py, pw, ph, "#FFFFFF", "#6B7280", 1.5, rx=4))
        elif t == "round_table":
            items.append(f'<ellipse cx="{px + pw // 2}" cy="{py + ph // 2}" rx="{pw // 2}" ry="{ph // 2}" fill="#FFFFFF" stroke="#374151" stroke-width="1.5"/>')
        elif t == "reserved":
            items.append(rect(px, py, pw, ph, "#FFFFFF", C["rack"], 1.2, dash="4 3"))
        elif t == "panel":
            items.append(rect(px, py, pw, ph, "#FEF3C7", C["power_tray_s"], 1.5))
        elif t == "tv":
            items.append(rect(px, py, pw, ph, "#111827"))
        elif t in ("cabinet", "counter", "sofa", "printer"):
            items.append(rect(px, py, pw, ph, "#F3F4F6", "#9CA3AF", 1.5, rx=2))
        else:
            items.append(rect(px, py, pw, ph, "#FFFFFF", "#374151", 1.5, rx=3))
        lab = f.get("label")
        if lab and t not in ("chair", "tv") and pw > 24 and ph > 10:
            fs = 7 if min(pw, ph) < 30 else 8
            if ph > pw * 1.6:
                items.append(svg.text(px + pw // 2 + 3, py + ph // 2, lab, fs, 600, "#374151", "middle", rotate=90))
            else:
                items.append(svg.text(px + pw // 2, py + ph // 2 + 3, lab, fs, 600, "#374151", "middle"))
    svg.group("Furniture", items)

    # columns
    if wifi:
        svg.parts.pop() if plan.get("furniture") else None  # keep the coverage drawing clean
    svg.group("Columns", [rect(X(c["rect"][0]), Y(c["rect"][1]), L(c["rect"][2]), L(c["rect"][3]), C["column"]) for c in plan.get("columns", [])])

    # walls
    items = []
    for w_ in sorted(plan.get("walls", []), key=lambda w: w.get("kind") == "rated"):
        kind = w_.get("kind", "new")
        th = max(3, L(w_.get("thickness", {"existing": 200, "rated": 150}.get(kind, 100))))
        (x1, y1), (x2, y2) = w_["from"], w_["to"]
        a_, b_ = th // 2, th - th // 2
        xa, xb = sorted((X(x1), X(x2))); ya, yb = sorted((Y(y1), Y(y2)))
        bx = (xa, ya - a_, xb - xa, th) if y1 == y2 else (xa - a_, ya, th, yb - ya)
        if kind == "glass":
            items.append(rect(*bx, "#E0F2FE", C["glass"], 1))
        else:
            items.append(rect(*bx, {"existing": C["wall"], "rated": C["rated"]}.get(kind, C["new"])))
    svg.group("Walls", items)
    svg.group("Doors and windows", openings(svg, plan, X, Y, L))

    # rack(s)
    items = []
    for rk in [] if wifi else it.get("racks", []):
        x, y, w, h = rk["rect"]
        px, py, pw, ph = X(x), Y(y), L(w), L(h)
        items.append(rect(px, py, pw, ph, C["rack"], name=rk["id"], svg=svg))
        items.append(svg.text(px + pw // 2 + 3, py + ph // 2, f'{rk.get("size_u", 42)}U RACK', 7, 700, "#FFFFFF", "middle", rotate=90 if ph > pw else None, name=rk["id"] + " label"))
        f_ = rk.get("front", "down")  # white bar = front
        items.append(rect(*{"down": (px, py + ph - 4, pw, 2), "up": (px, py + 2, pw, 2), "left": (px + 2, py, 2, ph), "right": (px + pw - 4, py, 2, ph)}[f_], "#FFFFFF"))
    svg.group("Racks", items)
    items = []
    for c in [] if wifi else it.get("cooling", []):
        x, y, w, h = c["rect"]
        items.append(rect(X(x), Y(y), L(w), L(h), "#E0F2FE", C["cool"], 1.5, rx=2, name=c["id"], svg=svg))
        items.append(svg.text(X(x + w / 2), Y(y + h / 2) + 3, c["id"], 7, 700, C["cool"], "middle", name=c["id"] + " label"))
    for i_, z in enumerate([] if wifi else it.get("sensors", [])):
        cx, cy = X(z["at"][0]), Y(z["at"][1])
        t_, col = SENSOR.get(z["type"], ("?", C["muted"]))
        items.append(f'<circle id="{svg.nid(z.get("id", z["type"]))}" cx="{cx}" cy="{cy}" r="6" fill="#FFFFFF" stroke="{col}" stroke-width="1.5"/>')
        items.append(svg.text(cx, cy + 2.5, t_, 6 if len(t_) == 1 else 5.5, 700, col, "middle", name=z["type"] + " text"))
    svg.group("Cooling and sensors", items)

    # room labels (after furniture so they sit on top)
    items = []
    for r in plan.get("rooms", []):
        if "rect" not in r or (r.get("type") == "corridor" and "label_at" not in r):
            continue
        x, y, w, h = r["rect"]
        lab = r["name"].upper() + (f' · {r["seats"]} PAX' if r.get("seats") and r.get("type") in ("meeting", "boardroom") else "")
        where = r.get("label_at", "top")
        if isinstance(where, list):
            lx, ly = X(where[0]), Y(where[1])
        elif where == "bottom":
            lx, ly = X(x + w / 2), Y(y + h) - 8
        else:
            lx, ly = X(x + w / 2), Y(y) + 16
        items.append(svg.text(lx, ly, lab, 10, 700, ROOM_TEXT.get(r.get("type"), C["muted"]), "middle", ls="0.6"))
    svg.group("Room labels", items)

    # IT symbols
    S = 9  # marker size px
    def marker(cx, cy, col, name):
        return rect(cx - S // 2, cy - S // 2, S, S, col, "#FFFFFF", 1, rx=1.5, name=name, svg=svg)
    items, labels = [], []
    for p in [] if wifi else it.get("points", []):
        cx, cy = X(p["at"][0]), Y(p["at"][1])
        t = p.get("type")
        if t == "combo":
            items.append(marker(cx - 5, cy, C["data"], p["id"] + " data"))
            items.append(marker(cx + 5, cy, C["power"], p["id"] + " power"))
        else:
            items.append(marker(cx, cy, C["data"] if t == "data" else C["power"], p["id"]))
        q = int(p.get("qty", 1))
        lx = cx + (13 if t == "combo" else 8)
        left = p.get("label_side") == "left"
        labels.append(svg.text(cx - (13 if t == "combo" else 8) if left else lx, cy + 3, p["id"] + (f" ×{q}" if q > 1 else ""), 6, 600, C["muted"], "end" if left else "start", name=p["id"] + " label"))
    svg.group("Data + power points", items)
    svg.group("Point labels", labels)
    items = []
    for a in it.get("aps", []):
        cx, cy = X(a["at"][0]), Y(a["at"][1])
        items.append(f'<circle id="{svg.nid(a["id"])}" cx="{cx}" cy="{cy}" r="11" fill="#FFFFFF" stroke="{C["ap"]}" stroke-width="3"/>')
        items.append(svg.text(cx, cy + 3, "AP", 7, 700, C["ap"], "middle", name=a["id"] + " text"))
        items.append(svg.text(cx, cy + 22, a["id"], 6, 600, C["ap"], "middle", name=a["id"] + " label"))
    svg.group("Wi-Fi APs", items)
    items = []
    for c in [] if wifi else it.get("cameras", []):
        cx, cy = X(c["at"][0]), Y(c["at"][1])
        items.append(f'<polygon id="{svg.nid(c["id"])}" points="{cx},{cy - 8} {cx + 8},{cy + 6} {cx - 8},{cy + 6}" fill="{C["cam"]}" stroke="#FFFFFF" stroke-width="1"/>')
        items.append(svg.text(cx, cy + 4, "C", 6, 700, "#FFFFFF", "middle", name=c["id"] + " text"))
        items.append(svg.text(cx, cy + 16, c["id"], 6, 600, C["cam"], "middle", name=c["id"] + " label"))
    for d in [] if wifi else it.get("access", []):
        cx, cy = X(d["at"][0]), Y(d["at"][1])
        items.append(rect(cx - 8, cy - 6, 16, 12, C["access"], "#FFFFFF", 1, rx=2, name=d["id"], svg=svg))
        items.append(svg.text(cx, cy + 3, "DA", 6, 700, "#FFFFFF", "middle", name=d["id"] + " text"))
        items.append(svg.text(cx, cy + 16, d["id"], 6, 600, C["access"], "middle", name=d["id"] + " label"))
    svg.group("CCTV + door access", items)

    # dimensions
    items = []
    def hdim(x1, x2, y, t):
        a, bb = X(x1), X(x2)
        return [rect(a, y, bb - a, 1, C["dim"]), rect(a, y - 6, 1, 13, C["dim"]), rect(bb - 1, y - 6, 1, 13, C["dim"]),
                svg.text((a + bb) // 2, y - 6, t, 9, 600, "#374151", "middle", name="dim " + t)]
    def vdim(y1, y2, x, t):
        a, bb = Y(y1), Y(y2)
        return [rect(x, a, 1, bb - a, C["dim"]), rect(x - 6, a, 13, 1, C["dim"]), rect(x - 6, bb - 1, 13, 1, C["dim"]),
                svg.text(x - 8, (a + bb) // 2, t, 9, 600, "#374151", "middle", rotate=-90, name="dim " + t)]
    items += hdim(minx, maxx, OY - 32, f"{maxx - minx:,.0f}")
    items += vdim(miny, maxy, OX - 32, f"{maxy - miny:,.0f}")
    svg.group("Dimensions", items)

    # ---------- right panel
    px0 = W - M - PANEL_W + 20
    pw = PANEL_W - 20
    y = TOP - 10
    data_n = sum(int(p.get("qty", 1)) for p in it.get("points", []) if p.get("type") in ("data", "combo"))
    power_n = sum(int(p.get("qty", 1)) for p in it.get("points", []) if p.get("type") in ("power", "combo"))
    kinds = {w.get("kind", "new") for w in plan.get("walls", [])}
    dk = {d.get("kind", "hinged") for d in plan.get("doors", [])}
    srv = {t.get("service", "data") for t in it.get("trays", [])}
    legend = [("wall", "Existing / outside wall", "")] + [x for x, on in (
        (("new", "New partition", ""), "new" in kinds), (("glass", "Glazed partition", ""), "glass" in kinds),
        (("rated", "Full-height fire-rated wall", ""), "rated" in kinds), (("window", "Window", len(plan.get("windows", []))), plan.get("windows")),
        (("door", "Swing door", sum(d.get("kind", "hinged") in ("hinged", "double") for d in plan.get("doors", []))), dk & {"hinged", "double"}),
        (("slide", "Sliding door (dashed: open position)", sum("sliding" in d.get("kind", "") for d in plan.get("doors", []))), dk & {"sliding", "double_sliding"}),
        (("column", "Structural column", ""), plan.get("columns"))) if on]
    if wifi:
        legend += [("ap", "Wi-Fi access point", len(it.get("aps", [])))]
    else:
        legend += [("data", "Data point", data_n), ("power", "Power point", power_n), ("ap", "Wi-Fi access point", len(it.get("aps", []))),
                   ("cam", "CCTV camera", len(it.get("cameras", []))), ("access", "Door access reader", len(it.get("access", []))),
                   ("rack", "Rack (white bar: front)", len(it.get("racks", [])))]
        legend += [x for x, on in ((("cool", "Server room A/C unit", len(it.get("cooling", []))), it.get("cooling")),
                                   (("sensor", "Smoke, Temperature, Leak, Extinguisher", len(it.get("sensors", []))), it.get("sensors")),
                                   (("tray", "Data tray or trunking", ""), "data" in srv),
                                   (("ptray", "Power trunking (dashed: under the floor)", ""), "power" in srv)) if on]
    rows_h = 22 + len(legend) * 19 + 16
    items = [rect(px0, y, pw, rows_h, C["panel"], C["line"], 1, rx=8), svg.text(px0 + 16, y + 22, "LEGEND", 10, 700, C["muted"], ls="1.2")]
    yy = y + 42
    for key, lab, n in legend:
        sx = px0 + 16
        if key == "ap":
            items.append(f'<circle cx="{sx + 7}" cy="{yy - 4}" r="6" fill="#FFFFFF" stroke="{C["ap"]}" stroke-width="2.5"/>')
        elif key == "cam":
            items.append(f'<polygon points="{sx + 7},{yy - 11} {sx + 14},{yy + 2} {sx},{yy + 2}" fill="{C["cam"]}"/>')
        elif key in ("tray", "ptray"):
            k_ = "power_tray" if key == "ptray" else "tray"
            items.append(rect(sx, yy - 8, 16, 7, C[k_ + "_f"], C[k_ + "_s"], 1))
        elif key in ("window", "glass"):
            items.append(rect(sx, yy - 8, 18, 7, "#FFFFFF" if key == "window" else "#E0F2FE", C["wall"] if key == "window" else C["glass"], 1))
            if key == "window":
                items.append(rect(sx, yy - 5, 18, 2, C["glass"]))
        elif key == "slide":
            items += [rect(sx, yy - 6, 9, 4, C["door"]), rect(sx + 10, yy - 6, 9, 4, "#FFFFFF", C["door"], 1, dash="3 2")]
        elif key == "sensor":
            items.append(f'<circle cx="{sx + 7}" cy="{yy - 4}" r="6" fill="#FFFFFF" stroke="{C["muted"]}" stroke-width="1.5"/>')
        elif key == "door":
            items.append(f'<path d="M{sx},{yy + 1} L{sx},{yy - 11} A12,12 0 0 1 {sx + 12},{yy + 1} Z" fill="{C["door"]}" fill-opacity="0.08" stroke="{C["door"]}" stroke-width="1.2"/>')
            items.append(rect(sx, yy - 11, 2, 12, C["door"]))
        else:
            items.append(rect(sx, yy - 10, 14 if key in ("data", "power", "column", "access", "rack") else 18, 11, C[key], rx=2 if key in ("data", "power") else 0))
        items.append(svg.text(sx + 26, yy, lab, 11.5, 400, C["text"], name="legend " + lab))
        if n != "":
            items.append(svg.text(px0 + pw - 16, yy, f"× {n}", 11.5, 600, C["text"], "end", name="legend count " + lab))
        yy += 19
    svg.group("Legend", items)
    y += rows_h + 14

    if wifi:
        m = design.wifi_summary(plan)
        rowsw = [("Working area at target", f'{m["coverage"]:.0%}'), ("Second AP in range (roaming)", f'{m["roaming"]:.0%}'), ("Weakest spot", f'{m["weakest"]} dBm'),
                 ("Closest two APs", f'{m["closest_m"]} m' if m["closest_m"] else "one AP")]
        h_ = 34 + 19 * len(SIGNAL_BANDS) + 34 + 19 * len(rowsw) + 78
        items = [rect(px0, y, pw, h_, C["panel"], C["line"], 1, rx=8), svg.text(px0 + 16, y + 22, "SIGNAL AT DESK HEIGHT", 10, 700, C["muted"], ls="1.2")]
        yy = y + 42
        for lim, lab in SIGNAL_BANDS:
            items += [rect(px0 + 16, yy - 10, 18, 11, signal_colour(lim), op=0.5), svg.text(px0 + 42, yy, lab.replace("-", "\u2212"), 11.5)]
            yy += 19
        yy += 12
        items.append(svg.text(px0 + 16, yy, "RESULT", 10, 700, C["muted"], ls="1.2")); yy += 20
        for a_, b_ in rowsw:
            items += [svg.text(px0 + 16, yy, a_, 11.5), svg.text(px0 + pw - 16, yy, b_.replace("-", "\u2212"), 11.5, 600, anchor="end")]
            yy += 19
        for ln in ("Faded cells (server room, store) are not counted.", "Model: distance loss plus typical wall losses at 5 GHz.", "Not proof of coverage: survey before and after installation."):
            yy += 15
            items.append(svg.text(px0 + 16, yy, ln, 10, 400, C["muted"]))
        svg.group("Signal legend", items)
        svg.h = max(svg.h, y + h_ + 40)
        svg.save(os.path.join(out, "wifi.svg"))
        return svg.w, svg.h

    eq = it.get("equipment", []) + [dict(c, model=f'{c.get("kw", "?")} kW split A/C, {c.get("role", "")}') for c in it.get("cooling", [])]
    items = []
    h_eq = 22 + 18 * max(1, len(eq)) + 24
    items.append(rect(px0, y, pw, h_eq, C["panel"], C["line"], 1, rx=8))
    items.append(svg.text(px0 + 16, y + 22, "EQUIPMENT SCHEDULE", 10, 700, C["muted"], ls="1.2"))
    yy = y + 42
    for e in eq:
        items.append(svg.text(px0 + 16, yy, e["id"], 11, 600, name="eq " + e["id"]))
        m = e.get("model", "verify")
        m = m if len(m) <= 34 else m[:33] + "…"
        items.append(svg.text(px0 + 92, yy, m, 11, 400, C["muted"], name="eq model " + e["id"]))
        info = f'{e.get("ports")}p' if e.get("ports") else (f'{e.get("va"):.0f} VA' if e.get("va") else "")
        items.append(svg.text(px0 + pw - 16, yy, info, 11, 400, C["muted"], "end", name="eq info " + e["id"]))
        yy += 18
    svg.group("Equipment schedule", items)
    y += h_eq + 14

    notes = [("NOTES", plan.get("notes", [])), ("ASSUMPTIONS", plan.get("assumptions", [])), ("OPEN QUESTIONS", plan.get("open_questions", []))]
    # notes sit under the plan, one column per heading
    notes = [(t, arr) for t, arr in notes if arr]
    if notes:
        x0, ny = OX - 9, OY + plan_h + 75
        cw = (px0 - 20 - x0) // len(notes)
        fit = int((cw - 34) / 5.7)
        cols = []
        for title, arr in notes:
            col = []
            for n in arr:
                rows = textwrap.wrap(n, fit) or [""]
                col += [("•", rows[0])] + [("", t) for t in rows[1:]]
            cols.append((title, col))
        h_n = 44 + 17 * max(len(c) for _, c in cols)
        items = [rect(x0, ny, px0 - 20 - x0, h_n, C["panel"], C["line"], 1, rx=8)]
        for k, (title, col) in enumerate(cols):
            cx = x0 + 16 + k * cw
            items.append(svg.text(cx, ny + 22, title, 10, 700, C["muted"], ls="1.2"))
            for i_, (dot, t) in enumerate(col):
                if dot:
                    items.append(svg.text(cx, ny + 42 + 17 * i_, dot, 11, name="bullet"))
                items.append(svg.text(cx + 10, ny + 42 + 17 * i_, t, 11, name="note " + t[:30]))
        svg.group("Notes", items)
        y = max(y, ny + h_n)
    svg.h = max(svg.h, int(y + 40))
    svg.save(os.path.join(out, "floorplan.svg"))
    return svg.w, svg.h


# ------------------------------------------------------------------ helpers for network drawings
TYPE_COL = {"isp": "#111827", "load_balancer": "#7C2D12", "firewall": "#B91C1C", "router": "#B91C1C",
            "core_switch": "#1E3A8A", "poe_switch": "#2F6FDE", "edge_switch": "#2F6FDE", "nvr": "#B45309",
            "cctv_nas": "#B45309", "server": "#374151", "hypervisor": "#374151", "nas": "#6D28D9", "ups": "#111827",
            "pdu": "#374151", "access_controller": "#7C3AED", "other": "#4B5563"}


def header(svg, kicker, title, sub=""):
    svg.add(svg.text(70, 46, kicker, 11, 600, C["muted"], ls="1.2"))
    svg.add(svg.text(70, 84, title, 28, 700))
    if sub:
        svg.add(svg.text(svg.w - 70, 46, sub, 11, 400, C["muted"], "end"))


def ranges(nums):
    nums = sorted(int(n) for n in nums)
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append((start, prev)); start = prev = n
    if start is not None:
        out.append((start, prev))
    return ", ".join(f"{a}" if a == b else f"{a}–{b}" for a, b in out)


def device_box(svg, x, y, w, h, e, items, sub=None):
    col = TYPE_COL.get(e.get("type"), "#4B5563")
    items.append(rect(x, y, w, h, col, rx=8, name=e["id"], svg=svg))
    items.append(svg.text(x + w // 2, y + 22, e["id"], 12, 700, "#FFFFFF", "middle", name=e["id"] + " title"))
    m = sub if sub is not None else e.get("model", "")
    lim = max(18, int(w / 6.2))
    m = m if len(m) <= lim else m[:lim - 1] + "…"
    items.append(svg.text(x + w // 2, y + 39, m, 9.5, 400, "#FFFFFF", "middle", name=e["id"] + " model"))


def tiers(plan):
    rank = {"isp": 0, "load_balancer": 1, "router": 2, "firewall": 2, "core_switch": 3, "poe_switch": 4, "edge_switch": 4}
    eq = [e for e in plan.get("it", {}).get("equipment", []) if e.get("type") in rank]
    t = {}
    for e in eq:
        t.setdefault(rank[e["type"]], []).append(e)
    return [t[k] for k in sorted(t)]


# ------------------------------------------------------------------ physical network (L1/L2)
def physical_network(a, out, W=1640):
    plan = a["plan"]
    proj = plan.get("project", {})
    eq = {e["id"]: e for e in plan.get("it", {}).get("equipment", [])}
    vlans = a["vlans"]
    rows_ = tiers(plan)
    BOX_W, BOX_H, VG = 210, 52, 96
    TOP = 150
    # endpoint groups per switch: contiguous port ranges by (service, vlan)
    groups = {}
    for r in a["rows"]:
        if r["status"] != "used":
            continue
        key = (r["switch"], r["service"], r["access_or_native_vlan"] + ("+" + r["tagged_vlans"] if r["tagged_vlans"] else ""))
        groups.setdefault(key, []).append(r)
    sw_ids = [e["id"] for e in eq.values() if e.get("type") in netlib.SWITCH_TYPES]
    leaf = {s: [k for k in groups if k[0] == s] for s in sw_ids}
    n_leaf_rows = max([len(v) for v in leaf.values()] + [0])
    # Switches with other switches on a lower tier (core, aggregation) show their own devices beside them; the rest below.
    tier = {e["id"]: d for d, row in enumerate(rows_) for e in row}
    pairs = [(l["from"], l["to"]) for l in a["inter"] if l["from"] in sw_ids and l["to"] in sw_ids]
    parents = {x if tier[x] < tier[y] else y for x, y in pairs if tier[x] != tier[y]}
    GW = 250
    for row in rows_:  # widen the page until every switch has room for its devices
        cell = max([310 if e["id"] in sw_ids else BOX_W + 20 for e in row] +
                   [BOX_W + 2 * (40 + (len(leaf[e["id"]]) + 1) // 2 * (GW + 20)) for e in row if e["id"] in parents and leaf[e["id"]]])
        W = max(W, 140 + cell * len(row))
    H = TOP + len(rows_) * (BOX_H + VG) + n_leaf_rows * 52 + 120
    svg = Svg(W, max(H, 700), f'Physical network – {proj.get("site", "")}')
    header(svg, "PHYSICAL NETWORK · PORT-TO-PORT · DRAFT", proj.get("name", ""), f'{proj.get("site", "")} · Rev {proj.get("revision", "")}')
    pos = {}
    area = W - 140
    for d, row in enumerate(rows_):
        for k, e in enumerate(row):
            cx = int(70 + area * (k + 0.5) / len(row))
            pos[e["id"]] = (cx - BOX_W // 2, TOP + d * (BOX_H + VG))
    items, labels = [], []
    # spread link attachment points along each box edge
    down = defaultdict(list); up = defaultdict(list)
    for i_, l in enumerate(a["inter"]):
        if l["from"] in pos and l["to"] in pos and pos[l["from"]][1] != pos[l["to"]][1]:
            hi, lo = (l["from"], l["to"]) if pos[l["from"]][1] < pos[l["to"]][1] else (l["to"], l["from"])
            down[hi].append(i_); up[lo].append(i_)
    def attach(dev, lst, i_):
        n = len(lst); k = lst.index(i_)
        x = pos[dev][0]
        return x + BOX_W // 2 if n == 1 else x + int(BOX_W * (k + 1) / (n + 1))
    for i_, l in enumerate(a["inter"]):
        if l["from"] not in pos or l["to"] not in pos:
            continue
        (ax, ay), (bx, by) = pos[l["from"]], pos[l["to"]]
        if ay == by:  # same tier: horizontal link
            y = ay + BOX_H // 2
            x1, x2 = (ax + BOX_W, bx) if ax < bx else (ax, bx + BOX_W)
            items.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#374151" stroke-width="2"/>')
            labels.append(svg.text(x1 + (6 if x2 > x1 else -6), y - 6, str(l["from_port"]), 9, 700, C["text"], "start" if x2 > x1 else "end"))
            labels.append(svg.text(x2 + (-6 if x2 > x1 else 6), y - 6, str(l["to_port"]), 9, 700, C["text"], "end" if x2 > x1 else "start"))
            labels.append(svg.text((x1 + x2) // 2, y + 14, l["media_speed"] + (" · trunk" if l["mode"] == "trunk" else ""), 9, 400, C["muted"], "middle"))
            continue
        if ay < by:
            hi, lo, hp, lp = l["from"], l["to"], l["from_port"], l["to_port"]
        else:
            hi, lo, hp, lp = l["to"], l["from"], l["to_port"], l["from_port"]
        tx, ty = attach(hi, down[hi], i_), pos[hi][1] + BOX_H
        bx_, by_ = attach(lo, up[lo], i_), pos[lo][1]
        midy = ty + (by_ - ty) // 2
        items.append(f'<path d="M{tx},{ty} V{midy} H{bx_} V{by_}" fill="none" stroke="#374151" stroke-width="2"/>')
        labels.append(rect(tx + 4, ty + 3, 34, 14, "#FFFFFF", "#D1D5DB", 1, rx=3))
        labels.append(svg.text(tx + 21, ty + 13, str(hp), 9, 700, C["text"], "middle", name=f'{hi}-{lo} port a'))
        labels.append(rect(bx_ + 4, by_ - 17, 34, 14, "#FFFFFF", "#D1D5DB", 1, rx=3))
        labels.append(svg.text(bx_ + 21, by_ - 7, str(lp), 9, 700, C["text"], "middle", name=f'{hi}-{lo} port b'))
        mt = l["media_speed"] + (" · trunk" if l["mode"] == "trunk" else "")
        if tx == bx_:
            labels.append(svg.text(tx + 44, midy + 4, mt, 9, 500, C["muted"], name=f'{hi}-{lo} media'))
        else:
            labels.append(svg.text((tx + bx_) // 2, midy - 5, mt, 9, 500, C["muted"], "middle", name=f'{hi}-{lo} media'))
    svg.group("Links", items)
    items = []
    for eid, (x, y) in pos.items():
        e = eq[eid]
        ip = next((r["ip"] for r in a["ips"] if r["device"] == eid and r["vlan"] == "MGMT"), "")
        sub = (e.get("model", "") if not ip else f'{ip} · {e.get("model", "")}')
        device_box(svg, x, y, BOX_W, BOX_H, e, items, sub)
    svg.group("Devices", items)
    svg.group("Port labels", labels)
    # endpoint groups under each switch
    items = []
    base_y = TOP + len(rows_) * (BOX_H + VG) - VG + 40
    for s in sw_ids:
        if s not in pos:
            continue
        sx, sy = pos[s]
        if s in parents:  # core / aggregation: lay its groups out sideways in its own row
            slots = []
            for j in range(len(leaf[s])):
                side = 1 if j % 2 == 0 else -1
                step = j // 2
                gx_ = sx + BOX_W + 40 + step * (GW + 20) if side > 0 else sx - 40 - GW - step * (GW + 20)
                slots.append(gx_)
            for j, k in enumerate(leaf[s]):
                rs = groups[k]; ports = [r["port"] for r in rs]
                vl = k[2].split("+")[0]
                if vl == "UNUSED" and "+" in k[2]:
                    vl = k[2].split("+")[1].split(",")[0]
                col = netlib.vlan_color(vl, vlans)
                gx_ = slots[j]; gy_ = sy + 5
                x_from = sx + BOX_W if gx_ > sx else sx
                x_to = gx_ if gx_ > sx else gx_ + GW
                items.insert(0, f'<line x1="{x_from}" y1="{gy_ + 21}" x2="{x_to}" y2="{gy_ + 21}" stroke="#94A3B8" stroke-width="1.5"/>')
                items.append(rect(gx_, gy_, GW, 42, "#FFFFFF", col, 1.5, rx=6, name=f"{s} {k[1]}", svg=svg))
                items.append(rect(gx_, gy_, 6, 42, col))
                items.append(svg.text(gx_ + 14, gy_ + 17, f'{len(rs)} × {k[1]}', 10.5, 600, name=f"{s} {k[1]} title"))
                vtxt = k[2].replace("+", " + tagged ").replace(",", ", ")
                pl = "Port" if len(ports) == 1 else "Ports"
                t = f'{pl} {ranges(ports)} · {vtxt}'
                items.append(svg.text(gx_ + 14, gy_ + 33, t if len(t) <= 44 else t[:43] + "…", 9, 400, C["muted"], name=f"{s} {k[1]} ports"))
            continue

        gx = sx - 10
        gw = BOX_W + 80
        yy = base_y
        spine_x = sx + 24
        if leaf[s]:
            items.append(f'<path d="M{spine_x},{sy + BOX_H} V{base_y + (len(leaf[s]) - 1) * 52 + 21}" fill="none" stroke="#94A3B8" stroke-width="1.5"/>')
        for k in leaf[s]:
            rs = groups[k]
            ports = [r["port"] for r in rs]
            vl = k[2].split("+")[0]
            col = netlib.vlan_color(vl, vlans)
            items.append(rect(gx + 40, yy, gw - 40, 42, "#FFFFFF", col, 1.5, rx=6, name=f"{s} {k[1]}", svg=svg))
            items.append(rect(gx + 40, yy, 6, 42, col))
            items.append(rect(spine_x, yy + 21, gx + 40 - spine_x, 2, "#94A3B8"))
            items.append(svg.text(gx + 54, yy + 17, f'{len(rs)} × {k[1]}', 10.5, 600, name=f"{s} {k[1]} title"))
            vtxt = k[2].replace("+", " + tagged ").replace(",", ", ")
            pl = "Port" if len(ports) == 1 else "Ports"
            items.append(svg.text(gx + 54, yy + 33, (lambda t: t if len(t) <= 44 else t[:43] + '…')(f'{pl} {ranges(ports)} · {vtxt}'), 9, 400, C["muted"], name=f"{s} {k[1]} ports"))
            yy += 52
    svg.group("Endpoint groups", items)
    svg.h = max(svg.h, base_y + n_leaf_rows * 52 + 40)
    svg.save(os.path.join(out, "physical-network.svg"))
    return svg.w, svg.h


# ------------------------------------------------------------------ logical network (L3)
def logical_l3(a, out, W=1640):
    plan = a["plan"]
    proj = plan.get("project", {})
    vlans = [v for v in a["vlans"] if v.get("subnet")]
    eq = plan.get("it", {}).get("equipment", [])
    fw = next((e for e in eq if e.get("type") in ("firewall", "router")), {"id": "FIREWALL", "type": "firewall", "model": ""})
    wan = [e for e in eq if e.get("type") in ("isp", "load_balancer")]
    # members per VLAN
    members = {v["name"]: Counter() for v in vlans}
    for r in a["rows"]:
        if r["status"] == "used" and r["access_or_native_vlan"] in members and r["mode"] == "access":
            members[r["access_or_native_vlan"]][r["service"]] += 1
    for r in a["ips"]:
        if r["type"] in ("load_balancer", "core_switch", "edge_switch", "poe_switch") and r["vlan"] in members:
            members[r["vlan"]][{"load_balancer": "Load balancer", "core_switch": "Core switch"}.get(r["type"], "Switch")] += 1
        if r["type"] == "ap" and r["vlan"] in members:
            members[r["vlan"]]["AP management"] += 1
    n_ap = len(plan.get("it", {}).get("aps", []))
    for name in ("STAFF-WIFI", "GUEST-WIFI"):
        if name in members and n_ap:
            members[name][f"SSID on {n_ap} APs"] += 1
    cols = min(3, max(1, len(vlans)))
    rows_n = math.ceil(len(vlans) / cols)
    CW, CH, GAP = 330, 170, 34
    grid_w = cols * CW + (cols - 1) * GAP
    TOP = 150
    H = TOP + 280 + rows_n * (CH + GAP) + 60
    svg = Svg(W, max(H, 760), f'Logical network – {proj.get("site", "")}')
    header(svg, "LOGICAL NETWORK · L3 · VLANS, SUBNETS, POLICY · DRAFT", proj.get("name", ""), f'Site range 10.{netlib.site_octet(plan)}.0.0/16')
    gx0 = 70
    cx = gx0 + grid_w // 2
    items = []
    # WAN rows: ISPs, then load balancers, then the firewall
    isps = [e for e in wan if e.get("type") == "isp"]
    lbs = [e for e in wan if e.get("type") == "load_balancer"]
    wan_rows = [rw for rw in (isps, lbs) if rw]
    prev_centres = []
    yrow = TOP
    for rw in wan_rows:
        wx = cx - (len(rw) * 190 - 20) // 2
        centres = []
        for k, e in enumerate(rw):
            device_box(svg, wx + k * 190, yrow, 170, 46, e, items)
            centres.append(wx + k * 190 + 85)
        for pcx in prev_centres:
            for ccx in centres:
                items.append(f'<line x1="{pcx}" y1="{yrow - 26}" x2="{ccx}" y2="{yrow}" stroke="#6B7280" stroke-width="1.5"/>')
        prev_centres = centres
        yrow += 72
    TOP_FW = yrow
    for pcx in prev_centres:
        items.append(f'<line x1="{pcx}" y1="{TOP_FW - 26}" x2="{cx}" y2="{TOP_FW}" stroke="#6B7280" stroke-width="1.5"/>')
    fy = TOP_FW if wan else TOP
    device_box(svg, cx - 150, fy, 300, 52, fw, items, "Inter-VLAN routing + VLAN gateways")
    if plan.get("network", {}).get("wan"):
        items.append(svg.text(cx + 162, fy + 30, "↔ " + "; ".join(w["name"] for w in plan["network"]["wan"]), 10, 600, C["muted"], name="WAN note"))
    # trunk bus
    bus_y = fy + 52 + 28
    items.append(f'<line x1="{cx}" y1="{fy + 52}" x2="{cx}" y2="{bus_y}" stroke="#374151" stroke-width="2"/>')
    items.append(rect(gx0 - 18, bus_y, grid_w + 18, 3, "#374151"))
    items.append(svg.text(gx0 + grid_w, bus_y - 6, "802.1Q trunk · native VLAN 999 (UNUSED)", 9, 500, C["muted"], "end", name="trunk note"))
    gy0 = bus_y + 30
    for i, v in enumerate(vlans):
        r_, c_ = divmod(i, cols)
        x = gx0 + c_ * (CW + GAP); y = gy0 + r_ * (CH + GAP)
        col = netlib.vlan_color(v["name"], a["vlans"])
        row_bus = bus_y if r_ == 0 else y - 14
        if r_ > 0 and c_ == 0:
            items.append(rect(gx0 - 18, bus_y, 3, row_bus - bus_y + 3, "#374151"))
            items.append(rect(gx0 - 18, row_bus, grid_w + 18, 3, "#374151"))
        items.append(f'<line x1="{x + CW // 2}" y1="{row_bus + 3}" x2="{x + CW // 2}" y2="{y}" stroke="#374151" stroke-width="1.5"/>')
        items.append(rect(x, y, CW, CH, "#FFFFFF", col, 1.5, rx=8, name=f'VLAN {v["id"]} {v["name"]}', svg=svg))
        items.append(rect(x, y, CW, 34, col, rx=8)); items.append(rect(x, y + 20, CW, 14, col))
        items.append(svg.text(x + 14, y + 22, f'VLAN {v["id"]} · {v["name"]}', 13, 700, "#FFFFFF", name=f'VLAN {v["id"]} title'))
        lines = [("Subnet", f'{v["subnet"]}  ({v["mask"]})'), ("Gateway", v["gateway"]),
                 ("DHCP", f'{v["dhcp_start"]} – {v["dhcp_end"]}' if v.get("dhcp_start") else "none (static)"),
                 ("Static", v.get("static_range", ""))]
        yy = y + 54
        for k_, val in lines:
            items.append(svg.text(x + 14, yy, k_, 10, 600, C["muted"], name=f'VLAN {v["id"]} {k_}'))
            items.append(svg.text(x + 78, yy, val, 10.5, 500, name=f'VLAN {v["id"]} {k_} value'))
            yy += 17
        mem = ", ".join(f"{n} {s}" for s, n in members[v["name"]].most_common())
        mem = mem or v["purpose"]
        words, cur, out_lines = mem.split(), "", []
        for wd in words:
            if len(cur) + len(wd) + 1 > 50:
                out_lines.append(cur); cur = wd
            else:
                cur = (cur + " " + wd).strip()
        out_lines.append(cur)
        for ln in out_lines[:2]:
            items.append(svg.text(x + 14, yy + 4, ln, 9.5, 400, C["muted"], name=f'VLAN {v["id"]} members'))
            yy += 14
    svg.group("VLANs", items)
    # policy matrix
    names, m, internet = netlib.policy_matrix(a["vlans"])
    px = gx0 + grid_w + 50
    cw_ = max(44, min(66, (W - 50 - px - 110) // (len(names) + 1)))
    py = TOP
    items = [svg.text(px, py + 10, "INTER-VLAN POLICY (enforced on the firewall)", 10, 700, C["muted"], ls="1.2")]
    py += 30
    hdrs = names + ["INTERNET"]
    for j, h in enumerate(hdrs):
        items.append(svg.text(px + 110 + j * cw_ + cw_ // 2, py + 56, h, 8.5, 700, C["text"], "start", rotate=-55, name=f"policy col {h}"))
    py += 66
    fills = {"allow": "#D1FAE5", "limited": "#FEF3C7", "deny": "#FEE2E2", "—": "#F3F4F6"}
    for i_, rname in enumerate(names):
        items.append(svg.text(px + 104, py + i_ * 26 + 17, rname, 9.5, 700, C["text"], "end", name=f"policy row {rname}"))
        for j, cname in enumerate(hdrs):
            val = internet[rname] if cname == "INTERNET" else m[(rname, cname)]
            items.append(rect(px + 110 + j * cw_, py + i_ * 26, cw_ - 2, 24, fills.get(val, "#FFFFFF"), "#FFFFFF", 1))
            items.append(svg.text(px + 110 + j * cw_ + (cw_ - 2) // 2, py + i_ * 26 + 16, val, 9, 600, C["text"], "middle", name=f"policy {rname}-{cname}"))
    ly = py + len(names) * 26 + 22
    for t in ("Rows = source, columns = destination.", "limited = named hosts or ports only", "GUEST-WIFI: internet only, client isolation",
              "Unused ports: shut down in VLAN 999"):
        items.append(svg.text(px, ly, t, 10, 400, C["muted"], name="policy note " + t[:20])); ly += 16
    svg.group("Policy matrix", items)
    svg.h = max(svg.h, gy0 + rows_n * (CH + GAP) + 30, ly + 30)
    svg.save(os.path.join(out, "logical.svg"))
    return svg.w, svg.h


# ------------------------------------------------------------------ rack elevation + port faceplates
ORDER = {"patch_panel": 0, "core_switch": 1, "poe_switch": 2, "edge_switch": 2, "firewall": 3, "router": 3,
         "load_balancer": 4, "isp": 5, "server": 6, "hypervisor": 6, "nas": 6, "nvr": 6, "cctv_nas": 6, "other": 7, "ups": 9}


def rack_view(a, out):
    plan = a["plan"]
    it = plan.get("it", {})
    racks = it.get("racks", [])
    if not racks:
        return None
    eq = it.get("equipment", [])
    vlans = a["vlans"]
    U = 16
    port_by = {}
    for r in a["rows"]:
        port_by[(r["switch"], str(r["port"]))] = r
    patch_by = {r["patch_port"]: r for r in a["patch"]}
    panels = [e for e in eq if e.get("type") in netlib.SWITCH_TYPES + ("patch_panel",)]
    FP_W = 760
    W = 100 + len(racks) * 330 + FP_W + 60
    maxu = max(r.get("size_u", 42) for r in racks)
    fp_h = 60 + len(panels) * 96 + 140
    H = max(150 + maxu * U + 90, 150 + fp_h)
    svg = Svg(W, H, "Rack elevation")
    header(svg, "RACK ELEVATION · FRONT VIEW · PORT DETAIL · DRAFT", plan.get("project", {}).get("site", ""))
    for k, r in enumerate(racks):
        size = r.get("size_u", 42)
        x0, y0 = 100 + k * 330, 150
        items = [rect(x0, y0, 250, size * U + 8, "#E5E7EB", "#374151", 2, rx=4, name=r["id"] + " frame", svg=svg),
                 svg.text(x0 + 125, y0 - 12, f'{r["id"]} · {size}U', 12, 700, anchor="middle", name=r["id"] + " title")]
        for u in range(size):
            if u % 5 == 0 or u == size - 1:
                items.append(svg.text(x0 - 8, y0 + 4 + (u + 1) * U - 4, str(size - u), 8, 400, C["muted"], "end", name=f"U{size - u}"))
        mine = [e for e in eq if e.get("rack", r["id"]) == r["id"]]
        top = sorted([e for e in mine if e.get("type") != "ups"], key=lambda e: (ORDER.get(e.get("type"), 7), e["id"]))
        bottom = [e for e in mine if e.get("type") == "ups"]
        slot, used = 1, 0
        for i_, e in enumerate(top):
            uu = int(e.get("u", 1)); yy = y0 + 4 + slot * U
            col = {"patch_panel": "#9CA3AF"}.get(e.get("type"), TYPE_COL.get(e.get("type"), "#4B5563"))
            items.append(rect(x0 + 4, yy, 242, uu * U - 1, col, rx=2, name=e["id"], svg=svg))
            items.append(svg.text(x0 + 12, int(yy + uu * U / 2 + 4), f'{e["id"]}  {e.get("model", "")}'[:42], 9, 600, "#FFFFFF", name=e["id"] + " text"))
            slot += uu; used += uu
            nxt = top[i_ + 1] if i_ + 1 < len(top) else None
            if e.get("type") in netlib.SWITCH_TYPES or (e.get("type") == "patch_panel" and (not nxt or nxt.get("type") != "patch_panel")):
                ym = y0 + 4 + slot * U
                items.append(rect(x0 + 4, ym, 242, U - 1, "#D1D5DB", "#9CA3AF", 1, rx=2, name="Cable manager", svg=svg))
                items.append(svg.text(x0 + 12, ym + U // 2 + 3, "cable manager", 8, 400, C["muted"], name="cable manager text"))
                slot += 1; used += 1
        bslot = size
        for e in reversed(bottom):
            uu = int(e.get("u", 2)); bslot -= uu; yy = y0 + 4 + bslot * U
            items.append(rect(x0 + 4, yy, 242, uu * U - 1, "#111827", rx=2, name=e["id"], svg=svg))
            items.append(svg.text(x0 + 12, int(yy + uu * U / 2 + 4), f'{e["id"]}  {e.get("model", "")}'[:42], 9, 600, "#FFFFFF", name=e["id"] + " text"))
            used += uu
        if slot > bslot:
            items.append(svg.text(x0, y0 + size * U + 30, "⚠ Equipment does not fit in this rack", 11, 700, "#B91C1C"))
        items.append(svg.text(x0, y0 + size * U + 48, f"Used {used}U of {size}U incl. cable managers · {size - used}U spare", 10, 400, C["muted"]))
        svg.group(r["id"], items)
    # faceplates
    fx = 100 + len(racks) * 330
    fy = 150
    items = [svg.text(fx, fy - 12, "FRONT PANELS · PORT BY PORT", 11, 700, C["muted"], ls="1.2")]
    PS, PG = 18, 4
    for e in panels:
        n = int(e.get("ports", 24))
        is_sw = e.get("type") in netlib.SWITCH_TYPES
        up = netlib._uplink_n(e) if is_sw else 0
        copper = n - up
        per_row = math.ceil(copper / 2)
        items.append(rect(fx, fy, FP_W, 80, "#1F2937" if is_sw else "#6B7280", rx=4, name=e["id"] + " panel", svg=svg))
        items.append(svg.text(fx + 10, fy + 16, f'{e["id"]} · {e.get("model", "")}'[:70], 10, 700, "#FFFFFF", name=e["id"] + " panel title"))
        for p in range(1, n + 1):
            if p <= copper:
                row_, colp = (0, (p - 1) // 2) if p % 2 == 1 else (1, (p - 1) // 2)
                px_ = fx + 12 + colp * (PS + PG); py_ = fy + 24 + row_ * (PS + 8)
            else:
                k_ = p - copper - 1
                px_ = fx + 12 + per_row * (PS + PG) + 18 + (k_ // 2) * (PS + 8); py_ = fy + 24 + (k_ % 2) * (PS + 8)
            if is_sw:
                r = port_by.get((e["id"], str(p)))
                status = r["status"] if r else "spare"
                vl = r["access_or_native_vlan"] if r else "UNUSED"
                if r and r["mode"] == "trunk" and vl == "UNUSED" and r["tagged_vlans"]:
                    vl = r["tagged_vlans"].split(",")[0]
                col = "#4B5563" if status.startswith("spare") else netlib.vlan_color(vl, vlans)
                if r and r["status"] == "uplink":
                    col = "#111827"
                items.append(rect(px_, py_, PS, PS, col, "#E5E7EB" if p > copper else None, 1 if p > copper else 1, rx=2, name=f'{e["id"]} port {p}', svg=svg))
                if r and r["mode"] == "trunk" and r["status"] == "used":
                    items.append(rect(px_ + 4, py_ + 4, PS - 8, PS - 8, "none", "#FFFFFF", 1.5))
                items.append(svg.text(px_ + PS // 2, py_ + PS // 2 + 3, str(p), 7, 700, "#FFFFFF", "middle", name=f'{e["id"]} p{p} n'))
            else:
                pr = patch_by.get(f'{e["id"]}-{p:02d}')
                col = netlib.vlan_color(pr["vlan"], vlans) if pr and pr["point"] else "#9CA3AF"
                items.append(rect(px_, py_, PS, PS, col if pr and pr["point"] else "#E5E7EB", "#374151", 1, rx=2, name=f'{e["id"]} port {p}', svg=svg))
                items.append(svg.text(px_ + PS // 2, py_ + PS // 2 + 3, str(p), 7, 700, "#FFFFFF" if pr and pr["point"] else "#374151", "middle", name=f'{e["id"]} p{p} n'))
        fy += 96
    # legend
    fy += 6
    items.append(svg.text(fx, fy, "PORT COLOURS (access / native VLAN)", 10, 700, C["muted"], ls="1.2"))
    fy += 14
    lx = fx
    for v in vlans:
        items.append(rect(lx, fy, 14, 14, netlib.vlan_color(v["name"], vlans), rx=2))
        lab = f'{v["id"]} {v["name"]}'
        items.append(svg.text(lx + 20, fy + 11, lab, 10, 500, name="port legend " + v["name"]))
        lx += 26 + len(lab) * 6.4
        if lx > fx + FP_W - 120:
            lx = fx; fy += 22
    fy += 26
    for sw_, t in ((rect(fx, fy, 14, 14, "#111827", rx=2), "Uplink / interconnect"),
                   (rect(fx + 200, fy, 14, 14, "#2F6FDE", rx=2) + rect(fx + 204, fy + 4, 6, 6, "none", "#FFFFFF", 1.5), "Trunk port (e.g. AP)"),
                   (rect(fx + 400, fy, 14, 14, "#4B5563", rx=2), "Spare, shut down (VLAN 999)")):
        items.append(sw_)
    items.append(svg.text(fx + 20, fy + 11, "Uplink / interconnect", 10, 500))
    items.append(svg.text(fx + 220, fy + 11, "Trunk port (e.g. AP)", 10, 500))
    items.append(svg.text(fx + 420, fy + 11, "Spare, shut down (VLAN 999)", 10, 500))
    svg.group("Front panels", items)
    svg.h = max(svg.h, fy + 50)
    svg.save(os.path.join(out, "rack.svg"))
    return svg.w, svg.h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="out")
    ap.add_argument("--width", type=int, default=1640)
    ap.add_argument("--no-credit", action="store_true", help="leave the Infra Blueprint credit line off the drawings")
    args = ap.parse_args()
    plan = netlib.load(args.plan)
    global show_credit
    show_credit = not args.no_credit and plan.get("project", {}).get("credit", True) is not False
    os.makedirs(args.out, exist_ok=True)
    a = calc.analyse(plan)
    sizes = OrderedDict()
    sizes["Floor plan"] = ("floorplan.svg", floorplan(plan, args.out, args.width))
    if plan.get("it", {}).get("aps"):
        sizes["Wi-Fi coverage"] = ("wifi.svg", floorplan(plan, args.out, args.width, wifi=True))
    sizes["Physical network"] = ("physical-network.svg", physical_network(a, args.out, args.width))
    sizes["Logical network (L3)"] = ("logical.svg", logical_l3(a, args.out, args.width))
    rk = rack_view(a, args.out)
    if rk:
        sizes["Rack elevation"] = ("rack.svg", rk)
    title = esc(plan.get("project", {}).get("name", "IT plan"))
    parts = "".join(f'<h2>{k}</h2><img src="{f}" width="{wh[0]}">' for k, (f, wh) in sizes.items())
    with open(os.path.join(args.out, "preview.html"), "w", encoding="utf-8") as f:
        f.write(f'<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>'
                '<style>body{font-family:Inter,Arial,sans-serif;margin:24px;background:#fff}img{max-width:100%;height:auto;border:1px solid #e5e7eb}</style>'
                f'</head><body><h1>{title}</h1>{parts}</body></html>')
    print(json.dumps({k: v[1] for k, v in sizes.items()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
