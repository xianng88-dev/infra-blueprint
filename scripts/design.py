#!/usr/bin/env python3
"""Design review: does the layout follow common construction, server room and Wi-Fi practice?

Usage: python design.py plan.json [--strict]

check.py finds contradictions in the network. This script reviews the building side: doors, windows,
the server room, and Wi-Fi AP placement. Rules, reasons and the standards behind them are in
references/design-standards.md. Accept a finding on purpose with an entry in plan.json:
  "exceptions": [ { "rule": "SR-03", "reason": "Landlord does not allow a raised floor; overhead tray used" } ]
--strict exits with 1 when a finding is still open. Standard library only.
"""
import argparse, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netlib  # noqa: E402

OPEN_TYPES = ("open", "reception", "corridor")       # spaces people walk through freely
WET_TYPES = ("pantry", "toilet", "washroom", "kitchen", "shower")
SIDE = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
WALL_LOSS_DB = {"new": 4, "glass": 3, "rated": 8, "existing": 12}   # typical at 5 GHz; coated glass is far worse
WIFI = {"eirp_dbm": 20, "target_dbm": -67, "roam_dbm": -75, "min_coverage": 0.95, "min_spacing_m": 8, "users_per_ap": 30}


# ------------------------------------------------------------------ geometry
def inside(poly, p):
    x, y = p; hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def edges(plan):
    b = [tuple(p) for p in plan["boundary"]]
    return list(zip(b, b[1:] + b[:1]))


def in_rect(r, p, pad=0):
    return r[0] - pad <= p[0] <= r[0] + r[2] + pad and r[1] - pad <= p[1] <= r[1] + r[3] + pad


def overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def centre(r):
    return (r[0] + r[2] / 2, r[1] + r[3] / 2)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def segs_cross(a, b, c, d):
    o = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def span(d):
    """Ends of a door or window along its wall."""
    (x, y), w = d["at"], d.get("width", 900)
    return ((x, y), (x + w, y)) if d.get("wall") == "h" else ((x, y), (x, y + w))


def on_line(seg, p, tol=120):
    (x1, y1), (x2, y2) = seg
    return min(x1, x2) - tol <= p[0] <= max(x1, x2) + tol and min(y1, y2) - tol <= p[1] <= max(y1, y2) + tol


def on_perimeter(plan, d):
    a, b = span(d)
    return any(on_line(e, a) and on_line(e, b) for e in edges(plan))


def sides(plan, d):
    """The spaces on each side of a door: {direction: room, None (open floor) or "outside"}."""
    a, b = span(d); m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    out = {}
    for k in (("up", "down") if d.get("wall") == "h" else ("left", "right")):
        p = (m[0] + SIDE[k][0] * 300, m[1] + SIDE[k][1] * 300)
        if not inside(plan["boundary"], p):
            out[k] = "outside"
        else:
            hits = [r for r in plan.get("rooms", []) if "rect" in r and in_rect(r["rect"], p)]
            out[k] = next((r for r in hits if r.get("type") not in OPEN_TYPES), hits[0] if hits else None)
    return out


def is_open(space):
    return space is None or (isinstance(space, dict) and space.get("type") in OPEN_TYPES)


def label(space):
    return space if isinstance(space, str) else (space["name"] if space else "open floor")


def leaves(d):
    """(hinge point, closed end) of each hinged leaf."""
    a, b = span(d)
    if d.get("kind") == "double":
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        return [(a, m), (b, m)]
    return [(b, a)] if d.get("hinge") == "end" else [(a, b)]


def swept(d, r):
    """Does an opening leaf hit rectangle r?"""
    sx, sy = SIDE[d.get("swing", "down")]
    for h, e in leaves(d):
        w = dist(h, e)
        tip = (h[0] + sx * w, h[1] + sy * w)
        box = (min(h[0], e[0], tip[0]), min(h[1], e[1], tip[1]), w, w)
        if overlap(box, r):
            near = (min(max(h[0], r[0], box[0]), r[0] + r[2]), min(max(h[1], r[1], box[1]), r[1] + r[3]))
            if dist(h, near) < w - 1:
                return True
    return False


# ------------------------------------------------------------------ Wi-Fi estimate
def rssi(plan, ap, p):
    """Estimated 5 GHz signal: ITU-R P.1238 style distance loss plus the walls on the direct path."""
    h = plan.get("it", {}).get("ceiling_height_mm", 2700) / 1000 - 1.0
    d = max(1.0, math.hypot(dist(ap["at"], p) / 1000, h))
    walls = sum(WALL_LOSS_DB.get(w.get("kind", "new"), 4) for w in plan.get("walls", []) if segs_cross(ap["at"], p, w["from"], w["to"]))
    walls += sum(WALL_LOSS_DB["existing"] for e in edges(plan) if segs_cross(ap["at"], p, *e))
    cfg = dict(WIFI, **plan.get("it", {}).get("wifi", {}))
    return cfg["eirp_dbm"] - (46.8 + 31 * math.log10(d)) - walls


def wifi_survey(plan, step=500):
    """Predicted signal on a grid: [(x, y, best dBm, second-best dBm, counts towards coverage)]."""
    aps = plan.get("it", {}).get("aps", [])
    b = plan["boundary"]
    x0, y0, x1, y1 = min(p[0] for p in b), min(p[1] for p in b), max(p[0] for p in b), max(p[1] for p in b)
    skip = [r["rect"] for r in plan.get("rooms", []) if r.get("type") in ("server", "store") and "rect" in r]
    out = []
    for i in range(int((x1 - x0) // step)):
        for j in range(int((y1 - y0) // step)):
            p = (x0 + (i + .5) * step + 1.3, y0 + (j + .5) * step + 1.7)   # off the wall lines
            if inside(b, p):
                s = sorted((rssi(plan, a, p) for a in aps), reverse=True) + [-120, -120]
                out.append((p[0], p[1], s[0], s[1], not any(in_rect(r, p) for r in skip)))
    return out


def wifi_summary(plan):
    cfg = dict(WIFI, **plan.get("it", {}).get("wifi", {}))
    cells = [c for c in wifi_survey(plan) if c[4]]
    n = len(cells) or 1
    aps = plan.get("it", {}).get("aps", [])
    gaps = [dist(a["at"], b["at"]) / 1000 for i, a in enumerate(aps) for b in aps[i + 1:]]
    return {"coverage": sum(c[2] >= cfg["target_dbm"] for c in cells) / n, "roaming": sum(c[3] >= cfg["roam_dbm"] for c in cells) / n,
            "weakest": round(min([c[2] for c in cells] or [-120])), "closest_m": round(min(gaps), 1) if gaps else None,
            "target": cfg["target_dbm"], "roam": cfg["roam_dbm"], "cfg": cfg}


# ------------------------------------------------------------------ server room cooling
def cooling_need_kw(plan, rack_w):
    """Heat one unit must remove alone: rack load + UPS losses (10%) + 100 W/m2 for the room, then 20% margin."""
    area = sum(r["rect"][2] * r["rect"][3] / 1e6 for r in plan.get("rooms", []) if r.get("type") == "server" and "rect" in r)
    return round((rack_w * 1.1 + area * 100) * 1.2 / 1000, 1)


# ------------------------------------------------------------------ the review
def review(plan, rack_w=0):
    """Return findings: [{rule, item, finding, fix, exception}]."""
    F = []
    add = lambda rule, item, finding, fix: F.append({"rule": rule, "item": item, "finding": finding, "fix": fix})
    it, rooms = plan.get("it", {}), [r for r in plan.get("rooms", []) if "rect" in r]
    doors, windows, walls = plan.get("doors", []), plan.get("windows", []), plan.get("walls", [])
    solid = [("column", c["rect"]) for c in plan.get("columns", [])] + \
            [(f.get("label") or f["type"], f["rect"]) for f in plan.get("furniture", []) if f.get("type") != "reserved"] + \
            [(r["id"], r["rect"]) for r in it.get("racks", [])]
    name = lambda d: d.get("id") or f'door at {d["at"][0]:.0f},{d["at"][1]:.0f}'
    lines = [(tuple(w["from"]), tuple(w["to"])) for w in walls] + edges(plan)

    # doors
    for d in doors:
        kind, w, sp = d.get("kind", "hinged"), d.get("width", 900), sides(plan, d)
        a, b = span(d)
        if not (any(on_line(l, a) for l in lines) and any(on_line(l, b) for l in lines)):
            add("DR-01", name(d), "is not in a wall", "Put the door on a wall line")
        leaf = w / 2 if kind in ("double", "double_sliding") else w
        if kind != "opening" and leaf < (750 if kind.startswith("double") else 900):
            add("DR-02", name(d), f"leaf is only {leaf:.0f} mm", "Use at least 900 mm (about 850 mm clear) for a single leaf")
        if kind in ("hinged", "sliding") and leaf > 1200:
            add("DR-02", name(d), f"a single {leaf:.0f} mm leaf is not practical", "Use a double door above 1200 mm")
        if kind in ("hinged", "double"):
            into = sp.get(d.get("swing", "down"))
            other = next((v for k, v in sp.items() if k != d.get("swing", "down")), None)
            server = any(isinstance(s, dict) and s.get("type") == "server" for s in sp.values())
            if is_open(into) and isinstance(other, dict) and not is_open(other) and not server and other.get("seats", 0) < 50:
                add("DR-03", name(d), f'{label(other)} door swings into the walkway', "Swing it into the room, or use a sliding door")
            if "outside" in sp.values() and into != "outside":
                add("DR-04", name(d), "exit door opens inwards", "Swing it outwards, in the direction of escape")
            for n, r in solid:
                if swept(d, r):
                    add("DR-05", name(d), f"leaf hits {n}", "Move it, change the hinge side, or use a sliding door")
        if kind in ("sliding", "double_sliding"):
            if "outside" in sp.values() and not d.get("automatic"):
                add("DR-04", name(d), "manual sliding door on an exit", "Use outward swing doors, or an automatic slider that breaks out or fails open")
            n_ = w if kind == "sliding" else w / 2
            ax = 0 if d.get("wall") == "h" else 1
            parks = [(-1, a)] if d.get("swing") in ("left", "up") else [(1, b)]
            if kind == "double_sliding":
                parks = [(-1, a), (1, b)]
            for sgn, e in parks:
                q = [e[0], e[1]]; q[ax] += sgn * n_
                mids = [[e[0], e[1]], q]; mids[0][ax] += sgn * 60
                blocked = any(o is not d and any(on_line(span(o), m, 40) for m in mids) and o.get("wall") == d.get("wall") for o in doors) or \
                    any(segs_cross((mids[0][0], mids[0][1] - 90) if ax == 0 else (mids[0][0] - 90, mids[0][1]),
                                   (q[0], q[1] - 90) if ax == 0 else (q[0] - 90, q[1]), *l) or
                        segs_cross((mids[0][0], mids[0][1] + 90) if ax == 0 else (mids[0][0] + 90, mids[0][1]),
                                   (q[0], q[1] + 90) if ax == 0 else (q[0] + 90, q[1]), *l) for l in lines)
                if blocked or not any(on_line(l, q) for l in lines):
                    add("DR-06", name(d), "sliding leaf has no clear wall to park on", f"Keep {n_:.0f} mm of plain wall beside the opening")
    for r in rooms:
        if r.get("type") not in OPEN_TYPES + ("riser",) and not any(isinstance(s, dict) and s["id"] == r["id"] for d in doors for s in sides(plan, d).values()):
            add("DR-07", r["name"], "has no door or opening", "Add a door")

    # windows
    for w in windows:
        a, b = span(w); nm = w.get("id") or f'window at {w["at"][0]:.0f},{w["at"][1]:.0f}'
        if not on_perimeter(plan, w):
            add("WN-01", nm, "is not on the outside wall", "Move it to the perimeter, or draw an internal glazed wall as kind glass")
        if any(o.get("wall") == w.get("wall") and on_line(span(o), a, 100) or on_line(span(w), span(o)[0], 40) for o in doors):
            add("WN-01", nm, "overlaps a door", "Move the window or the door")
        for wl in walls:
            for e in (wl["from"], wl["to"]):
                ax = 0 if w.get("wall") == "h" else 1
                if on_line((a, b), e, 60) and a[ax] + 50 < e[ax] < b[ax] - 50:
                    add("WN-02", nm, "a partition meets the glass", "End the partition on a mullion, a column or solid wall")

    # server room
    racks, trays = it.get("racks", []), it.get("trays", [])
    for r in (x for x in rooms if x.get("type") == "server"):
        R, nm = r["rect"], r["name"]
        mine = [(d, sides(plan, d)) for d in doors]
        mine = [(d, next(v for v in s.values() if not (isinstance(v, dict) and v["id"] == r["id"])), s) for d, s in mine
                if any(isinstance(v, dict) and v["id"] == r["id"] for v in s.values())]
        for d, other, s in mine:
            if not is_open(other):
                add("SR-01", nm, f"is entered through {label(other)}", "Put the door on a main walkway where staff can see it")
            else:
                k = next(k for k, v in s.items() if v is other)
                a, b = span(d); dx, dy = SIDE[k]; D = 1200 + (d["width"] if d.get("kind") == "hinged" and d.get("swing") == k else 0)
                zone = (min(a[0], a[0] + dx * D), min(a[1], a[1] + dy * D), max(abs(dx) * D, b[0] - a[0]), max(abs(dy) * D, b[1] - a[1]))
                for n, o in solid:
                    if overlap(zone, o):
                        add("SR-01", nm, f"walkway in front of the door is blocked by {n}", "Keep 1200 mm clear past the open door")
            if d.get("kind") == "opening" or d.get("width", 900) < 1000:
                add("SR-02", nm, "door is narrower than 1000 mm or missing", "Use a lockable door at least 1000 mm wide so that a rack fits through")
            if d.get("kind") == "hinged" and isinstance(s.get(d.get("swing")), dict) and s[d["swing"]]["id"] == r["id"]:
                add("SR-02", nm, "door opens into the room", "Open it outwards, or use a sliding door, to keep rack and floor space clear")
            m = ((span(d)[0][0] + span(d)[1][0]) / 2, (span(d)[0][1] + span(d)[1][1]) / 2)
            if not any(dist(x["at"], m) < 2000 for x in it.get("access", [])):
                add("SR-08", nm, "has no door access reader", "Add a reader so that entry is logged")
            if not any(dist(c["at"], m) < 8000 and not in_rect(R, c["at"]) and not any(segs_cross(c["at"], (m[0] + SIDE[k][0] * 150, m[1] + SIDE[k][1] * 150), w["from"], w["to"]) for w in walls)
                       for k, v in s.items() if v is other for c in it.get("cameras", [])):
                add("SR-08", nm, "door is not seen by a camera", "Add a camera on the walkway facing the door")
        if len(mine) > 1:
            add("SR-02", nm, f"has {len(mine)} doors", "Keep one controlled entrance unless the fire code needs a second exit")
        if not r.get("raised_floor_mm"):
            add("SR-03", nm, "has no raised floor", "Add one (150-300 mm for cabling, 450 mm or more for underfloor cooling)")
        elif r.get("ramp") and max(r["ramp"]["rect"][2:]) < 12 * r["raised_floor_mm"] * 0.99:
            add("SR-03", nm, "ramp is steeper than 1:12", f'Make it at least {12 * r["raised_floor_mm"]:.0f} mm long')
        elif not r.get("ramp"):
            add("SR-03", nm, "raised floor has no ramp at the door", "Add a 1:12 ramp")
        ac = [c for c in it.get("cooling", []) if in_rect(R, centre(c["rect"]))]
        need = cooling_need_kw(plan, rack_w)
        if len(ac) < 2:
            add("SR-04", nm, f"has {len(ac)} cooling unit(s)", "Fit at least two (duty and standby), each able to carry the full load")
        for c in ac:
            if c.get("kw", 0) < need:
                add("SR-04", c["id"], f'{c.get("kw", 0)} kW cannot carry the room alone ({need} kW)', "Use a larger unit")
            if any(overlap(c["rect"], k["rect"]) for k in racks):
                add("SR-04", c["id"], "is above a rack", "Move it: condensate leaks would drip on the equipment")
        for k in (k for k in racks if in_rect(R, centre(k["rect"]))):
            x, y, w, h = k["rect"]; front = k.get("front", "down")
            gap = {"up": y - R[1], "down": R[1] + R[3] - y - h, "left": x - R[0], "right": R[0] + R[2] - x - w}
            back = {"up": "down", "down": "up", "left": "right", "right": "left"}[front]
            if gap[front] < 1000 or gap[back] < 600:
                add("SR-05", k["id"], f"clearance is {gap[front]:.0f} mm in front and {gap[back]:.0f} mm behind", "Keep at least 1000 mm in front and 600 mm behind")
            if not any(any(on_line((p, q), centre(k["rect"]), 600) for p, q in zip(t["path"], t["path"][1:])) for t in trays):
                add("SR-06", k["id"], "no cable tray or trunking reaches the rack", "Run the tray to the rack")
        svc = {t.get("service", "data") for t in trays}
        if svc != {"data", "power"} and trays:
            add("SR-06", nm, "data and power do not have separate containment", "Draw separate data and power trunking, 300 mm apart")
        for o in rooms:
            if o.get("type") in WET_TYPES and overlap((R[0] - 200, R[1] - 200, R[2] + 400, R[3] + 400), o["rect"]):
                add("SR-07", nm, f'shares a wall with {o["name"]} (water)', "Put a dry room between them")
        if any(in_rect(R, p, 150) for w in windows for p in span(w)):
            add("SR-07", nm, "has a window", "Remove or block it: heat, dust and security")
        kinds = {s["type"] for s in it.get("sensors", []) if in_rect(R, s["at"])}
        for need_, txt in (("smoke", "smoke detector"), ("temp", "temperature and humidity sensor"), ("leak", "water leak sensor")):
            if need_ not in kinds:
                add("SR-09", nm, f"has no {txt}", "Add one and send its alarm to monitoring")
        if not r.get("fire_suppression"):
            add("SR-09", nm, "has no fire suppression stated", "State it: a clean-agent system or a clean-agent / CO2 extinguisher, as the fire consultant advises")
        rated = [w for w in walls if w.get("kind") == "rated"]
        for (p, q) in (((R[0], R[1]), (R[0] + R[2], R[1])), ((R[0], R[1] + R[3]), (R[0] + R[2], R[1] + R[3])),
                       ((R[0], R[1]), (R[0], R[1] + R[3])), ((R[0] + R[2], R[1]), (R[0] + R[2], R[1] + R[3]))):
            m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            if not any(on_line((w["from"], w["to"]), m) for w in rated) and not any(on_line(e, m) for e in edges(plan)):
                add("SR-10", nm, "a wall is not marked full-height and fire-rated", "Use kind rated, slab to slab, above the false ceiling")

    # Wi-Fi
    aps = it.get("aps", [])
    if aps:
        s = wifi_summary(plan); cfg = s["cfg"]
        if s["coverage"] < cfg["min_coverage"]:
            add("WF-01", "Wi-Fi", f'only {s["coverage"]:.0%} of the floor reaches {s["target"]} dBm', "Move an AP towards the weak area, or add one")
        for i, a in enumerate(aps):
            for b in aps[i + 1:]:
                if dist(a["at"], b["at"]) < cfg["min_spacing_m"] * 1000:
                    add("WF-02", f'{a["id"]} and {b["id"]}', f'are only {dist(a["at"], b["at"]) / 1000:.1f} m apart', f'Keep about {cfg["min_spacing_m"]} m or more between APs')
            near = min([abs((a["at"][0] if w["from"][0] == w["to"][0] else a["at"][1]) - (w["from"][0] if w["from"][0] == w["to"][0] else w["from"][1]))
                        for w in [{"from": p, "to": q} for p, q in lines] if on_line((w["from"], w["to"]), a["at"], 1000)] or [9999])
            if near < 1000:
                add("WF-03", a["id"], f"is {near:.0f} mm from a wall", "Keep 1 m or more from walls and columns")
            if any(r.get("type") in ("server", "riser") and in_rect(r["rect"], a["at"]) for r in rooms):
                add("WF-03", a["id"], "is inside the server room or riser", "Mount it on the ceiling of the space it serves")
        hc = netlib.headcount(plan)
        if hc > len(aps) * cfg["users_per_ap"]:
            add("WF-04", "Wi-Fi", f"{hc} people on {len(aps)} AP(s)", f'Plan no more than {cfg["users_per_ap"]} people per AP')

    ok = {e["rule"]: e.get("reason", "") for e in plan.get("exceptions", [])}
    for f in F:
        f["exception"] = ok.get(f["rule"], "")
    return F


def main():
    import calc
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--strict", action="store_true", help="exit with 1 if a finding is open")
    a = ap.parse_args()
    F = calc.analyse(netlib.load(a.plan))["design"]
    still = [f for f in F if not f["exception"]]
    for f in F:
        print(f'{"ACCEPTED" if f["exception"] else "FIX"} {f["rule"]} {f["item"]}: {f["finding"]}. {f["exception"] or f["fix"]}')
    print(f"{len(still)} design finding(s) to fix" if still else "OK: doors, windows, server room and Wi-Fi follow the design rules")
    return 1 if still and a.strict else 0


if __name__ == "__main__":
    sys.exit(main())
