---
name: infra-blueprint
description: Plan, document and draw the IT infrastructure for an office floor plan - data and power points, Wi-Fi APs, cable trays, server room, racks, switches, PoE and UPS sizing, CCTV and door access - plus the network itself - VLAN structure, 10.x IP plan with gateways and DHCP ranges, static IP assignments, every switch port (mode, VLANs, connected device, service), switch-to-switch interconnects, patch panels and firewall policy. Produces a floor plan, physical network diagram, logical L3 diagram and port-level rack elevation in Figma, a Claude design canvas or SVG, plus a network documentation workbook. Use this whenever someone shares a floor plan or site details and wants network points, cabling, Wi-Fi, a server room, a VLAN or IP plan, switch port documentation, a rack diagram or a network diagram, even if they only say "plan the IT for this office", "what VLANs and subnets should we use" or "document which switch port goes where".
license: Apache-2.0 (see LICENSE and NOTICE)
---

# Infra Blueprint

Turn a floor plan into an IT infrastructure plan that a fit-out contractor, an M&E engineer and a network engineer can all work from:

- **Five drawings:** a scaled floor plan (walls, doors, windows, every data point, power point, AP, tray, rack and device), a Wi-Fi coverage map, a physical network diagram (port to port), a logical L3 diagram (VLANs, subnets, gateways, DHCP, inter-VLAN policy), and a rack elevation with every switch and patch panel port drawn and coloured by VLAN.
- **Network documentation:** a workbook covering VLANs, IP plan, IP assignments, every switch port, interconnects, patch panels, firewall policy, port map, BOM and warnings.
- **The checks:** ports, PoE, UPS, cable lengths, IP pool sizes, and a design review of the doors, windows, server room and Wi-Fi placement.

The heart of the skill is a single **plan file** (`plan.json`, schema in `references/plan-schema.md`). Everything is derived from it: the calculations, the floor plan drawing, the topology diagram and whatever you build in Figma or a canvas. Keep the plan file as the source of truth and re-render from it, rather than editing drawings by hand and letting them drift apart.

## Workflow

Work through these stages in order. Keep a task list if your environment has one; this is a multi-stage job and the person may step away.

### 1. Intake: get what you need, ask only for what's missing

Collect, from the conversation and any attachments:

- **Floor plan**: PDF, image, CAD export, a sketch, or just room dimensions. Which area is theirs (plans often show several tenancies).
- **Furniture or space layout**, if one exists (from a designer or an earlier draft). If not, you will propose one in stage 3.
- **Headcount and rooms**: workstations, offices, meeting rooms, boardroom, print area, pantry, server/comms room.
- **Existing or preferred kit**: firewall, switch, AP and camera brands; ISP; whether there is an existing rack or building riser.
- **Constraints**: landlord rules, ceiling type (false ceiling or exposed), raised floor, budget, standards the company follows.

Ask one short, focused question only when a wrong guess would be expensive (for example which tenancy on a multi-tenant plan is theirs, or whether a coloured room is the server room). Otherwise state the assumption in the plan's `assumptions` list and keep going.

### 2. Read the floor plan into coordinates

- Use millimetres with the origin at the top-left corner of the tenancy; x increases to the right and y downwards.
- Take dimensions from the labelled dimension strings on the drawing. Use the grid lines (A/B/C, 1/2/3) and the stated room areas to cross-check. If you have to scale something by eye, mark it `"scaled": true` and list it in `assumptions`. Never present an estimated dimension as measured.
- Read each door from the drawing. An arc is a swing door, two arcs a double door, a leaf parallel to the wall a sliding door, a plain gap an open doorway. Never draw every door as a swing door by default. If a scan is unclear, list it in `open_questions`.
- Capture the perimeter, windows, walls (existing, new, glazed, fire-rated), doors (type, width, and which way they open), structural columns, risers and shafts, and the lift lobby or corridor.
- Rotated scans and non-English annotations are common. Translate the labels you rely on and note the translation.

### 3. Space model

Fill `rooms`, `walls`, `doors`, `columns` and `furniture` in the plan file. If the person gave a furniture layout, reproduce it faithfully. If not, propose one, following `references/planning-rules.md` (desk sizes, clearances, meeting table sizing) and say clearly that it is a proposal. Choose doors, walls and windows from `references/design-standards.md`, section 1.

### 4. Physical IT plan

Read `references/planning-rules.md` (sizing) and `references/design-standards.md` (server room and AP placement) before this stage. In short:

- **Server or comms room**: door on a main walkway, never through another room; near the building riser, away from water and the facade; raised floor with a ramp, separate data and power trunking, two or more A/C units, fire-rated walls, access reader, camera and sensors. If space is tight, a lockable wall cabinet is an option, but say what it costs in security and cooling.
- **Points**: data and power at every workstation, desk, meeting table, TV or display, printer and AP, plus CCTV and door-access devices. Give every point an ID; these IDs become labels on the drawing and the patch panel.
- **Wi-Fi**: size by area and by people, stagger APs 8 m or more apart in the zones they serve, away from walls and metal, then check `wifi.svg` and move them until the whole working area is covered.
- **Containment**: route ceiling trays from the rack to every zone; drops to points; keep every horizontal run under 90 m.
- **Active equipment and power**: ISP termination, firewall, core, edge and PoE switches, patch panels, UPS, NVR; circuits for the server room and the IT points.

### 5. Logical network: VLANs, IP plan, links

Read `references/logical-network.md`. The planner (`scripts/netlib.py`) builds the VLAN and IP plan from a default standard unless the person or company has their own:

- VLANs MGMT 10, SVR 20, SECURITY 30, STAFF-LAN 40, STAFF-WIFI 50, GUEST-WIFI 60, plus UNUSED 999 for parked ports and as the trunk native VLAN.
- /24 per VLAN, except STAFF-LAN, STAFF-WIFI and GUEST-WIFI at /23.
- `10.<site>.<VLAN ID>.0`. One /16 per site, so set `network.site_octet`. Never 192.168.x.x.
- Gateway `.1` (or `.254` when `.1` can't be used), statics and reservations in `.2–.99` by device type, DHCP from `.100`.

In `plan.json`, fill `network.site_octet`, `project.headcount` and the links between devices (ISP → load balancer → firewall → core → access switches; ports if known). Mark hypervisors `"trunk": true`. Ask for the company's existing addressing standard if there might be one. If they give it, put it in `network.vlans` and it overrides the defaults.

### 6. Build, then fix shortfalls

Run everything in one go:

```bash
python scripts/build.py plan.json --out out/
```

This runs five scripts:

- **`calc.py`** writes `report.md` (counts, VLAN/IP table, switch ports versus demand with 20% spare, PoE budget, UPS sizing, cable runs, circuits, warnings), `portmap.csv` and `bom.csv`.
- **`netdoc.py`** writes the network documentation: `network-docs.xlsx` (when openpyxl is installed) and the same tables as CSV in `out/netdoc/`. The tabs are VLANs, IP Assignments, Switch Ports, Interconnects, Patch Panels, Firewall Policy, Port Map, BOM and Warnings.
- **`render_svg.py`** writes the five drawings (next stage).
- **`design.py`** reviews doors, windows, the server room and AP placement against `references/design-standards.md`. Fix what it lists. If the building makes a rule impossible, ask the person, then record it under `exceptions` with the reason; never add an exception just to clear the list.
- **`check.py`** looks for contradictions: overlapping VLANs, a gateway or static address inside a DHCP pool, duplicate IPs or IDs, a port used twice, a device with no port. An error here stops the build; fix the plan rather than handing over the drawings.

Read the warnings first: switch ports short, PoE over 80%, UPS too small, a cable run near or over 90 m, a DHCP pool smaller than the estimated demand, a VLAN that doesn't fit, or a device on an undefined VLAN. Fix the plan (add a switch, widen a VLAN, move the rack) and run it again. Never hand over a plan with unresolved red flags without calling them out.

Where the session has a Sheets artifact type and the person hasn't asked for Excel, offer the network documentation as a Sheet built from the CSVs, so the team can keep it updated together. Otherwise send the `.xlsx`.

### 7. Render

`build.py` has already produced the portable drawings. They are the fallback and the hand-off format:

| File | Drawing |
|---|---|
| `floorplan.svg` | Scaled layout with legend and counts, equipment schedule, notes |
| `wifi.svg` | Predicted 5 GHz signal over the floor plan, with coverage, roaming and AP spacing. An estimate: say so, and recommend a site survey |
| `physical-network.svg` | ISP → load balancer → firewall → core → access switches, with the port number at **both ends** of every link, media/speed, management IPs, and endpoint groups with their port ranges and VLANs |
| `logical.svg` | L3 view: firewall as the gateway, one card per VLAN (subnet, mask, gateway, DHCP range, static range, members), and the inter-VLAN policy matrix |
| `rack.svg` | Elevation of each rack, U by U, plus the front panel of every switch and patch panel drawn port by port, coloured by VLAN; trunks, uplinks and spares marked |
| `preview.html` | All five on one page |

All geometry is snapped to whole pixels, so walls, ticks and dimension lines line up exactly when imported into Figma or Illustrator.

Then build it in the person's design tool. Check which tools this session actually has. If more than one is available and the person hasn't said which they want, ask once ("Figma or the Claude canvas?") and build there. Read `references/renderers.md` for the details:

| Available | Do this |
|---|---|
| Figma connector (`use_figma`) | Create the file and build editable layers from `plan.json`: one frame per drawing (floor plan, Wi-Fi coverage, physical network, logical network, rack elevation). |
| Claude design canvas (the Design artifact type) | Create a canvas with five artboards, one per drawing. |
| Neither, or the tool is blocked (plan limits, network policy) | Hand over the SVGs; they import as editable layers when dragged into Figma, Visio, draw.io or Illustrator. |

Use the same symbols and colours everywhere (`references/symbols.md`), so that a drawing made in Figma matches one made on the canvas.

Each drawing carries a small "Made with Infra Blueprint" credit at the bottom right. If the person asks to leave it off, set `"credit": false` under `project` in `plan.json` (or run with `--no-credit`). Don't argue for keeping it.

### 8. Check before you hand over

- Render the SVG to PNG and look at it: labels overlapping symbols, symbols on top of walls, text cut off, wrong colours.
- Look at the plan as an architect would: can every door open, can people walk past, is the server room reached from a walkway?
- The legend counts must equal the counts in `report.md`.
- Every used switch port in the workbook appears on the rack front panel in its VLAN colour, and every interconnect shows the same ports on the physical network diagram.
- No two VLANs overlap, every gateway is `.1` (or `.254` where chosen), and every DHCP pool starts at `.100`.
- The rack elevation must fit: `render_svg.py` flags a rack that overflows.
- Every point ID on the drawing must appear in `portmap.csv`.
- Unresolved warnings and assumptions go in the drawing's notes panel, not just in chat.

### 9. Hand over

Give the person the five drawings (link or files), the network documentation workbook or Sheet, the report and the BOM, a short list of what you assumed, and the questions for the landlord, M&E contractor or fire consultant. Keep the reply short; the files carry the detail.

## Revising a plan

People edit drawings by hand between turns. Before any change:

1. Re-read the **current** drawing or file, not your memory of it, and compare it with your last version. Treat every difference as an intentional edit.
2. Change only what was asked. If you spot a clash in something they placed (an AP on top of a label, a printer behind a door), point it out instead of moving it.
3. If they keep "copy" or "option" versions, change only the one they name.
4. Update `plan.json` to match, re-run `build.py`, and make the legend, schedule and notes agree with the drawing.

## Honesty rules

- Product models, prices, PoE budgets and electrical ratings change. Use what the person tells you or what a datasheet says, and mark anything else "verify".
- Electrical, fire and structural work needs a licensed professional. The plan states requirements (for example "dedicated 20 A circuit for the server room"), not an installation design.
- Local codes vary by country. `planning-rules.md` gives common international practice (ISO/IEC 11801, TIA-568/569/606, BICSI); tell the person to confirm with their local contractor.
