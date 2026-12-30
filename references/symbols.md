# Symbols and colours

Use these everywhere (SVG, Figma, Claude canvas) so that every drawing reads the same way. `render_svg.py` uses exactly these values.

| Element | Symbol | Colour |
|---|---|---|
| Existing wall / perimeter | solid bar, 200 mm | `#1F2328` |
| New partition | solid bar, 100 mm | `#2F6FDE` |
| Hinged door | quarter-circle swing, dashed outline | stroke `#2F6FDE`, fill 8% |
| Sliding door | line along the wall plus an arrow in the direction of travel | `#2F6FDE` |
| Structural column | filled square | `#4B5563` |
| Data point | small square | `#D31900` (red) |
| Power point | small square | `#15803D` (green) |
| Combo point | red and green squares side by side | as above |
| Wi-Fi AP | ring with "AP" | `#0F766E` |
| CCTV camera | triangle with "C" | `#B45309` |
| Door access reader | square with "DA" | `#7C3AED` |
| Rack | filled rectangle with "RACK" and its U size | `#7A4FD0` |
| Ceiling cable tray | light band with outline | fill `#CFFAFE`, stroke `#0E7490` |
| Dimension line | thin line with end ticks; text in mm | `#6B7280` |

Room fills (light, so the symbols stand out): office `#E6EEFB`, meeting/boardroom `#FDF0E1`, open area `#F1F5EE`, server `#EDE7F6`, pantry `#FFF6DA`, store/print `#F3F4F6`, corridor `#ECEBE6`.

Keep red and green apart by position (combo points always red on the left, green on the right) and by the legend. Some readers are red-green colour blind, so the legend carries the meaning and every point keeps its ID label.

## Layout of a drawing

- A title block at the top: project name, site, revision, date, source drawing, "Draft, verify on site".
- The plan on the left at a single scale.
- A panel on the right: the legend **with counts**, the equipment schedule, then notes, assumptions and open questions.
- Dimensions: overall width and depth outside the perimeter, plus key room sizes.
- Snap every coordinate to a whole pixel so lines that meet line up exactly.

## VLAN colours (ports, VLAN cards, workbook)

| VLAN | Colour |
|---|---|
| MGMT | `#1E3A8A` navy |
| SVR | `#6D28D9` purple |
| SECURITY | `#B45309` amber |
| STAFF-LAN | `#2F6FDE` blue |
| STAFF-WIFI | `#0F766E` teal |
| GUEST-WIFI | `#BE185D` magenta |
| UNUSED / spare | `#9CA3AF` / `#4B5563` grey |
| Uplink / interconnect | `#111827` near-black |

On rack front panels, a trunk port gets a white inner square, and a trunk with native VLAN 999 takes the colour of its first tagged VLAN.
