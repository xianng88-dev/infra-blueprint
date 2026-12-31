# Changelog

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
