"""R1404: the style in the prompt and in the design levels, and the prompt
trim that makes room for it (SPEC-style e.1-e.3, INT-C4, INT-C5).

    <bundled python> -m unittest -v test_style_prompt_r1404

System Python is enough (build.py is loaded the way test_quality_mode
does, with the stubbed package; the electronics fixture is R601's, with
the API card stubbed at its full 4000-character cap).

Covered, each guard with a sabotage case:

- No style is the trimmed reference: with no style.json, a malformed or
  linked one, a raising atech_style.load or no atech_style module, the
  quality prompt (levels and one-turn), the fast prompt and every level
  text and message (L1-L9, seeded and unseeded) equal the prompt built
  with the style hooks switched off.
- The trim (e.3): the matched archetype row only (one-turn), no design
  words for a matched request in levels mode (LEVEL 1's design note
  carries it), the MODULE PLAN pointer, the shorter helper card, the
  INT-C5 REJECTED line at LEVEL 1.
- The style block (e.1) at {style}, after the design words, in place of
  REAL_WORLD, with the style's materials and colour lines; levels mode
  leaves out the Details line; the fast prompt has it before the Atech
  section; the cap (<= 900) over 8 presets x {none, B, worst} x {levels,
  one-turn}; no "restyle" in the block or the style lines.
- The level wording (e.2): every old string of level_edits is in today's
  text; a hard style's LEVEL 3 has no RADIUS HIERARCHY, "round it
  through" or "no sharp or faceted visible edge"; a soft style's is
  today's text plus its line; levels 7 and 9 get their lines; the seed
  line only in seeded levels 2-9; atech_levels.advance reads the style.
- The detail targets (INT-C4, GUS-5's cases): minimal -> 12 / 8, rich ->
  25 / 15; None, "bogus", a raising stub and no module -> byte-identical;
  QUALITY_DETAILS read at call time.
- The budget (R601, e.3): the styled car within 32,000 with the panel's
  700 characters.

Measured on this tree (2026-11-29, the R601 car, the 4000-character card
stub, +700 for the panel): no style, levels 31,438 and one-turn 30,892 in
this fixture (R601's own: 31,447 / 30,901; BASE 40,869 / 39,834). The
worst styled car (bubbly, 24-character text, 40-character "for", flower,
3 mood pictures, 80-character note, a material name in every role):
levels 31,948 and one-turn 31,422 (spec estimate 31,895 / 31,468); the
worst over all 8 presets with that case: levels 31,978 (organic, 22
spare), one-turn 31,452. The largest block is 893 (cap 900).
Hard styles' LEVEL 3 holds "S.edges" twice (the EDGE LANGUAGE line or the
seeded line, and the gate), not three times as the spec said (the wording
is atech_style's EDIT_L3_*; STYLE-1's note).
"""
import contextlib
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import style_fixtures as F                             # noqa: E402
import test_design_first_r600 as R600                  # noqa: E402
from test_quality_mode import _flat, build             # noqa: E402

import atech_levels as lv                              # noqa: E402
import atech_style as S                                # noqa: E402

CAR = "I want a car"
#: a request no archetype row matches
UNMATCHED = "a plant watering reminder"
BUDGET = R600.PROMPT_MAX - R600.PANEL_SUFFIX
SKIPPED = ("fit_coupon", "snap_fit_cantilever", "countersink", "mirror",
           "edges_parallel")


def form_defects(block):
    """What is broken on a block's Form line: a bracket cut in two by the
    cap's fifth drop step ("S.radius(size)g x ..."), a "%" left over, or
    unbalanced brackets."""
    form = " ".join(block.split("- Form: ", 1)[1].split("\n- ", 1)[0].split())
    bad = []
    if re.search(r"\)g\b", form) or "%" in form:
        bad.append("template left over: " + form[:90])
    if form.count("(") != form.count(")"):
        bad.append("brackets: " + form[:90])
    return bad


def raising_load(ws=None):
    raise RuntimeError("sabotaged load")


class _Prompts(R600._Electronics):
    """R601's electronics fixture plus workspaces with a style.json."""

    #: a style.json path the workspace's style.json links to (the link
    #: variant), or None
    link_to = None

    def setUp(self):
        super().setUp()
        self.ws_path = os.path.join(self.tmp, "ws")

    def fresh(self, style=None, moods=0):
        """The SAME workspace path, emptied (the prompt names the path), with
        `style` (a dict, bytes or text) as its style.json and `moods` mood
        pictures."""
        shutil.rmtree(self.ws_path, ignore_errors=True)
        os.makedirs(self.ws_path)
        for i in range(1, moods + 1):
            with open(os.path.join(self.ws_path, "mood_%d.jpg" % i), "wb") as fh:
                fh.write(b"\xff\xd8\xff\xd9")
        if style is not None:
            F.write_style(self.ws_path, style)
        if self.link_to:
            os.symlink(self.link_to, os.path.join(self.ws_path, "style.json"))
        return self.ws_path

    def levels(self, style=None, request=CAR, moods=0):
        ws = self.fresh(style, moods)
        ladder, seed = build.start_levels(ws, request, True)
        return build.quality_prompt(ws, True, ladder, seed, request=request)

    def one_turn(self, style=None, request=CAR, moods=0):
        ws = self.fresh(style, moods)
        os.environ["ATECH_PROMPT_OFF"] = "levels"
        try:
            return build.system_prompt(ws, request=request, atech=True)
        finally:
            os.environ.pop("ATECH_PROMPT_OFF", None)

    def fast(self, style=None, request="a toy car"):
        ws = self.fresh(style)
        os.environ["ATECH_PROMPT_MODE"] = "fast"
        try:
            build._CARD = None
            return build.system_prompt(ws, request=request, atech=True)
        finally:
            os.environ["ATECH_PROMPT_MODE"] = "quality"
            build._CARD = None

    def next_levels(self, style=None, seed=None):
        """build.next_level's messages for levels 2-9."""
        ws = self.fresh(style)
        lv.write(ws, 1, seed)
        return [build.next_level(ws) for _n in range(2, lv.COUNT + 1)]

    @contextlib.contextmanager
    def no_style_module(self):
        """The style hooks switched off: the trimmed reference."""
        self.patch(build, "_style_module", lambda: None)
        self.patch(lv, "_style_module", lambda: None)
        yield


# ------------------------------------------------------------ the reference
class NoStyleIsTheReference(_Prompts):

    def build_all(self, style=None):
        out = {}
        for req in (CAR, UNMATCHED, "a smart speaker"):
            out["levels " + req] = self.levels(style, req)
            out["one-turn " + req] = self.one_turn(style, req)
        out["fast"] = self.fast(style)
        out["next unseeded"] = self.next_levels(style)
        out["next seeded"] = self.next_levels(style, "toy_car.py")
        return out

    def reference(self):
        n = len(self._saved)
        with self.no_style_module():
            ref = self.build_all()
        self.unpatch(n)
        return ref

    def unpatch(self, n):
        while len(self._saved) > n:
            obj, name, val = self._saved.pop()
            setattr(obj, name, val)

    def test_every_no_style_variant_equals_the_reference(self):
        ref = self.reference()
        target = os.path.join(self.tmp, "elsewhere.json")
        F.write_style(self.tmp, F.STYLE_RETRO)
        os.replace(os.path.join(self.tmp, "style.json"), target)
        for name in ("no file", "malformed", "a link", "raising load"):
            n = len(self._saved)
            content = b"{not json" if name == "malformed" else None
            if name == "raising load":
                self.patch(S, "load", raising_load)
            if name == "a link":
                self.patch(self, "link_to", target)
            try:
                got = self.build_all(content)
            finally:
                self.unpatch(n)
            for key in ref:
                with self.subTest(variant=name, prompt=key):
                    self.assertEqual(got[key], ref[key])

    def test_sabotage_a_style_is_not_the_reference(self):
        ref = self.reference()
        got = self.build_all(F.STYLE_RETRO)
        self.assertNotEqual(got["levels " + CAR], ref["levels " + CAR])
        self.assertNotEqual(got["fast"], ref["fast"])

    def test_level_texts_without_a_style(self):
        house = S.house_style("sabotaged")
        for seed in (None, "toy_car.py"):
            for n in range(1, lv.COUNT + 1):
                want = lv.level_text(n, seed=seed)
                with self.subTest(seed=seed, level=n):
                    self.assertEqual(lv.level_text(n, seed=seed, style=None), want)
                    self.assertEqual(lv.level_text(n, seed=seed, style=house), want)
                    self.assertEqual(lv.level_text(n, seed=seed, style="bogus"), want)

    def test_level_texts_without_the_module(self):
        st = S.normalize({"preset": "workshop"})
        self.patch(lv, "_style_module", lambda: None)
        for n in (1, 3, 7, 9):
            self.assertEqual(lv.level_text(n, style=st), lv.level_text(n))


# ------------------------------------------------------------------ the trim
class Trim(_Prompts):

    def test_one_turn_has_the_matched_row_only(self):
        flat = _flat(self.one_turn())
        self.assertIn("Design words by category (inspiration, never rules)", flat)
        self.assertIn("- vehicle: long and low", flat)
        for label, _w, rule in build.ARCHETYPES:
            if label != "vehicle":
                self.assertNotIn(_flat("- %s: %s" % (label, rule))[:60], flat, label)

    def test_unmatched_keeps_every_row(self):
        flat = _flat(self.one_turn(request=UNMATCHED))
        for label, _w, rule in build.ARCHETYPES:
            self.assertIn(_flat("- %s: %s" % (label, rule))[:50], flat, label)

    def test_levels_matched_has_no_design_words(self):
        sp = self.levels()
        flat = _flat(sp)
        self.assertNotIn("Design words by category", flat)
        self.assertIn("- Design note (advisory, never a gate): vehicle - long and "
                      "low", flat)
        self.assertIn(_flat(build.HW_MODULE_POINTER), flat)
        self.assertNotIn("even ones the user did not name", flat)
        self.assertIn("MODULE PLAN in the brief", flat)

    def test_sabotage_ladder_without_a_note_keeps_the_words(self):
        ws = self.fresh()
        lv.write(ws, 1, None, None)
        flat = _flat(build.quality_prompt(ws, True, lv.read(ws), None))
        self.assertIn("Design words by category", flat)

    def test_one_turn_keeps_the_long_module_plan(self):
        flat = _flat(self.one_turn())
        self.assertIn("even ones the user did not name", flat)
        self.assertNotIn(_flat(build.HW_MODULE_POINTER), flat)

    def test_short_card(self):
        card = build.short_helper_card()
        self.assertEqual(build.SHORT_CARD_CHARS, 24)
        for name in SKIPPED:
            self.assertNotIn("cad.%s(" % name, card)
            self.assertIn("  cad.%s(" % name, build.helper_card())
        for line in card.splitlines():
            _sig, sep, desc = line.partition(" - ")
            if sep:
                self.assertLessEqual(len(desc), build.SHORT_CARD_CHARS + 3, line)

    def test_rejected_line_at_level_one(self):
        self.assertTrue(os.path.isfile(lv.REJECTED_FILE))
        self.assertEqual(len(lv.REJECTED_LINE), 68)
        self.assertEqual(lv.REJECTED_LINE, "- Read reference/REJECTED.md once: "
                                           "designs people rejected on sight.")
        for seed in (None, "toy_car.py"):
            self.assertIn(lv.REJECTED_LINE + "\n", lv.level_text(1, seed=seed))
            for n in range(2, lv.COUNT + 1):
                self.assertNotIn("REJECTED.md", lv.level_text(n, seed=seed))
        self.assertIn(lv.REJECTED_LINE, self.levels())
        self.assertIn(lv.REJECTED_LINE, self.levels(F.STYLE_RETRO))

    def test_sabotage_no_file_no_line(self):
        self.patch(lv, "REJECTED_FILE", os.path.join(self.tmp, "nope.md"))
        self.assertNotIn("REJECTED.md", lv.level_text(1))
        self.assertNotIn("REJECTED.md", self.levels())

    def test_no_style_budget(self):
        lvl, one = len(self.levels()), len(self.one_turn())
        sys.stderr.write("\n  [R1404] no style: levels %d, one-turn %d (+%d)\n"
                         % (lvl, one, R600.PANEL_SUFFIX))
        self.assertLessEqual(lvl, BUDGET)
        self.assertLessEqual(one, BUDGET)


# ---------------------------------------------------------- the style block
class StyleBlock(_Prompts):

    def test_one_turn_block_in_place_of_real_world(self):
        sp = self.one_turn(F.STYLE_RETRO)
        block = S.prompt_block(S.load(self.ws_path))
        self.assertTrue(block)
        self.assertIn("- Details: about 18, each with a job.", block)
        self.assertIn(block, sp)
        self.assertNotIn(build.REAL_WORLD, sp)
        # directly after the design words, before the fit section
        a = sp.index("Design words by category")
        self.assertLess(a, sp.index(block))
        self.assertEqual(sp[sp.index(block) + len(block):][:2], "\n2")
        flat = _flat(sp)
        self.assertIn("S.color(role) (style roles above); cad.color(name) only "
                      "for a part the palette does not cover", flat)
        self.assertIn('obj.ViewObject.ShapeColor = S.color("body") # exactly '
                      'this form', flat)
        self.assertNotIn('cad.color("matte_white") # exactly', flat)
        self.assertIn("about 18 items", flat)
        self.assertIn("at least 12 on the outside", flat)

    def test_levels_block_has_no_details_and_level_one_is_styled(self):
        sp = self.levels(F.STYLE_RETRO)
        block = S.prompt_block(S.load(self.ws_path), levels=True)
        self.assertIn(block, sp)
        self.assertNotIn("- Details:", block)
        self.assertNotIn(build.REAL_WORLD, sp)
        flat = _flat(sp)
        self.assertIn("its character in the STYLE words; two or three real "
                      "products in that style", flat)
        self.assertIn("at least 18 items, at least 12 on the outside", flat)
        # cut 1: no STYLE level line, no seed line in the system prompt
        for line in (S.LEVEL3_SOFT, S.LEVEL7, S.LEVEL9, S.SEED_LINE):
            self.assertNotIn(_flat(line), flat)

    def test_no_style_keeps_real_world(self):
        self.assertIn(build.REAL_WORLD, self.levels())
        self.assertIn(build.REAL_WORLD, self.one_turn())

    def test_fast_prompt_has_the_block_before_atech(self):
        sp = self.fast(F.STYLE_RETRO)
        block = S.prompt_block(S.load(self.ws_path))
        self.assertIn(block, sp)
        self.assertIn("- Details:", block)
        plain = self.fast()
        self.assertNotIn(block, plain)
        # the block is the only change (R1779: without one the prompt says
        # itself that the product carries no brand), and the Atech section
        # follows it
        self.assertEqual(sp.replace(block, build.NO_BRAND_RULE, 1), plain)
        self.assertNotIn(build.NO_BRAND_RULE, sp)
        at = sp.index(block) + len(block)
        self.assertTrue(sp[at:].startswith("\nATECH MODULES AND BOARDS"),
                        sp[at:at + 80])

    def test_cap_over_every_preset(self):
        worst = 0
        for pid in S.PRESET_IDS:
            for name, d, moods in (("none", {"preset": pid}, 0),
                                   ("B", dict(F.STYLE_B, preset=pid), 1),
                                   ("worst", F.style_worst(pid), 3)):
                ws = self.fresh(d, moods)
                st = S.load(ws)
                for levels in (True, False):
                    b = S.prompt_block(st, levels=levels)
                    with self.subTest(preset=pid, case=name, levels=levels):
                        self.assertTrue(b)
                        self.assertLessEqual(len(b), 900)
                        self.assertNotIn("restyle", b.lower())
                        self.assertEqual(form_defects(b), [])
                    worst = max(worst, len(b))
        sys.stderr.write("\n  [R1404] largest style block %d\n" % worst)
        self.assertLessEqual(worst, 900)

    def test_numbers_dropped_cleanly(self):
        for pid, want in (("retro", "rounded edges: S.edges(body), r = S.radius(size);"),
                          ("workshop", "chamfered edges: S.edges(body), no round main edge;"),
                          ("faceted", "faceted planes: S.edges(body);"),
                          ("deco", "chamfered edges: S.edges(body), no round main edge;")):
            b = S._block(S.normalize({"preset": pid}), drop=["numbers"])
            self.assertIn(want, " ".join(b.split()))
            self.assertEqual(form_defects(b), [])

    def test_sabotage_the_old_drop_step_is_caught(self):
        edge = S.EDGE_WORDS["fillet"]
        broken = re.sub(r" \([^)]*\)", "", edge) % {"r": 0.12, "s": 1.5}
        self.assertNotEqual(form_defects("- Form: " + broken + ".\n"), [])

    def test_no_restyle_in_the_style_lines(self):
        texts = [S.LEVEL3_SOFT, S.LEVEL7, S.LEVEL9, S.SEED_LINE, S.EDIT_L1[1],
                 S.EDIT_L3_RADIUS_HARD, S.EDIT_L3_RADIUS_FACET, S.EDIT_L3_SEEDED[1],
                 S.EDIT_L3_SEEDED_HEAD[1], S.EDIT_L3_SEEDED_FILLET[1],
                 S.EDIT_L3_GATE[1], build.HW_MODULE_POINTER]
        for t in texts:
            self.assertNotIn("restyle", t.lower())

    def test_sabotage_restyle_in_a_line_is_caught(self):
        self.patch(S, "LEVEL7", S.LEVEL7 + " Restyle it.")
        self.assertIn("restyle", lv.level_text(7, style=S.normalize(
            {"preset": "retro"})).lower())


# ---------------------------------------------------------- level wording
class LevelWording(unittest.TestCase):

    HARD = ("workshop", "faceted", "deco")
    SOFT = ("bubbly", "retro", "nordic")

    def style(self, pid):
        return S.normalize({"preset": pid})

    def test_every_old_string_is_in_todays_text(self):
        where = {S.EDIT_L1[0]: (None, "toy_car.py"),
                 S.EDIT_L1_COLOUR[0]: (None, "toy_car.py"),     # STYLE-6
                 S.EDIT_L3_RADIUS_OLD: (None,),
                 S.EDIT_L3_SEEDED[0]: ("toy_car.py",),
                 S.EDIT_L3_SEEDED_HEAD[0]: ("toy_car.py",),       # review fix
                 S.EDIT_L3_SEEDED_FILLET[0]: ("toy_car.py",),
                 S.EDIT_L3_GATE[0]: (None, "toy_car.py")}
        seen = set()
        for pid in self.HARD + self.SOFT:
            for n, pairs in S.level_edits(self.style(pid)).items():
                for old, _new in pairs:
                    seen.add(old)
                    for seed in where[old]:
                        with self.subTest(preset=pid, level=n, seed=seed):
                            self.assertIn(old, lv.level_text(n, seed=seed))
        self.assertEqual(seen, set(where))

    def test_sabotage_reworded_level_breaks_it(self):
        old = S.EDIT_L3_GATE[0]
        rows = list(lv.LEVELS)
        t, p, c, g = rows[2]
        rows[2] = (t, p, c, g.replace("no sharp or faceted", "no harsh"))
        saved = lv.LEVELS
        lv.LEVELS = tuple(rows)
        try:
            self.assertNotIn(old, lv.level_text(3))
        finally:
            lv.LEVELS = saved

    def test_hard_style_level_three(self):
        for pid in self.HARD:
            for seed in (None, "toy_car.py"):
                t = lv.level_text(3, seed=seed, style=self.style(pid))
                with self.subTest(preset=pid, seed=seed):
                    for gone in ("RADIUS HIERARCHY", "round it through",
                                 "no sharp or faceted visible edge",
                                 # review fix: the seed's fillets are not "done",
                                 # and the gate no longer asks for highlights
                                 "already filleted", "highlights run on",
                                 "new fillet goes in"):
                        self.assertNotIn(gone, t)
                    self.assertEqual(t.count("S.edges"), 3 if seed else 2)
                    if seed:
                        self.assertIn("fillet=None", t)
                    self.assertNotIn(S.LEVEL3_SOFT, t)
                    self.assertIn("Shape the surfaces and smooth the edges".upper(), t)
        facet = lv.level_text(3, style=self.style("faceted"))
        self.assertIn("cad.facet planes on the outer form", facet)

    def test_sabotage_without_the_style_it_is_round(self):
        t = lv.level_text(3)
        self.assertIn("RADIUS HIERARCHY", t)
        self.assertIn("no sharp or faceted visible edge", t)

    def test_soft_style_level_three_is_todays_plus_its_line(self):
        for pid in self.SOFT:
            for seed in (None, "toy_car.py"):
                t = lv.level_text(3, seed=seed, style=self.style(pid))
                with self.subTest(preset=pid, seed=seed):
                    self.assertIn("\n" + S.LEVEL3_SOFT + "\n", t)
                    lines = [S.LEVEL3_SOFT] + ([S.SEED_LINE] if seed else [])
                    stripped = t
                    for line in lines:
                        stripped = stripped.replace("\n" + line, "", 1)
                    self.assertEqual(stripped, lv.level_text(3, seed=seed))

    def test_levels_seven_and_nine_and_the_seed_line(self):
        st = self.style("retro")
        for n in range(1, lv.COUNT + 1):
            un = lv.level_text(n, style=st)
            se = lv.level_text(n, seed="toy_car.py", style=st)
            with self.subTest(level=n):
                self.assertEqual(S.LEVEL7 in un, n == 7)
                self.assertEqual(S.LEVEL9 in un, n == 9)
                self.assertNotIn(S.SEED_LINE, un)
                self.assertEqual(S.SEED_LINE in se, n >= 2)
                # the style lines are checklist lines, never the GATE
                self.assertNotIn("STYLE:", se.split("\nGATE: ", 1)[1])
                self.assertNotIn(S.SEED_LINE, se.split("\nGATE: ", 1)[1])

    def test_level_one_sentence(self):
        for seed in (None, "toy_car.py"):
            t = lv.level_text(1, seed=seed, style=self.style("bubbly"))
            self.assertIn(S.EDIT_L1[1], t)
            self.assertNotIn(S.EDIT_L1[0], t)
            # EDIT_L1 is 20 shorter; STYLE-6's EDIT_L1_COLOUR 21 longer
            self.assertEqual(len(lv.level_text(1, seed=seed)) - len(t), 20 - 21)


class Advance(_Prompts):

    def test_advance_reads_the_style(self):
        ws = self.fresh({"preset": "workshop", "detail": "minimal"})
        lv.write(ws, 2, "toy_car.py")
        msg = lv.advance(ws)                       # run_eval: no keywords
        self.assertNotIn("RADIUS HIERARCHY", msg)
        self.assertIn(S.EDIT_L3_SEEDED[1], msg)
        self.assertIn(S.SEED_LINE, msg)
        lv.write(ws, 5, "toy_car.py")
        msg = lv.advance(ws)
        self.assertIn("at least 8 exterior detail-list items", msg)

    def test_build_next_level_reads_the_style(self):
        # msgs[i] is LEVEL i + 2
        msgs = self.next_levels({"preset": "workshop", "detail": "minimal"},
                                "toy_car.py")
        three = msgs[1]
        self.assertTrue(three.startswith("LEVEL 3 of 9"))
        self.assertNotIn("no sharp or faceted visible edge", three)
        self.assertIn(S.EDIT_L3_GATE[1], three)
        self.assertIn("at least 8 exterior detail-list items", msgs[4])
        self.assertIn(S.LEVEL7, msgs[5])
        self.assertIn(S.LEVEL9, msgs[7])
        for m in msgs:
            self.assertIn(S.SEED_LINE, m)

    def test_caller_keyword_wins(self):
        ws = self.fresh({"preset": "workshop"})
        lv.write(ws, 2)
        msg = lv.advance(ws, style=None, details=25, exterior=15, flaws=5,
                         brief_lines=20)
        self.assertIn("RADIUS HIERARCHY", msg)

    def test_sabotage_advance_without_the_style(self):
        ws = self.fresh({"preset": "workshop"})
        lv.write(ws, 2)
        self.patch(lv, "load_style", lambda workspace: None)
        self.assertIn("RADIUS HIERARCHY", lv.advance(ws))


# ------------------------------------------------------------ detail targets
class DetailTargets(_Prompts):
    """GUS-5's cases (INT A2), with a stub style returned by
    atech_style.load (only its "detail" key is real)."""

    def stub(self, detail):
        self.patch(S, "load", lambda ws=None: {"detail": detail, "problems": []})

    def numbers(self):
        return (_flat(self.levels()), _flat(self.one_turn()),
                _flat("\n".join(self.next_levels(seed="toy_car.py"))))

    def test_minimal(self):
        self.stub("minimal")
        self.assertEqual(lv.detail_targets(S.load()), (12, 8))
        self.assertEqual(build._level_values(self.fresh())["details"], 12)
        lvl, one, msgs = self.numbers()
        self.assertIn("at least 12 items, at least 8 on the outside", lvl)
        self.assertIn("about 12 items, the hero feature first, at least 8 on the "
                      "outside", one)
        self.assertIn("at least 8 exterior detail-list items", msgs)

    def test_rich(self):
        self.stub("rich")
        lvl, one, msgs = self.numbers()
        self.assertIn("at least 25 items, at least 15 on the outside", lvl)
        self.assertIn("about 25 items", one)
        self.assertIn("at least 15 exterior detail-list items", msgs)

    def test_sabotage_the_table(self):
        self.stub("minimal")
        self.patch(S, "DETAIL_TARGETS", dict(S.DETAIL_TARGETS, minimal=(25, 15)))
        lvl, _one, _msgs = self.numbers()
        self.assertNotIn("at least 12 items", lvl)

    def test_no_targets_is_byte_identical(self):
        ref = self.numbers()
        for name, setup in (
                ("None", lambda: self.patch(S, "load", lambda ws=None: None)),
                ("raising", lambda: self.patch(S, "load", raising_load)),
                ("no module", lambda: (self.patch(build, "_style_module", lambda: None),
                                       self.patch(lv, "_style_module", lambda: None)))):
            n = len(self._saved)
            setup()
            try:
                with self.subTest(case=name):
                    self.assertEqual(self.numbers(), ref)
            finally:
                while len(self._saved) > n:
                    obj, attr, val = self._saved.pop()
                    setattr(obj, attr, val)

    def test_bogus_detail_keeps_todays_numbers(self):
        # a detail level the table does not know: no targets (the stub is
        # still a style for the wording, so only the numbers are compared)
        self.stub("bogus")
        self.assertIsNone(lv.detail_targets(S.load()))
        lvl, one, msgs = self.numbers()
        self.assertIn("at least %d items, at least %d on the outside" % (
            build.QUALITY_DETAILS, build.QUALITY_EXTERIOR), lvl)
        self.assertIn("about %d items" % build.QUALITY_DETAILS, one)
        self.assertIn("at least %d exterior detail-list items"
                      % build.QUALITY_EXTERIOR, msgs)

    def test_quality_details_read_at_call_time(self):
        self.patch(build, "QUALITY_DETAILS", 31)
        self.patch(build, "QUALITY_EXTERIOR", 17)
        self.assertEqual(build._level_values()["details"], 31)
        lvl, one, _msgs = self.numbers()
        self.assertIn("at least 31 items, at least 17 on the outside", lvl)
        self.assertIn("about 31 items", one)

    def test_no_argument_level_values(self):
        v = build._level_values()
        self.assertEqual((v["details"], v["exterior"]),
                         (build.QUALITY_DETAILS, build.QUALITY_EXTERIOR))


# ------------------------------------------------------------------- budget
class Budget(_Prompts):

    def test_styled_car_within_budget(self):
        """The worst style (bubbly worst case) on R601's car, with the
        REJECTED line: measured levels 31,948, one-turn 31,422 (+700)."""
        lvl = self.levels(F.style_worst("bubbly"), moods=3)
        one = self.one_turn(F.style_worst("bubbly"), moods=3)
        sys.stderr.write("\n  [R1404] styled car (bubbly worst): levels %d, "
                         "one-turn %d (+%d)\n" % (len(lvl), len(one),
                                                  R600.PANEL_SUFFIX))
        self.assertIn(lv.REJECTED_LINE, lvl)
        self.assertIn("mood_3.jpg", lvl)
        self.assertLessEqual(len(lvl) + R600.PANEL_SUFFIX, R600.PROMPT_MAX)
        self.assertLessEqual(len(one) + R600.PANEL_SUFFIX, R600.PROMPT_MAX)

    def test_every_preset_worst_within_budget(self):
        rows = []
        for pid in S.PRESET_IDS:
            lvl = len(self.levels(F.style_worst(pid), moods=3))
            one = len(self.one_turn(F.style_worst(pid), moods=3))
            rows.append((lvl, one, pid))
            with self.subTest(preset=pid):
                self.assertLessEqual(lvl, BUDGET)
                self.assertLessEqual(one, BUDGET)
        sys.stderr.write("\n  [R1404] worst preset: levels %d (%s), one-turn %d "
                         "(+%d)\n" % (max(rows)[0], max(rows)[2],
                                      max(r[1] for r in rows), R600.PANEL_SUFFIX))

    def test_sabotage_an_uncapped_block_breaks_it(self):
        real = S.prompt_block
        self.patch(S, "prompt_block", lambda d, limit=900, levels=False:
                   real(d, limit=900, levels=levels) * 3)
        lvl = self.levels(F.style_worst("bubbly"), moods=3)
        self.assertGreater(len(lvl), BUDGET)


class ReviewFixes(_Prompts):

    def test_short_card_makes_no_tuple_claim(self):
        # card-tuple-claim: the 24-character card cuts "returns (lower,
        # upper)", so "never a tuple unless its line says otherwise" was false
        lvl = _flat(self.levels(F.style_worst("retro"), moods=3))
        self.assertIn("cad.split(", lvl)
        self.assertNotIn("into (lower, upper)", lvl)
        self.assertNotIn("never a tuple", lvl)
        self.assertIn("returns a SHAPE unless its docstring says otherwise", lvl)

    def test_any_capped_block_fits_the_budget(self):
        # budget: any block up to the cap fits, not only the worst sample
        for pid in S.PRESET_IDS:
            with_block = len(self.levels(F.style_worst(pid), moods=3))
            block = len(S.prompt_block(S.load(self.ws_path), levels=True))
            with self.subTest(preset=pid):
                self.assertLessEqual(with_block - block + S.BLOCK_MAX, BUDGET)


if __name__ == "__main__":
    unittest.main()
