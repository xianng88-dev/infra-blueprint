"""Planner tests. Standard library only: python -m unittest discover -s tests"""
import copy, ipaddress, json, os, sys, tempfile, unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import calc, check, netlib, render_svg  # noqa: E402

with open(os.path.join(ROOT, "assets", "example-plan.json"), encoding="utf-8") as f:
    EXAMPLE = json.load(f)


def plan(**network):
    p = copy.deepcopy(EXAMPLE)
    p["network"].update(network)
    return p


def vlan(p, name):
    return netlib.vlan_by_name(netlib.plan_vlans(p))[name]


class Addressing(unittest.TestCase):
    def test_defaults(self):
        v = vlan(plan(), "STAFF-LAN")
        self.assertEqual((v["subnet"], v["gateway"], v["dhcp_start"], v["dhcp_end"]),
                         ("10.99.40.0/23", "10.99.40.1", "10.99.40.100", "10.99.41.250"))

    def test_high_gateway_is_outside_dhcp(self):
        p = plan(gateway="high")
        self.assertEqual(vlan(p, "MGMT")["gateway"], "10.99.10.254")
        self.assertEqual(vlan(p, "STAFF-LAN")["gateway"], "10.99.41.254")
        self.assertEqual(check.problems(p), [])

    def test_small_subnets_stay_inside_their_block(self):
        for prefix in (25, 26, 27, 28):
            p = plan(vlans=[{"id": 70, "name": "IOT", "prefix": prefix}])
            v = vlan(p, "IOT")
            net = ipaddress.ip_network(v["subnet"])
            lo, hi = ipaddress.ip_address(v["dhcp_start"]), ipaddress.ip_address(v["dhcp_end"])
            self.assertTrue(lo in net and hi in net and lo < hi, (prefix, v))
            self.assertEqual(check.problems(p), [], prefix)

    def test_statics_never_leave_a_shrunken_vlan(self):
        p = plan(vlans=[{"id": 30, "name": "SECURITY", "prefix": 27}])
        self.assertEqual(check.problems(p), [])
        self.assertTrue(any("CAM-01" in w for w in calc.analyse(p)["warnings"]))


class Checks(unittest.TestCase):
    def test_example_is_clean(self):
        self.assertEqual(check.problems(plan()), [])
        self.assertEqual(calc.analyse(plan())["warnings"], [])

    def test_gateway_inside_dhcp_is_caught(self):
        p = plan(vlans=[{"id": 40, "name": "STAFF-LAN", "gateway": "10.99.40.200"}])
        self.assertTrue(any("gateway" in x for x in check.problems(p)))

    def test_overlap_is_caught(self):
        p = plan(vlans=[{"id": 70, "name": "IOT", "subnet": "10.99.40.0/24"}])
        self.assertTrue(any("overlap" in x for x in check.problems(p)))

    def test_duplicate_id_is_caught(self):
        p = plan()
        p["it"]["aps"][1]["id"] = p["it"]["aps"][0]["id"]
        self.assertTrue(any("more than once" in x for x in check.problems(p)))

    def test_no_free_port_is_caught(self):
        p = plan()
        for e in p["it"]["equipment"]:
            if e["id"] == "SW-01":
                e["ports"] = 8
            if e["id"] == "SW-02":
                e["ports"] = 4
        self.assertTrue(any("no switch port" in x for x in check.problems(p)))


def network(n_access, n_core):
    """The sample with a core tier (each core has its own servers) above n access switches."""
    p = plan(links=[])
    it = p["it"]
    base = [e for e in it["equipment"] if e["type"] not in netlib.SWITCH_TYPES + ("nas", "nvr", "ups")]
    cores = [{"id": f"CORE-{i}", "type": "core_switch", "ports": 24} for i in range(n_core)]
    acc = [{"id": f"ACC-{i}", "type": "poe_switch", "ports": 24, "poe_budget_w": 370} for i in range(n_access)]
    srv = [{"id": f"SRV-{i:03d}", "type": t} for i, t in enumerate(["server", "nas", "nvr", "ups", "pdu"] * 34)]
    it["equipment"] = base + cores + acc + srv[: n_access * 22]
    p["network"]["links"] = [{"from": "FW-01", "to": c["id"]} for c in cores] + \
        [{"from": cores[i % n_core]["id"], "to": s["id"]} for i, s in enumerate(acc)]
    return p


class PhysicalDrawing(unittest.TestCase):
    def boxes(self, p):
        with tempfile.TemporaryDirectory() as d:
            render_svg.physical_network(calc.analyse(p), d)
            root = ET.parse(os.path.join(d, "physical-network.svg")).getroot()
        rects = [[float(r.get(k)) for k in ("x", "y", "width", "height")] for r in root.iter("{http://www.w3.org/2000/svg}rect")]
        return float(root.get("width")), float(root.get("height")), [r for r in rects if r[2] >= 200 and r[3] in (42, 52)]

    def assert_clean(self, p):
        w, h, b = self.boxes(p)
        self.assertGreater(len(b), 5)
        for i, (x, y, bw, bh) in enumerate(b):
            self.assertTrue(x >= 0 and y >= 0 and x + bw <= w and y + bh <= h, f"box off the page: {b[i]} on {w}x{h}")
            for x2, y2, w2, h2 in b[i + 1:]:
                self.assertFalse(x < x2 + w2 and x2 < x + bw and y < y2 + h2 and y2 < y + bh, f"overlap: {b[i]} and {(x2, y2, w2, h2)}")

    def test_switches_side_by_side(self):
        self.assert_clean(plan())

    def test_core_with_access_switches(self):
        for n_access, n_core in ((1, 1), (3, 1), (7, 1), (4, 2)):
            self.assert_clean(network(n_access, n_core))


class Credit(unittest.TestCase):
    FILES = ("floorplan.svg", "physical-network.svg", "logical.svg", "rack.svg")

    def draw(self, p, *flags):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "plan.json")
            with open(src, "w", encoding="utf-8") as f:
                json.dump(p, f)
            argv, out = sys.argv, sys.stdout
            sys.argv = ["render_svg.py", src, "--out", d] + list(flags)
            try:
                with open(os.devnull, "w") as sys.stdout:
                    render_svg.main()
            finally:
                sys.argv, sys.stdout = argv, out
            res = []
            for n in self.FILES:
                with open(os.path.join(d, n), encoding="utf-8") as f:
                    res.append("Made with Infra Blueprint" in f.read())
            return res

    def test_on_by_default(self):
        self.assertEqual(self.draw(plan()), [True] * 4)

    def test_can_be_turned_off(self):
        p = plan()
        p["project"]["credit"] = False
        self.assertEqual(self.draw(p), [False] * 4)
        self.assertEqual(self.draw(plan(), "--no-credit"), [False] * 4)


if __name__ == "__main__":
    unittest.main()
