"""R1730: atech_hw - the Atech hardware placed from the product plan.

    cd addon/AcadAgent/tests && python3 -m unittest test_hw_r1730

Plain Python here: the plan side of atech_hw (reading plan.json, refusing
an unsettled plan, fitted_after from the assembly order), the ribbon
router on a hand-made obstacle (pure numpy), the fit table and the kit
agreeing (R1730 drift), and that atech_hw types no fit or cable number
of its own. Under freecadcmd (skipped without it): fc_hw_r1730.py measures
every fixture and breaks each one (sabotage), and the three proof
products in tests/data/hw_r1730/ go through the real ./check.
"""
import json
import math
import os
# R1766: the hardware calls keep what they drew beside plan.json. Here the
# plans are read from tests/data, which must stay as it is.
os.environ["ATECH_HW_CACHE_OFF"] = "1"
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
PROOFS = os.path.join(HERE, "data", "hw_r1730")
sys.path.insert(0, KIT)
sys.path.insert(0, ADDON)

try:
    import numpy as np
except ImportError:                                     # pragma: no cover
    np = None

import atech_fit  # noqa: E402
import atech_hw as hw  # noqa: E402
import p2p_plan as P  # noqa: E402

PRODUCTS = ("car", "lamp", "gadget")


def _plan(name):
    with open(os.path.join(PROOFS, name, "plan.json"), encoding="utf-8") as fh:
        return json.load(fh)


class Plan(unittest.TestCase):

    def test_the_proofs_plans_are_settled(self):
        for name in PRODUCTS:
            p = hw.use_plan(os.path.join(PROOFS, name))
            self.assertEqual(P.errors(p), [], name)
            raw = P.clean(_plan(name))
            # what the build follows is plan.json's own ports, not new ones
            self.assertEqual({m["id"]: m["ports"] for m in p["modules"]},
                             {m["id"]: m["ports"] for m in raw["modules"]}, name)

    def test_intent_lists_what_the_plan_fits_after(self):
        """intent.json "fitted_after" of each proof is hw.fitted_after():
        the parts that go on after a module plugged into the board."""
        for name in PRODUCTS:
            hw.use_plan(os.path.join(PROOFS, name))
            with open(os.path.join(PROOFS, name, "intent.json"), encoding="utf-8") as fh:
                intent = json.load(fh)
            self.assertEqual(intent["fitted_after"], hw.fitted_after(), name)

    def test_fitted_after_follows_the_order(self):
        d = _plan("car")
        hw.use_plan(d)
        got = hw.fitted_after()
        self.assertNotIn("Chassis", got)            # in place before the motors
        self.assertIn("Body", got)
        self.assertEqual([x for x in got if x.startswith("Screw")],
                         ["Screw_%d" % i for i in range(1, 5)])
        # the body moved before every module: nothing comes after a module
        # but the screws and wheels
        d2 = json.loads(json.dumps(d))
        d2["assembly"] = ["chassis", "board", "body", "power", "motor_l", "motor_r", "eye",
                          "lamp_l", "lamp_r", "screw", "rim_l", "tyre_l", "rim_r", "tyre_r"]
        hw.use_plan(d2)
        self.assertNotIn("Body", hw.fitted_after())
        self.assertIn("Screw_1", hw.fitted_after())

    def test_an_unsettled_plan_is_refused(self):
        d = _plan("lamp")
        d["modules"][0]["ports"] = []               # the light has no port
        with self.assertRaises(hw.PlanError) as cm:
            hw.use_plan(d)
        self.assertIn("not settled", str(cm.exception))
        self.assertIn("glow given port", str(cm.exception))

    def test_a_plan_without_power_is_refused(self):
        d = _plan("lamp")
        d["modules"] = [m for m in d["modules"] if m["module"] != "usbc"]
        d["assembly"] = [x for x in d["assembly"] if x != "power"]
        with self.assertRaises(hw.PlanError) as cm:
            hw.use_plan(d)
        self.assertIn("USB-C", str(cm.exception))

    def test_a_plan_with_errors_is_refused(self):
        d = _plan("lamp")
        d["joints"] = []                            # nothing holds anything
        with self.assertRaises(hw.PlanError) as cm:
            hw.use_plan(d)
        self.assertIn("error", str(cm.exception))

    def test_no_plan_json_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(hw.PlanError) as cm:
                hw.use_plan(d)
        self.assertIn("plan.json", str(cm.exception))

    def test_module_and_part_labels(self):
        hw.use_plan(_plan("car"))
        self.assertEqual(hw.module("eye")["ports"], [7])
        self.assertEqual(hw.part_labels("screw"), ["Screw_%d" % i for i in range(1, 5)])
        with self.assertRaises(hw.PlanError):
            hw.module("nose")


def _seg_points(pts, step=0.5):
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(2, int(math.ceil(np.linalg.norm(b - a) / step)))
        out += [a + (b - a) * t for t in np.linspace(0.0, 1.0, n)]
    return np.array(out)


def _box_dist(P, lo, hi):
    """Distance of points P to the box lo..hi (0 inside): measured here,
    not with the router's own grid."""
    d = np.maximum(np.maximum(lo - P, P - hi), 0.0)
    return np.linalg.norm(d, axis=1)


def _box_tris(lo, hi):
    c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    F = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6),
         (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return c[np.array(F)]


@unittest.skipIf(np is None, "numpy")
class Route(unittest.TestCase):
    """The router finds a way round a wall; the measure of that way is
    taken here, independently, and is seen to fail on the way the router
    gives when it is not told about the wall (sabotage)."""
    START = np.array([0.0, 0.0, 0.0])
    END = np.array([60.0, 0.0, 0.0])
    OUT0 = np.array([1.0, 0.0, 0.0])
    OUT1 = np.array([1.0, 0.0, 0.0])        # the module beyond `end`, pins toward -X
    LO = np.array([27.0, -30.0, -8.0])
    HI = np.array([33.0, 30.0, 8.0])

    def path(self, way):
        return _seg_points([self.START] + [np.array(w) for w in way] + [self.END])

    def test_a_free_run_needs_no_waypoint(self):
        way, info = hw.route(self.START, self.END, self.OUT0, -self.OUT1)
        self.assertEqual(way, [], info)

    def test_round_a_wall(self):
        way, info = hw.route(self.START, self.END, self.OUT0, -self.OUT1,
                             [_box_tris(self.LO, self.HI)], soft=8.0)
        self.assertTrue(way, info)
        d = _box_dist(self.path(way), self.LO, self.HI)
        self.assertGreater(float(d.min()), 1.5, (way, info))

    def test_sabotage_the_wall_left_out(self):
        way, _info = hw.route(self.START, self.END, self.OUT0, -self.OUT1, [])
        d = _box_dist(self.path(way), self.LO, self.HI)
        self.assertEqual(float(d.min()), 0.0)        # straight through the wall

    def test_no_way_at_all(self):
        # a closed box round the end: nothing gets in
        lo, hi = self.END - 20.0, self.END + 20.0
        tris = [_box_tris(lo, hi)]
        way, info = hw.route(self.START, self.END, self.OUT0, -self.OUT1,
                             tris, carve=2.0, margin=12.0)
        # the end is inside a closed shell: the grid path cannot reach it
        self.assertIsNone(way, info)
        self.assertIn("no free way", info.get("why", ""))


class FitAndKitAgree(unittest.TestCase):
    """R1730 drift: the numbers the kit draws with come from the fit table."""

    def test_boss_rule_reads_as_printed(self):
        self.assertEqual(atech_fit.value("boss_od_rule"), "max(2.5d, 5.0)")
        self.assertEqual(atech_fit.boss_od(2.0), 5.0)
        self.assertEqual(atech_fit.boss_od(3.0), 7.5)
        self.assertEqual(atech_fit.boss_od(2.5), 6.25)

    def test_boss_rule_is_what_screw_boss_draws(self):
        with open(os.path.join(KIT, "atech_detail.py"), encoding="utf-8") as fh:
            src = fh.read()
        body = src[src.index("def screw_boss("):src.index("def _infer_axis(")]
        self.assertIn("od = boss_od(d)", body)
        self.assertNotRegex(body, r"od = \d")
        self.assertNotIn("2.2 * d", src[src.index("def screw_through("):])

    def test_split_default_is_a_kit_applied_lip(self):
        self.assertIn("lip_loose", atech_fit.KIT_APPLIED)
        self.assertNotIn("lip_friction", atech_fit.KIT_APPLIED)
        with open(os.path.join(KIT, "atech_form.py"), encoding="utf-8") as fh:
            src = fh.read()
        import ast
        fn = next(n for n in ast.walk(ast.parse(src))
                  if isinstance(n, ast.FunctionDef) and n.name == "split")
        names = [a.arg for a in fn.args.args]
        default = fn.args.defaults[names.index("clearance") - (len(names) - len(fn.args.defaults))]
        # the agreed signature shows the number; it is the table's
        self.assertEqual(ast.literal_eval(default), atech_fit.value("lip_loose"))

    def test_snap_default_limit_is_the_table(self):
        with open(os.path.join(KIT, "atech_cad.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("max_strain=SNAP_STRAIN_TABLE):", src)
        self.assertEqual(atech_fit.value("snap_strain")[atech_fit.value("material")], 0.015)

    def test_printed_values_carry_their_source(self):
        for key in ("pocket_clear", "pocket_corner_r", "board_recess_clear",
                    "module_floor_gap"):
            val, tag, note = atech_fit.FIT[key]
            self.assertIn("P", tag.split("/"), key)
            self.assertTrue(atech_fit.source(key), key)
        self.assertEqual(atech_fit.value("pocket_clear"), 0.90)
        self.assertEqual(atech_fit.value("pocket_corner_r"), 2.2)
        self.assertEqual(atech_fit.value("board_recess_clear"), 0.60)
        # the module pocket's 0.4 that bound and the recess's 0.3 that did
        # not fit are in the records, so a later reader sees why
        self.assertIn("0.4 per side", atech_fit.SOURCES["pocket_clear"]["result"])
        self.assertIn("0.3", atech_fit.SOURCES["board_recess_clear"]["result"])

    def test_render_tables_still_fit(self):
        out = atech_fit.render_tables()
        self.assertLess(len(out), 2600, len(out))
        self.assertNotRegex(out, r"(^|[\s;-])lip_loose ")


class NoNumbersOfItsOwn(unittest.TestCase):
    """atech_hw reads the fit table, atech_ports and p2p_plan; it types
    neither a clearance nor the cable's length."""

    def setUp(self):
        with open(os.path.join(KIT, "atech_hw.py"), encoding="utf-8") as fh:
            self.src = fh.read()

    def test_the_cable_length_is_p2p_plans(self):
        self.assertEqual(hw.reach_mm(), P.cable_reach_mm())
        import ast
        nums = {node.value for node in ast.walk(ast.parse(self.src))
                if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
                and not isinstance(node.value, bool)}
        # the stock cable, its reach, the printed pocket corner,
        # the USB-C opening and plug: numbers only the fit table and
        # p2p_plan hold
        for n in (80, 72, 2.2, 13.5, 12.35, 6.5, 3.25):
            self.assertNotIn(n, nums)

    def test_windows_safe(self):
        self.assertNotIn("os.system", self.src)
        self.assertNotIn("/tmp", self.src)
        for m in re.finditer(r"\bopen\(", self.src):
            line = self.src[m.start():self.src.index("\n", m.start())]
            self.assertIn("encoding", line, line)


def _freecadcmd():
    fc = os.environ.get("ATECH_FREECADCMD")
    if fc and os.path.isfile(fc):
        return fc
    try:
        from acadagent import sandbox
        return sandbox.find_freecadcmd()
    except Exception:                                   # noqa: BLE001
        return None


def _need_fc(test):
    fc = _freecadcmd()
    if fc is None:
        if os.environ.get("ATECH_REQUIRE_FREECADCMD") == "1":
            test.fail("no freecadcmd")
        test.skipTest("bundled freecadcmd not found")
    return fc


class Fixtures(unittest.TestCase):

    def test_fc_fixtures_measured_and_sabotaged(self):
        fc = _need_fc(self)
        p = subprocess.run([fc, os.path.join(HERE, "fc_hw_r1730.py")],
                           capture_output=True, text=True, timeout=1500,
                           cwd=tempfile.gettempdir(),
                           env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        out = p.stdout + p.stderr
        self.assertIn("ATECH_HW_R1730=0", out, out[-4000:])
        self.assertGreaterEqual(out.count("\nPASS "), 40, out[-4000:])


class Proofs(unittest.TestCase):
    """The three hand-written products pass the real ./check, every cable
    within the stock cable's reach (measured in the model, AtechCableLength)."""

    def check(self, name):
        fc = _need_fc(self)
        with tempfile.TemporaryDirectory() as ws:
            for f in ("model.py", "plan.json", "intent.json"):
                shutil.copyfile(os.path.join(PROOFS, name, f), os.path.join(ws, f))
            repo = os.path.dirname(os.path.dirname(ADDON))
            libs = [d for d in (os.path.join(repo, "projects"), os.path.join(ADDON, "projects"))
                    if os.path.isdir(d)]
            env = dict(os.environ, ATECH_CHECK_SCRIPT=os.path.join(ws, "model.py"),
                       ATECH_CHECK_PNG="", ATECH_CHECK_TIMEOUT="600",
                       ATECH_CHECK_PATH=os.pathsep.join(libs),
                       QT_QPA_PLATFORM="offscreen")
            env.setdefault("ATECH_ARTIFACTS", os.path.join(repo, "models"))
            env.pop("ATECH_CHECK_DIGEST", None)
            p = subprocess.run([fc, os.path.join(KIT, "check.py")], env=env, cwd=ws,
                               capture_output=True, text=True, timeout=1500)
        out = p.stdout + p.stderr
        last = [ln for ln in out.splitlines() if ln.startswith("CHECK ")]
        self.assertTrue(last and last[-1].startswith("CHECK PASS"), out[-4000:])
        line = next(ln for ln in out.splitlines() if ln.startswith("ATECH_CHECK="))
        res = json.loads(line[len("ATECH_CHECK="):])
        plan = P.clean(_plan(name))
        lengths = [c["length"] for m in res["atech"]["modules"] for c in m.get("cables") or []]
        self.assertEqual(len(lengths), len([m for m in plan["modules"] if m["link"] == "cable"]))
        for L in lengths:
            self.assertLessEqual(L, P.cable_reach_mm())
        probs, _notes = P.compare(plan, {"modules": res["atech"]["modules"],
                                         "parts": [o["label"] for o in res["objects"]]})
        self.assertEqual(probs, [], name)
        return res

    def test_car(self):
        self.check("car")

    def test_lamp(self):
        self.check("lamp")

    def test_gadget(self):
        self.check("gadget")


if __name__ == "__main__":
    unittest.main()
