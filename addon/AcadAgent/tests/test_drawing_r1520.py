"""R1520: drawing sheets (acadagent/drawing.py), the parts that need no
FreeCAD: the scale, file names, hole grouping, the title block and the
colour rule. The sheets themselves (TechDraw, the bracket example, the
budgets, the pack) are tested by fc_drawing_r1520.py under freecadcmd; the
last class here runs it and reads its marker line.

    python -m unittest test_drawing_r1520
"""
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
if ADDON not in sys.path:
    sys.path.insert(0, ADDON)

from acadagent import drawing as D  # noqa: E402

SRC = os.path.join(ADDON, "acadagent", "drawing.py")
#: the UI lint's colour literal (SPEC-ui J.1, L1)
HEX = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b|rgba?\(|QColor\(\s*\d")


def colour_findings(text):
    """Lines with a colour literal and no `# design-ok:` escape."""
    return [(i, ln) for i, ln in enumerate(text.splitlines(), 1)
            if HEX.search(ln) and "# design-ok:" not in ln]


def half(r, axis, c, t0, t1, through=True, span=math.pi):
    return {"r": r, "a": axis, "c": c, "t0": t0, "t1": t1, "through": through, "span": span}


def bracket_faces():
    """The bracket example's holes as two half cylinders each (as OCCT
    makes them): 4 x 4.5 along z (drilled down, axis -Z), 2 x 4.5 along x."""
    out = []
    for x in (25.0, 48.0):
        for y in (10.0, 30.0):
            out.append(half(2.25, (0, 0, -1), (x, y, 5.0), 0.0, 5.0))
            out.append(half(2.25, (0, 0, 1), (x, y, 0.0), 0.0, 5.0))
    for y in (10.0, 30.0):
        out.append(half(2.25, (1, 0, 0), (0.0, y, 25.0), 0.0, 5.0))
        out.append(half(2.25, (1, 0, 0), (2.0, y, 25.0), -2.0, 3.0))
    return out


class Scale(unittest.TestCase):
    def test_bracket_is_one_to_one(self):
        # front 60 x 35, top 60 x 40, right 40 x 35: 100 + 30 <= 187 and 75 + 30 <= 160
        self.assertEqual(D.choose_scale((60, 35), (60, 40), (40, 35)), 1)

    def test_small_and_big(self):
        self.assertEqual(D.choose_scale((10, 8), (10, 6), (6, 8)), 5)
        self.assertEqual(D.choose_scale((40, 30), (40, 20), (20, 30)), 2)
        self.assertEqual(D.choose_scale((500, 300), (500, 200), (200, 300)), 0.2)
        self.assertEqual(D.choose_scale((9000, 9000), (9000, 9000), (9000, 9000)), 0.05)

    def test_the_largest_that_fits(self):
        avail_w = D.SHEET_W - 2 * D.MARGIN - D.TABLE_W
        avail_h = D.SHEET_H - 2 * D.MARGIN - D.TITLE_H
        self.assertEqual((avail_w, avail_h), (187.0, 160.0))
        for fw in (3, 17, 60, 90, 140, 400, 1500):
            for fh in (2, 25, 70, 300):
                for d in (4, 40, 120):
                    s = D.choose_scale((fw, fh), (fw, d), (d, fh))
                    fits = (fw + d) * s + 2 * D.GAP <= avail_w and (d + fh) * s + 2 * D.GAP <= avail_h
                    if s != D.SCALES[-1]:
                        self.assertTrue(fits, (fw, fh, d, s))
                    bigger = [x for x in D.SCALES if x > s]
                    if bigger:
                        b = min(bigger)
                        self.assertFalse((fw + d) * b + 2 * D.GAP <= avail_w
                                         and (d + fh) * b + 2 * D.GAP <= avail_h, (fw, fh, d, s))

    def test_scale_text(self):
        self.assertEqual([D.scale_text(s) for s in D.SCALES],
                         ["5:1", "2:1", "1:1", "1:2", "1:5", "1:10", "1:20"])


class Names(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(D.clean_name("Arm L"), "Arm_L")
        self.assertEqual(D.clean_name("Fu\u00df/2.v1"), "Fu__2_v1")
        self.assertEqual(D.clean_name("Key-Mode_2"), "Key-Mode_2")
        self.assertEqual(D.clean_name(""), "part")

    def test_unique_ignoring_case(self):
        self.assertEqual(D.file_names(["Foot", "Foot", "foot", "A b", "A_b"]),
                         ["Foot", "Foot_2", "foot_3", "A_b", "A_b_2"])


class Holes(unittest.TestCase):
    def test_bracket_two_rows_not_twelve(self):
        rows = D.group_holes(bracket_faces())
        self.assertEqual([(r["id"], r["d"], r["axis"], r["count"], r["through"]) for r in rows],
                         [("A", 4.5, "x", 2, True), ("B", 4.5, "z", 4, True)])
        self.assertEqual(sorted(rows[1]["at"]), [(25.0, 10.0, 2.5), (25.0, 30.0, 2.5),
                                                 (48.0, 10.0, 2.5), (48.0, 30.0, 2.5)])
        self.assertEqual(sorted(rows[0]["at"]), [(2.5, 10.0, 25.0), (2.5, 30.0, 25.0)])

    def test_sabotage_halves_off_the_line_are_not_one_hole(self):
        faces = bracket_faces()
        faces[0] = dict(faces[0], c=(25.05, 10.0, 5.0))   # one half moved 0.05 mm
        rows = D.group_holes(faces)
        self.assertEqual([(r["axis"], r["count"]) for r in rows], [("x", 2), ("z", 3)])

    def test_sabotage_one_more_hole_is_a_new_row(self):
        faces = bracket_faces() + [half(1.5, (0, 0, 1), (12, 20, 0), 0, 5),
                                   half(1.5, (0, 0, 1), (12, 20, 0), 0, 5)]
        rows = D.group_holes(faces)
        self.assertEqual([(r["id"], r["d"], r["count"]) for r in rows],
                         [("A", 3.0, 1), ("B", 4.5, 2), ("C", 4.5, 4)])

    def test_size_and_axis_tolerances(self):
        def one(r, axis):
            return [half(r, axis, (0, 0, 0), 0, 5, span=2 * math.pi)]
        t1 = math.radians(1.0)
        t3 = math.radians(3.0)
        rows = D.group_holes(one(2.25, (0, 0, 1)) + [dict(one(2.252, (0, math.sin(t1),
                                                                   math.cos(t1)))[0], c=(9, 0, 0))])
        self.assertEqual([(r["d"], r["axis"], r["count"]) for r in rows], [(4.5, "z", 2)])
        rows = D.group_holes(one(2.25, (0, 0, 1)) + [dict(one(2.26, (0, 0, 1))[0], c=(9, 0, 0))])
        self.assertEqual([(r["d"], r["count"]) for r in rows], [(4.5, 1), (4.52, 1)])
        rows = D.group_holes(one(2.25, (0, 0, 1)) + [dict(one(2.25, (0, math.sin(t3),
                                                                  math.cos(t3)))[0], c=(9, 0, 0))])
        self.assertEqual(sorted(r["axis"] for r in rows), ["tilted", "z"])

    def test_not_all_the_way_round_is_not_a_hole(self):
        fillet = half(3.0, (0, 1, 0), (8, 0, 8), 0, 20, span=math.pi / 2)
        self.assertEqual(D.group_holes([fillet]), [])
        slot_end = half(2.0, (0, 0, 1), (8, 0, 0), 0, 5, span=math.pi)
        self.assertEqual(D.group_holes([slot_end]), [])

    def test_through_and_blind_are_two_rows(self):
        faces = [half(1.5, (0, 0, 1), (0, 0, 0), 0, 5, span=2 * math.pi),
                 half(1.5, (0, 0, 1), (10, 0, 0), 0, 3, through=False, span=2 * math.pi)]
        rows = D.group_holes(faces)
        self.assertEqual([(r["d"], r["through"]) for r in rows], [(3.0, True), (3.0, False)])
        # the through test given by hole_rows decides for a merged hole
        rows = D.group_holes(faces, through=lambda c, a, t0, t1: t1 - t0 > 4)
        self.assertEqual([(r["d"], r["through"]) for r in rows], [(3.0, True), (3.0, False)])

    def test_two_holes_on_one_axis_line_stay_two(self):
        faces = [half(2.0, (1, 0, 0), (0, 5, 5), 0, 3, span=2 * math.pi),
                 half(2.0, (1, 0, 0), (0, 5, 5), 20, 23, span=2 * math.pi)]
        self.assertEqual([r["count"] for r in D.group_holes(faces)], [2])

    def test_letters(self):
        self.assertEqual([D._letter(i) for i in (0, 1, 25, 26, 27)], ["A", "B", "Z", "AA", "AB"])


class Text(unittest.TestCase):
    def block(self, label="Foot", product="Weather station"):
        return "\n".join(D._title_block(label, product, 0.5, (3, 18), None))

    def test_title_block(self):
        t = self.block()
        for want in ("Foot", "Weather station", "1:2", "mm", "3 of 18", "Made with Prompt2Product",
                     "Third-angle projection"):
            self.assertIn(want, t)
        self.assertRegex(t, r">\d{4}-\d{2}-\d{2}<")
        self.assertNotIn("\u2014", t)
        self.assertNotIn(os.path.expanduser("~"), t)
        self.assertNotIn(os.getcwd(), t)

    def test_title_block_escapes(self):
        t = self.block("<b>Arm & leg</b>", 'A "quoted" name')
        self.assertIn("&lt;b&gt;Arm &amp; leg&lt;/b&gt;", t)
        self.assertNotIn("<b>", t)

    def test_hole_table_texts(self):
        self.assertEqual(len([x for x in D._hole_table([]) if "No holes" in x]), 1)
        unknown = "\n".join(D._hole_table(None))
        self.assertIn("could not be measured", unknown)
        self.assertNotIn("No holes", unknown)
        rows = [{"id": D._letter(i), "d": 3.0 + i, "axis": "z", "count": 1, "through": True,
                 "at": [(0, 0, 0)]} for i in range(23)]
        t = "\n".join(D._hole_table(rows))
        self.assertEqual(t.count('class="hole-row"'), D.MAX_ROWS)
        self.assertIn("and 3 more", t)

    def test_source_has_no_em_dash_or_home_path(self):
        with open(SRC, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("\u2014", src)
        self.assertNotRegex(src, r"/home/|/Users/|C:\\\\Users")


class Colours(unittest.TestCase):
    def test_hex_only_on_design_ok_lines(self):
        with open(SRC, encoding="utf-8") as fh:
            src = fh.read()
        self.assertEqual(colour_findings(src), [])
        ok = [ln for ln in src.splitlines() if "# design-ok:" in ln]
        self.assertEqual(len(ok), 3)
        self.assertTrue(all("# design-ok: drawing sheet ink" in ln for ln in ok))

    def test_sabotage_a_colour_without_the_escape_is_found(self):
        with open(SRC, encoding="utf-8") as fh:
            src = fh.read()
        bad = src.replace('fill="%s"/>\' % PAPER', 'fill="#fff"/>\'', 1)
        self.assertNotEqual(bad, src, "the sabotage did not apply")
        self.assertEqual(len(colour_findings(bad)), 1)
        bad = src + '\nX = "rgb(1, 2, 3)"\n'
        self.assertEqual(len(colour_findings(bad)), 1)


class Plain(unittest.TestCase):
    def test_imports_without_freecad(self):
        code = ("import sys; sys.path.insert(0, %r); from acadagent import drawing; "
                "print('FreeCAD' in sys.modules, 'TechDraw' in sys.modules)" % ADDON)
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(p.stdout.strip(), "False False", p.stderr[-2000:])


def fake_shape(**kinds):
    """A stand-in for a Part shape: Faces whose Surface class names are
    the keyword names (Plane=6, Sphere=44), and exportBrep."""
    faces = []
    for name, n in kinds.items():
        cls = type(name, (), {})
        faces += [type("Face", (), {"Surface": cls()})() for _i in range(n)]

    class Shape(object):
        Faces = faces

        def exportBrep(self, path):
            with open(path, "w") as fh:
                fh.write("brep stand-in\n")
    return Shape()


#: a stand-in freecadcmd: sleeps (the slow projection) or draws at once
FAKE_FC = """#!%s
import json, re, sys, time
run = open(sys.argv[1]).read()
job = json.load(open(re.findall(r"_child_main\\((.*)\\)", run)[0].strip("'\\"")))
if %r:
    time.sleep(60)
with open(job["out"], "w") as fh:
    fh.write("<svg>%%s</svg>" %% job["label"])
print("ATECH_DRAW_CHILD_OK", flush=True)
"""


class TimeLimits(unittest.TestCase):
    """The pack never blocks past its budget: the cost limit (decided
    before any projection, used when no freecadcmd can draw in a child),
    each part's kill time, and the child that is killed (a stand-in
    freecadcmd, so no FreeCAD is needed)."""

    def test_cost_counts_freeform_faces(self):
        self.assertEqual(D.cost(fake_shape(Plane=3, Cylinder=4, Cone=1)), (8, 0))
        self.assertEqual(D.cost(fake_shape(Plane=3, Sphere=44, OffsetSurface=2,
                                           SurfaceOfRevolution=1, Cylinder=1)), (51, 47))

    def test_measured_parts_against_the_limit(self):
        # face kinds as measured (2026-12-02), and their seconds for three views
        fast = (fake_shape(Plane=6, Cylinder=12, Sphere=8),            # rounded box, 0.03 s
                fake_shape(Plane=6, Cylinder=60),                       # 60 holes, 0.5 s
                fake_shape(Plane=163, Cylinder=42),                     # 40 flutes, 0.25 s
                fake_shape(Plane=6, BSplineSurface=2))                  # a key, 0.2 s
        slow = (fake_shape(Plane=3, Sphere=44, OffsetSurface=2,        # dimpled vase, 97 s
                           SurfaceOfRevolution=1, Cylinder=1),
                fake_shape(Plane=3, Sphere=792, Cylinder=2),           # over 150 s
                fake_shape(Plane=115, OffsetSurface=29, SurfaceOfRevolution=1,
                           Cylinder=1))                                 # 28 flutes, 6 s
        for s in fast:
            self.assertFalse(D.too_detailed(s), D.cost(s))
        for s in slow:
            self.assertTrue(D.too_detailed(s), D.cost(s))

    def test_limit_edges(self):
        self.assertFalse(D.too_detailed(fake_shape(Plane=6, Torus=D.FREEFORM_CAP)))
        self.assertTrue(D.too_detailed(fake_shape(Plane=6, Torus=D.FREEFORM_CAP + 1)))
        self.assertFalse(D.too_detailed(fake_shape(Plane=D.FACE_CAP)))
        self.assertTrue(D.too_detailed(fake_shape(Plane=D.FACE_CAP + 1)))

    def test_kill_times(self):
        # budget 10 s from t=0, hard limit 13 s
        self.assertEqual(D._until(1.0, 10.0, 13.0, 0), 13.0)       # the last part: the grace too
        self.assertEqual(D._until(1.0, 10.0, 13.0, 1), 9.5)        # leaves 0.5 s for the next
        self.assertEqual(D._until(1.0, 10.0, 13.0, 11), 4.5)       # 11 waiting: 5.5 s for them
        self.assertEqual(D._until(9.0, 10.0, 13.0, 11), 11.0)      # the floor, 2 s
        self.assertEqual(D._until(12.0, 10.0, 13.0, 3), 13.0)      # never past the hard limit

    def test_without_a_child_the_limit_decides_before_projecting(self):
        keep = D.sheet_svg
        D.sheet_svg = lambda *a, **k: self.fail("projected a part over the limit")
        try:
            with self.assertRaises(D.TooDetailed):
                D._draw(fake_shape(Sphere=44), "Dimpled", "", (1, 1), 0.0, None)
        finally:
            D.sheet_svg = keep

    def _fake_fc(self, slow):
        import stat
        import tempfile
        d = tempfile.mkdtemp(prefix="atech-fake-fc-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        fc = os.path.join(d, "freecadcmd")
        with open(fc, "w") as fh:
            fh.write(FAKE_FC % (sys.executable, slow))
        os.chmod(fc, os.stat(fc).st_mode | stat.S_IXUSR)
        return fc

    def _own_temp(self):
        import tempfile
        d = tempfile.mkdtemp(prefix="atech-own-temp-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        keep = tempfile.tempdir
        tempfile.tempdir = d
        self.addCleanup(setattr, tempfile, "tempdir", keep)
        return d

    @unittest.skipIf(sys.platform == "win32", "a shell-script stand-in")
    def test_a_slow_child_is_killed_at_its_time(self):
        import time
        fc = self._fake_fc(slow=True)
        own = self._own_temp()
        t = time.monotonic()
        with self.assertRaises(D.TooLong):
            D._sheet_in_child(fake_shape(Sphere=44), "Dimpled", "", (1, 1), 1.0, fc)
        wall = time.monotonic() - t
        self.assertLess(wall, 4.0)          # sabotage: no kill -> 60 s
        self.assertEqual(os.listdir(own), [])

    @unittest.skipIf(sys.platform == "win32", "a shell-script stand-in")
    def test_a_quick_child_returns_the_sheet(self):
        fc = self._fake_fc(slow=False)
        own = self._own_temp()
        svg = D._sheet_in_child(fake_shape(Plane=6), "Box", "", (1, 1), 30.0, fc)
        self.assertEqual(svg, "<svg>Box</svg>")
        self.assertEqual(os.listdir(own), [])

    @unittest.skipIf(sys.platform == "win32", "a shell-script stand-in")
    def test_write_sheets_names_the_part_it_stopped(self):
        """A pack of a slow part and a quick one: the slow one is stopped
        and named in "skipped" (Share's 'No drawing sheet for ...' note),
        the quick one is written, and the whole call stays inside budget +
        DRAW_GRACE_S."""
        import tempfile
        import time
        out = tempfile.mkdtemp(prefix="atech-sheets-")
        self.addCleanup(__import__("shutil").rmtree, out, True)

        class Obj(object):
            def __init__(self, label, shape):
                self.Label, self.Shape = label, shape
        slow_fc, quick_fc = self._fake_fc(slow=True), self._fake_fc(slow=False)
        own = self._own_temp()
        keep = (D._freecadcmd, D._solids, D._sheet_in_child)
        real = D._sheet_in_child

        def pick(shape, label, product, sheet, timeout_s, fc):
            return real(shape, label, product, sheet, timeout_s,
                        slow_fc if label == "Dimpled" else quick_fc)
        D._freecadcmd, D._solids, D._sheet_in_child = (lambda: "fc"), (lambda objs: objs), pick
        try:
            t = time.monotonic()
            r = D.write_sheets([Obj("Dimpled", fake_shape(Sphere=44)),
                                Obj("Second", fake_shape(Plane=6))],
                               os.path.join(out, "drawings"), budget_s=2.5)
            wall = time.monotonic() - t
        finally:
            D._freecadcmd, D._solids, D._sheet_in_child = keep
        self.assertEqual(r["skipped"], [("Dimpled", "took too long")])
        self.assertEqual(r["written"], ["drawings/Second.svg"])
        self.assertLess(wall, 2.5 + D.DRAW_GRACE_S)
        self.assertEqual(os.listdir(own), [])


try:
    import test_agent_kit as tak
    FC = tak.FC
except Exception:                                                 # noqa: BLE001
    FC = None


@unittest.skipIf(FC is None, "freecadcmd not found")
class Sheets(unittest.TestCase):
    def test_fc_drawing(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
                   ATECH_ARTIFACTS=os.environ.get("ATECH_ARTIFACTS")
                   or os.path.join(os.path.dirname(os.path.dirname(ADDON)), "models"))
        p = subprocess.run([FC, os.path.join(HERE, "fc_drawing_r1520.py")], env=env,
                           capture_output=True, text=True, timeout=900)
        out = p.stdout + p.stderr
        fails = [ln for ln in out.splitlines() if ln.startswith("FC_DRAWING FAIL")]
        self.assertEqual(fails, [], out[-3000:])
        self.assertIn("FC_DRAWING_OK", out, out[-3000:])


if __name__ == "__main__":
    unittest.main()
