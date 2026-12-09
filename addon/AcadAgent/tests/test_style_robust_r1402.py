"""R1402: atech_style never raises, whatever style.json holds.

    <bundled python> -m unittest -v test_style_robust_r1402

A table over no file, garbage bytes, bad JSON, a list, {"v": 2},
{"preset": "nope"}, wrong types in every field, a 10 MB file, a link and a
folder named style.json. Every public function and every Style method is
called on each; none may raise. Malformed files give the house look with
fallback True and a one-line problem; no file gives None ("Agent's
choice") and a Style that behaves as the house look.

Sabotage: normalize patched to raise inside load still gives the house
fallback (the broad except is what catches it).
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import style_fixtures as F                             # noqa: E402
import atech_style as S                                # noqa: E402

WRONG_TYPES = {"v": 1, "preset": ["retro"], "set_by": 3, "label": 7, "words": {"a": 1},
               "edges": None, "radius_ratio": "x", "small_r": [1], "chamfer": {},
               "facet": float("nan"), "surface": 1.5, "surface_zone": 0, "split": True,
               "band_mm": "8", "grille": [], "feet": {}, "font": 3, "case": None,
               "detail": 2, "proportion": 5, "palette": [1, 2], "personal": "MIA",
               "mood": "mood_1.jpg", "note": ["n"], "seed": 1.5, "updated": 3}
WRONG_INSIDE = {"preset": "retro",
                "palette": {"name": 5, "body": 1, "second": None, "accent": [0, 0, 0],
                            "trim": {"x": 1}, "lens": 2},
                "personal": {"text": 5, "motif": [], "drawing": 1, "for": None,
                             "where": 9},
                "mood": [1, None, {"a": 1}]}


class Shape(object):
    """A garbage 'shape' with no BoundBox."""


class Robust(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atech-r1402-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ws = os.path.join(self.tmp, "ws")
        os.makedirs(self.ws)
        self._env = os.environ.get(S.TASTE_ENV)
        os.environ[S.TASTE_ENV] = os.path.join(self.tmp, "taste.json")

    def tearDown(self):
        if self._env is None:
            os.environ.pop(S.TASTE_ENV, None)
        else:
            os.environ[S.TASTE_ENV] = self._env

    def put(self, content):
        path = os.path.join(self.ws, "style.json")
        if os.path.isdir(path) and not os.path.islink(path):
            os.rmdir(path)
        elif os.path.lexists(path):
            os.unlink(path)
        if content == "LINK":
            target = os.path.join(self.tmp, "target.json")
            F.write_style(self.tmp, {"preset": "retro"})
            os.rename(os.path.join(self.tmp, "style.json"), target)
            os.symlink(target, path)
        elif content == "DIR":
            os.mkdir(path)
        elif content is not None:
            F.write_style(self.ws, content)

    def exercise(self):
        """Every function on the current workspace; returns load()."""
        d = S.load(self.ws)
        for fn in (S.normalize, S.prompt_block, S.summary, S.level_lines, S.level_edits,
                   S.seed_line, S.detail_targets, S.is_soft, S.palette_hex,
                   S.remember):
            fn(d)
        S.prompt_block(d, limit=10, levels=True)
        S.with_palette(d, 1)
        S.with_palette(d, "Walnut")
        S.with_palette(d, {"body": 5})
        S.with_palette(d, object())
        S.check_lines(F.canned_res(), self.ws)
        S.check_lines({"part_colours": "x", "texts": 5, "style_edges": [1],
                       "style_used": 3}, self.ws)
        S.check_lines(None, self.ws)
        S.facts(F.canned_res(), self.ws)
        st = S.load_style(self.ws)
        for role in ("body", "second", "accent", "trim", "lens", "nope", None, 5,
                     "#ABCDEF", "rubber"):
            rgb = st.color(role)
            self.assertEqual(len(rgb), 3)
            st.transparency(role)
        for size in (100, 0, -3, "x", None, float("inf")):
            self.assertGreater(st.radius(size), 0)
        sh = Shape()
        self.assertIs(st.edges(sh), sh)
        self.assertIs(st.surface(sh), sh)
        self.assertEqual(st.mark(), "")           # R1779: no name unless the owner gave one
        self.assertEqual(st.mark(None), "")
        self.assertTrue(st.mark("hello"))
        self.assertIsInstance(st.feet([(0, 0), "bad", None, (1, 2, 3)]), list)
        st.feet(None)
        st.motif()
        repr(st)
        return d, st

    def test_table(self):
        cases = [
            (None, "none"),
            (b"\x00\xff\xfe garbage", "fallback"),
            (b'{"preset": "retro"', "fallback"),
            (b"[1, 2, 3]", "fallback"),
            (b'"retro"', "fallback"),
            (b"null", "fallback"),
            ({"v": 2, "preset": "retro"}, "fallback"),
            ({"v": "1", "preset": "retro"}, "fallback"),
            (b"x" * (10 * 1024 * 1024), "fallback"),
            (b" " * (64 * 1024) + b"{}", "fallback"),
            ("LINK", "fallback"),
            ("DIR", "fallback"),
            ({"preset": "nope"}, "style"),
            (WRONG_TYPES, "style"),
            (WRONG_INSIDE, "style"),
            ({}, "style"),
        ]
        for content, want in cases:
            label = content if not isinstance(content, bytes) else content[:20]
            with self.subTest(content=label):
                self.put(content)
                d, st = self.exercise()
                if want == "none":
                    self.assertIsNone(d)
                    self.assertFalse(st.chosen)
                    self.assertFalse(st.fallback)
                elif want == "fallback":
                    self.assertTrue(d["fallback"])
                    self.assertTrue(d["problem"])
                    self.assertNotIn("\n", d["problem"])
                    self.assertTrue(st.fallback)
                    self.assertEqual(S.prompt_block(d), "")
                    lines = S.check_lines(F.canned_res(), self.ws)
                    self.assertEqual(len(lines), 1)
                    self.assertTrue(lines[0].startswith(
                        "STYLE note: style.json could not be read ("))
                    self.assertTrue(lines[0].endswith("; the house look was used."))
                else:
                    self.assertFalse(d["fallback"])
                    self.assertLessEqual(len(d["problems"]), 5)
                    self.assertTrue(S.prompt_block(d))
                if want != "style":
                    # house look: what today's examples wear
                    self.assertEqual(st.color("body"), S.MATERIAL_RGB["matte_white"][0])
                    self.assertEqual(st.color("accent"), S.MATERIAL_RGB["coral"][0])
                    self.assertEqual(st.mark(), "")
                    self.assertEqual(st.font, "sans")
                    self.assertEqual(st.feet([(0, 0), (10, 0)]), [])
                    self.assertAlmostEqual(st.radius(100), 18.0)

    def test_wrong_types_fall_back_per_field(self):
        d = S.normalize(WRONG_TYPES)
        self.assertEqual(d["preset"], None)
        self.assertEqual(d["edges"], "fillet")
        self.assertEqual(d["palette"]["body"], "matte_white")
        self.assertEqual(d["personal"]["text"], "")
        self.assertEqual(d["mood"], [])
        d = S.normalize(WRONG_INSIDE)
        self.assertEqual(d["palette"], S.PRESETS["retro"]["palettes"][0])
        self.assertEqual(d["personal"]["where"], "auto")
        self.assertTrue(d["problems"])

    def test_non_dict_inputs(self):
        for x in ("retro", 5, [1], b"x", object()):
            with self.subTest(x=repr(x)):
                self.assertTrue(S.normalize(x)["fallback"])
                self.assertEqual(S.prompt_block(x), "")
                self.assertIsNone(S.detail_targets(x))
                S.summary(x)
                S.level_lines(x)
                S.Style(x).color()
        for x in (None, 5, "", "\x00" * 100, "retro " * 10000):
            S.from_words(x)
        for seed in (None, "x", -1, 2 ** 80, True):
            self.assertIn(S.surprise(seed)["preset"], S.PRESET_IDS)

    def test_sabotage_normalize_raising_inside_load(self):
        self.put({"preset": "retro"})
        saved = S._normalize

        def boom(d, ws):
            raise RuntimeError("sabotage")
        S._normalize = boom
        try:
            d = S.load(self.ws)
            st = S.load_style(self.ws)
            self.assertEqual(S.check_lines(F.canned_res(), self.ws)[0][:42],
                             "STYLE note: style.json could not be read (")
        finally:
            S._normalize = saved
        self.assertTrue(d["fallback"])
        self.assertIn("RuntimeError", d["problem"])
        self.assertTrue(st.fallback)
        self.assertEqual(st.color("body"), S.MATERIAL_RGB["matte_white"][0])

    def test_size_cap_names_its_reason(self):
        # Valid JSON behind 64 KB of padding: only the size check refuses it
        # (a bounded read alone would also fail to parse, for another reason).
        self.put(b" " * (64 * 1024) + b"{}")
        self.assertEqual(S.load(self.ws)["problem"], "larger than 64 KB")
        self.put(b" " * (64 * 1024 - 2) + b"{}")               # exactly 64 KB: read
        self.assertFalse(S.load(self.ws)["fallback"])

    def test_unreadable_file(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root reads every file")
        self.put({"preset": "retro"})
        os.chmod(os.path.join(self.ws, "style.json"), 0)
        d = S.load(self.ws)
        self.assertTrue(d["fallback"])

    def test_taste_never_raises(self):
        os.environ[S.TASTE_ENV] = self.ws          # a folder, not a file
        self.assertEqual(S.load_taste()["recent"], [])
        self.assertFalse(S.save_taste({"v": 1}))
        S.remember({"preset": "retro"})
        self.assertIsNone(S.taste_default())
        os.environ[S.TASTE_ENV] = os.path.join(self.tmp, "t.json")
        self.assertTrue(S.save_taste("garbage"))
        self.assertEqual(S.load_taste()["default"], None)


if __name__ == "__main__":
    unittest.main()
