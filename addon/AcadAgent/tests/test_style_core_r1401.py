"""R1401: the style core (agent_kit/atech_style.py) and where Studio puts it.

    <bundled python> -m unittest -v test_style_core_r1401

Pure python except the build.py cases (no FreeCAD, no Qt needed for
atech_style; build.py is imported the way test_quality_mode does).

Covered: the 8 presets (distinct from the house look and from each other,
valid palettes, MATERIAL_RGB equal to atech_detail's literal, no brand
names), normalize (a table of 30+ cases), from_words (16 cases), surprise,
the prompt block (the cap table of SPEC-style e.1, samples A and B golden),
the level wording tables, the detail targets (INT-C4), the taste file, the
STYLE note on the canned result, load()'s workspace order, the in-process
build's ATECH_STYLE_WS, the kit copy (KIT_READABLE, PROTECTED, 0o444) and
the stdlib-only rule. Each guard has a sabotage case.

Measured: the largest capped block over 8 presets x {no personal text,
sample B, the worst case, the worst case with material names} x {levels,
one-turn} is 893 characters (organic, the worst case); the cap is 900.
(R1404: 897 before the fifth drop step was fixed - it cut the Form line's
words on the unformatted template and left "S.radius(size)g x ...".)
"""
import ast
import json
import os
# R1730: TestLevelTables pins the style's edits of the nine-level ladder's
# texts; the ladder stays behind ATECH_LADDER=nine.
os.environ["ATECH_LADDER"] = "nine"
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import style_fixtures as F                             # noqa: E402

ADDON, KIT = F.ADDON, F.KIT
import atech_style as S                                # noqa: E402

FORM_KEYS = ("edges", "surface", "split", "feet", "font")


def form_differences(table):
    """[(a, b, n)] for every pair of styles in `table` ({name: dict}) that
    differ on fewer than 3 FORM_KEYS."""
    out = []
    names = list(table)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            n = sum(table[a][k] != table[b][k] for k in FORM_KEYS)
            if n < 3:
                out.append((a, b, n))
    return out


def detail_materials():
    """atech_detail.MATERIALS as plain data, read with ast (no FreeCAD)."""
    with open(os.path.join(KIT, "atech_detail.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "MATERIALS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("no MATERIALS literal in atech_detail.py")


def material_mismatches(copy, materials):
    bad = []
    for name, (rgb, tr) in copy.items():
        row = materials.get(name)
        if row is None or tuple(row["ShapeColor"]) != tuple(rgb) or \
                row["Transparency"] != tr:
            bad.append(name)
    return bad


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atech-r1401-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._env = {k: os.environ.get(k) for k in
                     (S.WS_ENV, "ATECH_CHECK_SCRIPT", S.TASTE_ENV)}
        for k in self._env:
            os.environ.pop(k, None)
        self._cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self._cwd)
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def ws(self, name="ws"):
        p = os.path.join(self.tmp, name)
        os.makedirs(p, exist_ok=True)
        return p


# ------------------------------------------------------------- presets
class TestPresets(Case):
    def test_eight_presets_in_order(self):
        self.assertEqual(S.PRESET_IDS, ("bubbly", "retro", "workshop", "toy",
                                        "faceted", "deco", "nordic", "organic"))
        for pid, p in S.PRESETS.items():
            self.assertEqual(len(p["palettes"]), 3, pid)
            self.assertEqual(len(p["words"]), 3, pid)
            self.assertLessEqual(len(p["label"]), 32, pid)

    def test_presets_differ_from_house_and_each_other(self):
        table = dict(S.PRESETS)
        table["house"] = S.CUSTOM_BASE
        self.assertEqual(form_differences(table), [])

    def test_sabotage_a_copy_of_house_fails_distinctness(self):
        table = dict(S.PRESETS)
        table["house"] = S.CUSTOM_BASE
        table["copy"] = dict(S.CUSTOM_BASE)
        self.assertIn(("house", "copy", 0), form_differences(table))
        near = dict(S.PRESETS["retro"], font="mono", feet="skid")
        table = {"retro": S.PRESETS["retro"], "near": near}
        self.assertTrue(form_differences(table), "two form changes passed")

    def test_palette_values_are_hex_or_known_materials(self):
        for pid, p in S.PRESETS.items():
            for pal in p["palettes"]:
                self.assertTrue(pal["name"], pid)
                for role in ("body", "second", "accent", "trim"):
                    v = pal[role]
                    self.assertTrue(S._HEX.match(v) or v in S.MATERIAL_RGB,
                                    "%s %s %s" % (pid, role, v))
                self.assertIn(pal["lens"], S.LENSES)

    def test_no_coral_and_no_cream_graphite(self):
        for pid, p in S.PRESETS.items():
            for pal in p["palettes"]:
                vals = [pal[r] for r in S.ROLES]
                self.assertNotIn("coral", vals, pid)
                self.assertFalse(pal["body"] in ("matte_white", "cream") and
                                 pal["second"] == "graphite", pid)
            self.assertNotEqual(p["palettes"][0], S.HOUSE)

    def test_labels_have_no_brand_names(self):
        deny = ("lego", "ikea", "apple", "braun", "nintendo", "sony", "dieter",
                "bauhaus", "tesla", "disney", "pixar", "hello kitty", "fisher")
        for p in S.PRESETS.values():
            text = " ".join([p["label"], p["blurb"]] + [x["name"] for x in p["palettes"]])
            for w in deny:
                self.assertNotIn(w, text.lower())

    def test_material_rgb_equals_atech_detail(self):
        mats = detail_materials()
        self.assertEqual(material_mismatches(S.MATERIAL_RGB, mats), [])
        for name in ("chrome", "brass", "wood", "brushed_alu", "frosted", "smoked",
                     "glass", "matte_white", "graphite", "coral"):
            self.assertIn(name, S.MATERIAL_RGB)
        self.assertEqual(S.MATERIAL_RGB["frosted"][1], 35)
        self.assertEqual(S.MATERIAL_RGB["smoked"][1], 50)
        self.assertEqual(S.MATERIAL_RGB["glass"][1], 60)

    def test_sabotage_a_changed_material_copy_fails(self):
        bad = dict(S.MATERIAL_RGB)
        bad["brass"] = ((0.78, 0.64, 0.31), 0)
        self.assertEqual(material_mismatches(bad, detail_materials()), ["brass"])

    def test_house_palette(self):
        self.assertEqual({k: S.HOUSE[k] for k in S.ROLES},
                         {"body": "matte_white", "second": "graphite",
                          "accent": "coral", "trim": "chrome", "lens": "smoked"})


# ------------------------------------------------------------ normalize
class TestNormalize(Case):
    # (input, key path, expected value)
    TABLE = [
        ({"preset": "retro"}, ("preset",), "retro"),
        ({"preset": "retro"}, ("label",), "Retro radio"),
        ({"preset": "retro", "label": "Mine"}, ("label",), "Retro radio"),
        ({"preset": "custom", "label": "Mine"}, ("label",), "Mine"),
        ({"preset": "nope"}, ("preset",), None),
        ({"preset": "nope"}, ("edges",), "fillet"),
        ({"preset": "custom"}, ("radius_ratio",), 0.18),
        ({"preset": "custom"}, ("palette", "body"), "matte_white"),
        ({"preset": "retro"}, ("palette", "body"), "#2F7F86"),
        ({"preset": "retro", "edges": "chamfer"}, ("edges",), "chamfer"),
        ({"preset": "retro", "edges": "wobbly"}, ("edges",), "fillet"),
        ({"preset": "retro", "radius_ratio": 3}, ("radius_ratio",), 0.45),
        ({"preset": "retro", "radius_ratio": -1}, ("radius_ratio",), 0.0),
        ({"preset": "retro", "radius_ratio": "big"}, ("radius_ratio",), 0.12),
        ({"preset": "retro", "radius_ratio": True}, ("radius_ratio",), 0.12),
        ({"preset": "retro", "small_r": 0.0}, ("small_r",), 0.4),
        ({"preset": "retro", "facet": 100}, ("facet",), 12.0),
        ({"preset": "retro", "band_mm": 50}, ("band_mm",), 20.0),
        ({"preset": "retro", "font": "comic"}, ("font",), "serif"),
        ({"preset": "retro", "case": "title"}, ("case",), "title"),
        ({"preset": "retro", "set_by": "hacker"}, ("set_by",), "user"),
        ({"preset": "retro", "set_by": "eval"}, ("set_by",), "eval"),
        ({"preset": "retro", "words": ["cosy", "w4rm!", 3, "cosy"]}, ("words",),
         ["cosy", "wrm"]),
        ({"preset": "retro", "words": "warm"}, ("words",), ["warm", "nostalgic", "crafted"]),
        ({"preset": "retro", "words": ["a" * 30, "b", "c", "d"]}, ("words",),
         ["a" * 20, "b", "c"]),
        ({"preset": "retro", "palette": {"body": "#abcdef"}}, ("palette", "body"), "#ABCDEF"),
        ({"preset": "retro", "palette": {"body": "#abc"}}, ("palette", "body"), "#2F7F86"),
        ({"preset": "retro", "palette": {"body": "Brushed alu"}}, ("palette", "body"),
         "brushed_alu"),
        ({"preset": "retro", "palette": {"body": "rubber"}}, ("palette", "body"), "#2F7F86"),
        ({"preset": "retro", "palette": {"lens": "clear"}}, ("palette", "lens"), "clear"),
        ({"preset": "retro", "palette": {"lens": "#FFFFFF"}}, ("palette", "lens"), "smoked"),
        ({"preset": "retro", "palette": "Walnut"}, ("palette", "body"), "#2F7F86"),
        ({"preset": "retro", "personal": {"text": "  Leo {x}\n\"!"}}, ("personal", "text"),
         "Leo x !"),
        ({"preset": "retro", "personal": {"text": "M" * 40}}, ("personal", "text"), "M" * 24),
        ({"preset": "retro", "personal": {"text": "MIA美"}}, ("personal", "text"), "MIA美"),
        ({"preset": "retro", "personal": {"motif": "skull"}}, ("personal", "motif"), ""),
        ({"preset": "retro", "personal": {"motif": "star"}}, ("personal", "motif"), "star"),
        ({"preset": "retro", "personal": {"drawing": "../x.png"}}, ("personal", "drawing"), ""),
        ({"preset": "retro", "personal": {"drawing": "style_drawing.png"}},
         ("personal", "drawing"), "style_drawing.png"),
        ({"preset": "retro", "personal": {"where": "inside"}}, ("personal", "where"), "auto"),
        ({"preset": "retro", "personal": {"for": "my son Leo, aged six and a half years old "
                                          "next week"}},
         ("personal", "for"), "my son Leo aged six and a half years old"),
        ({"preset": "retro", "mood": ["mood_1.jpg", "mood_9.jpg", "../mood_2.jpg",
                                      "mood_1.jpg", "mood_3.jpg"]}, ("mood",),
         ["mood_1.jpg", "mood_3.jpg"]),
        ({"preset": "retro", "note": "line one\nline two"}, ("note",), "line one line two"),
        ({"preset": "retro", "note": "word " * 30}, ("note",),
         ("word " * 16).strip()),
        ({"preset": "retro", "seed": 7}, ("seed",), 7),
        ({"preset": "retro", "seed": "7"}, ("seed",), None),
        ({"preset": "retro", "avoid": ["x"]}, ("avoid",), ["x"]),
        ({"v": 2, "preset": "retro"}, ("fallback",), True),
        ({"v": True, "preset": "retro"}, ("fallback",), True),
        ({}, ("preset",), None),
        ({}, ("fallback",), False),
    ]

    def get(self, d, path):
        for k in path:
            d = d[k]
        return d

    def test_table(self):
        self.assertGreaterEqual(len(self.TABLE), 30)
        for d, path, want in self.TABLE:
            with self.subTest(d=d, path=path):
                self.assertEqual(self.get(S.normalize(d), path), want)

    def test_none_is_agents_choice(self):
        self.assertIsNone(S.normalize(None))

    def test_problems_are_listed_and_capped(self):
        s = S.normalize({"preset": "retro", "edges": 1, "surface": 2, "split": 3,
                         "grille": 4, "feet": 5, "font": 6, "case": 7})
        self.assertEqual(len(s["problems"]), 5)
        self.assertFalse(s["fallback"])
        self.assertEqual(S.normalize({"preset": "retro"})["problems"], [])

    def test_idempotent(self):
        for d in (F.STYLE_RETRO, F.STYLE_B, F.style_worst("deco"), {"preset": "custom"}):
            n = S.normalize(d)
            self.assertEqual(S.normalize(n), n)

    def test_mood_needs_the_file_in_the_workspace(self):
        ws = self.ws()
        with open(os.path.join(ws, "mood_2.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8")
        s = S.normalize({"preset": "retro", "mood": ["mood_1.jpg", "mood_2.jpg"]}, ws=ws)
        self.assertEqual(s["mood"], ["mood_2.jpg"])


# ------------------------------------------------------ words, surprise
class TestWordsAndSurprise(Case):
    CASES = [
        ("a cute pastel lamp", "bubbly"),
        ("kawaii night light", "bubbly"),
        ("a retro radio speaker", "retro"),
        ("vintage clock in walnut", "retro"),
        ("a rugged industrial tool box", "workshop"),
        ("chunky toy for kids", "toy"),
        ("primary colours, playful", "toy"),
        ("low poly neon fox", "faceted"),
        ("a sci-fi cyber helmet", "faceted"),
        ("art deco gold clock", "deco"),
        ("elegant luxury brass lamp", "deco"),
        ("calm simple oak shelf", "nordic"),
        ("scandi minimal speaker", "nordic"),
        ("organic pebble lamp with moss", "organic"),
        ("I want a car", None),
        ("", None),
    ]

    def test_table(self):
        self.assertEqual(len(self.CASES), 16)
        for text, want in self.CASES:
            with self.subTest(text=text):
                d = S.from_words(text)
                self.assertEqual(d and d["preset"], want)
                if d:
                    self.assertEqual(d["set_by"], "words")
                    self.assertEqual(len(d["words"]), 3)

    def test_matched_words_and_colour(self):
        d = S.from_words("a rugged red tool")
        self.assertEqual(d["words"], ["rugged", "tool", "tough"])
        self.assertEqual(d["palette"]["body"], "#C8102E")
        self.assertEqual(S.from_words("sci-fi #00ff88 console")["palette"]["body"], "#00FF88")
        self.assertEqual(S.from_words("art deco gold clock")["palette"]["body"], "brass")

    def test_tie_goes_to_the_first_preset(self):
        # one bubbly word and one retro word: bubbly comes first in PRESETS
        self.assertEqual(S.from_words("a cute retro lamp")["preset"], "bubbly")

    def test_surprise_is_repeatable(self):
        for seed in range(12):
            a, b = S.surprise(seed), S.surprise(seed)
            self.assertEqual(a, b)
            self.assertEqual((a["set_by"], a["seed"]), ("surprise", seed))
            self.assertIn(a["preset"], S.PRESET_IDS)
            self.assertEqual(a["problems"], [])
        picks = {(S.surprise(s)["preset"], S.surprise(s)["palette"]["name"])
                 for s in range(40)}
        self.assertGreater(len(picks), 8)
        self.assertIsInstance(S.surprise()["seed"], int)


# ----------------------------------------------------------- the block
SAMPLE_A = """\
STYLE, the user's choice: it beats your taste and the seed's look, never a
fit, port, print or ./check rule.
- Character: warm, nostalgic, crafted (Retro radio); face-forward, lifted on
  splayed legs about a fifth of its height.
- Form: rounded edges: S.edges(body), r = S.radius(size) (0.12 x the smallest
  size, at least 1.5 mm); a contrast band 8 mm tall at the split; flutes on
  the band (S.surface); slot louvres in grilles; body = S.feet(pts,body=body):
  splayed legs.
- Colour: S = cad.style(); every ShapeColor = S.color(role): body #2F7F86,
  second #EFE6D2, accent #C8102E (touch points), trim chrome, lens smoked. Not
  the seed's colours.
- Lettering: font=S.font, upper case; text only if indicated or obvious.
- Details: about 18, each with a job.
"""

SAMPLE_B = """\
STYLE, the user's choice: it beats your taste and the seed's look, never a
fit, port, print or ./check rule.
- Character: cute, puffy, cheerful (Sweet and bubbly); a big round head or top
  over a smaller body, squat and wide.
- Form: rounded edges: S.edges(body), r = S.radius(size); the split is a
  colour change; round holes in grilles; body = S.feet(pts,body=body): round
  bun feet.
- Colour: S = cad.style(); every ShapeColor = S.color(role): body #F4A6B7,
  second #FFF3D6, accent #7FD1B9 (touch points), trim #B9A7E0, lens frosted.
  Not the seed's colours.
- Lettering: font=S.font, lower case; the front mark S.mark() gives "MIA".
- It is for my daughter Mia: make it theirs.
- Motif: cad.motif("star", size), inlaid, one hero detail.
- Details: about 18, each with a job.
- Mood picture mood_1.jpg: Read at LEVEL 1; take colours, materials and feel,
  not shape.
"""


class TestBlock(Case):
    def test_sample_a_golden(self):
        t = S.prompt_block({"preset": "retro"})
        self.assertEqual(t, SAMPLE_A)
        self.assertEqual(len(t), 766)

    def test_sample_b_golden(self):
        t = S.prompt_block(F.STYLE_B)
        self.assertEqual(t, SAMPLE_B)
        # review fix: the numbers go first, the silhouette clause stays
        self.assertEqual(len(t), 875)
        self.assertIn(S.PRESETS["bubbly"]["proportion"], " ".join(t.split()))
        full = S._block(S.normalize(F.STYLE_B))
        self.assertEqual(len(full), 919)

    def test_cap_table(self):
        worst = 0
        for pid in S.PRESET_IDS:
            w = F.style_worst(pid)
            w_hex = dict(w)
            w_hex.pop("palette")
            for d in ({"preset": pid}, dict(F.STYLE_B, preset=pid), w, w_hex):
                for levels in (False, True):
                    t = S.prompt_block(d, levels=levels)
                    worst = max(worst, len(t))
                    with self.subTest(pid=pid, levels=levels):
                        self.assertLessEqual(len(t), S.BLOCK_MAX)
                        self.assertIn("S.color(role)", t)
                        self.assertIn("STYLE, the user's choice", t)
                        if d is w:
                            self.assertIn('"' + "W" * 24 + '"', t)  # never dropped
                            self.assertIn('cad.motif("flower"', t)
                            self.assertIn("mood_3.jpg", t)
        self.assertEqual(worst, 894)                 # at the cap, S.BLOCK_MAX (893 before R1779)

    def test_sabotage_without_the_cap_it_is_over(self):
        self.assertGreater(len(S.prompt_block(F.style_worst("retro"), limit=10 ** 6)), 900)

    def test_levels_mode_leaves_out_the_details(self):
        self.assertNotIn("- Details:", S.prompt_block({"preset": "retro"}, levels=True))
        self.assertIn("- Details:", S.prompt_block({"preset": "retro"}))

    def test_no_style_no_block(self):
        self.assertEqual(S.prompt_block(None), "")
        self.assertEqual(S.prompt_block(S.house_style("bad")), "")

    def test_no_restyle_word(self):
        for pid in S.PRESET_IDS:
            for d in ({"preset": pid}, F.style_worst(pid)):
                text = S.prompt_block(d) + "".join(S.level_lines(d).values()) + \
                    S.seed_line(d) + "".join(n for p in S.level_edits(d).values()
                                             for _o, n in p)
                self.assertNotIn("restyle", text.lower())

    def test_summary(self):
        self.assertEqual(S.summary(F.STYLE_RETRO), "Retro radio · Walnut · LEO")
        self.assertEqual(S.summary(None), "")
        self.assertEqual(S.summary(S.house_style("x")), "House look")
        long = S.summary({"preset": "custom", "label": "L" * 32,
                          "palette": {"name": "P" * 20},
                          "personal": {"text": "T" * 24}})
        self.assertLessEqual(len(long), 60)


# --------------------------------------------------------- level tables
class TestLevelTables(Case):
    def test_lines(self):
        self.assertEqual(S.level_lines(None), {})
        soft = S.level_lines({"preset": "bubbly"})
        self.assertEqual(sorted(soft), [3, 7, 9])
        self.assertEqual(len(soft[3]), 65)
        self.assertEqual(len(soft[7]), 204)
        self.assertEqual(len(soft[9]), 124)
        self.assertEqual(sorted(S.level_lines({"preset": "workshop"})), [7, 9])

    def test_edits_find_todays_text(self):
        import atech_levels as lv
        texts = [lv.level_text(n, seed=seed) for n in (1, 3) for seed in (None, "x.py")]
        for pid in ("retro", "workshop", "faceted"):
            for level, pairs in S.level_edits({"preset": pid}).items():
                for old, new in pairs:
                    with self.subTest(pid=pid, level=level, old=old[:30]):
                        self.assertTrue(any(old in t for t in texts))
        hard = S.level_edits({"preset": "workshop"})
        self.assertEqual(sorted(hard), [1, 3])
        self.assertEqual(sorted(S.level_edits({"preset": "retro"})), [1])
        self.assertEqual(S.level_edits(None), {})
        t = lv.level_text(3)
        for old, new in hard[3]:
            t = t.replace(old, new)
        for gone in ("RADIUS HIERARCHY", "round it through",
                     "no sharp or faceted visible edge"):
            self.assertNotIn(gone, t)
        self.assertIn("S.edges", t)

    def test_seed_line_and_soft(self):
        self.assertEqual(S.seed_line(None), "")
        self.assertEqual(len(S.seed_line({"preset": "toy"})), 98)
        self.assertTrue(S.is_soft(None))
        self.assertTrue(S.is_soft({"preset": "nordic"}))
        self.assertFalse(S.is_soft({"preset": "deco"}))
        self.assertFalse(S.is_soft({"preset": "bubbly", "radius_ratio": 0.01}))

    def test_detail_targets(self):
        self.assertEqual(S.detail_targets({"preset": "toy"}), (12, 8))
        self.assertEqual(S.detail_targets({"preset": "retro"}), (18, 12))
        self.assertEqual(S.detail_targets({"preset": "deco"}), (25, 15))
        self.assertIsNone(S.detail_targets(None))
        self.assertIsNone(S.detail_targets(S.house_style("bad")))
        self.assertEqual(S.detail_targets({"preset": "deco", "detail": "bogus"}), (25, 15))


# --------------------------------------------------- palettes and fonts
class TestPaletteAndFonts(Case):
    def test_palette_hex(self):
        self.assertEqual(S.palette_hex(F.STYLE_RETRO),
                         {"body": "#6B4226", "second": "#EFE6D2", "accent": "#D4A017",
                          "trim": "#C7A34C", "lens": "#333840"})
        self.assertEqual(S.palette_hex(None)["accent"], "#FA8073")       # coral

    def test_from_preset_and_with_palette(self):
        self.assertIsNone(S.from_preset("nope"))
        self.assertEqual(S.from_preset("retro", 1)["palette"]["name"], "Walnut")
        self.assertEqual(S.from_preset("retro", "cherry")["palette"]["name"], "Cherry")
        d = S.with_palette(F.STYLE_RETRO, {"accent": "#010203", "lens": "nope"})
        self.assertEqual((d["palette"]["accent"], d["palette"]["lens"]),
                         ("#010203", "smoked"))
        self.assertEqual(S.with_palette(F.STYLE_RETRO, 9)["palette"]["name"], "Walnut")
        self.assertEqual(S.with_palette(None, 0)["palette"]["body"], "matte_white")
        self.assertEqual(S.from_preset("custom")["palette"]["body"], "matte_white")

    def test_font_file_and_fallback(self):
        home = self.ws("home")
        os.makedirs(os.path.join(home, "fonts"))
        mpl = os.path.join(home, "lib", "python3.11", "site-packages", "matplotlib",
                           "mpl-data", "fonts", "ttf")
        os.makedirs(mpl)
        for p in (os.path.join(home, "fonts", "DejaVuSans.ttf"),
                  os.path.join(home, "fonts", "Ubuntu-Th.ttf"),
                  os.path.join(mpl, "DejaVuSerif-Bold.ttf")):
            open(p, "wb").close()
        sans = os.path.join(home, "fonts", "DejaVuSans.ttf")
        self.assertEqual(S.font_file("sans", home), sans)
        self.assertEqual(S.font_file("light", home),
                         os.path.join(home, "fonts", "Ubuntu-Th.ttf"))
        self.assertEqual(S.font_file("serif", home),
                         os.path.join(mpl, "DejaVuSerif-Bold.ttf"))
        self.assertEqual(S.font_file("rounded", home), sans)      # fallback chain
        self.assertIsNone(S.font_file("comic", home))
        os.unlink(sans)
        self.assertIsNone(S.font_file("rounded", home))
        self.assertEqual(sorted(S.FONT_CANDIDATES),
                         sorted(["sans", "sans_bold", "rounded", "light", "condensed",
                                 "mono", "serif", "technical"]))


# --------------------------------------------------------------- taste
class TestTaste(Case):
    def test_round_trip(self):
        path = os.path.join(self.tmp, "cfg", "taste.json")
        os.environ[S.TASTE_ENV] = path
        self.assertEqual(S.taste_path(), path)
        self.assertEqual(S.load_taste(), {"v": 1, "use_default": False,
                                          "default": None, "recent": []})
        self.assertIsNone(S.taste_default())
        default = dict(S.from_preset("retro", "Walnut"), mood=["mood_1.jpg"], seed=4)
        self.assertTrue(S.save_taste({"v": 1, "use_default": True, "default": default,
                                      "recent": []}))
        t = S.load_taste()
        self.assertNotIn("mood", t["default"])
        self.assertNotIn("seed", t["default"])
        self.assertEqual(S.taste_default()["palette"]["name"], "Walnut")
        t["use_default"] = False
        S.save_taste(t)
        self.assertIsNone(S.taste_default())
        for i in range(10):
            S.remember(dict(F.STYLE_RETRO, personal={"text": "N%d" % i}))
        S.remember(dict(F.STYLE_RETRO, personal={"text": "N5"}))
        rec = S.load_taste()["recent"]
        self.assertEqual(len(rec), 8)
        self.assertEqual(rec[0], {"preset": "retro", "palette": "Walnut",
                                  "personal_text": "N5"})
        self.assertEqual([r["personal_text"] for r in rec].count("N5"), 1)

    def test_bad_file_gives_the_empty_taste(self):
        path = os.path.join(self.tmp, "taste.json")
        os.environ[S.TASTE_ENV] = path
        for raw in (b"{", b"[]", b'{"v": 2, "use_default": true}', b"\xff\xfe"):
            with open(path, "wb") as fh:
                fh.write(raw)
            self.assertEqual(S.load_taste()["recent"], [])
            self.assertIsNone(S.taste_default())

    def test_default_path_is_the_config_folder(self):
        self.assertEqual(S.taste_path(), os.path.join(
            os.path.expanduser("~"), ".config", "acadagent", "taste.json"))


# --------------------------------------------------------- STYLE note
class TestNote(Case):
    def test_canned_result(self):
        ws = self.ws()
        S.save(ws, F.STYLE_RETRO)
        lines = S.check_lines(F.canned_res(), ws)
        self.assertEqual(lines[0], "STYLE note: Retro radio · Walnut (advisory, never a gate)")
        self.assertIn("4/5 parts on palette", lines[1])
        self.assertIn('#E6E6E6 ("Back")', lines[1])
        self.assertIn("rounded, as the style asks (12 of 14", lines[2])
        self.assertEqual(lines[3], '  owner\'s text: "LEO" found')
        self.assertIn("body, accent, trim (second, lens never asked)", lines[4])
        f = S.facts(F.canned_res(), ws)
        self.assertEqual((f["palette"]["on"], f["palette"]["total"]), (4, 5))

    def test_no_style_no_note(self):
        self.assertEqual(S.check_lines(F.canned_res(), self.ws()), [])
        self.assertEqual(S.facts(F.canned_res(), self.ws()), {})

    def test_missing_records_cannot_determine(self):
        ws = self.ws()
        S.save(ws, F.STYLE_RETRO)
        text = "\n".join(S.check_lines({}, ws))
        self.assertEqual(text.count("CANNOT DETERMINE"), 4)


# ------------------------------------------- workspace order, in-process
class TestWorkspace(Case):
    def test_load_order(self):
        a, b, c, d = (self.ws(n) for n in "abcd")
        for ws, pid in ((a, "retro"), (b, "toy"), (c, "deco"), (d, "nordic")):
            S.save(ws, {"preset": pid})
        os.chdir(d)
        self.assertEqual(S.load()["preset"], "nordic")
        os.environ["ATECH_CHECK_SCRIPT"] = os.path.join(c, "model.py")
        self.assertEqual(S.load()["preset"], "deco")
        os.environ[S.WS_ENV] = b
        self.assertEqual(S.load()["preset"], "toy")
        self.assertEqual(S.load(a)["preset"], "retro")
        os.chdir(self.ws("empty"))
        os.environ.pop(S.WS_ENV)
        os.environ.pop("ATECH_CHECK_SCRIPT")
        self.assertIsNone(S.load())

    def test_save_mode_and_overwrite(self):
        ws = self.ws()
        path = S.save(ws, {"preset": "retro"})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o444)
        self.assertEqual(S.save(ws, {"preset": "toy"}), path)    # over a read-only file
        self.assertEqual(S.load(ws)["preset"], "toy")
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
        self.assertEqual(tuple(saved), S.SAVED_KEYS)
        self.assertEqual([n for n in os.listdir(ws) if n != "style.json"], [])
        self.assertTrue(S.clear(ws))
        self.assertIsNone(S.load(ws))
        self.assertIsNone(S.save(os.path.join(ws, "nope"), {"preset": "toy"}))
        self.assertIsNone(S.save(ws, None))

    def test_unknown_keys_kept_on_load_dropped_on_save(self):
        ws = self.ws()
        F.write_style(ws, {"preset": "retro", "future": 1})
        self.assertEqual(S.load(ws)["future"], 1)
        S.save(ws, S.load(ws))
        with open(os.path.join(ws, "style.json"), encoding="utf-8") as fh:
            self.assertNotIn("future", json.load(fh))


try:
    from acadagent import build, runner, sandbox
except Exception:                                      # noqa: BLE001
    build = runner = sandbox = None


@unittest.skipIf(build is None, "build.py needs the bundled python (PySide6)")
class TestStudio(Case):
    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)

    def run_in_process(self, ws):
        """build._code_runner around a fake runner.apply_code that reads the
        style the way model.py does (cad.style() = load_style())."""
        seen = {}

        def fake_apply(code, doc_name, filename=None, env_out=None):
            seen["env"] = os.environ.get(S.WS_ENV)
            seen["rgb"] = S.load_style().color("body")
            return True, "", None
        self.patch(runner, "apply_code", fake_apply)

        class Doc(object):
            Name = "D"
        ok, err, _env = build._code_runner("x = 1\n", Doc(),
                                           os.path.join(ws, "model.py"))()
        self.assertTrue(ok, err)
        return seen

    def test_in_process_build_reads_the_workspace_style(self):
        ws = self.ws()
        S.save(ws, {"preset": "bubbly"})
        os.chdir(self.ws("elsewhere"))
        os.environ[S.WS_ENV] = "/before"
        seen = self.run_in_process(ws)
        self.assertEqual(seen["env"], ws)
        self.assertEqual(S._rgb_hex(seen["rgb"]), "#F4A6B7")
        self.assertEqual(os.environ.get(S.WS_ENV), "/before")      # restored
        os.environ.pop(S.WS_ENV)
        self.run_in_process(ws)
        self.assertNotIn(S.WS_ENV, os.environ)                     # deleted again

    def test_sabotage_without_the_env_the_colour_is_house(self):
        ws = self.ws()
        S.save(ws, {"preset": "bubbly"})
        os.chdir(self.ws("elsewhere"))
        self.patch(build, "STYLE_WS_ENV", "ATECH_STYLE_WS_SABOTAGE")
        seen = self.run_in_process(ws)
        self.assertEqual(seen["rgb"], S.MATERIAL_RGB["matte_white"][0])
        os.environ.pop("ATECH_STYLE_WS_SABOTAGE", None)

    def test_env_names_agree(self):
        self.assertEqual(build.STYLE_WS_ENV, S.WS_ENV)

    def test_kit_readable_is_protected(self):
        # R1737: and the hardware calls, when the kit has them
        self.assertEqual(build.KIT_READABLE, ("atech_style.py", "atech_look.py",
                                              "atech_fea.py", "atech_mesh.py",
                                              "atech_hw.py"))
        self.assertLessEqual(set(build.KIT_READABLE), set(sandbox.PROTECTED))
        self.assertIn("style.json", sandbox.PROTECTED)
        self.assertNotIn("atech_style.py", build.KIT_MODULES)      # never on the card

    def test_prepare_workspace_copies_and_protects(self):
        kit = self.ws("kit")
        for rel, text in (("atech_cad.py", "x = 1\n"), ("atech_style.py", "y = 2\n"),
                          ("examples/TRAPS.md", "traps\n"), ("examples/a.py", "z = 3\n")):
            p = os.path.join(kit, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
        self.patch(build, "KIT_DIR", kit)
        self.patch(build, "_HELPERS", None)
        self.patch(sandbox, "wrapper_script", lambda *a, **k: None)
        self.patch(build, "start_turn", lambda *a, **k: None)
        ws = self.ws()
        F.write_style(ws, {"preset": "retro"})                # as unpack_chat writes it
        os.chmod(os.path.join(ws, "style.json"), 0o644)
        written = build.prepare_workspace(ws)
        self.assertIn("atech_style.py", written)
        self.assertNotIn("atech_look.py", written)             # not in this kit
        self.assertEqual(os.stat(os.path.join(ws, "atech_style.py")).st_mode & 0o777, 0o444)
        self.assertEqual(os.stat(os.path.join(ws, "style.json")).st_mode & 0o777, 0o444)
        self.assertNotIn("atech_style.py", build.prepare_workspace(ws))   # idempotent


# ---------------------------------------------------------- stdlib only
STDLIB = {"colorsys", "datetime", "glob", "importlib", "json", "math", "os", "random", "re",
          "textwrap"}


def imports_of(path):
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            out.add("." if node.level else node.module.split(".")[0])
    return out


class TestStdlibOnly(Case):
    def test_imports(self):
        got = imports_of(os.path.join(KIT, "atech_style.py"))
        self.assertLessEqual(got, STDLIB, got - STDLIB)

    def test_sabotage_a_qt_import_is_caught(self):
        p = os.path.join(self.tmp, "m.py")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("import json\n\ndef f():\n    from PySide6 import QtCore\n")
        self.assertIn("PySide6", imports_of(p) - STDLIB)


# ------------------------------------------------------ review fixes
class ReviewFixes(Case):
    """The final review's style findings (each test fails on the code
    before the fix)."""

    PERSONAL = {"text": "MIA", "for": "my daughter Mia", "motif": "star"}

    def test_silhouette_clause_stays_when_personalised(self):
        # cap-drops-proportion-first: sample B dropped it in 7-8 of 8 presets
        for pid in S.PRESET_IDS:
            for d in (dict(F.STYLE_B, preset=pid),
                      {"preset": pid, "personal": dict(self.PERSONAL),
                       "mood": ["mood_1.jpg"], "note": "must survive drops"}):
                for levels in (True, False):
                    t = S.prompt_block(d, levels=levels)
                    with self.subTest(pid=pid, levels=levels, note="note" in d):
                        self.assertIn(S.PRESETS[pid]["proportion"], " ".join(t.split()))
                        self.assertLessEqual(len(t), S.BLOCK_MAX)
                        if "note" in d:
                            self.assertIn("must survive drops", t)

    def test_drop_order_numbers_first_note_last(self):
        self.assertEqual(S.DROP_ORDER[0], "numbers")
        self.assertEqual(S.DROP_ORDER[-1], "note")
        self.assertLess(S.DROP_ORDER.index("for"), S.DROP_ORDER.index("proportion"))

    def test_feet_line_names_the_fuse(self):
        # style-feet-fail-check: a foot that only touches fails ./check
        for pid in S.PRESET_IDS:
            t = " ".join(S.prompt_block({"preset": pid}).split())
            with self.subTest(pid=pid):
                if S.FOOT_STYLE.get(S.PRESETS[pid]["feet"]):
                    self.assertIn("body = S.feet(pts,body=body)", t)
        self.assertIn("never add them as parts", S.Style.feet.__doc__)

    def test_accent_differs_from_body_and_second(self):
        # safety-palette-accent: Safety's accent was its second colour
        for pid in S.PRESET_IDS:
            for pal in S.PRESETS[pid]["palettes"]:
                with self.subTest(pid=pid, palette=pal["name"]):
                    self.assertNotEqual(pal["accent"], pal["second"])
                    self.assertNotEqual(pal["accent"], pal["body"])

    def test_one_drawing_name(self):
        # my-drawing-name-mismatch: the UI saved my_drawing.png, the kit
        # traced style_drawing.png
        self.assertEqual(S.DRAWING_FILE, "style_drawing.png")
        with open(os.path.join(ADDON, "acadagent", "style_ui.py"), encoding="utf-8") as fh:
            ui = fh.read()
        self.assertNotIn("my_drawing.png", ui)
        self.assertIn("DRAWING_FILE", ui)
        with open(os.path.join(KIT, "atech_look.py"), encoding="utf-8") as fh:
            look = fh.read()
        motif = look[look.index("\ndef motif("):]
        self.assertNotIn("style_drawing.png", motif.split('"""', 2)[2])
        self.assertIn("outline_from_image(_drawing_name(drawing), size)", motif)

    def test_unknown_role_is_named(self):
        # wrong-role-silent: S.color("secondary") gave the body colour
        # with nothing in the STYLE note
        d = tempfile.mkdtemp(prefix="r1401-role-")
        self.addCleanup(shutil.rmtree, d, True)
        F.write_style(d, F.STYLE_RETRO)
        res = F.canned_res()
        res["style_unknown"] = ["secondary"]
        lines = S.check_lines(res, d)
        self.assertIn("  unknown colour role 'secondary': the body colour was used (the "
                      "roles are body, second, accent, trim, lens)", lines)
        del res["style_unknown"]
        self.assertFalse([x for x in S.check_lines(res, d) if "unknown colour" in x])
        S.UNKNOWN.clear()
        st = S.Style(F.STYLE_RETRO)
        self.assertEqual(st.color("secondary"), st.color("body"))
        self.assertIn("secondary", S.UNKNOWN)
        st.color("accent")
        st.color("#123456")
        self.assertEqual(S.UNKNOWN, {"secondary"})
        S.UNKNOWN.clear()

    def test_edge_verdict_by_length(self):
        # style-edge-verdict-wrong: the verdict counted every edge of every
        # detail; check.py now measures the main forms by length
        d = tempfile.mkdtemp(prefix="r1401-edges-")
        self.addCleanup(shutil.rmtree, d, True)
        row = {"round": 2, "sharp": 40, "chamfer": 0, "facet": 0,
               "round_mm": 900.0, "sharp_mm": 120.0, "chamfer_mm": 0.0, "facet_mm": 0.0}
        F.write_style(d, F.STYLE_RETRO)
        f = S.facts({"style_edges": {"Body": row}}, d)["edges"]
        self.assertTrue(f["ok"])                 # 40 short sharp edges, 900 mm round
        self.assertIn("  edges: rounded, as the style asks (900 of 1020 mm of main outer "
                      "edge round)", S.check_lines({"style_edges": {"Body": row}}, d))
        F.write_style(d, {"preset": "workshop"})
        plain = dict(row, round_mm=0.0, sharp_mm=520.0)
        self.assertFalse(S.facts({"style_edges": {"Box": plain}}, d)["edges"]["ok"])
        self.assertIn("  edges: 520 of 520 mm of main outer edge sharp, with no chamfer; "
                      "the style is chamfered (S.edges)",
                      S.check_lines({"style_edges": {"Box": plain}}, d))
        ch = dict(row, round_mm=0.0, sharp_mm=60.0, chamfer_mm=1000.0)
        self.assertTrue(S.facts({"style_edges": {"Box": ch}}, d)["edges"]["ok"])


if __name__ == "__main__":
    unittest.main()
