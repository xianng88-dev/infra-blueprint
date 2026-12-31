"""Shared network logic for the planner: VLAN/IP plan, static IP assignment, switch ports,
interconnects and patch panels. Standard library only; imported by calc.py, netdoc.py and
render_svg.py so that every output agrees.

Default standard (override any of it in plan.json -> network):
  VLANs     MGMT 10, SVR 20, SECURITY 30, STAFF-LAN 40, STAFF-WIFI 50, GUEST-WIFI 60,
            plus UNUSED 999 (not routed) for parked ports and trunk native VLAN
  Size      /24, except STAFF-LAN, STAFF-WIFI, GUEST-WIFI at /23
  Address   10.<site>.<vlan id>.0/<prefix>   (third octet = VLAN ID when it fits, else next free block)
  Gateway   .1 (or .254, the last usable address of the block, when .1 is not available: "gateway": "high")
  DHCP      starts at .100 (per VLAN, where DHCP is enabled), ends .250 of the last /24 in the block
  Statics   .2-.99 in fixed blocks per device type (see STATIC_BLOCKS)
  Smaller   a VLAN smaller than /24 keeps the same split (about 40% static, then DHCP), scaled to its size
"""
import ipaddress, json
from collections import OrderedDict, defaultdict

DEFAULT_VLANS = [
    # id, name, purpose, prefix, dhcp, routed
    (10, "MGMT", "Management: firewall, load balancers, core and edge switches, APs, UPS", 24, False, True),
    (20, "SVR", "Servers: physical and virtual servers, NAS", 24, False, True),
    (30, "SECURITY", "Security: CCTV, CCTV NAS/NVR, door access", 24, True, True),
    (40, "STAFF-LAN", "Staff PCs on wired LAN", 23, True, True),
    (50, "STAFF-WIFI", "Staff PCs and mobiles on Wi-Fi", 23, True, True),
    (60, "GUEST-WIFI", "Guest Wi-Fi: internet only, isolated from all internal VLANs", 23, True, True),
    (999, "UNUSED", "Parking VLAN for unused ports and trunk native VLAN; not routed", None, False, False),
]

# Which VLAN each kind of thing belongs to (by VLAN name). Override per item with "vlan".
ROLE_VLAN = {
    "data": "STAFF-LAN", "printer": "STAFF-LAN", "tv": "STAFF-LAN", "phone": "STAFF-LAN",
    "camera": "SECURITY", "access": "SECURITY", "nvr": "SECURITY", "cctv_nas": "SECURITY", "access_controller": "SECURITY",
    "server": "SVR", "nas": "SVR", "hypervisor": "SVR",
    "firewall": "MGMT", "router": "MGMT", "load_balancer": "MGMT", "core_switch": "MGMT", "edge_switch": "MGMT",
    "poe_switch": "MGMT", "ap": "MGMT", "ups": "MGMT", "pdu": "MGMT", "isp": None, "patch_panel": None,
}
AP_TAGGED = ["STAFF-WIFI", "GUEST-WIFI"]

# Static IP blocks inside each VLAN (last-octet offsets from the start of the block).
STATIC_BLOCKS = {
    "MGMT": [(("firewall", "router", "load_balancer"), 2, 9), (("core_switch",), 10, 19),
             (("edge_switch", "poe_switch"), 20, 49), (("ap",), 50, 89), (("ups", "pdu", "other"), 90, 99)],
    "SVR": [(("server", "hypervisor"), 10, 49), (("nas",), 50, 69), (("other",), 70, 99)],
    "SECURITY": [(("nvr", "cctv_nas"), 10, 19), (("access_controller", "access"), 20, 29), (("camera",), 30, 89), (("other",), 90, 99)],
    "STAFF-LAN": [(("printer",), 20, 49), (("tv", "other"), 50, 99)],
}
SWITCH_TYPES = ("core_switch", "edge_switch", "poe_switch")


def _net_cfg(plan):
    return plan.setdefault("network", {})


def site_octet(plan):
    n = _net_cfg(plan)
    so = n.get("site_octet")
    if so is None:
        so = 1
    return int(so)


def headcount(plan):
    p = plan.get("project", {})
    if p.get("headcount"):
        return int(p["headcount"])
    return sum(int(r.get("seats", 0)) for r in plan.get("rooms", []) if r.get("type") in ("open", "office")) or \
        sum(1 for f in plan.get("furniture", []) if f.get("type") == "desk")


# ------------------------------------------------------------------ VLAN / IP plan
def plan_vlans(plan, warnings=None):
    """Return an ordered list of VLAN dicts with subnet, gateway, DHCP range, static ranges."""
    warnings = warnings if warnings is not None else []
    n = _net_cfg(plan)
    so = site_octet(plan)
    if not (0 <= so <= 255):
        warnings.append(f"site_octet {so} is outside 0-255"); so = so % 256
    base = ipaddress.ip_network(f"10.{so}.0.0/16")
    given = {v["name"]: v for v in n.get("vlans", [])}
    defs = []
    seen = set()
    use_defaults = n.get("use_default_vlans", True)
    if use_defaults:
        for vid, name, purpose, prefix, dhcp, routed in DEFAULT_VLANS:
            g = given.get(name, {})
            defs.append({"id": g.get("id", vid), "name": name, "purpose": g.get("purpose", purpose),
                         "prefix": g.get("prefix", prefix), "dhcp": g.get("dhcp", dhcp), "routed": g.get("routed", routed),
                         "subnet": g.get("subnet"), "gateway": g.get("gateway"), "dhcp_start": g.get("dhcp_start"),
                         "dhcp_end": g.get("dhcp_end"), "dns": g.get("dns")})
            seen.add(name)
    for name, g in given.items():  # extra VLANs (VOICE, PRINT, IOT ...)
        if name in seen:
            continue
        defs.append({"id": g["id"], "name": name, "purpose": g.get("purpose", ""), "prefix": g.get("prefix", 24),
                     "dhcp": g.get("dhcp", True), "routed": g.get("routed", True), "subnet": g.get("subnet"),
                     "gateway": g.get("gateway"), "dhcp_start": g.get("dhcp_start"), "dhcp_end": g.get("dhcp_end"),
                     "dns": g.get("dns")})
    ids = [d["id"] for d in defs]
    for i in set(x for x in ids if ids.count(x) > 1):
        warnings.append(f"VLAN ID {i} is used more than once")

    gw_mode = n.get("gateway", "low")  # "low" -> .1, "high" -> last usable of the block (.254)
    used = []
    for d in sorted(defs, key=lambda x: x["id"]):
        if not d["routed"] or d["prefix"] is None:
            d.update(subnet="", gateway="", dhcp_start="", dhcp_end="", hosts=0)
            continue
        if d["subnet"]:
            net = ipaddress.ip_network(d["subnet"], strict=False)
        else:
            net = None
            want = d["id"] if d["id"] <= 255 else None
            if want is not None:
                cand = ipaddress.ip_network(f"10.{so}.{want}.0/{d['prefix']}", strict=False)
                if str(cand.network_address) == f"10.{so}.{want}.0" and not any(cand.overlaps(u) for u in used):
                    net = cand
                else:
                    warnings.append(f'VLAN {d["id"]} {d["name"]}: 10.{so}.{want}.0/{d["prefix"]} is not aligned or overlaps; '
                                    f'using the next free block (use an even VLAN ID for a /23 to keep third octet = VLAN ID)')
            if net is None:
                for cand in base.subnets(new_prefix=d["prefix"]):
                    if not any(cand.overlaps(u) for u in used) and int(str(cand.network_address).split(".")[2]) >= 2:
                        net = cand; break
        if net is None:
            warnings.append(f'No free space in {base} for VLAN {d["name"]}'); continue
        if not net.subnet_of(base):
            warnings.append(f'VLAN {d["name"]} subnet {net} is outside the site range {base}')
        used.append(net)
        first = int(net.network_address)
        last = int(net.broadcast_address)
        static_end = 99 if net.prefixlen <= 24 else net.num_addresses * 99 // 256
        dhcp_first = 100 if net.prefixlen <= 24 else static_end + 1
        per_gw = d["gateway"] or (str(ipaddress.ip_address(last - 1)) if gw_mode == "high" else str(ipaddress.ip_address(first + 1)))
        d["subnet"], d["gateway"], d["hosts"] = str(net), per_gw, net.num_addresses - 2
        d["mask"] = str(net.netmask)
        if d["dhcp"]:
            d["dhcp_start"] = d["dhcp_start"] or str(ipaddress.ip_address(first + dhcp_first))
            d["dhcp_end"] = d["dhcp_end"] or str(ipaddress.ip_address(last - 5))
            d["dhcp_size"] = int(ipaddress.ip_address(d["dhcp_end"])) - int(ipaddress.ip_address(d["dhcp_start"])) + 1
        else:
            d["dhcp_start"] = d["dhcp_end"] = ""; d["dhcp_size"] = 0
        d["static_range"] = f'{ipaddress.ip_address(first + 2)} – {ipaddress.ip_address(first + static_end)}'
        d["static_end"] = static_end
        d["dns"] = d["dns"] or d["gateway"]
    return sorted(defs, key=lambda x: x["id"])


def vlan_by_name(vlans):
    return {v["name"]: v for v in vlans}


def demand(plan):
    """Estimated addresses needed per VLAN, with growth, so the plan can warn when a pool is too small."""
    it = plan.get("it", {})
    n = _net_cfg(plan)
    growth = float(n.get("growth", 0.3))
    wifi_per_user = float(n.get("wifi_devices_per_user", 2.5))
    guests = int(n.get("guest_capacity", 50))
    hc = headcount(plan)
    d = defaultdict(float)
    for e in endpoints(plan) + rack_devices(plan):
        d[e["vlan"]] += 1
    for e in it.get("equipment", []):
        if e.get("type") in SWITCH_TYPES + ("load_balancer",):
            d["MGMT"] += 1
    d["STAFF-WIFI"] += hc * wifi_per_user
    d["GUEST-WIFI"] += guests
    return {k: int(round(v * (1 + growth))) for k, v in d.items()}


# ------------------------------------------------------------------ endpoints
def endpoints(plan):
    """Things that take a horizontal cable run to a switch port (via the patch panel)."""
    it = plan.get("it", {})
    out = []
    for p in it.get("points", []):
        if p.get("type") in ("data", "combo"):
            q = int(p.get("qty", 1))
            dev = p.get("device", "data")
            for k in range(q):
                pid = p["id"] if q == 1 else f'{p["id"]}{chr(97 + k)}'
                out.append({"id": pid, "kind": dev if dev in ROLE_VLAN else "data", "at": p["at"],
                            "vlan": p.get("vlan") or ROLE_VLAN.get(dev, "STAFF-LAN"), "poe_w": float(p.get("poe_w", 0)),
                            "serves": p.get("serves", ""), "horizontal": True})
    for kind, key, w, label in (("ap", "aps", 25.5, "Wi-Fi AP"), ("camera", "cameras", 12.95, "CCTV camera"),
                                ("access", "access", 12.95, "Door access")):
        for d in it.get(key, []):
            out.append({"id": d["id"], "kind": kind, "at": d["at"], "vlan": d.get("vlan") or ROLE_VLAN[kind],
                        "poe_w": float(d.get("poe_w", w)), "serves": d.get("serves", label), "horizontal": True})
    return out


def rack_devices(plan):
    """Rack equipment that needs an access port on a switch (not switches/firewall/ISP)."""
    out = []
    for e in plan.get("it", {}).get("equipment", []):
        t = e.get("type")
        if t in ("nvr", "cctv_nas", "server", "nas", "hypervisor", "ups", "pdu", "access_controller", "other") and e.get("network", True):
            out.append({"id": e["id"], "kind": t, "at": None, "vlan": e.get("vlan") or ROLE_VLAN.get(t, "MGMT"),
                        "poe_w": 0.0, "serves": e.get("model", ""), "horizontal": False, "trunk": e.get("trunk", False)})
    return out


# ------------------------------------------------------------------ static IPs
def assign_ips(plan, vlans, warnings=None):
    warnings = warnings if warnings is not None else []
    vb = vlan_by_name(vlans)
    it = plan.get("it", {})
    rows = []
    cursor = defaultdict(dict)

    def take(vname, kind, dev_id, role):
        v = vb.get(vname)
        if not v or not v.get("subnet"):
            return
        net = ipaddress.ip_network(v["subnet"])
        blocks = STATIC_BLOCKS.get(vname, [(("other",), 2, 99)])
        blk = next((b for b in blocks if kind in b[0]), None) or next((b for b in blocks if "other" in b[0]), None) or (("other",), 2, 99)
        key = blk[0]
        cur = cursor[vname].get(key, blk[1])
        if cur > blk[2]:
            warnings.append(f"{vname}: static block for {'/'.join(key)} is full (.{blk[1]}–.{blk[2]}); {dev_id} not assigned")
            return
        if cur > v["static_end"]:
            warnings.append(f'{vname}: {v["subnet"]} is too small for the default static blocks; {dev_id} not assigned (use a /24)')
            return
        cursor[vname][key] = cur + 1
        ip = str(ipaddress.ip_address(int(net.network_address) + cur))
        rows.append({"device": dev_id, "type": kind, "vlan": vname, "vlan_id": v["id"], "ip": ip,
                     "mask": v["mask"], "gateway": v["gateway"], "role": role, "method": "static"})

    # gateways: one row per routed VLAN, on the firewall (or router)
    gw_dev = next((e["id"] for e in it.get("equipment", []) if e.get("type") in ("firewall", "router")), "FIREWALL")
    for v in vlans:
        if v.get("subnet"):
            rows.append({"device": gw_dev, "type": "gateway", "vlan": v["name"], "vlan_id": v["id"], "ip": v["gateway"],
                         "mask": v["mask"], "gateway": "", "role": f'VLAN {v["id"]} gateway (sub-interface / SVI)', "method": "static"})
    for e in it.get("equipment", []):
        t = e.get("type")
        if t in ("isp", "patch_panel"):
            continue
        vname = e.get("vlan") or ROLE_VLAN.get(t, "MGMT")
        if t in ("firewall", "router"):
            continue  # already listed as gateway on every VLAN
        take(vname, t, e["id"], "management" if vname == "MGMT" else "service")
    for a in it.get("aps", []):
        take("MGMT", "ap", a["id"], "AP management (static or DHCP reservation)")
    for c in it.get("cameras", []):
        take("SECURITY", "camera", c["id"], "camera (static or DHCP reservation)")
    for p in it.get("points", []):
        if p.get("device") in ("printer", "tv"):
            take(p.get("vlan") or ROLE_VLAN[p["device"]], p["device"], p["id"] + " " + p.get("serves", ""), "DHCP reservation")
    return rows


# ------------------------------------------------------------------ switch ports
def _uplink_n(s):
    ports = int(s.get("ports", 0))
    return int(s.get("uplink_ports", 4 if ports > 24 else 2))


def assign_ports(plan, vlans, warnings=None):
    """Return (port_rows, interconnects, patch_rows). Deterministic: sorted by type, then id."""
    warnings = warnings if warnings is not None else []
    it = plan.get("it", {})
    eq = it.get("equipment", [])
    vnames = {v["name"] for v in vlans}
    routed = [v["name"] for v in vlans if v.get("subnet")]
    by_id = {e["id"]: e for e in eq}
    switches = [e for e in eq if e.get("type") in SWITCH_TYPES]
    access = [s for s in switches if s.get("type") != "core_switch"] or switches
    poe_sw = [s for s in access if s.get("type") == "poe_switch" or float(s.get("poe_budget_w", 0)) > 0]

    # free access ports per switch
    free = OrderedDict()
    for s in switches:
        ports = int(s.get("ports", 0))
        free[s["id"]] = list(range(1, ports - _uplink_n(s) + 1)) if s in access else []
    uplink_free = {}
    for s in switches:
        n_ = int(s.get("ports", 0))
        if s in access:
            uplink_free[s["id"]] = list(range(n_ - _uplink_n(s) + 1, n_ + 1))
        else:  # core / aggregation: every port is available for interconnects and rack servers
            uplink_free[s["id"]] = list(range(1, n_ + 1))
    core = [s for s in switches if s not in access]
    if switches and not access:
        pass

    rows = []
    order = {"data": 0, "printer": 1, "tv": 2, "phone": 3, "ap": 4, "camera": 5, "access": 6}
    eps = sorted(endpoints(plan), key=lambda e: (order.get(e["kind"], 7), e["id"]))
    rds = sorted(rack_devices(plan), key=lambda e: e["id"])

    # patch panels for horizontal runs
    panels = [e for e in eq if e.get("type") == "patch_panel"]
    pp_slots = [(p["id"], i) for p in panels for i in range(1, int(p.get("ports", 24)) + 1)]
    patch_rows = []

    def place(e, candidates):
        for s in candidates:
            if free[s["id"]]:
                return s["id"], free[s["id"]].pop(0)
        return None, None

    for i, e in enumerate(eps + rds):
        if e["vlan"] not in vnames:
            warnings.append(f'{e["id"]}: VLAN "{e["vlan"]}" is not in the VLAN plan')
        if e["poe_w"] > 0 and poe_sw:
            cands = poe_sw
        elif not e["horizontal"]:  # rack devices: prefer non-PoE switches to keep PoE ports for endpoints
            cands = [s for s in access if s not in poe_sw] + [s for s in access if s in poe_sw]
            if not any(free[s["id"]] for s in cands) and core:
                # fall back to the core switch for servers / NAS
                for c in core:
                    if uplink_free[c["id"]]:
                        free[c["id"]].append(uplink_free[c["id"]].pop())
                cands = core
        else:
            cands = access
        if e["poe_w"] > 0 and not poe_sw:
            warnings.append(f'{e["id"]} needs PoE but no switch has PoE')
        sw, port = place(e, cands)
        if sw is None:
            sw, port = place(e, access)
        if sw is None:
            warnings.append(f'{e["id"]}: no free switch port'); sw, port = "UNASSIGNED", ""
        pp = ""
        if e["horizontal"]:
            if pp_slots:
                pid, pn = pp_slots.pop(0); pp = f"{pid}-{pn:02d}"
                patch_rows.append({"patch_port": pp, "point": e["id"], "serves": e["serves"], "switch": sw, "switch_port": port,
                                   "vlan": e["vlan"]})
            else:
                warnings.append(f'{e["id"]}: no free patch panel port')
        if e["kind"] == "ap":
            mode, native, tagged = "trunk", "MGMT", ",".join(v for v in AP_TAGGED if v in vnames)
            service = "Wi-Fi AP (trunk)"
        elif e.get("trunk"):
            mode, native, tagged = "trunk", "UNUSED", ",".join(v for v in routed if v in ("SVR", "MGMT"))
            service = "Hypervisor trunk"
        else:
            mode, native, tagged = "access", e["vlan"], ""
            service = {"data": "Staff wired PC", "printer": "Printer / MFP", "tv": "Display / TV", "phone": "IP phone",
                       "camera": "CCTV camera", "access": "Door access", "nvr": "NVR / CCTV recorder", "cctv_nas": "CCTV NAS",
                       "server": "Server", "nas": "NAS", "ups": "UPS network card", "pdu": "Rack PDU"}.get(e["kind"], e["kind"])
        rows.append({"switch": sw, "port": port, "status": "used", "mode": mode, "access_or_native_vlan": native,
                     "tagged_vlans": tagged, "connected_to": e["id"], "connected_port": "eth0" if e["horizontal"] else "mgmt/LAN",
                     "patch_port": pp, "service": service, "description": f'{e["id"]} {e["serves"]}'.strip()[:60],
                     "poe": "Y" if e["poe_w"] > 0 else "N", "poe_w": e["poe_w"]})

    # interconnects: explicit links first, then equipment.uplink
    links = []
    seen = set()
    for l in plan.get("network", {}).get("links", []):
        links.append(dict(l)); seen.add(frozenset((l["from"], l["to"])))
    for e in eq:
        if e.get("uplink") and frozenset((e["uplink"], e["id"])) not in seen and e.get("type") not in ("patch_panel",):
            if e.get("type") in ("nvr", "server", "nas", "ups", "pdu", "cctv_nas", "hypervisor"):
                continue  # access-port devices are already in the port table
            links.append({"from": e["uplink"], "to": e["id"], "type": e.get("uplink_type", "")}); seen.add(frozenset((e["uplink"], e["id"])))
    port_ctr = defaultdict(int)
    inter = []

    def dev_port(dev, given, side):
        """side: 'wan' (towards the internet) or 'lan' (towards the inside)."""
        if given:
            return str(given)
        d = by_id.get(dev, {})
        t = d.get("type")
        if t in SWITCH_TYPES:
            if uplink_free.get(dev):
                return uplink_free[dev].pop(0)
            if free.get(dev):
                return free[dev].pop(0)
            warnings.append(f"{dev}: no free uplink port"); return "?"
        if t == "isp":
            return "LAN1"
        port_ctr[(dev, side)] += 1
        return f"{side}{port_ctr[(dev, side)]}"

    rank = {"isp": 0, "load_balancer": 1, "router": 2, "firewall": 2, "core_switch": 3, "poe_switch": 4, "edge_switch": 4}
    for l in links:
        a, b = l["from"], l["to"]
        ta, tb = by_id.get(a, {}).get("type"), by_id.get(b, {}).get("type")
        # the end closer to the internet uses its LAN side; the other end its WAN side (for non-switches)
        a_up = rank.get(ta, 5) <= rank.get(tb, 5)
        pa = dev_port(a, l.get("from_port"), "lan" if a_up else "wan")
        pb = dev_port(b, l.get("to_port"), "wan" if a_up else "lan")
        if "isp" in (ta, tb):
            mode, native, tagged, svc = "routed", "", "", "WAN / internet uplink"
        elif "load_balancer" in (ta, tb):
            mode, native, tagged, svc = "routed", "", "", "Load balancer ↔ firewall (WAN side)"
        elif ta in ("firewall", "router") or tb in ("firewall", "router"):
            mode, native, tagged, svc = "trunk", "UNUSED", ",".join(routed), "Firewall ↔ switch trunk (all routed VLANs)"
        else:
            mode, native, tagged, svc = "trunk", "UNUSED", ",".join(routed), "Switch ↔ switch trunk"
        inter.append({"from": a, "from_port": pa, "to": b, "to_port": pb, "media_speed": l.get("type", ""), "mode": mode,
                      "native_vlan": native, "tagged_vlans": tagged, "lag": l.get("lag", ""), "service": svc})
        for dev, port, other, oport in ((a, pa, b, pb), (b, pb, a, pa)):
            if by_id.get(dev, {}).get("type") in SWITCH_TYPES:
                rows.append({"switch": dev, "port": port, "status": "uplink", "mode": mode, "access_or_native_vlan": native,
                             "tagged_vlans": tagged, "connected_to": other, "connected_port": oport, "patch_port": "",
                             "service": svc, "description": f"Uplink to {other} {oport}", "poe": "N", "poe_w": 0})
    # spare ports
    for s in switches:
        for p in free.get(s["id"], []) + uplink_free.get(s["id"], []):
            rows.append({"switch": s["id"], "port": p, "status": "spare (shut down)", "mode": "access",
                         "access_or_native_vlan": "UNUSED", "tagged_vlans": "", "connected_to": "", "connected_port": "",
                         "patch_port": "", "service": "", "description": "SPARE", "poe": "N", "poe_w": 0})
    def pkey(r):
        try:
            return (r["switch"], int(r["port"]))
        except (TypeError, ValueError):
            return (r["switch"], 9999)
    rows.sort(key=pkey)
    # remaining patch panel ports
    for pid, pn in pp_slots:
        patch_rows.append({"patch_port": f"{pid}-{pn:02d}", "point": "", "serves": "SPARE", "switch": "", "switch_port": "", "vlan": ""})
    return rows, inter, patch_rows


def policy_matrix(vlans):
    """Default inter-VLAN policy (enforced on the firewall). Values: allow / limited / deny."""
    names = [v["name"] for v in vlans if v.get("subnet")]
    rules = {
        ("MGMT", "*"): "limited",          # admin hosts only
        ("STAFF-LAN", "SVR"): "allow", ("STAFF-WIFI", "SVR"): "allow",
        ("STAFF-LAN", "STAFF-WIFI"): "deny", ("STAFF-WIFI", "STAFF-LAN"): "deny",
        ("SVR", "SECURITY"): "limited", ("SECURITY", "SVR"): "limited",
        ("STAFF-LAN", "SECURITY"): "limited",  # e.g. CCTV viewing client, if needed
    }
    m = OrderedDict()
    for a in names:
        for b in names:
            if a == b:
                m[(a, b)] = "—"; continue
            if a == "GUEST-WIFI" or b == "GUEST-WIFI":
                m[(a, b)] = "deny"; continue
            m[(a, b)] = rules.get((a, b), rules.get((a, "*"), "deny"))
    internet = {n: ("allow" if n in ("STAFF-LAN", "STAFF-WIFI", "GUEST-WIFI") else "limited") for n in names}
    return names, m, internet


VLAN_COLORS = {"MGMT": "#1E3A8A", "SVR": "#6D28D9", "SECURITY": "#B45309", "STAFF-LAN": "#2F6FDE",
               "STAFF-WIFI": "#0F766E", "GUEST-WIFI": "#BE185D", "UNUSED": "#9CA3AF"}
EXTRA_COLORS = ["#4D7C0F", "#0E7490", "#A16207", "#7C2D12", "#3730A3"]


def vlan_color(name, vlans=None):
    if name in VLAN_COLORS:
        return VLAN_COLORS[name]
    names = [v["name"] for v in (vlans or []) if v["name"] not in VLAN_COLORS]
    return EXTRA_COLORS[names.index(name) % len(EXTRA_COLORS)] if name in names else "#6B7280"


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
