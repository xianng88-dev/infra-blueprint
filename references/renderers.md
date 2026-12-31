# Renderers: getting the plan into a design tool

`render_svg.py` always runs first. Its SVGs are the master hand-off files, and they are what the other renderers reproduce.

## A. Figma (when a Figma connector with `use_figma` is available)

1. Load the Figma skills your environment provides before calling `use_figma` (usually `figma-use`, plus `figma-create-new-file` for a new file).
2. `whoami` gives the plan, then `create_new_file` (design), then `create_session`.
3. Build from `plan.json`, not from the SVG, so the layers have names: one frame per drawing: `Floor plan`, `Wi-Fi coverage`, `Physical network`, `Logical network`, `Rack elevation` (suffixed with the site), each at the same pixel size as the SVG. Inside the floor plan frame, group layers as `Walls`, `Doors`, `Rooms`, `Furniture`, `Containment`, `Points`, `APs`, `Security`, `Rack`, `Dimensions`, `Legend`, `Notes`. Name each IT symbol by its ID (`D-014`, `AP-03`).
4. Make components once and place instances for the repeated symbols: data point, power point, AP, camera, door reader, chair.
5. Use whole-pixel coordinates (the same scale as `render_svg.py`: `px = round(mm × scale)`).
6. Copy the credit line at the bottom right of each SVG into its frame, unless the plan turns it off (`"credit": false`).
7. Take a screenshot at the end and compare it with `floorplan.svg`.

**Known limits:** Figma's Starter plan and View seats cap MCP tool calls, and some workspaces block uploads to figma.com. If either stops you, don't retry in a loop. Hand over the SVGs and say how to import them: open the Figma file and drag the five SVGs onto the canvas; they come in as editable vectors and text. Hatch patterns come in as solid fills, which is why the symbol set uses solid fills.

## B. Claude design canvas (when the Design artifact type is available)

1. List the artifact types, create one canvas from the Design type, and title it after the site.
2. Five artboards: `floorplan.dc.html`, `wifi.dc.html`, `physical-network.dc.html`, `logical.dc.html` and `rack.dc.html`, sized like the SVGs. Build each as absolutely positioned elements from `plan.json`, using the colours in `symbols.md`. Keep text as real text so people can edit it in place. Copy the SVG's credit line too, unless the plan turns it off.
3. When the person edits the canvas by hand, read the artboard again before changing it and keep their edits (see "Revising a plan" in SKILL.md).

## C. Portable files only

Send the five SVGs, `preview.html`, `network-docs.xlsx` (or the CSVs in `netdoc/`), `report.md` and `bom.csv`. The SVGs open in any browser and import into Figma, Visio, draw.io/diagrams.net, Illustrator and Inkscape.

## Which to choose

The person's stated tool comes first. If they name none and more than one is available, ask them once which to use, and remember the answer for the rest of the conversation. If only one is available, use it. Always attach the SVGs for contractors who use neither tool.

## Network documentation workbook

- **Claude Sheets** (when the Sheets artifact type is available and the person hasn't asked for Excel): one Sheet with the same tabs as `network-docs.xlsx`, filled from the CSVs in `out/netdoc/`. Freeze the header row, and add a dropdown on Switch Ports → Status (used / uplink / spare (shut down) / faulty) so the team can maintain it.
- **Excel:** send `network-docs.xlsx`. It is colour-coded by VLAN and the policy matrix is coloured allow / limited / deny.
- **Google Sheets / SharePoint:** upload the `.xlsx` or import the CSVs.
