#!/usr/bin/env python3
"""Check the plan: counts, switch ports, PoE, UPS, cable runs, VLAN pool sizes, BOM, warnings.

Usage: python calc.py plan.json --out out/

Writes out/report.md, out/portmap.csv (point -> patch port -> switch port -> VLAN -> length),
out/bom.csv and out/summary.json. Standard library only.
"""
import argparse, csv, json, math, os, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design  # noqa: E402
import netlib  # noqa: E402

DEFAULT_POWER_W = {"isp": 15, "firewall": 60, "router": 40, "load_balancer": 25, "core_switch": 120,
                   "edge_switch": 50, "poe_switch": 120, "nvr": 60, "cctv_nas": 60, "server": 300, "hypervisor": 400,
                   "nas": 80, "access_controller": 20, "pdu": 0, "patch_panel": 0, "ups": 0, "other": 50}
UPS_PF, UPS_HEADROOM, POE_MAX_UTIL, SPARE = 0.9, 1.25, 0.80, 0.20
LINK_LIMIT_M, LINK_WARN_M, SERVICE_LOOP_M = 90, 80, 3


def rect_center(r):
    return (r[0] + r[2] / 2, r[1] + r[3] / 2)


def room_of(plan, pt):
    if not pt:
        return "Rack"
    x, y = pt
    for r in plan.get("rooms", []):
        if "rect" in r:
            rx, ry, rw, rh = r["rect"]
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return r.get("name", r.get("id", ""))
    return ""


def run_length_m(plan, at, rack_xy):
    ceiling = plan.get("it", {}).get("ceiling_height_mm", 2700) / 1000
    horiz = (abs(at[0] - rack_xy[0]) + abs(at[1] - rack_xy[1])) / 1000
    return round(horiz * 1.1 + 2 * ceiling + SERVICE_LOOP_M, 1)


def analyse(plan):
    it = plan.get("it", {})
    eq = it.get("equipment", [])
    ids = {e["id"] for e in eq}
    warnings, info = [], []
    vlans = netlib.plan_vlans(plan, warnings)
    vb = netlib.vlan_by_name(vlans)
    for e in eq:
        if e.get("uplink") and e["uplink"] not in ids:
            warnings.append(f'{e["id"]}: uplink "{e["uplink"]}" is not a known equipment id')
    for l in plan.get("network", {}).get("links", []):
        for end in (l["from"], l["to"]):
            if end not in ids:
                warnings.append(f'network link end "{end}" is not a known equipment id')

    eps = netlib.endpoints(plan)
    rds = netlib.rack_devices(plan)
    rows, inter, patch = netlib.assign_ports(plan, vlans, warnings)
    ips = netlib.assign_ips(plan, vlans, warnings)

    need = len(eps) + len(rds)
    need_spare = math.ceil(need * (1 + SPARE))
    switches = [e for e in eq if e.get("type") in netlib.SWITCH_TYPES]
    access = [s for s in switches if s.get("type") != "core_switch"] or switches
    usable = sum(max(0, int(s.get("ports", 0)) - netlib._uplink_n(s)) for s in access)
    if usable < need:
        warnings.append(f"Switch ports short: need {need}, usable {usable}. Add a switch.")
    elif usable < need_spare:
        warnings.append(f"Switch ports cover today ({need}) but not 20% spare ({need_spare}); usable {usable}.")

    poe_need = round(sum(e["poe_w"] for e in eps), 1)
    poe_budget = sum(float(s.get("poe_budget_w", 0)) for s in switches)
    if poe_need and not poe_budget:
        warnings.append(f"PoE needed ({poe_need} W) but no switch has a poe_budget_w.")
    elif poe_need > poe_budget * POE_MAX_UTIL:
        warnings.append(f"PoE demand {poe_need} W is above 80% of the budget ({poe_budget:.0f} W).")

    rack_w, typical = 0.0, []
    for e in eq:
        if e.get("type") == "ups":
            continue
        w = e.get("power_w")
        if w is None:
            w = DEFAULT_POWER_W.get(e.get("type", "other"), 50); typical.append(e["id"])
        rack_w += float(w)
    rack_w += poe_need
    ups_need = math.ceil(rack_w / UPS_PF * UPS_HEADROOM / 100) * 100
    ups_have = sum(float(e.get("va", 0)) for e in eq if e.get("type") == "ups")
    if not ups_have:
        warnings.append(f"No UPS in the plan; size about {ups_need} VA for {rack_w:.0f} W.")
    elif ups_have < ups_need:
        warnings.append(f"UPS {ups_have:.0f} VA is below the {ups_need} VA needed for {rack_w:.0f} W + 25% headroom.")
    if typical:
        info.append("Typical power assumed for: " + ", ".join(typical) + " (verify against datasheets).")

    # VLAN pool sizing (warn only; defaults stay as the person set them)
    dem = netlib.demand(plan)
    for name, n in dem.items():
        v = vb.get(name)
        if not v or not v.get("subnet"):
            continue
        cap = v["dhcp_size"] if v.get("dhcp") else v["static_end"] - 1  # statics .2-.99
        if n > cap:
            warnings.append(f"{name}: about {n} addresses needed (incl. growth) but the "
                            f"{'DHCP pool' if v.get('dhcp') else 'static range'} holds {cap}. Use a larger prefix.")

    # cable runs
    racks = it.get("racks", [])
    want = it.get("rack_location_for_cable")
    rk = next((r for r in racks if r["id"] == want), racks[0] if racks else None)
    rack_xy = rect_center(rk["rect"]) if rk else None
    if not rack_xy:
        warnings.append("No rack in the plan, so cable lengths cannot be estimated.")
    by_point = {r["connected_to"]: r for r in rows if r["status"] == "used"}
    portmap, lengths = [], []
    for e in sorted(eps, key=lambda x: x["id"]):
        r = by_point.get(e["id"], {})
        L = run_length_m(plan, e["at"], rack_xy) if rack_xy else ""
        if L != "":
            lengths.append(L)
            if L > LINK_WARN_M:
                warnings.append(f'{e["id"]}: estimated run {L} m ' + ("exceeds the 90 m limit" if L > LINK_LIMIT_M else "is close to the 90 m limit"))
        portmap.append({"point": e["id"], "type": e["kind"], "serves": e["serves"], "room": room_of(plan, e["at"]),
                        "vlan": e["vlan"], "patch_port": r.get("patch_port", ""), "switch": r.get("switch", ""),
                        "switch_port": r.get("port", ""), "mode": r.get("mode", ""), "poe": r.get("poe", ""),
                        "est_length_m": L})
    pts = it.get("points", [])
    findings = design.review(plan, rack_w)
    if any(not f["exception"] for f in findings):
        warnings.append(f'Design review: {sum(not f["exception"] for f in findings)} finding(s) to fix (see the design review in report.md)')
    counts = {
        "Data outlets": sum(int(p.get("qty", 1)) for p in pts if p.get("type") in ("data", "combo")),
        "Power outlets": sum(int(p.get("qty", 1)) for p in pts if p.get("type") in ("power", "combo")),
        "Wi-Fi APs": len(it.get("aps", [])), "CCTV cameras": len(it.get("cameras", [])),
        "Door access readers": len(it.get("access", [])), "Racks": len(racks), "Cooling units": len(it.get("cooling", [])),
        "Switches": len(switches), "Horizontal cable runs": len(eps), "VLANs (routed)": sum(1 for v in vlans if v.get("subnet")),
    }
    return dict(plan=plan, vlans=vlans, rows=rows, inter=inter, patch=patch, ips=ips, warnings=warnings, info=info,
                counts=counts, need=need, need_spare=need_spare, usable=usable, poe_need=poe_need, poe_budget=poe_budget,
                rack_w=rack_w, ups_need=ups_need, ups_have=ups_have, portmap=portmap,
                cable_total=round(sum(lengths)), cable_max=max(lengths) if lengths else 0, rack_id=rk["id"] if rk else "",
                demand=dem, n_rack_devices=len(rds), design=findings,
                wifi=design.wifi_summary(plan) if it.get("aps") else None, cooling_need=design.cooling_need_kw(plan, rack_w))


def bom_rows(a):
    plan = a["plan"]; it = plan.get("it", {})
    bom = Counter()
    for e in it.get("equipment", []):
        bom[(e.get("type", "other"), e.get("model", "verify"))] += 1
    for kind, key in (("ap", "aps"), ("camera", "cameras"), ("access_reader", "access")):
        for d in it.get(key, []):
            bom[(kind, d.get("model", "verify"))] += 1
    for c in it.get("cooling", []):
        bom[("server room cooling", f'{c.get("kw", "?")} kW, {c.get("model", "verify")}')] += 1
    for s in it.get("sensors", []):
        bom[("sensor / safety", {"temp": "temperature and humidity sensor", "smoke": "smoke detector", "leak": "water leak sensor", "extinguisher": "clean-agent or CO2 extinguisher"}.get(s["type"], s["type"]))] += 1
    for r in plan.get("rooms", []):
        if r.get("raised_floor_mm") and "rect" in r:
            bom[("raised floor (m2)", f'{r["raised_floor_mm"]} mm, anti-static, {r["name"]}')] += math.ceil(r["rect"][2] * r["rect"][3] / 1e6)
    for r in it.get("racks", []):
        bom[("rack", f'{r.get("size_u", 42)}U floor-standing rack')] += 1
    rows = [[k, m, q] for (k, m), q in sorted(bom.items())]
    rows += [["data outlet (faceplate / floor box)", "Cat6 / Cat6A", a["counts"]["Data outlets"]],
             ["power outlet", "twin outlet, rating per local code", a["counts"]["Power outlets"]],
             ["horizontal cable (estimate, m)", "Cat6 / Cat6A", a["cable_total"]],
             ["patch cords", "one per used port + 10% spare", math.ceil(sum(1 for r in a["rows"] if r["status"] == "used") * 1.1)]]
    return rows


def write(a, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "portmap.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(a["portmap"][0].keys()) if a["portmap"] else ["point"])
        w.writeheader(); w.writerows(a["portmap"])
    with open(os.path.join(out, "bom.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["item", "model / spec", "qty"]); w.writerows(bom_rows(a))
    p = a["plan"].get("project", {})
    L = [f'# {p.get("name", "IT infrastructure plan")}', "", f'Site: {p.get("site", "")} · Revision {p.get("revision", "")} · {p.get("date", "")}', "",
         "## Counts", "", "| Item | Qty |", "|---|---|"] + [f"| {k} | {v} |" for k, v in a["counts"].items()]
    L += ["", "## VLAN / IP plan", "", "| VLAN | Name | Subnet | Gateway | DHCP | Est. need |", "|---|---|---|---|---|---|"]
    for v in a["vlans"]:
        dh = f'{v["dhcp_start"]} – {v["dhcp_end"]} ({v["dhcp_size"]})' if v.get("dhcp_start") else ("static only" if v.get("subnet") else "not routed")
        L.append(f'| {v["id"]} | {v["name"]} | {v.get("subnet") or "—"} | {v.get("gateway") or "—"} | {dh} | {a["demand"].get(v["name"], "")} |')
    L += ["", "## Switch ports", "", f'- Needed: **{a["need"]}** ({a["counts"]["Horizontal cable runs"]} horizontal runs + {a["n_rack_devices"]} rack devices)',
          f'- With 20% spare: **{a["need_spare"]}** · Usable access ports (after uplinks): **{a["usable"]}**', "",
          "## PoE", "", f'- Demand **{a["poe_need"]} W** · Budget **{a["poe_budget"]:.0f} W**' +
          (f' · Utilisation **{a["poe_need"] / a["poe_budget"] * 100:.0f}%** (target ≤ 80%)' if a["poe_budget"] else ""), "",
          "## UPS", "", f'- Rack load incl. PoE **{a["rack_w"]:.0f} W** · Minimum UPS **{a["ups_need"]} VA** (PF {UPS_PF}, +25%) · Planned **{a["ups_have"]:.0f} VA**', "",
          "## Cabling", "", f'- Runs to {a["rack_id"] or "rack"}: **{a["counts"]["Horizontal cable runs"]}** · Estimated total **{a["cable_total"]} m** · Longest **{a["cable_max"]} m** (limit 90 m)', ""]
    it = a["plan"].get("it", {})
    if it.get("cooling"):
        L += ["## Server room cooling", "", f'- One unit must carry **{a["cooling_need"]} kW** alone (rack load + UPS losses + 100 W/m² for the room, +20%)'] + \
             [f'- {c["id"]}: {c.get("kw", "?")} kW, {c.get("role", "")}' for c in it["cooling"]] + [""]
    if a["wifi"]:
        w = a["wifi"]
        L += ["## Wi-Fi (5 GHz estimate, not a survey)", "", f'- **{w["coverage"]:.0%}** of the working area at {w["target"]} dBm or better · weakest spot about {w["weakest"]} dBm',
              f'- **{w["roaming"]:.0%}** also hears a second AP at {w["roam"]} dBm or better, for roaming' +
              (f' · closest two APs are {w["closest_m"]} m apart' if w["closest_m"] else ""), ""]
    L += ["## Design review", ""] + ([f'- {"Accepted" if f["exception"] else "⚠ Fix"} · {f["rule"]} · {f["item"]}: {f["finding"]}. {f["exception"] or f["fix"]}.' for f in a["design"]] or
                                     ["- No findings against `references/design-standards.md`"]) + [""]
    if it.get("circuits"):
        L += ["## Power circuits (requirements for the electrician)", "", "| Circuit | Purpose | Rating | Dedicated |", "|---|---|---|---|"]
        L += [f'| {c["id"]} | {c.get("purpose", "")} | {c.get("amps", "")} A | {"Yes" if c.get("dedicated") else "No"} |' for c in it["circuits"]] + [""]
    L += ["## Warnings", ""] + ([f"- ⚠ {w}" for w in a["warnings"]] or ["- None"]) + [""]
    for title, key in (("Notes", None), ("Assumptions", "assumptions"), ("Open questions", "open_questions")):
        arr = a["info"] if key is None else a["plan"].get(key, [])
        if arr:
            L += [f"## {title}", ""] + [f"- {x}" for x in arr] + [""]
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    summary = {k: a[k] for k in ("counts", "need", "usable", "poe_need", "poe_budget", "ups_need", "ups_have", "cable_total", "warnings", "design", "wifi", "cooling_need")}
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, ensure_ascii=False)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--out", default="out")
    a = ap.parse_args()
    res = analyse(netlib.load(a.plan))
    print(json.dumps(write(res, a.out), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
