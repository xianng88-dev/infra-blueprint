# Logical network: VLANs, IP plan, ports, policy

`scripts/netlib.py` applies everything here automatically. Read this file to explain the choices to the person, or to change them for a site.

## Contents
1. Default VLAN standard
2. Addressing rules
3. Inside each subnet (gateway, statics, DHCP)
4. Sizing check
5. Switch port rules
6. Interconnects and trunks
7. Inter-VLAN policy
8. Changing the defaults

## 1. Default VLAN standard

| VLAN | Name | Prefix | DHCP | What goes in it |
|---|---|---|---|---|
| 10 | MGMT | /24 | no (static) | Load balancers, firewall management, core and edge switches, AP management, UPS/PDU network cards |
| 20 | SVR | /24 | no (static) | Physical servers, virtual servers, hypervisor management, NAS |
| 30 | SECURITY | /24 | yes | CCTV cameras, CCTV NAS / NVR, door access controllers and readers |
| 40 | STAFF-LAN | /23 | yes | Staff PCs on wired LAN, printers (reservations), meeting-room displays |
| 50 | STAFF-WIFI | /23 | yes | Staff laptops and mobiles on Wi-Fi (802.1X / WPA3-Enterprise) |
| 60 | GUEST-WIFI | /23 | yes | External guests. Internet only, totally isolated from every internal VLAN, client isolation on |
| 999 | UNUSED | — | — | Not routed. Unused switch ports are shut down in it, and it is the native VLAN on trunks so that no traffic travels untagged by accident |

Optional VLANs, added only when the site needs them (define them in `network.vlans`): VOICE (IP phones), PRINT (if printers must be separated from staff), IOT (building systems, displays).

## 2. Addressing rules

- **Private 10.x.x.x only.** Never 192.168.x.x: it clashes with home routers and makes VPN routing ambiguous.
- **One /16 per site:** `10.<site>.0.0/16`. Set `network.site_octet` (for example site A = 1, site B = 2, …). Each site then summarises to a single route over SD-WAN or VPN.
- **Third octet = VLAN ID** where it fits: VLAN 40 → `10.<site>.40.0/23`. This is why the default VLAN IDs are even: a /23 must start on an even third octet. If an ID can't be used that way (odd ID with a /23, overlap, or ID > 255), the planner takes the next free aligned block and says so.
- Leave gaps between VLAN IDs (10, 20, 30…) so related VLANs can be added later next to their group.

## 3. Inside each subnet

| Range | Use |
|---|---|
| `.1` | Gateway: the firewall sub-interface or switch SVI for that VLAN. Use `.254` if `.1` can't be used (set `network.gateway: "high"`, or `gateway` on one VLAN). In a /23 that is the `.254` of the second /24, so it stays clear of the DHCP pool. |
| `.2 – .99` | Static addresses and DHCP reservations, in fixed blocks per device type (below) |
| `.100 – .250` | DHCP pool. In a /23 the pool runs from `.100` of the first /24 to `.250` of the second, so 10.x.40.100 – 10.x.41.250 holds 407 leases |
| `.251 – .253` | Spare |
| `.254` | Reserved (alternate gateway, or VRRP/HA virtual IP) |

A VLAN smaller than /24 keeps the same order, scaled to its size: gateway, about 40% static, then DHCP. A /26 gets statics `.2 – .24` and DHCP `.25 – .58`.

Static blocks (last octet of the first /24):

| VLAN | Block | Devices |
|---|---|---|
| MGMT | .2–.9 | Firewall management, load balancers, routers |
| MGMT | .10–.19 | Core switches |
| MGMT | .20–.49 | Edge / PoE switches |
| MGMT | .50–.89 | Wi-Fi APs |
| MGMT | .90–.99 | UPS, PDU, other |
| SVR | .10–.49 | Servers and hypervisors |
| SVR | .50–.69 | NAS |
| SECURITY | .10–.19 | NVR / CCTV NAS |
| SECURITY | .20–.29 | Door access controllers |
| SECURITY | .30–.89 | Cameras (static or reservation) |
| STAFF-LAN | .20–.49 | Printers (reservations) |

DNS defaults to the gateway (the firewall's DNS proxy). Change it to the company's DNS servers if they have them.

## 4. Sizing check

The default prefix sizes stay as set. The planner then estimates demand and **warns** if a pool is too small:

- STAFF-LAN = wired data points + printers
- STAFF-WIFI = headcount × 2.5 devices (`network.wifi_devices_per_user`)
- GUEST-WIFI = `network.guest_capacity` (default 50)
- All of it × (1 + growth); growth defaults to 30% (`network.growth`)

If demand is larger than the DHCP pool (407 for a /23, 151 for a /24), widen that VLAN (set its `prefix`, for example 22) and re-run. A /22 still keeps the third octet = VLAN ID if the ID is a multiple of 4.

## 5. Switch port rules

- **Port order on each access switch:** staff data points first, then printers and displays, then APs, then cameras and door access, then rack devices. Uplinks use the last ports (the last 4 on a switch with more than 24 ports, otherwise the last 2), normally the SFP+ ports.
- **PoE devices** (APs, cameras, door readers) only go on PoE switches. Rack devices go on non-PoE switches first, then the core.
- **Access ports:** one VLAN untagged.
- **AP ports:** trunk, MGMT untagged (native) so the AP can be managed out of the box, and STAFF-WIFI and GUEST-WIFI tagged for the SSIDs.
- **Hypervisor ports** (`"trunk": true` on the equipment): trunk, native UNUSED, MGMT and SVR tagged.
- **Unused ports:** administratively shut down in VLAN 999, with port security or 802.1X where the switch supports it.
- **Port description:** `<point ID> <what it serves>`, for example `D-014 WS12` or `AP-03 Meeting Room`. It matches the faceplate label and the patch panel.

## 6. Interconnects and trunks

- **ISP → load balancer / firewall:** routed WAN link, not a trunk.
- **Load balancer → firewall:** routed link (WAN side of the firewall).
- **Firewall → core or first switch:** 802.1Q trunk carrying every routed VLAN, with native VLAN 999. The firewall holds one sub-interface per VLAN; that interface is the `.1` gateway.
- **Switch ↔ switch:** trunk carrying every routed VLAN, native VLAN 999. Use two links in a LAG (`"lag": "LAG1"`) where you want resilience.
- Write explicit ports in `network.links` (`from_port`, `to_port`) when they are known. Otherwise the planner assigns the next free uplink port and the documentation shows which one.

## 7. Inter-VLAN policy (default, enforced on the firewall)

| From \ To | MGMT | SVR | SECURITY | STAFF-LAN | STAFF-WIFI | GUEST-WIFI | Internet |
|---|---|---|---|---|---|---|---|
| MGMT | — | limited | limited | limited | limited | deny | limited |
| SVR | deny | — | limited | deny | deny | deny | limited |
| SECURITY | deny | limited | — | deny | deny | deny | limited |
| STAFF-LAN | deny | allow | limited | — | deny | deny | allow |
| STAFF-WIFI | deny | allow | deny | deny | — | deny | allow |
| GUEST-WIFI | deny | deny | deny | deny | deny | — | allow |

- **limited** = named hosts or ports only: IT admin hosts or a jump host into MGMT, the NVR to its cameras, a CCTV viewing workstation, update servers for devices.
- **allow** still means "only the services needed", for example file, print, application and directory ports to SVR.
- Management interfaces are never reachable from the internet. Firewall administration is restricted to named source IPs or VPN.
- GUEST-WIFI has a captive portal or PSK rotation, client isolation on the AP, and a bandwidth cap.

## 8. Changing the defaults

Everything can be overridden in `plan.json → network`:

```jsonc
"network": {
  "site_octet": 99,                 // 10.99.0.0/16
  "gateway": "low",                 // "low" = .1, "high" = .254
  "growth": 0.3, "wifi_devices_per_user": 2.5, "guest_capacity": 50,
  "vlans": [
    { "name": "STAFF-WIFI", "prefix": 22 },                       // change one default
    { "id": 70, "name": "VOICE", "purpose": "IP phones", "prefix": 24 }  // add one
  ],
  "use_default_vlans": true         // false = use only the VLANs listed
}
```

If the company already has an addressing standard, put it here and the planner follows it, warning only about overlaps, misalignment or undersized pools.
