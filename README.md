# Infra Blueprint

**Floor plan in. Network out.** A Claude skill that turns an office floor plan into a complete IT infrastructure plan.

[![CI](https://github.com/xianng88-dev/infra-blueprint/actions/workflows/ci.yml/badge.svg)](https://github.com/xianng88-dev/infra-blueprint/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/xianng88-dev/infra-blueprint)](https://github.com/xianng88-dev/infra-blueprint/releases/latest)
[![Licence](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)
[![Stars](https://img.shields.io/github/stars/xianng88-dev/infra-blueprint)](https://github.com/xianng88-dev/infra-blueprint/stargazers)

![Demo: a floor plan becomes five drawings](docs/demo.gif)

Give Claude a floor plan and a headcount. You get data and power points, Wi-Fi, cable trays, racks, PoE and UPS sizing, CCTV and door access, plus the network itself: VLANs, a 10.x IP plan, every switch port and the firewall policy. The fit-out contractor, the electrician and the network engineer can all work from the same plan.

**[Install](#install)** · **[Try it](#try-it)** · **[See the sample output](examples/sample-office/)** · **[Roadmap](ROADMAP.md)**

## Install

**Claude app (web or desktop):** [download `infra-blueprint.skill`](https://github.com/xianng88-dev/infra-blueprint/releases/latest/download/infra-blueprint.skill) and add it where you manage your skills. On a work account, your organisation decides whether custom skills are allowed.

**Claude Code:**

```bash
git clone https://github.com/xianng88-dev/infra-blueprint.git ~/.claude/skills/infra-blueprint
```

You need Python 3.8 or later. `openpyxl` is optional, for the Excel workbook. Figma and the Claude design canvas are optional too, because you always get SVG files.

## The drawings

![Floor plan](docs/floorplan.png)

![Wi-Fi coverage](docs/wifi.png)

| Physical network (port to port) | Logical network (L3) |
|---|---|
| ![Physical network](docs/physical-network.png) | ![Logical network](docs/logical.png) |

![Rack elevation with port detail](docs/rack.png)

## What you get

From one conversation with Claude:

| Output | What it is |
|---|---|
| `floorplan.svg` | Scaled layout: rooms, walls, windows, swing and sliding doors, furniture, server room with raised floor and A/C, every data and power point (with IDs), APs, cameras, door readers, rack, cable trays, dimensions, a legend **with counts**, the equipment schedule, notes |
| `wifi.svg` | Predicted 5 GHz signal across the floor, with coverage, roaming and AP spacing |
| `physical-network.svg` | ISP → load balancer → firewall → core → access switches, with the **port number at both ends of every link**, media/speed, management IPs, and endpoint groups with port ranges and VLANs |
| `logical.svg` | L3 view: firewall as gateway, one card per VLAN (subnet, mask, gateway, DHCP range, static range, members), plus the inter-VLAN **policy matrix** |
| `rack.svg` | Rack elevation U by U, plus every switch and patch panel **front panel drawn port by port**, coloured by VLAN; trunks, uplinks and spares marked |
| `network-docs.xlsx` + CSVs | Network documentation: VLANs, IP plan, IP assignments, **every switch port** (mode, access/native VLAN, tagged VLANs, connected device and port, patch port, service, description, PoE), interconnects, patch panels, firewall policy, port map, BOM, warnings |
| `report.md` | Counts, VLAN/IP table, switch ports vs demand (+20% spare), PoE budget, UPS sizing, cable runs (90 m check), IP pool sizing, power circuits, warnings |
| Figma file / Claude canvas / Claude Sheet | The same drawings and documentation as editable layers or a shared sheet, when those tools are connected |

The SVGs snap every coordinate to a whole pixel, so walls, ticks and dimension lines line up exactly when you drag them into Figma, Visio, draw.io, Illustrator or Inkscape.

## Built-in design review

Every build checks the layout against common practice and lists what to fix:

- **Doors and windows:** right type and width, open the right way, hit nothing, windows on outside walls
- **Server room:** entered from a main walkway, raised floor and ramp, two A/C units that can each carry the load, rack clearances, separate data and power trunking, fire-rated walls, sensors, access control and camera
- **Wi-Fi:** coverage at −67 dBm, APs not too close together, people per AP

The rules, the reasons and the standards behind them (TIA-569, TIA-942, BICSI, ASHRAE and others) are in [`references/design-standards.md`](references/design-standards.md). If your building can't meet one, record the reason and the report shows it as accepted.

## Built-in network standard (override anything)

| VLAN | Name | Size | Use |
|---|---|---|---|
| 10 | MGMT | /24 | Load balancers, firewall, core and edge switches, AP management, UPS |
| 20 | SVR | /24 | Physical and virtual servers, NAS |
| 30 | SECURITY | /24 | CCTV, CCTV NAS / NVR, door access |
| 40 | STAFF-LAN | /23 | Staff PCs on wired LAN |
| 50 | STAFF-WIFI | /23 | Staff PCs and mobiles on Wi-Fi |
| 60 | GUEST-WIFI | /23 | Guests: internet only, isolated from all internal VLANs |
| 999 | UNUSED | — | Shut-down ports and trunk native VLAN; not routed |

- `10.<site>.<VLAN ID>.0`: one /16 per site, so every site summarises cleanly over SD-WAN. Never 192.168.x.x.
- Gateway `.1` (or `.254` if `.1` can't be used). Statics and reservations in `.2–.99`, in fixed blocks per device type. DHCP from `.100`.
- AP ports are trunks (MGMT native, Wi-Fi VLANs tagged), and switch and firewall trunks use native VLAN 999.
- A consistency check stops the build if VLANs, IP addresses or switch ports contradict each other.
- It warns when a pool is too small for headcount × devices × growth.

Full rules: `references/logical-network.md`.

## How it works

1. **Intake.** Share a floor plan (PDF, image, CAD export or just room sizes) and tell Claude the headcount and rooms. It asks only what it can't safely assume.
2. **Read the plan** into a millimetre coordinate model, keeping measured and estimated dimensions apart.
3. **Plan the physical IT layer** using built-in rules: outlets per position, AP density and placement, server room requirements, tray routing, the 90 m link limit, PoE and UPS sizing (`references/planning-rules.md`).
4. **Plan the logical network**: VLANs, subnets, uplinks, port map (`references/logical-network.md`).
5. **Build** with `scripts/build.py`: checks, design review, network documentation and the five drawings. Fix any shortfall it flags and run it again.
6. **Draw it in your tool:** Figma or a Claude canvas (Claude asks which you prefer), and the documentation as a Claude Sheet or Excel workbook.
7. **Check and hand over** the drawings, report, port map, BOM, assumptions and the questions for your landlord or M&E contractor.

Everything is driven from one `plan.json` (schema in `references/plan-schema.md`, full example in `assets/example-plan.json`), so revisions re-render consistently.

## Try it

Once the skill is installed, try prompts like these:

- "Here's the floor plan for our new branch office (attached). 24 staff, 2 directors, 1 boardroom. Plan the network and power points and draw it in Figma."
- "Where should the APs go on this floor? It's about 300 m² with glass meeting rooms."
- "We have a 48-port PoE switch and a 2 kVA UPS. Check whether that's enough for this layout and give me the port map."
- "What VLANs and subnets should our new office use? Site number 12, 60 staff."
- "Document which switch port goes to which device, and what VLAN and service is on each port."
- "Draw the logical network and the rack elevation for the plan we just made."

Or run the scripts directly on the sample:

```bash
pip install openpyxl          # optional, for network-docs.xlsx (CSVs are always written)
python scripts/build.py assets/example-plan.json --out out/
# then open out/preview.html in your browser
```

The rendered sample is in `examples/sample-office/`.

## Symbols

| | |
|---|---|
| 🟥 Data point | 🟩 Power point (combo points show both, red on the left) |
| ◯ Wi-Fi AP (teal ring) | ▲ CCTV camera (amber) |
| ■ Door access reader (purple) | ▮ Rack (violet) |
| Blue bar: new partition | Black bar: existing wall |
| Light cyan band: ceiling cable tray | Dashed quarter-circle / arrow: hinged or sliding door |

Full spec: `references/symbols.md`.

## Limits and honesty

- The output is a **planning draft**, not an electrical, fire or structural design. Electrical circuits are stated as requirements for a licensed electrician.
- Dimensions read from scanned plans are estimates unless the plan labels them; the skill marks scaled values and lists assumptions on the drawing.
- Product models, PoE budgets and prices are left as "verify" unless you give them.
- Planning rules follow common international practice (ISO/IEC 11801, TIA-568/569/606, BICSI). Local codes and landlord rules take priority.
- Figma's Starter plan limits MCP tool calls. If Claude hits the limit, it hands you SVGs to drag into Figma instead.

## Repository layout

```
infra-blueprint/
├── SKILL.md                   # the skill: workflow Claude follows
├── references/
│   ├── plan-schema.md         # plan.json format
│   ├── planning-rules.md      # physical layer rules (outlets, Wi-Fi, server room, cabling, PoE, UPS, CCTV, labelling)
│   ├── design-standards.md    # doors, windows, server room and Wi-Fi rules, with standards
│   ├── logical-network.md     # VLAN/IP standard, port rules, trunks, inter-VLAN policy
│   ├── symbols.md             # colours and symbols used in every renderer
│   └── renderers.md           # Figma, Claude canvas, SVG
├── scripts/
│   ├── build.py               # one command: calc + netdoc + render + design + check
│   ├── netlib.py              # VLAN/IP planner, static IPs, switch ports, interconnects, patch panels, policy
│   ├── calc.py                # counts, ports, PoE, UPS, cable, pool sizing, BOM, warnings
│   ├── netdoc.py              # network documentation workbook + CSVs
│   ├── render_svg.py          # floor plan, physical network, logical L3, rack with port detail
│   ├── design.py              # design review and Wi-Fi estimate
│   └── check.py               # stops the build if VLANs, IPs or ports contradict each other
├── assets/example-plan.json   # complete worked example
├── tests/                     # run with: python -m unittest discover -s tests
├── examples/sample-office/    # rendered output of the example
└── docs/                      # images for this README
```

## Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the [roadmap](ROADMAP.md). Before you share a plan, remove real IP ranges, public addresses, credentials and client names.

## About the author

Infra Blueprint is made by **Alvin Ng (Ng Hong Xian)**: [@xianng88-dev](https://github.com/xianng88-dev).

## Licence and credit

Copyright © 2026 Alvin Ng (Ng Hong Xian). Licensed under the [Apache License 2.0](LICENSE).

Use it, fork it and build on it freely, including at work. If you redistribute it or a modified version, keep the [NOTICE](NOTICE) file and the credit to the original author. To cite it, see [CITATION.cff](CITATION.cff).

Drawings carry a small "Made with Infra Blueprint" line. To leave it off, set `"credit": false` under `project` in `plan.json`, or run `build.py` with `--no-credit`.

This is an independent project. It is not made or endorsed by Anthropic.
