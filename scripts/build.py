#!/usr/bin/env python3
"""One command for everything: checks, network documentation and drawings.

Usage: python build.py plan.json --out out/

Runs calc.py (report, port map, BOM), netdoc.py (VLAN/IP/switch-port workbook + CSVs) and
render_svg.py (floor plan, physical network, logical network, rack elevation, preview), then
design.py (doors, windows, server room, Wi-Fi placement) and check.py (VLANs, IP addresses and switch ports must not contradict each other).
"""
import argparse, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--out", default="out")
    ap.add_argument("--no-credit", action="store_true", help="leave the Infra Blueprint credit line off the drawings")
    a = ap.parse_args()
    for script in ("calc.py", "netdoc.py", "render_svg.py"):
        print(f"== {script}", flush=True)
        r = subprocess.run([sys.executable, os.path.join(HERE, script), a.plan, "--out", a.out] +
                           (["--no-credit"] if a.no_credit and script == "render_svg.py" else []))
        if r.returncode:
            return r.returncode
    print("== design.py", flush=True)
    subprocess.run([sys.executable, os.path.join(HERE, "design.py"), a.plan])
    print("== check.py", flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), a.plan])
    if r.returncode:
        print("\nFix the errors above before you use these drawings.")
        return r.returncode
    print(f"\nDone. Open {os.path.join(a.out, 'preview.html')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
