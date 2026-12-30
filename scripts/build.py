#!/usr/bin/env python3
"""One command for everything: checks, network documentation and drawings.

Usage: python build.py plan.json --out out/

Runs calc.py (report, port map, BOM), netdoc.py (VLAN/IP/switch-port workbook + CSVs) and
render_svg.py (floor plan, physical network, logical network, rack elevation, preview).
"""
import argparse, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--out", default="out")
    a = ap.parse_args()
    for script in ("calc.py", "netdoc.py", "render_svg.py"):
        print(f"== {script}")
        r = subprocess.run([sys.executable, os.path.join(HERE, script), a.plan, "--out", a.out])
        if r.returncode:
            return r.returncode
    print(f"\nDone. Open {os.path.join(a.out, 'preview.html')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
