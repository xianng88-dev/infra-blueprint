#!/usr/bin/env python3
"""Consistency check: proves that the plan's VLANs, IPs and switch ports don't contradict each other.

Usage: python check.py plan.json

calc.py warns about design choices (too few spare ports, a small UPS). This script finds errors that
would break a real network. It exits with 1 if it finds any. Standard library only.
"""
import argparse, os, sys
from collections import Counter
from ipaddress import ip_address, ip_network

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calc  # noqa: E402
import netlib  # noqa: E402


def dupes(items):
    return sorted(str(k) for k, n in Counter(items).items() if n > 1)


def problems(plan):
    a = calc.analyse(plan)
    it = plan.get("it", {})
    out = []

    ids = [d["id"] for key in ("points", "aps", "cameras", "access", "racks", "equipment") for d in it.get(key, [])]
    out += [f"ID {i} is used more than once" for i in dupes(ids)]
    out += [f"VLAN ID {i} is used more than once" for i in dupes(v["id"] for v in a["vlans"])]

    # VLANs and pools
    routed = [v for v in a["vlans"] if v.get("subnet")]
    nets = {v["name"]: ip_network(v["subnet"]) for v in routed}
    pools = {}
    for i, v in enumerate(routed):
        name, net, gw = v["name"], nets[v["name"]], ip_address(v["gateway"])
        for w in routed[i + 1:]:
            if net.overlaps(nets[w["name"]]):
                out.append(f'{name} {net} and {w["name"]} {nets[w["name"]]} overlap')
        if gw not in net or gw in (net.network_address, net.broadcast_address):
            out.append(f"{name}: gateway {gw} is not a usable address in {net}")
        if v.get("dhcp_start"):
            lo, hi = ip_address(v["dhcp_start"]), ip_address(v["dhcp_end"])
            pools[name] = (lo, hi)
            if lo not in net or hi not in net or lo > hi or hi == net.broadcast_address:
                out.append(f"{name}: DHCP range {lo} - {hi} does not fit in {net}")
            if lo <= gw <= hi:
                out.append(f"{name}: gateway {gw} is inside the DHCP range {lo} - {hi}")

    # static addresses
    out += [f"IP address {ip} is assigned more than once" for ip in dupes(r["ip"] for r in a["ips"])]
    for r in a["ips"]:
        ip = ip_address(r["ip"])
        if ip not in nets[r["vlan"]]:
            out.append(f'{r["device"]}: {ip} is outside {r["vlan"]} {nets[r["vlan"]]}')
        elif r["type"] != "gateway" and r["vlan"] in pools and pools[r["vlan"]][0] <= ip <= pools[r["vlan"]][1]:
            out.append(f'{r["device"]}: static {ip} is inside the {r["vlan"]} DHCP range')

    # switch and patch ports
    size = {e["id"]: int(e.get("ports", 0)) for e in it.get("equipment", []) if e.get("type") in netlib.SWITCH_TYPES}
    known = {v["name"] for v in a["vlans"]}
    placed = [r for r in a["rows"] if r["switch"] != "UNASSIGNED"]
    out += [f"{p} is used by more than one device" for p in dupes(f'{r["switch"]} port {r["port"]}' for r in placed)]
    for r in a["rows"]:
        if r["switch"] == "UNASSIGNED":
            out.append(f'{r["connected_to"]}: no switch port assigned')
        elif not str(r["port"]).isdigit() or not 1 <= int(r["port"]) <= size.get(r["switch"], 0):
            out.append(f'{r["switch"]}: port {r["port"]} does not exist ({size.get(r["switch"], 0)} ports)')
        for v in [r["access_or_native_vlan"]] + r["tagged_vlans"].split(","):
            if v and v not in known:
                out.append(f'{r["switch"]} port {r["port"]}: VLAN {v} is not in the VLAN plan')
    out += [f"Patch port {p} is used more than once" for p in dupes(r["patch_port"] for r in a["patch"])]

    # guests must never reach the inside
    names, m, _ = netlib.policy_matrix(a["vlans"])
    out += [f"Policy {x} to {y} must be deny" for (x, y), val in m.items() if "GUEST-WIFI" in (x, y) and x != y and val != "deny"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    found = problems(netlib.load(ap.parse_args().plan))
    for p in found:
        print("ERROR:", p)
    print(f"{len(found)} error(s) found" if found else "OK: VLANs, IP addresses and switch ports are consistent")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
