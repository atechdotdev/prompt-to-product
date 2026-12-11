"""R1403: the look kit (atech_look), the new feet, the style fonts and the
glyph check, and the style facts ./check measures (INT-C6).

- fc_style_kit.py under freecadcmd: every helper with its sabotage case,
  the new feet (hang from `at`, flat tread >= 12 mm2), the 8 FONT lines,
  the glyph check (text("MIA美", font="rounded") records 美 as missing),
  the lettering and pattern boxes atech_fea reads (GUSTAV contract 9:
  within 0.5 mm of the material really added or cut, emptied by
  reset_details; sabotage: the whole tool's box, a reset that forgets),
  total own time < 60 s;
- helper_card() is byte-identical (sha1 of the af4d5f0 card): atech_look
  is not on the card;
- check.py run on a tiny model.py under a bubbly style.json: the body's
  recorded colour is #F4A6B7 and "body" is in style_used (sabotage: no
  style.json gives matte_white); texts, style_edges and part_colours have
  the INT-C6 shape, and so has style_fixtures.CANNED_RES when it is there;
- the hook lines sit at the agreed anchors (check.py, verify_tree.py) and
  verify_tree's font row is advisory (it never adds to the failures).

Runs under the built python (unittest); the FreeCAD parts run in the
bundled freecadcmd as children and skip when it is missing.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_agent_kit import FC, KIT, check_json  # noqa: E402

ADDON = os.path.dirname(HERE)
REPO = os.path.normpath(os.path.join(ADDON, "..", ".."))
VERIFY = os.path.join(REPO, "branding", "verify_tree.py")
HAVE_STYLE = os.path.isfile(os.path.join(KIT, "atech_style.py"))
STYLE_CASES = ("style", "style_feet_leg")

#: sha1 of build.helper_card() at af4d5f0 (61 lines, 11661 chars) was
#: 43061a99...; R1730 (the kit and its fit table agree) added one line,
#: cad.snap_strain_limit, and made snap_fit_pair's max_strain default the
#: FIT table's: 62 lines, 11886 chars. foot() and text() are as they were.
CARD_SHA1 = "f7ff4898d346a314fd9cf7ca067c5177b5de9944"

EDGE_KEYS = {"round", "sharp", "chamfer", "facet", "round_mm", "sharp_mm", "chamfer_mm",
             "facet_mm"}

LOOK_ALL = ["style", "skin_pattern", "facet", "tiers", "chamfer_body", "ring_text",
            "outline_from_image", "motif", "FONTS", "font_file"]


def run_fc(script, env=None, timeout=600):
    e = dict(os.environ, **(env or {}))
    p = subprocess.run([FC, script], env=e, capture_output=True, text=True,
                       timeout=timeout, cwd=tempfile.gettempdir())
    return p.stdout + p.stderr


def hexrgb(h):
    return [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]


def close(a, b, tol=0.01):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


# ------------------------------------------------------------ INT-C6 shape
def shape_problems(res):
    """What is wrong with the four INT-C6 keys of a result dict (each key
    may be absent: CANNOT DETERMINE)."""
    bad = []
    num = (int, float)
    if "part_colours" in res:
        pc = res["part_colours"]
        if not isinstance(pc, list):
            bad.append("part_colours is not a list")
        for r in pc if isinstance(pc, list) else []:
            if not (isinstance(r, dict) and set(r) == {"label", "rgb", "area_mm2"}
                    and isinstance(r["label"], str) and isinstance(r["rgb"], list)
                    and len(r["rgb"]) == 3 and all(isinstance(x, num) for x in r["rgb"])
                    and isinstance(r["area_mm2"], num)):
                bad.append("part_colours row %r" % (r,))
    if "texts" in res:
        tx = res["texts"]
        if not isinstance(tx, list):
            bad.append("texts is not a list")
        for r in tx if isinstance(tx, list) else []:
            if not (isinstance(r, dict) and set(r) == {"text", "label", "missing"}
                    and isinstance(r["text"], str) and (r["label"] is None
                                                        or isinstance(r["label"], str))
                    and isinstance(r["missing"], list)
                    and all(isinstance(c, str) for c in r["missing"])):
                bad.append("texts row %r" % (r,))
    if "style_edges" in res:
        se = res["style_edges"]
        if not isinstance(se, dict):
            bad.append("style_edges is not a dict")
        for k, v in (se.items() if isinstance(se, dict) else []):
            # review fix: chamfer and facet counts and the lengths ("_mm")
            # may come with round and sharp
            if not (isinstance(k, str) and isinstance(v, dict)
                    and {"round", "sharp"} <= set(v) <= EDGE_KEYS
                    and all(isinstance(v[x], int if not x.endswith("_mm") else (int, float))
                            and not isinstance(v[x], bool) for x in v)):
                bad.append("style_edges %r: %r" % (k, v))
    if "style_used" in res:
        su = res["style_used"]
        if not (isinstance(su, list) and all(isinstance(x, str) for x in su)
                and su == sorted(su)):
            bad.append("style_used %r" % (su,))
    return bad


class Shape(unittest.TestCase):
    def test_the_shape_check_can_fail(self):
        good = {"part_colours": [{"label": "Body", "rgb": [1.0, 0.5, 0.5], "area_mm2": 10.0}],
                "texts": [{"text": "LEO", "label": None, "missing": []}],
                "style_edges": {"Body": {"round": 3, "sharp": 1}},
                "style_used": ["accent", "body"]}
        self.assertEqual(shape_problems(good), [])
        for key, bad in (("part_colours", [{"label": "Body", "rgb": "#fff", "area_mm2": 1.0}]),
                         ("texts", [{"text": "LEO"}]),
                         ("style_edges", {"Body": {"round": "3", "sharp": 1}}),
                         ("style_used", ["body", "accent"])):
            d = dict(good, **{key: bad})
            self.assertTrue(shape_problems(d), key)


# ------------------------------------------------------------ no FreeCAD
class Card(unittest.TestCase):
    def test_helper_card_is_unchanged(self):
        from acadagent import build
        build._HELPERS = None
        card = build.helper_card()
        self.assertEqual(hashlib.sha1(card.encode("utf-8")).hexdigest(), CARD_SHA1,
                         "the helper card changed: atech_look must stay off it, and "
                         "foot()/text() keep their signature and first sentence")
        for name in LOOK_ALL:
            self.assertNotIn("cad.%s(" % name, card)

    def test_card_pin_bites(self):
        # sabotage: a card with one more line has another sha1
        from acadagent import build
        build._HELPERS = None
        card = build.helper_card() + "\n  cad.skin_pattern(body, kind) - x."
        self.assertNotEqual(hashlib.sha1(card.encode("utf-8")).hexdigest(), CARD_SHA1)
        build._HELPERS = None


def _tree(path):
    with open(path, encoding="utf-8") as fh:
        return ast.parse(fh.read())


class Source(unittest.TestCase):
    def test_look_all(self):
        tree = _tree(os.path.join(KIT, "atech_look.py"))
        got = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "__all__"
                                                    for t in node.targets):
                got = ast.literal_eval(node.value)
        self.assertEqual(got, LOOK_ALL)
        defs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue(set(LOOK_ALL) - {"FONTS"} <= defs)

    def test_not_on_the_card(self):
        from acadagent import build
        self.assertNotIn("atech_look.py", build.KIT_MODULES)

    def test_cad_reexports_look(self):
        with open(os.path.join(KIT, "atech_cad.py"), encoding="utf-8") as fh:
            src = fh.read()
        tail = src[src.index("# ------------------------------------------------------------ re-exports"):]
        self.assertIn("from atech_look import *", tail)
        self.assertIn('"atech_look")', tail)
        body = src[src.index("def reset_details():"):src.index("# ------------------------------------------------------------ atech parts")]
        self.assertIn("_TEXTS", body)
        self.assertIn("_PATTERNS", body)          # GUSTAV contract 9

    def test_check_anchors(self):
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        i = lines.index('    _at("scorecard")')
        self.assertEqual(lines[i - 1], "    _style_facts(res, doc, view, ends)   # R1403")
        tree = _tree(os.path.join(KIT, "check.py"))
        defs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
        self.assertEqual(defs[defs.index("_scorecard") - 1], "_style_facts")

    def test_style_facts_never_touch_problems(self):
        tree = _tree(os.path.join(KIT, "check.py"))
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name in ("_style_facts", "_edge_counts",
                                                             "_rgb_of"):
                src = ast.unparse(n)
                self.assertNotIn("problems", src, n.name)
                self.assertNotIn("warnings", src, n.name)

    def test_detail_keeps_materials_and_signatures(self):
        tree = _tree(os.path.join(KIT, "atech_detail.py"))
        fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertEqual(ast.unparse(fns["foot"].args), "d, h, style='dome', at=(0, 0, 0)")
        self.assertTrue(ast.get_docstring(fns["foot"]).startswith(
            "A rubber foot d across and h tall, its flat top at `at` pressed to the case "
            "bottom, hanging down (-Z); 'dome' has a rounded tread, 'cylinder' a small "
            "chamfer."))
        mats = None
        for n in tree.body:
            if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "MATERIALS"
                                                 for t in n.targets):
                mats = ast.literal_eval(n.value)
        self.assertEqual(len(mats), 27)
        self.assertEqual(mats["brass"]["ShapeColor"], (0.78, 0.64, 0.30))
        self.assertEqual(mats["matte_white"]["ShapeColor"], (0.93, 0.93, 0.91))

    def test_verify_tree_row_is_advisory_and_anchored(self):
        with open(VERIFY, encoding="utf-8") as fh:
            src = fh.read()
        a = src.index("# ------------------------------------------------ style fonts (R1403, advisory)")
        b = src.index("# ------------------------------------------------ personal data (public launch)")
        self.assertLess(a, b)
        block = src[a:b]
        self.assertNotIn("row(", block)
        self.assertNotIn("bad", block)
        self.assertIn('"style fonts"', block)
        # nothing but a blank line between the block and the anchor
        self.assertEqual(block.rstrip("\n").splitlines()[-1].strip()[:5], "print")


# --------------------------------------------------------------- FreeCAD
@unittest.skipIf(FC is None, "bundled freecadcmd not found")
class FcKit(unittest.TestCase):
    out = None

    @classmethod
    def setUpClass(cls):
        cls.out = run_fc(os.path.join(HERE, "fc_style_kit.py"))

    def cases(self):
        rows = {}
        for line in self.out.splitlines():
            m = re.match(r"CASE (\S+) (PASS|FAIL|SKIP) ?(.*)", line)
            if m:
                rows[m.group(1)] = (m.group(2), m.group(3))
        return rows

    def test_marker_and_every_case(self):
        rows = self.cases()
        self.assertIn("FC_STYLE_KIT_OK", self.out, self.out[-4000:])
        bad = {k: v for k, v in rows.items() if v[0] == "FAIL"}
        self.assertEqual(bad, {})
        for k, (verdict, _d) in rows.items():
            if verdict == "SKIP":
                self.assertIn(k, STYLE_CASES)
                self.assertFalse(HAVE_STYLE, "%s skipped though atech_style.py is in the "
                                             "kit" % k)
        for name in ("flutes_vase", "ribs_grip", "dimples", "pattern_invalid_sabotage",
                     "pattern_depth_sabotage", "facet_solid", "facet_hollow",
                     "facet_hollow_sabotage", "facet_wall_sabotage", "tiers", "tiers_outward_sabotage",
                     "chamfer_body", "chamfer_body_sabotage", "ring_text",
                     "ring_text_sabotage", "outline_from_image", "outline_sabotage",
                     "outline_busy_sabotage",
                     "motifs", "motif_sabotage", "motif_drawing", "feet", "feet_sabotage",
                     "fonts", "font_fallback", "text_missing", "text_missing_sabotage",
                     "decor_boxes", "decor_boxes_sabotage"):
            self.assertEqual(rows.get(name, ("missing",))[0], "PASS", name)
        for name in STYLE_CASES:
            self.assertEqual(rows.get(name, ("missing",))[0],
                             "PASS" if HAVE_STYLE else "SKIP", name)

    def test_font_lines(self):
        fonts = re.findall(r"^FONT (\S+) (found|fallback|missing) (\S+)$", self.out, re.M)
        self.assertEqual(sorted(k for k, _s, _f in fonts),
                         sorted(["sans", "sans_bold", "rounded", "light", "condensed",
                                 "mono", "serif", "technical"]))
        self.assertNotIn("missing", [s for _k, s, _f in fonts])

    def test_own_time(self):
        m = re.search(r"^OWN_TOTAL ([0-9.]+)$", self.out, re.M)
        self.assertIsNotNone(m, self.out[-2000:])
        self.assertLess(float(m.group(1)), 60.0)


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
@unittest.skipUnless(HAVE_STYLE, "atech_style.py (STYLE-1) is not in the kit")
class StyleFixes(unittest.TestCase):
    """fc_style_fixes.py: the final review's kit fixes (feet that fuse and
    stand on z - h, recorded refusals, facet of a compound, the dimple cap
    and budget, the drawing's one name, the edge verdict by length)."""

    @classmethod
    def setUpClass(cls):
        cls.out = run_fc(os.path.join(HERE, "fc_style_fixes.py"))

    def test_every_case(self):
        rows = dict(re.findall(r"^CASE (\S+) (PASS|FAIL) ", self.out, re.M))
        want = ["refused_surface", "refused_edges", "facet_compound", "dimples_default",
                "dimples_too_many", "drawing_name", "edges_verdict_rounded",
                "edges_verdict_chamfer"] + ["feet_" + p for p in
                                            ("bubbly", "retro", "workshop", "toy", "faceted",
                                             "deco", "nordic", "organic")]
        self.assertEqual(sorted(rows), sorted(want), self.out[-3000:])
        self.assertEqual({k: v for k, v in rows.items() if v != "PASS"}, {},
                         self.out[-3000:])
        self.assertIn("FC_STYLE_FIXES_OK", self.out)


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
@unittest.skipUnless(HAVE_STYLE, "atech_style.py (STYLE-1) is not in the kit")
class StylePresets(unittest.TestCase):
    """fc_style_presets.py: atech_style's Style methods (edges, surface,
    feet, motif, radius) through atech_look on real shapes for every
    preset, the legs' 12 degree splay outward, and atech_look's stand-in
    never used while atech_style is there (each with its sabotage)."""

    @classmethod
    def setUpClass(cls):
        cls.out = run_fc(os.path.join(HERE, "fc_style_presets.py"))

    def test_every_preset(self):
        with open(os.path.join(KIT, "atech_style.py"), encoding="utf-8") as fh:
            ids = re.findall(r'^_preset\("(\w+)"', fh.read(), re.M)
        rows = dict(re.findall(r"^PRESET (\S+) (PASS|FAIL) ", self.out, re.M))
        self.assertEqual(len(ids), 8, ids)
        self.assertEqual(sorted(rows), sorted(ids), self.out[-3000:])
        self.assertEqual({k: v for k, v in rows.items() if v != "PASS"}, {}, self.out[-3000:])
        timed = re.findall(r"^PRESET \S+ PASS .*\(own [0-9.]+ s, wall [0-9.]+ s\)$",
                           self.out, re.M)
        self.assertEqual(len(timed), 8, self.out[-3000:])

    def test_cases_and_marker(self):
        for name in ("house_unreachable", "leg_splay_sabotage"):
            self.assertRegex(self.out, r"(?m)^CASE %s PASS " % name)
        self.assertIn("FC_STYLE_PRESETS_OK", self.out, self.out[-3000:])


STUB_STYLE = '''"""A stand-in for atech_style (STYLE-1) while it is not in the kit:
only what R1403's check.py run reads."""
import json
import os

USED = set()
_BODY = {"bubbly": "#F4A6B7"}


def load(ws=None):
    ws = ws or os.environ.get("ATECH_STYLE_WS") or os.path.dirname(
        os.environ.get("ATECH_CHECK_SCRIPT") or os.path.join(os.getcwd(), "x"))
    try:
        with open(os.path.join(ws, "style.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


class Style(object):
    def __init__(self, d):
        self.d = d
        self.chosen = d is not None

    def color(self, role="body"):
        import atech_detail
        USED.add(role)
        h = _BODY.get((self.d or {}).get("preset")) if role == "body" else None
        return atech_detail.color(h or "matte_white")


def load_style(ws=None):
    return Style(load(ws))
'''

MODEL = u'''import Part
import atech_cad as cad
S = cad.style()
box = cad.soften(Part.makeBox(40, 30, 20), 3)
body = doc.addObject("Part::Feature", "Body")
body.Shape = box
body.ViewObject.ShapeColor = S.color("body")
plate = cad.text(Part.makeBox(50, 24, 4, cad.V((50, 0, 0))), u"LEO\\u7f8e", (75, 12, 4),
                 (0, 0, 1), 6, depth=0.6, mode="deboss", up=(0, 1, 0), font="rounded")
p = doc.addObject("Part::Feature", "Plate")
p.Shape = plate
'''


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
class CheckFacts(unittest.TestCase):
    """check.py's style facts on a tiny model.py (INT-C6)."""

    def run_check(self, style):
        ws = tempfile.mkdtemp(prefix="style-facts-")
        stub = None
        try:
            with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
                fh.write(MODEL)
            if style is not None:
                with open(os.path.join(ws, "style.json"), "w", encoding="utf-8") as fh:
                    json.dump(style, fh)
            env = {"ATECH_CHECK_SCRIPT": os.path.join(ws, "model.py"), "ATECH_CHECK_PNG": ""}
            if not HAVE_STYLE:
                stub = tempfile.mkdtemp(prefix="style-stub-")
                with open(os.path.join(stub, "atech_style.py"), "w", encoding="utf-8") as fh:
                    fh.write(STUB_STYLE)
                env["ATECH_CHECK_PATH"] = stub
            return check_json(run_fc(os.path.join(KIT, "check.py"), env, timeout=300))
        finally:
            shutil.rmtree(ws, ignore_errors=True)
            if stub:
                shutil.rmtree(stub, ignore_errors=True)

    @classmethod
    def setUpClass(cls):
        cls.styled = cls.run_check(cls, {"v": 1, "preset": "bubbly"})
        cls.plain = cls.run_check(cls, None)

    def colour(self, res, label):
        rows = [r for r in res.get("part_colours", []) if r["label"] == label]
        self.assertEqual(len(rows), 1, res.get("part_colours"))
        return rows[0]

    def test_bubbly_body_colour(self):
        row = self.colour(self.styled, "Body")
        self.assertTrue(close(row["rgb"], hexrgb("#F4A6B7")), row)
        self.assertGreater(row["area_mm2"], 4000)
        self.assertIn("body", self.styled.get("style_used", []))

    def test_sabotage_no_style_is_house(self):
        row = self.colour(self.plain, "Body")
        self.assertTrue(close(row["rgb"], [0.93, 0.93, 0.91]), row)
        self.assertFalse(close(row["rgb"], hexrgb("#F4A6B7")))

    def test_uncoloured_part_left_out(self):
        self.assertNotIn("Plate", [r["label"] for r in self.styled["part_colours"]])

    def test_texts(self):
        tx = self.styled.get("texts")
        self.assertEqual(tx, [{"text": u"LEO美", "label": None, "missing": [u"美"]}])

    def test_edges(self):
        se = self.styled.get("style_edges")
        self.assertIsNotNone(se)
        # the softened box: its long edges are round; the plate is a plain box
        self.assertGreater(se["Body"]["round"], 10, se)
        self.assertEqual(se["Body"]["sharp"], 0, se)
        self.assertGreaterEqual(se["Plate"]["sharp"], 12, se)

    def test_shape(self):
        for res in (self.styled, self.plain):
            for key in ("part_colours", "texts", "style_used"):
                self.assertIn(key, res)
            self.assertEqual(shape_problems(res), [])
        self.assertIn("style_edges", self.styled)
        # review fix (style-facts-always): no style.json, no edge measure
        self.assertNotIn("style_edges", self.plain)

    def test_facts_are_not_problems(self):
        for p in self.styled.get("problems", []) + self.styled.get("warnings", []):
            self.assertNotIn("style", p.lower())

    def test_canned_result_matches(self):
        try:
            import style_fixtures
        except ImportError:
            self.skipTest("tests/style_fixtures.py (STYLE-1) is not here yet")
        canned = style_fixtures.CANNED_RES
        self.assertEqual(shape_problems(canned), [])
        for key in ("part_colours", "texts", "style_edges", "style_used"):
            self.assertIn(key, canned)
            self.assertEqual(type(canned[key]), type(self.styled[key]), key)


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
class VerifyTreeRow(unittest.TestCase):
    """verify_tree's style-font block, run on its own in freecadcmd with
    this checkout's addon: 8 of 8 in the built tree; an empty home is a
    fallback row, never a failure."""

    def run_block(self, home):
        with open(VERIFY, encoding="utf-8") as fh:
            src = fh.read()
        a = src.index("# ------------------------------------------------ style fonts (R1403, advisory)")
        b = src.index("# ------------------------------------------------ personal data (public launch)")
        d = tempfile.mkdtemp(prefix="vt-fonts-")
        try:
            with open(os.path.join(d, "block.py"), "w", encoding="utf-8") as fh:
                fh.write(src[a:b])
            script = os.path.join(d, "run_block.py")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(
                    "import os, sys\n"
                    "import FreeCAD\n"
                    "bad = []\n"
                    "addon = %r\n"
                    "home = %r or os.path.realpath(FreeCAD.getHomePath())\n"
                    "exec(open(%r, encoding='utf-8').read())\n"
                    "print('VT_BAD=%%d' %% len(bad))\n" % (ADDON, home, os.path.join(d, "block.py")))
            return run_fc(script, timeout=120)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_built_tree(self):
        out = self.run_block("")
        self.assertRegex(out, r"style fonts\s+8 of 8 found\n")
        self.assertIn("VT_BAD=0", out)

    def test_empty_home_is_advisory(self):
        home = tempfile.mkdtemp(prefix="vt-home-")
        try:
            out = self.run_block(home)
        finally:
            shutil.rmtree(home, ignore_errors=True)
        self.assertRegex(out, r"style fonts\s+0 of 8 found \(falls back to sans:")
        self.assertIn("VT_BAD=0", out)


if __name__ == "__main__":
    unittest.main()
