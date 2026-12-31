# Design standards: building layout, server room and Wi-Fi placement

`scripts/design.py` checks every plan against these rules, and the report lists what to fix. The codes (`SR-01`) match its output.

**How far to trust this.** The numbers are common practice and typical design values. Standards are named so that you know where to look; they are paraphrased from general knowledge, not quoted, and editions change. Local building, fire, electrical and accessibility codes come first. Have an architect, M&E engineer or fire consultant confirm anything that will be built.

**Accept a finding on purpose.** Existing buildings can't always comply. Record why in `plan.json`; the finding then shows as accepted:
```json
"exceptions": [ { "rule": "SR-03", "reason": "One-rack room, landlord refused a raised floor; overhead tray used" } ]
```

## 1. Doors, windows and walls

| Code | Rule | Why |
|---|---|---|
| DR-01 | A door sits in a wall | |
| DR-02 | Single leaf 900 mm or more (about 850 mm clear). Above 1200 mm, use a double door | Wheelchair access, moving furniture |
| DR-03 | Doors of small rooms (under 50 people) swing into the room, or slide | An open leaf must not block the walkway |
| DR-04 | Exit doors swing outwards. No manual sliding doors on an exit | People must be able to push out in an emergency |
| DR-05 | The leaf opens fully without hitting a desk, column or rack | |
| DR-06 | A sliding door has a plain wall beside it, as long as the leaf | It needs somewhere to go |
| DR-07 | Every room has a door or opening | |
| WN-01 | Windows are on the outside wall and clear of doors | Use wall kind `glass` for internal glazing |
| WN-02 | Partitions meet a mullion, column or solid wall, never the middle of a pane | Can't be sealed for sound or fire |

**Choosing a door**

| Use | Usual choice |
|---|---|
| Private office with a glazed front, or a tight room | Sliding (`sliding`), 900–1000 mm |
| Meeting room | Swing into the room (`hinged`), 900 mm; it seals sound better than a slider |
| Server room | Solid fire-rated swing door, outwards, 1000 mm or wider, self-closing, with access control |
| Main entrance | Double swing (`double`), 1800 mm, outwards; or an automatic slider that breaks out or fails open |
| Pantry, copy area | Open doorway (`opening`) |
| Toilets, stores | Swing |

Copy the doors shown on the source drawing. Use this table only where you are proposing a layout. An arc is a swing door; a leaf drawn parallel to the wall is a slider. If you can't tell, say so in `open_questions`; don't default to a swing door.

**Walls:** outside or core wall about 200 mm, stud partition 100 mm, fire-rated wall 150 mm, glazed partition 100 mm.

*See:* the building code in force, the International Building Code (means of egress), ISO 21542 and local accessibility codes; ISO 7519 and national drawing standards for symbols. In Malaysia: the Uniform Building By-Laws and MS 1184.

## 2. Server room

| Code | Rule | Why |
|---|---|---|
| SR-01 | The door opens onto a main walkway, not through a pantry, office or store, with 1200 mm clear past the open door | Entry is seen by staff; equipment can be moved in |
| SR-02 | One lockable door, 1000 mm or wider, opening outwards or sliding | A rack has to fit; floor space stays clear |
| SR-03 | Raised floor with a 1:12 ramp: 150–300 mm for cabling, 450 mm or more if it carries cooling air | Tidy power and earthing, protection from small leaks |
| SR-04 | Two cooling units or more, each able to carry the full load alone (N+1), running 24/7, on separate breakers with auto-changeover. Never above a rack | One can fail or be serviced; condensate drips |
| SR-05 | 1000 mm clear in front of the rack and 600 mm behind; 1200 mm and 900 mm are better | Servers slide out from the front |
| SR-06 | Tray or trunking reaches every rack. Data and power are separate, 300 mm apart, crossing at 90° | Interference and safety |
| SR-07 | No window, and no wall shared with a pantry or toilet. No water pipes overhead | Leaks, heat, security |
| SR-08 | Access reader at the door, and a camera that can see it | A record of who entered |
| SR-09 | Smoke detector, temperature and humidity sensor, water leak sensor, and stated fire suppression | Early warning, no water on live equipment |
| SR-10 | Walls are fire-rated and run slab to slab, above the false ceiling | Fire, and nobody climbs over |

Also state these; the script can't check them:
- Keep rack inlet air at 18–27 °C. Send an alarm before it goes out of range.
- Size each cooling unit for the rack load plus UPS losses and the room itself. The report shows the figure. Check the unit's *sensible* capacity on its datasheet.
- Fire-stop every opening where tray or trunking passes through the walls.
- Bond the rack, raised floor and tray to the telecom earth bar.
- Check the floor loading for a full rack and UPS with a structural engineer.
- Use anti-static floor tiles, sealed walls and no carpet. Store nothing else in the room.

**A raised floor is not always the best answer.** For one or two racks, an overhead tray on a sealed anti-static floor is common and cheaper. This skill asks for a raised floor by default; use an exception when there is a good reason.

*See:* ANSI/TIA-569 (telecom spaces and pathways), ANSI/TIA-942 and ISO/IEC 22237 (data centres), ANSI/BICSI 002, ASHRAE TC 9.9 thermal guidelines, ISO/IEC 14763-2 (cabling installation), ISO/IEC 30129 (telecom bonding), NFPA 75, ISO/IEC 27001 Annex A.7 (physical controls).

## 3. Wi-Fi access points

| Code | Rule | Why |
|---|---|---|
| WF-01 | At least 95% of the working area at −67 dBm or better on 5 GHz | Voice and video calls hold up |
| WF-02 | APs 8 m or more apart. In open offices 10–15 m is typical | Closer APs share air time and make devices roam badly |
| WF-03 | 1 m or more from walls and columns, never inside the server room | Reflections, blocked signal |
| WF-04 | No more than about 30 people per AP | Capacity runs out before coverage |

**How to place them**
1. Start with one AP per 100–150 m², or one per 30 people, whichever is more.
2. Stagger them (zigzag, not a straight line) so that each covers a different zone.
3. Mount them in the open ceiling where people sit. Keep clear of luminaires, metal ducts and tray.
4. Run `build.py` and look at `wifi.svg`. Move an AP towards any weak area before you add another one.
5. Aim for a second AP at −75 dBm or better everywhere, so that devices can roam.
6. Give neighbouring APs different channels.

The prediction uses distance loss in the style of ITU-R P.1238 plus typical losses per wall (stud partition 4 dB, glass 3 dB, fire-rated 8 dB, core wall 12 dB). Coated glass and reinforced concrete lose far more. **It is an estimate, not a survey.** Do a site survey before installation where you can, and always after it. Change the targets under `it.wifi` in `plan.json`.

*See:* TIA TSB-162 and ISO/IEC TR 24704 (cabling for wireless access points), the vendor's design guide for the exact AP model.
