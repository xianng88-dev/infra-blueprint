# Contributing

Bug reports, planning rules from your region and new output formats are all welcome. You don't need to write Python: corrections from people who install and run networks are just as useful.

## Before you share anything
Remove real IP ranges, public addresses, site and client names, and credentials. Use the fictitious sample (`10.99.0.0/16`, "Contoso Demo Office") to show a problem.

## Make a change
1. Fork the repo and create a branch.
2. Make the change. The scripts must run on Python 3.8 with the standard library only (`openpyxl` stays optional).
3. Run the tests and rebuild the sample:
   ```bash
   python -m unittest discover -s tests
   python scripts/build.py assets/example-plan.json --out examples/sample-office
   ```
4. Open `examples/sample-office/preview.html` and look at the drawings.
5. Open a pull request.

For a bug fix, add a test that fails without it. For a large change, open an issue first so we can agree on the approach.

## Where things live
| To change | Edit |
|---|---|
| What Claude does and asks | `SKILL.md` |
| Outlet, Wi-Fi, rack and cabling rules | `references/planning-rules.md` |
| VLAN and IP defaults | `scripts/netlib.py` and `references/logical-network.md`, together |
| Drawings | `scripts/render_svg.py` and `references/symbols.md` |
| Door, server room and Wi-Fi rules | `scripts/design.py` and `references/design-standards.md`, together |
| Consistency checks | `scripts/check.py` |

If you cite a standard, name it and paraphrase it. Don't paste text from ISO, IEC or TIA documents.

Contributions are licensed under Apache-2.0, like the rest of the project.
