# plan.json schema

One JSON file describes the whole site. Units are **millimetres**. The origin is the top-left corner of the tenancy, x runs right and y runs down. Rectangles are `[x, y, width, height]`, points are `[x, y]`, and polygons and paths are lists of points.

`assets/example-plan.json` is a complete worked example. Copy it and edit it rather than starting from scratch.

```jsonc
{
  "project": {
    "name": "Sample Office - IT Infrastructure Plan",
    "site": "Contoso Demo Office",
    "revision": "R0",
    "date": "2027-01-15",
    "author": "IT",
    "source": "Landlord floor plan L5 rev B (scaled)",  // what the geometry came from
    "headcount": 24                                       // used to size STAFF-WIFI
    // optional: "credit": false leaves the "Made with Infra Blueprint" line off the drawings
  },

  "boundary": [[0,0],[22000,0],[22000,14000],[0,14000]],   // tenancy perimeter polygon

  "rooms": [
    // type: office | meeting | boardroom | open | server | pantry | store | print | reception | corridor | other
    { "id": "R-SVR", "name": "Server Room", "type": "server", "rect": [0,10000,2400,2500] },
    { "id": "R-MR1", "name": "Meeting Room 1", "type": "meeting", "rect": [16000,0,6000,4500], "seats": 8,
      "label_at": "top" }   // optional: "top" (default) | "bottom" | [x, y] to keep the label off furniture
    // server room extras: "raised_floor_mm": 150, "ramp": { "rect": [2550,10500,1100,1800], "up": "down" },
    //                     "fire_suppression": "clean-agent extinguisher"
  ],

  "walls": [
    // kind: existing | new | glass | rated (full-height, fire-rated).  thickness defaults: 200, 100, 100, 150
    // draw walls straight through; doors and windows cut their own gap
    { "from": [0,4500], "to": [7000,4500], "kind": "new" }
  ],

  "doors": [
    // "at" is the left end (wall "h") or top end (wall "v") of the opening.
    // kind: hinged | double | sliding | double_sliding | opening (no door).  Copy the source drawing; don't default to hinged.
    // hinged, double: "swing" = side it opens to (up | down | left | right); "hinge" = start (default) | end
    // sliding:        "swing" = direction it slides open; "side" = side of the wall it runs on; "automatic": true for a powered door
    { "id": "DR-02", "at": [1000,4000], "width": 1000, "wall": "h", "kind": "sliding", "swing": "right", "side": "up" },
    { "at": [5000,4500], "width": 900, "wall": "h", "kind": "hinged", "swing": "down" }
  ],

  "windows": [ { "id": "W-01", "at": [900,0], "width": 2200, "wall": "h" } ],   // on the outside wall only

  "columns": [ { "rect": [7800,3000,600,600] } ],

  "furniture": [
    // type: desk | table | round_table | chair | cabinet | sofa | tv | printer | counter | panel (electrical board) | reserved (future rack) | other
    { "type": "desk", "rect": [8000,6000,1400,700], "label": "WS1" },
    { "type": "tv", "rect": [21900,1200,100,1600] }
  ],

  "it": {
    "points": [
      // type: data | power | combo (one data + one power at the same spot)
      // mount: floor | wall | table | ceiling.  qty = number of outlets at that spot
      { "id": "D-001", "type": "combo", "at": [8700,6350], "mount": "floor", "serves": "WS1", "qty": 1 },
      // optional "device": "printer" | "tv" | "phone" (default: staff PC) and "vlan" to override the default VLAN
      { "id": "D-017", "type": "combo", "at": [7050,13700], "serves": "MFP", "device": "printer" }
    ],
    "aps":      [ { "id": "AP-01", "at": [11000,7000], "model": "verify", "poe_w": 25.5 } ],   // trunk: MGMT native + Wi-Fi VLANs tagged
    "cameras":  [ { "id": "CAM-01", "at": [500,13500], "model": "verify", "poe_w": 12.95 } ],  // SECURITY
    "access":   [ { "id": "DA-01", "at": [5200,13900], "model": "verify", "poe_w": 12.95 } ],  // SECURITY
    "racks":    [ { "id": "RACK-01", "rect": [300,10300,600,1000], "size_u": 42, "front": "down" } ],   // front: up | down | left | right
    // trays: kind ceiling | underfloor | floor | trunking; service data | power, always separate runs
    "trays":    [ { "path": [[1100,10000],[1100,4300],[21000,4300]], "kind": "ceiling", "service": "data" } ],
    "cooling":  [ { "id": "AC-01", "rect": [250,13720,950,250], "kw": 3.5, "role": "duty", "model": "verify" } ],   // two or more
    "sensors":  [ { "id": "SMK-01", "type": "smoke", "at": [2050,12400] } ],   // smoke | temp | leak | extinguisher
    "wifi":     { "target_dbm": -67, "min_spacing_m": 8 },   // optional: change the Wi-Fi targets
    "equipment": [
      // type: isp | load_balancer | firewall | router | core_switch | edge_switch | poe_switch | patch_panel | ups | pdu |
      //       nvr | cctv_nas | access_controller | server | hypervisor | nas | other
      { "id": "FW-01", "type": "firewall", "model": "verify", "u": 1, "rack": "RACK-01", "power_w": 60 },
      { "id": "HV-01", "type": "hypervisor", "model": "verify", "u": 2, "rack": "RACK-01", "trunk": true },  // trunk port: MGMT + SVR tagged
      { "id": "SW-01", "type": "poe_switch", "model": "verify", "u": 1, "rack": "RACK-01", "ports": 48, "uplink_ports": 4,
        "poe_budget_w": 740, "power_w": 900, "uplink": "CORE-01" },
      { "id": "UPS-01", "type": "ups", "model": "verify", "u": 2, "rack": "RACK-01", "va": 3000 }
      // "u" (rack units) and "rack" place the device in the rack elevation: patch panels and switches at the top,
      // then firewall/ISP, then NVR/servers; UPS at the bottom
    ],
    "circuits": [
      { "id": "C-SVR", "purpose": "Server room rack (UPS input)", "amps": 20, "dedicated": true },
      { "id": "C-AC",  "purpose": "Server room A/C (duty + standby)", "amps": 20, "dedicated": true }
    ],
    "rack_location_for_cable": "RACK-01",     // optional: which rack the horizontal cable runs go to
    "ceiling_height_mm": 2700                  // optional: used for cable drop allowance
  },

  "network": {
    "site_octet": 99,          // site range 10.99.0.0/16
    "gateway": "low",          // "low" = .1 (default), "high" = .254 (in a /23, the .254 of the second /24)
    "growth": 0.3, "wifi_devices_per_user": 2.5, "guest_capacity": 50,
    "vlans": [],               // empty = default standard (MGMT 10, SVR 20, SECURITY 30, STAFF-LAN 40, STAFF-WIFI 50,
                               // GUEST-WIFI 60, UNUSED 999). Add entries to change a default or add a VLAN:
                               // { "name": "STAFF-WIFI", "prefix": 22 }  or  { "id": 70, "name": "VOICE", "prefix": 24 }
    "links": [                 // device-to-device connections; ports optional (auto-assigned from uplink ports)
      { "from": "ISP-01", "to": "LB-01", "type": "1G fibre 500 Mbps" },
      { "from": "LB-01",  "to": "FW-01", "type": "1G copper" },
      { "from": "FW-01",  "to": "SW-01", "type": "10G SFP+", "from_port": "port3", "to_port": 49, "lag": "LAG1" }
    ],
    "wan":   [ { "name": "SD-WAN to HQ", "type": "IPsec over internet" } ]
  },

  "exceptions": [ { "rule": "SR-03", "reason": "why this design rule does not apply here" } ],   // optional

  "assumptions": [ "Ceiling height 2.7 m (not on drawing)" ],
  "open_questions": [ "Confirm the building riser location with the landlord" ],
  "notes": [ "Each workstation: 2 power + 1 data minimum" ]
}
```

## Field notes

- `serves` links a point to a desk, room or device label; it appears in the port map.
- VLANs are assigned automatically by device role (see `logical-network.md`). A `vlan` on an item overrides that and must name a VLAN in the plan.
- Every `links[].from` and `links[].to` must name an equipment `id`. An `equipment.uplink` is also accepted as shorthand for a link. `calc.py` warns about dangling references.
- Endpoints (points, APs, cameras, access devices) are not listed in `links`. The logical diagram groups them by VLAN under the switches automatically.
- Leave `model` as `"verify"` until the person confirms the product.
