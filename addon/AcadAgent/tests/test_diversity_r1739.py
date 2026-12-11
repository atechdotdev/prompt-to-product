"""R1739 (G6): the same request must not give the same design every time.

Two halves:
  - the plan turn's starting points (p2p_flow.LENSES): three, drawn by a
    number that is kept, the same number the same draw;
  - the measure (tests/eval/silhouette.py): how alike two built designs
    are, from their geometry.

The measure's records in data/silhouette_r1739 are real builds of
2026-12-09: two runs of "a small box ... for my earbuds" that came out as
the same pebble (box_cad1, box_cad4), and a car (saved_car).

Needs Pillow (the app's Python has it); no FreeCAD.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
sys.path.insert(0, ADDON)
sys.path.insert(0, os.path.join(ADDON, "acadagent", "agent_kit"))
sys.path.insert(0, os.path.join(HERE, "eval"))

import p2p_flow as F                         # noqa: E402

try:
    import PIL                               # noqa: F401
    import silhouette as S                   # noqa: E402
except ImportError:                          # pragma: no cover
    S = None

DATA = os.path.join(HERE, "data", "silhouette_r1739")


def rec(name):
    with open(os.path.join(DATA, name + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


def box(x, y, z, at=(0.0, 0.0, 0.0)):
    """The twelve triangles of a box."""
    a, b, c = at
    p = [(a + i * x, b + j * y, c + k * z) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    quads = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4),
             (1, 3, 7, 5)]
    out = []
    for q in quads:
        out += [(p[q[0]], p[q[1]], p[q[2]]), (p[q[0]], p[q[2]], p[q[3]])]
    return out


def wedge(x, y, z, flip=False):
    """A ramp: full height at one end of its length, nothing at the other."""
    hi, lo = (0.0, x) if not flip else (x, 0.0)
    a, b = (hi, 0.0, 0.0), (hi, y, 0.0)
    c, d = (lo, 0.0, 0.0), (lo, y, 0.0)
    e, f = (hi, 0.0, z), (hi, y, z)
    return [(a, c, e), (b, d, f), (a, b, f), (a, f, e), (c, d, f), (c, f, e),
            (a, b, d), (a, d, c)]


class Lenses(unittest.TestCase):
    def test_three_different_ones_and_the_same_number_draws_the_same(self):
        a = F.draw_lenses(7)
        self.assertEqual(len(a), F.DIRECTIONS)
        self.assertEqual(len({k for k, _t in a}), F.DIRECTIONS)
        self.assertEqual(a, F.draw_lenses(7))
        self.assertEqual(a, F.draw_lenses("7"))

    def test_the_draw_is_pinned(self):
        # the same number must give the same draw on every machine: a
        # repeat of a run, and a bug report, depend on it
        self.assertEqual([k for k, _t in F.draw_lenses(1)], ['creature', 'chunky', 'tall'])
        self.assertEqual([k for k, _t in F.draw_lenses(2026)], ['low', 'twin', 'ribbed'])
        keys = [tuple(k for k, _t in F.draw_lenses(n)) for n in range(1, 41)]
        self.assertGreaterEqual(len(set(keys)), 38, "the numbers draw alike")
        first = {k[0] for k in keys}
        self.assertGreaterEqual(len(first), 12, "the first direction is always the same few")

    def test_the_pool(self):
        keys = [k for k, _t in F.LENSES]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertGreaterEqual(len(keys), 20)
        text = " ".join(t for _k, t in F.LENSES).lower()
        # shapes only: no product, module or mechanism is named
        import re
        for word in ("car", "robot", "lamp", "motor", "sensor", "wheel", "hinge",
                     "screw", "usb", "board", "cable", "port"):
            self.assertIsNone(re.search(r"\b%ss?\b" % word, text), word)

    def test_the_plan_message_carries_them(self):
        m = F.plan_message("a car", seed=7)
        self.assertIn(F.LENS_HEAD, m)
        for i, (_k, t) in enumerate(F.draw_lenses(7)):
            self.assertIn("%s. %s" % ("abc"[i], t), m)
        self.assertLess(m.index(F.LENS_HEAD), m.index(F.PLAN_TAIL))
        self.assertTrue(F.is_plan_turn(m))
        self.assertIn("the modules and how it works stay", m)
        self.assertNotIn(F.LENS_HEAD, F.plan_message("a car"))

    def test_the_number_is_kept_with_the_chat(self):
        ws = tempfile.mkdtemp(prefix="atech-r1739-")
        self.addCleanup(shutil.rmtree, ws, True)
        n = F.plan_seed(ws, env={})
        self.assertEqual(F.load_record(ws)["seed"], n)
        self.assertEqual(F.plan_seed(ws, env={}), n, "a plan made again keeps its draw")
        self.assertEqual(F.plan_seed(ws, env={"ATECH_PLAN_SEED": "42"}), 42)
        self.assertEqual(F.load_record(ws)["seed"], 42)
        # the record's other fields survive
        F.save_choice(ws, {"q": "a"}, {"id": "a", "name": "x"}, 1)
        self.assertEqual(F.load_record(ws)["seed"], 42)

    def test_the_app_draws_unless_switched_off(self):
        from acadagent import build
        ws = tempfile.mkdtemp(prefix="atech-r1739-")
        self.addCleanup(shutil.rmtree, ws, True)
        old = os.environ.pop("ATECH_PROMPT_OFF", None)
        try:
            self.assertIn(F.LENS_HEAD, build.plan_message(ws, "a car"))
            os.environ["ATECH_PROMPT_OFF"] = "lenses"
            self.assertNotIn(F.LENS_HEAD, build.plan_message(ws, "a car"))
        finally:
            os.environ.pop("ATECH_PROMPT_OFF", None)
            if old is not None:
                os.environ["ATECH_PROMPT_OFF"] = old


@unittest.skipIf(S is None, "Pillow is not installed in this Python")
class Measure(unittest.TestCase):
    def test_a_design_is_itself(self):
        a = S.describe(wedge(100, 60, 40), "a")
        c = S.compare(a, a)
        self.assertEqual(c["outline_mean"], 1.0)
        self.assertEqual(c["proportion_diff"], 0.0)
        self.assertTrue(c["same"])

    def test_turned_or_mirrored_it_is_the_same_design(self):
        a = S.describe(wedge(100, 60, 40), "a")
        mirrored = S.describe(wedge(100, 60, 40, flip=True), "b")
        c = S.compare(a, mirrored)
        self.assertGreater(c["outline_mean"], 0.95)
        self.assertEqual(c["mirror"], "length")
        self.assertTrue(c["same"])
        # the same wedge drawn along Y, and moved
        turned = S.describe([tuple((p[1] + 30, p[0] - 5, p[2] + 2) for p in t)
                             for t in wedge(100, 60, 40)], "c")
        self.assertTrue(turned["turned"])
        self.assertTrue(S.compare(a, turned)["same"])

    def test_scale_does_not_matter_proportions_do(self):
        a = S.describe(wedge(100, 60, 40), "a")
        big = S.describe(wedge(200, 120, 80), "b")
        self.assertTrue(S.compare(a, big)["same"])
        self.assertEqual(S.compare(a, big)["size_ratio"], 2.0)
        tall = S.describe(wedge(100, 60, 80), "c")
        c = S.compare(a, tall)
        self.assertGreater(c["outline_mean"], 0.95, "the outline, stretched, is the same")
        self.assertEqual(c["proportion_diff"], 0.5)
        self.assertFalse(c["same"])

    def test_a_wedge_is_not_a_box(self):
        c = S.compare(S.describe(wedge(100, 60, 40), "a"), S.describe(box(100, 60, 40), "b"))
        self.assertLess(c["outline"]["side"], 0.1)
        self.assertEqual(c["outline"]["top"], 1.0)
        self.assertEqual(c["outline_least"], c["outline"]["side"])
        self.assertFalse(c["same"], "alike from above and the front is not the same design")
        # the plain overlap would have called them half alike
        self.assertGreater(c["iou"]["side"], 0.45)

    def test_two_boxes_are_the_same_whatever_is_left_of_the_grid(self):
        c = S.compare(S.describe(box(100, 60, 40), "a"), S.describe(box(50, 30, 20), "b"))
        self.assertEqual(c["outline_mean"], 1.0)
        self.assertTrue(c["same"])

    def test_nothing_to_measure(self):
        with self.assertRaises(ValueError):
            S.describe([])
        with self.assertRaises(ValueError):
            S.describe([((0, 0, 0), (1, 0, 0), (0, 1, 0))])

    def test_the_real_builds(self):
        cad1, cad4, car = rec("box_cad1"), rec("box_cad4"), rec("saved_car")
        same = S.compare(cad1, cad4)
        self.assertTrue(same["same"], same)
        self.assertGreater(same["outline_least"], 0.6)
        for b in (cad1, cad4):
            other = S.compare(b, car)
            self.assertFalse(other["same"], other)
            self.assertLess(other["outline_least"], 0.35)
        tab = S.table([cad1, cad4, car])
        self.assertEqual(len(tab["pairs"]), 3)
        self.assertEqual(tab["same_pairs"], 1)
        self.assertFalse(tab["distinct"])
        self.assertIn("NOT all different", S.text(tab))
        self.assertTrue(S.table([cad1, car])["distinct"])

    def test_a_picture_in_text(self):
        art = S.ascii_art(S.describe(wedge(100, 60, 40), "a"), "side", cols=20)
        rows = art.splitlines()
        self.assertEqual(len(rows), 10)
        self.assertTrue(rows[-1].count("#") > rows[0].count("#"))


if __name__ == "__main__":
    unittest.main()
