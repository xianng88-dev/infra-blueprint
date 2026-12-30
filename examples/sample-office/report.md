# Sample Office – IT Infrastructure Plan

Site: Contoso Demo Office (fictitious) · Revision R0 · 2027-01-15

## Counts

| Item | Qty |
|---|---|
| Data outlets | 20 |
| Power outlets | 20 |
| Wi-Fi APs | 4 |
| CCTV cameras | 3 |
| Door access readers | 2 |
| Racks | 1 |
| Switches | 2 |
| Horizontal cable runs | 29 |
| VLANs (routed) | 6 |

## VLAN / IP plan

| VLAN | Name | Subnet | Gateway | DHCP | Est. need |
|---|---|---|---|---|---|
| 10 | MGMT | 10.99.10.0/24 | 10.99.10.1 | static only | 10 |
| 20 | SVR | 10.99.20.0/24 | 10.99.20.1 | static only | 1 |
| 30 | SECURITY | 10.99.30.0/24 | 10.99.30.1 | 10.99.30.100 – 10.99.30.250 (151) | 8 |
| 40 | STAFF-LAN | 10.99.40.0/23 | 10.99.40.1 | 10.99.40.100 – 10.99.41.250 (407) | 26 |
| 50 | STAFF-WIFI | 10.99.50.0/23 | 10.99.50.1 | 10.99.50.100 – 10.99.51.250 (407) | 52 |
| 60 | GUEST-WIFI | 10.99.60.0/23 | 10.99.60.1 | 10.99.60.100 – 10.99.61.250 (407) | 52 |
| 999 | UNUSED | — | — | not routed |  |

## Switch ports

- Needed: **32** (29 horizontal runs + 3 rack devices)
- With 20% spare: **39** · Usable access ports (after uplinks): **66**

## PoE

- Demand **166.8 W** · Budget **740 W** · Utilisation **23%** (target ≤ 80%)

## UPS

- Rack load incl. PoE **592 W** · Minimum UPS **900 VA** (PF 0.9, +25%) · Planned **2000 VA**

## Cabling

- Runs to RACK-01: **29** · Estimated total **736 m** · Longest **42.1 m** (limit 90 m)

## Power circuits (requirements for the electrician)

| Circuit | Purpose | Rating | Dedicated |
|---|---|---|---|
| C-SVR | Server room – UPS input | 20 A | Yes |
| C-AC | Server room A/C (duty + standby) | 20 A | Yes |
| C-WS1 | Workstations WS1–WS6 | 20 A | No |
| C-WS2 | Workstations WS7–WS12 | 20 A | No |

## Warnings

- None

## Notes

- Typical power assumed for: PP-A, PP-B (verify against datasheets).

## Assumptions

- Sample geometry – not a real building
- Ceiling height 2.7 m
- False ceiling throughout (tray above ceiling)

## Open questions

- Building riser location – confirm with landlord
- Glass or plasterboard for meeting room walls?
