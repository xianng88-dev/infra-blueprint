# Changelog

## 0.3.0
**Added**
- Design review (`design.py`): checks doors, windows, the server room and Wi-Fi AP placement against common practice, with reasons and standards in `references/design-standards.md`. Findings can be accepted with a recorded reason
- Wi-Fi coverage drawing (`wifi.svg`): predicted 5 GHz signal, roaming and AP spacing
- Door types: double, double sliding and open doorway, plus hinge side and slide side
- Windows, glazed partitions and fire-rated walls
- Server room: raised floor, ramp, A/C units with sizing, sensors, and separate data and power trunking

**Changed**
- Doors, windows and walls are drawn the way architects draw them. The outside wall has its true thickness, outside the room dimensions
- The sample office is redesigned. The old one broke 26 of the new rules, including a server room entered through the pantry
- Notes moved under the floor plan

Plans made for 0.2 still build, but expect new design findings.

## 0.2.1
**Fixed**
- `"gateway": "high"` put the gateway of a /23 inside its own DHCP pool. It now uses the last usable address of the block (for example `10.x.41.254`). **If you built a plan with this option in 0.2.0, build it again before you use it.**
- A VLAN smaller than /24 got a DHCP range outside its subnet. Static and DHCP ranges now scale to the subnet.
- Physical network drawing: devices no longer cover a neighbouring switch or run off the page. The page now widens for large networks.

**Added**
- `check.py`: stops the build if VLANs, IP addresses or switch ports contradict each other
- Tests, and a GitHub Actions workflow that runs them and rebuilds the sample
- "Made with Infra Blueprint" credit line on drawings, on by default; turn it off with `"credit": false` or `--no-credit`
- Demo GIF, contributing guide, code of conduct, security policy, roadmap, issue and pull request templates

**Changed**
- One author credit and year in LICENSE, NOTICE, README and CITATION

## 0.2.0
- VLAN/IP planner with a built-in standard: MGMT, SVR, SECURITY (/24), STAFF-LAN, STAFF-WIFI, GUEST-WIFI (/23), UNUSED 999; `10.<site>.<VLAN>.0`, gateway .1 (or .254), statics .2–.99 by device type, DHCP from .100; pool-size warnings
- Network documentation (`netdoc.py`): workbook and CSVs with VLANs, IP assignments, every switch port, interconnects, patch panels, firewall policy, port map, BOM, warnings
- New drawings: physical network (port numbers at both ends of every link) and logical L3 (VLAN cards and policy matrix); rack elevation now shows every switch and patch panel port coloured by VLAN
- `build.py`: one command for everything
- Load balancers, hypervisor trunks, core and aggregation switches, LAGs

## 0.1.0
- First release: floor plan, logical topology, rack elevation, calculations, port map, BOM
