# Sample Office – IT Infrastructure Plan

Site: Contoso Demo Office (fictitious) · Revision R1 · 2027-01-15

## Counts

| Item | Qty |
|---|---|
| Data outlets | 28 |
| Power outlets | 28 |
| Wi-Fi APs | 3 |
| CCTV cameras | 4 |
| Door access readers | 2 |
| Racks | 1 |
| Cooling units | 2 |
| Switches | 2 |
| Horizontal cable runs | 37 |
| VLANs (routed) | 6 |

## VLAN / IP plan

| VLAN | Name | Subnet | Gateway | DHCP | Est. need |
|---|---|---|---|---|---|
| 10 | MGMT | 10.99.10.0/24 | 10.99.10.1 | static only | 9 |
| 20 | SVR | 10.99.20.0/24 | 10.99.20.1 | static only | 1 |
| 30 | SECURITY | 10.99.30.0/24 | 10.99.30.1 | 10.99.30.100 – 10.99.30.250 (151) | 9 |
| 40 | STAFF-LAN | 10.99.40.0/23 | 10.99.40.1 | 10.99.40.100 – 10.99.41.250 (407) | 36 |
| 50 | STAFF-WIFI | 10.99.50.0/23 | 10.99.50.1 | 10.99.50.100 – 10.99.51.250 (407) | 68 |
| 60 | GUEST-WIFI | 10.99.60.0/23 | 10.99.60.1 | 10.99.60.100 – 10.99.61.250 (407) | 52 |
| 999 | UNUSED | — | — | not routed |  |

## Switch ports

- Needed: **40** (37 horizontal runs + 3 rack devices)
- With 20% spare: **48** · Usable access ports (after uplinks): **66**

## PoE

- Demand **154.2 W** · Budget **740 W** · Utilisation **21%** (target ≤ 80%)

## UPS

- Rack load incl. PoE **579 W** · Minimum UPS **900 VA** (PF 0.9, +25%) · Planned **2000 VA**

## Cabling

- Runs to RACK-01: **37** · Estimated total **943 m** · Longest **42.8 m** (limit 90 m)

## Server room cooling

- One unit must carry **2.5 kW** alone (rack load + UPS losses + 100 W/m² for the room, +20%)
- AC-01: 3.5 kW, duty
- AC-02: 3.5 kW, standby

## Wi-Fi (5 GHz estimate, not a survey)

- **100%** of the working area at -67 dBm or better · weakest spot about -60 dBm
- **100%** also hears a second AP at -75 dBm or better, for roaming · closest two APs are 8.7 m apart

## Design review

- No findings against `references/design-standards.md`

## Power circuits (requirements for the electrician)

| Circuit | Purpose | Rating | Dedicated |
|---|---|---|---|
| C-SVR | Server room – UPS input | 20 A | Yes |
| C-AC1 | Server room A/C 1 (duty) | 20 A | Yes |
| C-AC2 | Server room A/C 2 (standby), separate breaker | 20 A | Yes |
| C-WS1 | Workstations WS1–WS6 | 20 A | No |
| C-WS2 | Workstations WS7–WS12 | 20 A | No |
| C-WS3 | Workstations WS13–WS18 | 20 A | No |
| C-MFP | Large printer (MFP) | 20 A | Yes |

## Warnings

- None

## Notes

- Typical power assumed for: PP-A, PP-B (verify against datasheets).

## Assumptions

- Sample geometry – not a real building
- Ceiling height 2.7 m; false ceiling, except in the server room
- West and south sides are party walls, so windows are on the north and east only

## Open questions

- Building riser location and A/C outdoor unit position – confirm with landlord
- Fire escape: is one exit enough for this floor? Fire consultant to confirm
- Raised floor loading for a full rack – structural engineer to confirm
