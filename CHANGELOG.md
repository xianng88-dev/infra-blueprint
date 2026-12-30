# Changelog

## 0.2.0
- VLAN/IP planner with a built-in standard: MGMT, SVR, SECURITY (/24), STAFF-LAN, STAFF-WIFI, GUEST-WIFI (/23), UNUSED 999; `10.<site>.<VLAN>.0`, gateway .1 (or .254), statics .2–.99 by device type, DHCP from .100; pool-size warnings
- Network documentation (`netdoc.py`): workbook and CSVs with VLANs, IP assignments, every switch port, interconnects, patch panels, firewall policy, port map, BOM, warnings
- New drawings: physical network (port numbers at both ends of every link) and logical L3 (VLAN cards and policy matrix); rack elevation now shows every switch and patch panel port coloured by VLAN
- `build.py`: one command for everything
- Load balancers, hypervisor trunks, core and aggregation switches, LAGs

## 0.1.0
- First release: floor plan, logical topology, rack elevation, calculations, port map, BOM
