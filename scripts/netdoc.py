#!/usr/bin/env python3
"""Network documentation: VLANs, IP plan, IP assignments, every switch port, interconnects,
patch panels, firewall policy and BOM, as one workbook plus CSVs.

Usage: python netdoc.py plan.json --out out/

Writes out/network-docs.xlsx when openpyxl is installed (pip install openpyxl), and always
writes the same tables as CSV in out/netdoc/ so the docs work anywhere (Sheets, Excel, a wiki,
or a Claude Sheets artifact).
"""
import argparse, csv, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netlib  # noqa: E402
import calc  # noqa: E402


def tables(a):
    plan = a["plan"]
    p = plan.get("project", {})
    T = {}
    T["Summary"] = [["Item", "Value"],
                    ["Project", p.get("name", "")], ["Site", p.get("site", "")], ["Revision", p.get("revision", "")],
                    ["Date", p.get("date", "")], ["Site range", f'10.{netlib.site_octet(plan)}.0.0/16'],
                    ["Headcount", netlib.headcount(plan)]] + [[k, v] for k, v in a["counts"].items()] + \
        [["Switch ports needed / usable", f'{a["need"]} / {a["usable"]}'],
         ["PoE demand / budget (W)", f'{a["poe_need"]} / {a["poe_budget"]:.0f}'],
         ["UPS needed / planned (VA)", f'{a["ups_need"]} / {a["ups_have"]:.0f}'],
         ["Warnings", len(a["warnings"])]]
    T["VLANs"] = [["VLAN ID", "Name", "Purpose", "Subnet", "Mask", "Gateway", "DHCP start", "DHCP end", "DHCP size",
                   "Static range", "DNS", "Est. addresses needed"]]
    for v in a["vlans"]:
        T["VLANs"].append([v["id"], v["name"], v["purpose"], v.get("subnet", ""), v.get("mask", ""), v.get("gateway", ""),
                           v.get("dhcp_start", ""), v.get("dhcp_end", ""), v.get("dhcp_size", ""),
                           v.get("static_range", "") if v.get("subnet") else "", v.get("dns", "") if v.get("subnet") else "",
                           a["demand"].get(v["name"], "")])
    T["IP Assignments"] = [["Device", "Type", "VLAN", "VLAN ID", "IP address", "Mask", "Gateway", "Role", "Method"]]
    for r in a["ips"]:
        T["IP Assignments"].append([r["device"], r["type"], r["vlan"], r["vlan_id"], r["ip"], r["mask"], r["gateway"], r["role"], r["method"]])
    T["Switch Ports"] = [["Switch", "Port", "Status", "Mode", "Access / native VLAN", "Tagged VLANs", "Connected to",
                          "Remote port", "Patch port", "Service", "Port description", "PoE", "PoE W"]]
    for r in a["rows"]:
        T["Switch Ports"].append([r["switch"], r["port"], r["status"], r["mode"], r["access_or_native_vlan"], r["tagged_vlans"],
                                  r["connected_to"], r["connected_port"], r["patch_port"], r["service"], r["description"],
                                  r["poe"], r["poe_w"] or ""])
    T["Interconnects"] = [["From", "From port", "To", "To port", "Media / speed", "Mode", "Native VLAN", "Tagged VLANs", "LAG", "Service"]]
    for r in a["inter"]:
        T["Interconnects"].append([r["from"], r["from_port"], r["to"], r["to_port"], r["media_speed"], r["mode"],
                                   r["native_vlan"], r["tagged_vlans"], r["lag"], r["service"]])
    T["Patch Panels"] = [["Patch port", "Point", "Serves", "Switch", "Switch port", "VLAN"]]
    for r in a["patch"]:
        T["Patch Panels"].append([r["patch_port"], r["point"], r["serves"], r["switch"], r["switch_port"], r["vlan"]])
    names, m, internet = netlib.policy_matrix(a["vlans"])
    T["Firewall Policy"] = [["From \\ To"] + names + ["INTERNET"]]
    for x in names:
        T["Firewall Policy"].append([x] + [m[(x, y)] for y in names] + [internet[x]])
    T["Firewall Policy"] += [[], ["allow = permitted (restrict to needed services where practical)"],
                             ["limited = named hosts / ports only (e.g. IT admin hosts to MGMT, NVR to cameras)"],
                             ["deny = blocked; GUEST-WIFI is internet-only with client isolation"]]
    T["Port Map"] = [list(a["portmap"][0].keys())] + [list(r.values()) for r in a["portmap"]] if a["portmap"] else [["point"]]
    T["BOM"] = [["Item", "Model / spec", "Qty"]] + calc.bom_rows(a)
    T["Warnings"] = [["Warning"]] + [[w] for w in a["warnings"]] + ([["None"]] if not a["warnings"] else [])
    return T


def write_csv(T, out):
    d = os.path.join(out, "netdoc"); os.makedirs(d, exist_ok=True)
    for name, rows in T.items():
        with open(os.path.join(d, name.lower().replace(" ", "-") + ".csv"), "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
    return d


def write_xlsx(T, vlans, path):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        return None
    wb = Workbook(); wb.remove(wb.active)
    head_fill = PatternFill("solid", fgColor="1F2328")
    tint = {}
    for v in vlans:
        c = netlib.vlan_color(v["name"], vlans).lstrip("#")
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
        tint[v["name"]] = "%02X%02X%02X" % tuple(int(x + (255 - x) * 0.82) for x in (r, g, b))
    pol = {"allow": "D1FAE5", "limited": "FEF3C7", "deny": "FEE2E2"}
    for name, rows in T.items():
        ws = wb.create_sheet(name[:31])
        for r in rows:
            ws.append(r)
        if not rows:
            continue
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = head_fill
            c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "B2" if name in ("Switch Ports", "Firewall Policy") else "A2"
        if name not in ("Summary", "Firewall Policy", "Warnings"):
            ws.auto_filter.ref = ws.dimensions
        for row in ws.iter_rows(min_row=2):
            for c in row:
                val = str(c.value) if c.value is not None else ""
                first = val.split(",")[0]
                if first in tint:
                    c.fill = PatternFill("solid", fgColor=tint[first])
                if name == "Firewall Policy" and val in pol:
                    c.fill = PatternFill("solid", fgColor=pol[val]); c.alignment = Alignment(horizontal="center")
                if name == "Switch Ports" and c.column == 3 and val.startswith("spare"):
                    for cc in row:
                        cc.font = Font(color="6B7280")
        for i, col in enumerate(ws.columns, 1):
            width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(i)].width = min(60, max(9, width + 2))
    wb.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--out", default="out")
    a = ap.parse_args()
    res = calc.analyse(netlib.load(a.plan))
    T = tables(res)
    d = write_csv(T, a.out)
    x = write_xlsx(T, res["vlans"], os.path.join(a.out, "network-docs.xlsx"))
    print(f"CSV tables: {d}")
    print(f"Workbook: {x}" if x else "Workbook skipped (pip install openpyxl to get network-docs.xlsx)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
