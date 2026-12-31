# Planning rules: physical IT layer

These are sensible defaults for a small or medium office (5–200 seats). They come from common practice in ISO/IEC 11801, ANSI/TIA-568, TIA-569 (pathways and spaces), TIA-606 (labelling) and BICSI guidance. They are starting points, not law: local electrical and fire codes, the landlord's rules and the company's own standards win. Tell the person to confirm them with their contractor.

Doors, windows, the server room layout and AP placement have their own checked rules in `design-standards.md`. Read both.

## Contents
1. Space and furniture defaults
2. Server / comms room
3. Outlets (data and power)
4. Wi-Fi access points
5. Containment and cabling
6. Active equipment, ports and PoE
7. Power, UPS and circuits
8. CCTV and door access
9. Labelling

## 1. Space and furniture defaults

| Item | Typical size | Clearance |
|---|---|---|
| Workstation desk | 1200–1400 × 600–700 mm | 1000 mm behind the chair; main walkway 1200 mm |
| Office desk | 1600–1800 × 800 mm | 2 guest chairs in front |
| Meeting table, 6–8 people | 2400–3600 × 1000–1200 mm | 1000 mm from table edge to wall |
| Boardroom table, 10–14 people | 4800 × 1200–1400 mm | 1200 mm at the head end |
| Chair footprint | 500 × 500 mm | |

Allow about 700–800 mm of table edge per seat.

## 2. Server / comms room

**Where to put it (best first):** next to the building riser or where the ISP fibre enters; an internal room with no exterior window; not under wet areas such as toilets or pantries; not on a facade that gets the afternoon sun.

**Size:** one 42U rack with 1000 mm clear in front and 600 mm behind needs about 2.4 × 2.5 m. Allow about 4 × 3.5 m with a raised-floor ramp, two A/C units and space for a second rack. Add 0.8 m of width for each extra rack.

**Must have:**
- A door on a main walkway, never through a pantry, office or store.
- A lockable door with access control (log who goes in). If the room has a glass wall, frost it.
- Dedicated cooling: two split units (duty and standby) running 24/7, sized to the heat load (watts in ≈ watts of heat). A room that relies on office A/C overheats at night and over weekends.
- A dedicated power circuit to the UPS input, plus a separate circuit and breaker for each A/C unit.
- No water pipes overhead; a smoke detector; ideally a temperature and humidity sensor reporting into monitoring.
- A raised floor with a ramp, and separate data and power trunking into the rack.

**If there is no room:** a lockable, ventilated wall cabinet (9–18U) with a fan kit, mounted where heat can escape. Say what that costs: weaker physical security and cooling.

## 3. Outlets (data and power)

| Position | Data | Power |
|---|---|---|
| Workstation | 1–2 | 2 (twin outlet) |
| Private office | 2 | 2–4 |
| Meeting table | 1 table box (data + HDMI or USB-C pass-through if the AV design needs it) | 2–4 in the table box |
| TV or display wall | 1–2 behind the screen | 1–2 |
| Printer / MFP | 1 | 1 (dedicated if it is a large copier) |
| AP | 1 at the ceiling (PoE; no separate power) | |
| Camera / door reader | 1 (PoE) | door lock power from the access controller |
| Rack | — | PDU fed from the UPS |

Group a workstation's data and power into one floor box or desk-mounted module (a "combo" point). Add 10–20% spare data points for growth, or leave spare slack in the ceiling at each zone.

## 4. Wi-Fi access points

- **Coverage:** for Wi-Fi 6/6E/7 in an office with partitions, plan one AP per 100–150 m² or per 25–35 active users, whichever needs more. Open-plan, low-density offices can stretch to about 200 m².
- **Placement:** ceiling-mounted, near the centre of the area it serves, not above metal ceiling tiles, not inside cabinets, and not right next to the rack. Give meeting rooms and boardrooms their own AP when more than 8 people use them.
- **Effective radius:** check the predicted signal in `wifi.svg`; it should have no gaps, and APs should be 8 m or more apart. Walls cost signal: plasterboard a little, brick or concrete a lot, glass with metal film a lot.
- **Channels (5 GHz):** reuse 20/40 MHz channels across neighbouring APs, and use 80 MHz only where there are few APs and little interference from neighbours. Enable DFS if the region allows it. Avoid one AP covering a whole floor at high power: clients then cling to a far AP. Use lower transmit power, more APs, and a minimum RSSI or roaming threshold.
- **Survey:** before going live, run a post-installation walk survey (or at least a speed and roaming test). A predictive plan is not proof.

## 5. Containment and cabling

- **Horizontal cable:** Cat6 for most offices; Cat6A for Wi-Fi 6E/7 APs and anything that needs 10 GbE or high-power PoE. Fibre (OM4 or OS2) between racks or floors.
- **Length:** a permanent link must stay under 90 m (100 m channel). `calc.py` estimates each run as the Manhattan distance to the rack along the tray, plus the ceiling drop, plus a service loop, and warns at 80 m.
- **Trays:** ceiling cable tray or basket along the main corridors, with drops to each zone. Keep data at least 300 mm from lighting ballasts and power cables, and cross power at 90°.
- **Pathways:** floor boxes need a raised floor or slab trenching. Without them, use desk-mounted modules fed from ceiling poles or wall trunking. Surface trunking is acceptable along walls in a rented space.

## 6. Active equipment, ports and PoE

- **Edge ports:** count every data point, AP, camera, door reader, printer and device in the rack. Add 20% spare. Reserve 2–4 uplink ports per switch (by default `calc.py` assumes 4 on a switch with more than 24 ports, otherwise 2).
- **PoE budget:** 802.3af (15.4 W at the switch), 802.3at (30 W), 802.3bt (60/90 W). Typical draw: Wi-Fi 6 AP 18–25 W, Wi-Fi 7 AP 30–45 W, fixed camera 6–13 W, PTZ camera 25–60 W, door reader 5–13 W. Keep PoE demand at or below 80% of the switch's budget.
- **Topology:** ISP → firewall (and an HA pair or second ISP if the site matters) → core or aggregation switch → edge and PoE switches. For 1–2 switches, the "core" can be the edge switch itself.
- **Rack layout (top to bottom):** patch panels and cable managers, switches, firewall and ISP devices, NVR and servers, UPS at the bottom (it is heavy).

## 7. Power, UPS and circuits

- **UPS size:** add up the rack load in watts, divide by the UPS power factor (0.9 for modern online UPS units), then add 25% headroom. That gives the minimum VA. Include PoE switches at their PoE load plus the base load.
- **Runtime:** a typical office target is 10–15 minutes of rack runtime to ride out short outages and allow a clean shutdown. Longer runtimes need external battery packs or a generator feed.
- **Circuits (requirements to give the electrician):** a dedicated circuit for the UPS input; a separate one for each server-room A/C unit; desk power on ring or radial circuits spread so that no circuit carries more than about 8–10 workstations; a dedicated outlet for a large MFP.
- **Earthing:** bond the rack and tray to the building earth.

## 8. CCTV and door access

- Cameras at the entrances, the server-room door, reception and corridors. Avoid pointing into private offices or washrooms, and check the local privacy law (for example notices and retention periods).
- Door access: at the main entrance(s) and the server room as a minimum. Readers need network (often PoE) and the lock needs power from the controller. The fire-alarm interface must release the doors on alarm.
- NVR storage ≈ cameras × bitrate × retention days. Example: 6 cameras at 4 Mbps for 30 days ≈ 7.8 TB.

## 9. Labelling (TIA-606 style)

- Point label: `<floor>-<rack>-<panel><port>`, for example `L5-R1-A01`. Put the same label on the faceplate, the patch panel and the port map.
- Every drawing symbol carries its point ID; the port map links ID → panel port → switch port → VLAN.
- Label both ends of every cable, and label the rack, PDU and UPS too.
