"""R1405: the style in ./check's STYLE note, in the brief and in the
brief's acceptance rows (SPEC-style f.1-f.3).

    <bundled python> -m unittest -v test_style_check_r1405

Plain python for everything but one class, which runs the real check.py
under the bundled freecadcmd (skipped when it is missing).

Covered, each with its sabotage case:

- The STYLE note on the shared canned result (style_fixtures.CANNED_RES):
  every part coral -> "off palette"; a rounded style with an unsoftened
  box -> "sharp outer edges"; no matching text -> "not found"; letters
  the font cannot draw are named. check.py appends it after the
  scorecard lines, as NOTE lines only (never a problem or a warning), also
  when the scorecard itself cannot run; a real ./check under a style.json
  prints it, and without one it does not.
- The brief (f.1): "a handheld console", "a retro console" and "I want a
  car" are no longer prints (they were before: sabotage by taking the fix
  out); "a toy car", "a phone stand for my car", "a car phone mount", "a
  handheld mirror" and "a lightweight phone stand in light grey" still
  are. The character block comes from the workspace's style.json only;
  the CHARACTER line is in BRIEF.md and the agent's BRIEF only with a
  style. A design-level message never changes brief.json.
- Acceptance (f.2): facts_from_check fills "colours" from part_colours
  (the nearest brief colour word) and "texts" from texts; the colours row
  of a style's palette passes with its body and accent words, also on
  the product window's export names and hex colours, and its text and
  reason name the roles, never the nearest word; the
  personal_text row is met / not met (missing letters named) / unknown
  without a text record.
"""
import ast
import importlib.util
import json
import os
# R1730: one test here pins the nine-level ladder; it stays behind
# ATECH_LADDER=nine.
os.environ["ATECH_LADDER"] = "nine"
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import style_fixtures as F                             # noqa: E402

ADDON, KIT = F.ADDON, F.KIT
import atech_style as S                                # noqa: E402
import atech_levels as lv                              # noqa: E402
import p2p_accept as A                                 # noqa: E402
import p2p_brief as B                                  # noqa: E402
from acadagent import p2p_ws                           # noqa: E402

CORAL = [0.95, 0.45, 0.38]
#: (request, print_only) - the f.1 table after the fix
TABLE = [("a handheld game console", False), ("a handheld console", False),
         ("a retro console", False), ("I want a car", False),
         ("a racing car for my son", False), ("a toy car", True),
         ("a phone stand for my car", True), ("a car phone mount", True),
         ("a handheld mirror", True),
         ("a lightweight phone stand in light grey", True)]
#: the rows that were prints before the fix
FIXED = ("a handheld console", "a retro console", "I want a car")


def load_check():
    """agent_kit/check.py as a module of its own (it imports no FreeCAD at
    the top)."""
    spec = importlib.util.spec_from_file_location(
        "atech_check_r1405", os.path.join(KIT, "check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Ws(unittest.TestCase):

    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="r1405-")
        self.addCleanup(shutil.rmtree, self.ws, True)
        self._saved = []
        self.addCleanup(self._restore)
        # the helpers' refusals another test module left in this process
        # (./check clears them before each run)
        self.patch(S, "REFUSED", [])

    def _restore(self):
        for obj, name, val in reversed(self._saved):
            setattr(obj, name, val)

    def patch(self, obj, name, val):
        self._saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, val)

    def style(self, d=F.STYLE_RETRO):
        F.write_style(self.ws, d)
        return self.ws


# ------------------------------------------------------------- STYLE note
class StyleNote(_Ws):

    def lines(self, res):
        return S.check_lines(res, self.style())

    def test_canned_result(self):
        out = self.lines(F.canned_res())
        self.assertEqual(out[0], "STYLE note: Retro radio · Walnut (advisory, never a gate)")
        text = "\n".join(out)
        self.assertIn("1 colour off palette: #E6E6E6 (\"Back\")", text)
        self.assertIn("edges: rounded, as the style asks (12 of 14 outer edges round)",
                      text)
        self.assertIn('owner\'s text: "LEO" found', text)

    def test_sabotage_every_part_coral(self):
        res = F.canned_res()
        for p in res["part_colours"]:
            p["rgb"] = list(CORAL)
        text = "\n".join(self.lines(res))
        self.assertIn("0/5 parts on palette", text)
        self.assertIn("off palette: #F27361", text)

    def test_sabotage_rounded_style_unsoftened_box(self):
        res = F.canned_res()
        res["style_edges"] = {"Box": {"round": 0, "sharp": 12}}
        self.assertIn("  edges: 12 sharp outer edges; the style is rounded",
                      self.lines(res))

    def test_sabotage_no_personal_text(self):
        res = F.canned_res()
        res["texts"] = []
        self.assertIn('  owner\'s text: "LEO" not found', self.lines(res))
        res["texts"] = [{"text": "LEO", "label": None, "missing": ["O"]}]
        self.assertIn("  owner's text: letters this font cannot draw: O",
                      self.lines(res))
        del res["texts"]
        self.assertIn("  owner's text: CANNOT DETERMINE (no text record)",
                      self.lines(res))


class CheckWiring(_Ws):

    @classmethod
    def setUpClass(cls):
        cls.check = load_check()

    def res(self):
        r = F.canned_res()
        r.update(script=os.path.join(self.ws, "model.py"), problems=[], warnings=[],
                 notes=["SCORECARD overall 100 x 50 x 30 mm"])
        return r

    def test_note_after_the_scorecard_lines(self):
        self.style()
        r = self.res()
        self.check._style_note(r)
        self.assertEqual(r["notes"][0], "SCORECARD overall 100 x 50 x 30 mm")
        self.assertTrue(r["notes"][1].startswith("STYLE note: Retro radio"))
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["warnings"], [])

    def test_no_style_no_note(self):
        r = self.res()
        self.check._style_note(r)
        self.assertEqual(r["notes"], ["SCORECARD overall 100 x 50 x 30 mm"])

    def test_scorecard_appends_it_even_when_the_card_fails(self):
        self.style()
        r = self.res()
        self.check._scorecard(r, None, None, {}, [], "")   # no document: the card fails
        self.assertTrue(any(n.startswith("STYLE note: Retro radio") for n in r["notes"]),
                        r["notes"])
        self.assertEqual(r["problems"], [])
        self.assertFalse([w for w in r["warnings"] if "style" in w.lower()], r["warnings"])

    def test_source_order_and_no_gate(self):
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        body = ast.unparse(fns["_scorecard"])
        self.assertLess(body.index("extend(card['lines'])"), body.rindex("_style_note(res)"))
        note = ast.unparse(fns["_style_note"])
        self.assertIn("atech_style.check_lines(res, ws)", note)
        self.assertNotIn("problems", note)
        self.assertNotIn("warnings", note)
        names = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
        # STYLE-2's anchor still holds: _style_facts directly before _scorecard
        self.assertEqual(names[names.index("_scorecard") - 1], "_style_facts")

    def test_refusals_are_note_lines(self):
        # review fix (silent-style-helper-failures): a refused S.surface /
        # S.edges reaches ./check's output as a NOTE, never a failure
        import types
        look = types.ModuleType("atech_look")
        look._REFUSED = [("skin_pattern", "offset, arc joins: Null shape - the input "
                                          "was kept unchanged"),
                         ("facet", "size 20.0 mm is outside 2-12 mm - the input was "
                                   "kept unchanged")]
        self.patch(S, "REFUSED", [("S.surface", "skin_pattern: offset, arc joins: Null "
                                                "shape - pass core=")])
        saved = sys.modules.get("atech_look")
        sys.modules["atech_look"] = look
        try:
            r = self.res()
            self.check._style_note(r)            # no style.json: the lines still come
        finally:
            if saved is None:
                sys.modules.pop("atech_look", None)
            else:
                sys.modules["atech_look"] = saved
        notes = [n for n in r["notes"] if n.startswith("style: ")]
        self.assertEqual(notes, [
            "style: S.surface did not do its job: skin_pattern: offset, arc joins: Null "
            "shape - pass core=",
            "style: facet did not do its job: size 20.0 mm is outside 2-12 mm - the "
            "input was kept unchanged"])       # skin_pattern's own row is said once
        self.assertEqual([x["helper"] for x in r["style_refused"]], ["S.surface", "facet"])
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["warnings"], [])

    def test_sabotage_without_the_refusal_lines_nothing_is_said(self):
        self.patch(S, "REFUSED", [("S.edges", "chamfer_safe(r=2) failed")])
        self.patch(self.check, "_style_refusals", lambda res: None)
        r = self.res()
        self.check._style_note(r)
        self.assertFalse([n for n in r["notes"] if n.startswith("style: ")])

    def test_refusals_cleared_before_each_run(self):
        self.patch(S, "REFUSED", [("S.edges", "x")])
        sys.modules["atech_style"] = S
        self.check._reset_details()
        self.assertEqual(S.REFUSED, [])

    def test_sabotage_without_the_hook_no_note(self):
        self.style()
        self.patch(self.check, "_style_note", lambda res: None)
        r = self.res()
        self.check._scorecard(r, None, None, {}, [], "")
        self.assertFalse([n for n in r["notes"] if n.startswith("STYLE note")])


def _fc():
    p = os.environ.get("ATECH_FREECADCMD")
    if p and os.path.exists(p):
        return p
    p = os.path.join(ADDON, "..", "..", "dist", "build", "squashfs-root", "usr", "bin",
                     "freecadcmd")
    return p if os.path.exists(p) else None


FC = _fc()
MODEL = u'''import Part
import atech_cad as cad
S = cad.style()
body = doc.addObject("Part::Feature", "Body")
body.Shape = cad.soften(Part.makeBox(40, 30, 20), 3)
body.ViewObject.ShapeColor = %s
plate = cad.text(Part.makeBox(50, 24, 4, cad.V((50, 0, 0))), u"LEO", (75, 12, 4),
                 (0, 0, 1), 6, depth=0.6, mode="deboss", up=(0, 1, 0))
p = doc.addObject("Part::Feature", "Plate")
p.Shape = plate
p.ViewObject.ShapeColor = S.color("accent")
'''


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
class RealCheck(unittest.TestCase):
    """check.py on a tiny model.py: the NOTE lines it prints."""

    @staticmethod
    def run_check(style, body='S.color("body")', model=None):
        ws = tempfile.mkdtemp(prefix="r1405-fc-")
        try:
            with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
                fh.write(model if model is not None else MODEL % body)
            if style is not None:
                F.write_style(ws, style)
            env = dict(os.environ, ATECH_CHECK_SCRIPT=os.path.join(ws, "model.py"),
                       ATECH_CHECK_PNG="")
            p = subprocess.run([FC, os.path.join(KIT, "check.py")], env=env,
                               capture_output=True, text=True, timeout=600,
                               cwd=tempfile.gettempdir())
            out = p.stdout + p.stderr
            for line in reversed(out.splitlines()):
                if line.startswith("ATECH_CHECK="):
                    return json.loads(line[len("ATECH_CHECK="):]), out
            raise AssertionError("no ATECH_CHECK line:\n" + out[-3000:])
        finally:
            shutil.rmtree(ws, ignore_errors=True)

    @classmethod
    def setUpClass(cls):
        cls.styled, cls.styled_out = cls.run_check(F.STYLE_RETRO)
        cls.coral, _ = cls.run_check(F.STYLE_RETRO, body='cad.color("coral")')
        cls.plain, cls.plain_out = cls.run_check(None)

    def note(self, res):
        return [n for n in res.get("notes", []) if n.startswith("STYLE note")
                or n.startswith("  ")]

    def test_styled_prints_the_note(self):
        notes = self.note(self.styled)
        self.assertTrue(notes and notes[0].startswith("STYLE note: Retro radio · Walnut"),
                        self.styled.get("notes"))
        text = "\n".join(notes)
        self.assertIn("2/2 parts on palette", text)
        self.assertIn('owner\'s text: "LEO" found', text)
        self.assertIn("style roles used by model.py: body, accent", text)
        self.assertIn("NOTE STYLE note: Retro radio", self.styled_out)
        for p in self.styled.get("problems", []) + self.styled.get("warnings", []):
            self.assertNotIn("style", p.lower())

    def test_sabotage_coral_body_is_off_palette(self):
        text = "\n".join(self.note(self.coral))
        self.assertIn("1/2 parts on palette", text)
        self.assertIn("off palette", text)
        self.assertIn('("Body")', text)

    def test_no_style_no_note(self):
        self.assertFalse([n for n in self.plain.get("notes", [])
                          if n.startswith("STYLE note")])
        self.assertNotIn("STYLE note", self.plain_out)


#: the review's product: the style helpers as the prompt names them
REVIEW_MODEL = u'''import Part
import atech_cad as cad
S = cad.style()
body = S.edges(Part.makeBox(90, 60, 50, cad.V((-45, -30, 4))))
body = S.surface(body)
pts = [(x, y, 4) for x in (-33, 33) for y in (-20, 20)]
%s
body = cad.text(body, S.mark(), (0, -30, 35), (0, -1, 0), 8, depth=0.6, mode="deboss",
                up=(0, 0, 1), font=S.font)
o = doc.addObject("Part::Feature", "Body")
o.Shape = body
o.ViewObject.ShapeColor = S.color("secondary")
'''
FUSED = "body = S.feet(pts, h=4, d=10, body=body)"
APART = '''for i, f in enumerate(S.feet(pts, h=4, d=10)):
    p = doc.addObject("Part::Feature", "Foot_%d" % i)
    p.Shape = f'''


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
class RealCheckReview(unittest.TestCase):
    """The review's fixes through the real check.py on a workshop product:
    fused style feet pass, a refused S.surface and a wrong colour role are
    NOTE lines, the edge verdict is right (sabotage: the feet as parts of
    their own fail the joint gate)."""

    @classmethod
    def setUpClass(cls):
        style = {"v": 1, "preset": "workshop"}
        cls.fused, cls.fused_out = RealCheck.run_check(style, model=REVIEW_MODEL % FUSED)
        cls.apart, _ = RealCheck.run_check(style, model=REVIEW_MODEL % APART)

    def test_fused_feet_pass(self):
        self.assertEqual(self.fused.get("problems"), [], self.fused_out[-3000:])
        self.assertTrue(self.fused.get("ok"))

    def test_refused_surface_and_wrong_role_are_notes(self):
        out = self.fused_out
        self.assertIn("NOTE style: S.surface did not do its job: skin_pattern:", out)
        self.assertIn("NOTE   unknown colour role 'secondary': the body colour was used", out)
        self.assertIn("NOTE   edges: chamfered, as the style asks", out)
        for p in self.fused.get("problems", []) + self.fused.get("warnings", []):
            self.assertNotIn("style", p.lower())

    def test_sabotage_feet_apart_fail(self):
        self.assertTrue([p for p in self.apart.get("problems", []) if "Foot_" in p],
                        self.apart.get("problems"))


# ------------------------------------------------------------------ brief
class BriefWords(unittest.TestCase):

    def test_table(self):
        for req, want in TABLE:
            with self.subTest(request=req):
                self.assertEqual(B.brief(req)["print_only"], want)

    def test_sabotage_without_the_fix_they_are_prints(self):
        saved = B.SMART_WORDS, B.VEHICLE_WORDS
        try:
            B.SMART_WORDS = [w for w in B.SMART_WORDS if w != "console"]
            B.VEHICLE_WORDS = []
            for req in FIXED:
                with self.subTest(request=req):
                    self.assertTrue(B.brief(req)["print_only"])
        finally:
            B.SMART_WORDS, B.VEHICLE_WORDS = saved

    def test_handheld_is_a_size_word_not_electronics(self):
        self.assertNotIn("handheld", B.SMART_WORDS)
        self.assertIn("console", B.SMART_WORDS)
        self.assertEqual(B.VEHICLE_WORDS, ["car", "cars", "vehicle", "truck", "rover"])


class BriefCharacter(_Ws):

    def test_character_from_the_style(self):
        b = B.brief("I want a car", ws=self.style())
        c = b["character"]
        self.assertEqual(c["source"], "style")
        self.assertEqual(c["words"], S.load(self.ws)["words"])
        self.assertEqual(c["palette"]["body"], "#6B4226")
        self.assertEqual(c["palette"]["accent"], "#D4A017")
        self.assertEqual(c["personal_text"], "LEO")
        line = B.brief_lines(b)
        self.assertEqual(line, ["CHARACTER: %s · palette #6B4226 #EFE6D2 #D4A017 · text "
                                "\"LEO\"" % ", ".join(c["words"])])
        self.assertIn("- **Character:** %s" % line[0][len("CHARACTER: "):], B.markdown(b))
        self.assertIn("- " + line[0] + ".", B.agent_text(b))

    def test_no_style_no_character(self):
        for ws in (None, self.ws):
            b = B.brief("I want a car", ws=ws)
            self.assertIsNone(b["character"]["source"])
            self.assertEqual(B.brief_lines(b), [])
            self.assertNotIn("Character", B.markdown(b))
            self.assertNotIn("CHARACTER", B.agent_text(b))
        # the brief of an older brief.json (no "character" key) reads the same
        old = B.brief("I want a car")
        old.pop("character")
        self.assertEqual(B.markdown(old), B.markdown(B.brief("I want a car")))

    def test_unreadable_style_no_character(self):
        self.style(b"{nope")
        self.assertIsNone(B.brief("I want a car", ws=self.ws)["character"]["source"])

    def test_sabotage_the_words_fallback_is_gone(self):
        # revision 1's from_words: a request's words never make a character
        b = B.brief("a cozy retro walnut and brass desk lamp", ws=self.ws)
        self.assertIsNone(b["character"]["source"])

    def test_update_follows_a_new_style(self):
        b = B.brief("I want a car", ws=self.ws)
        self.style()
        nb = B.update(b, "make it blue", ws=self.ws)
        self.assertEqual(nb["character"]["source"], "style")
        self.assertTrue(any(c.startswith("style: ") for c in nb["changes"]))
        self.assertEqual(B.update(nb, "make it blue", ws=self.ws)["changes"], [])

    def test_workspace_brief_has_the_character(self):
        self.style()
        b = p2p_ws.on_user_turn(self.ws, "I want a car with a light")
        self.assertEqual(b["character"]["source"], "style")
        with open(os.path.join(self.ws, p2p_ws.BRIEF_MD), encoding="utf-8") as fh:
            self.assertIn("**Character:**", fh.read())

    def test_level_message_does_not_change_the_brief(self):
        p2p_ws.on_user_turn(self.ws, "I want a car")
        path = os.path.join(self.ws, B.BRIEF_FILE)
        with open(path, "rb") as fh:
            before = fh.read()
        self.style()
        for n in range(2, lv.COUNT + 1):
            msg = lv.level_message(n, seed="toy_car.py", style=S.load(self.ws))
            self.assertTrue(lv.is_level_turn(msg))
            p2p_ws.on_user_turn(self.ws, msg)
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), before)

    def test_sabotage_without_the_guard_a_level_changes_it(self):
        p2p_ws.on_user_turn(self.ws, "I want a car")
        path = os.path.join(self.ws, B.BRIEF_FILE)
        with open(path, "rb") as fh:
            before = fh.read()
        self.patch(lv, "is_level_turn", lambda request: False)
        p2p_ws.on_user_turn(self.ws, lv.level_message(7, seed="toy_car.py"))
        with open(path, "rb") as fh:
            self.assertNotEqual(fh.read(), before)


# ------------------------------------------------------------- acceptance
class Acceptance(_Ws):

    def brief(self):
        return B.brief("I want a car", ws=self.style())

    def rows(self, res):
        b = self.brief()
        return {r["id"]: r for r in A.check(b, A.facts_from_check(res, self.ws))}

    def test_facts_colours_and_texts(self):
        f = A.facts_from_check(F.canned_res(), self.ws)
        self.assertEqual(f["colours"], ["brown", "gold", "white"])
        self.assertEqual(f["texts"], F.CANNED_RES["texts"])
        res = F.canned_res()
        del res["part_colours"], res["texts"]
        f = A.facts_from_check(res, self.ws)
        self.assertIsNone(f["colours"])
        self.assertIsNone(f["texts"])

    def test_palette_colours_row(self):
        b = self.brief()
        row = [a for a in b["acceptance"] if a["id"] == "colours"][0]
        self.assertEqual(row["colours"], ["brown", "gold"])
        self.assertEqual(row["text"], "Printed in the style's colours")
        self.assertEqual(self.rows(F.canned_res())["colours"]["state"], A.MET)

    def test_row_text_never_names_the_nearest_word(self):
        # Lemon's body #FFE08A is nearest to "pink": the match uses the
        # word, the text and the reason name the roles
        b = B.brief("I want a car", ws=self.style(S.from_preset("bubbly", 1)))
        row = [a for a in b["acceptance"] if a["id"] == "colours"][0]
        self.assertEqual(row["colours"], ["pink"])
        self.assertNotIn("pink", row["text"])
        got = {r["id"]: r for r in A.check(b, {"colours": ["Matte white"]})}
        self.assertEqual(got["colours"]["state"], A.NOT_MET)
        self.assertEqual(got["colours"]["detail"],
                         "no part in the style's body and accent colour")

    def test_sabotage_no_accent_part_fails_the_palette(self):
        res = F.canned_res()
        res["part_colours"] = [p for p in res["part_colours"] if p["label"] != "Knob"
                               and p["label"] != "Grille"]
        row = self.rows(res)["colours"]
        self.assertEqual(row["state"], A.NOT_MET)
        self.assertEqual(row["detail"], "no part in the style's accent colour")

    def test_product_window_colours_match_the_palette(self):
        # the product window gives export names or "#rrggbb" (a style's
        # walnut and gold are not kit colours), never brief words
        b = self.brief()
        facts = {"colours": ["#6b4226", "#d4a017", "Matte white"]}
        rows = {r["id"]: r for r in A.check(b, facts)}
        self.assertEqual(rows["colours"]["state"], A.MET)
        b = B.brief("a red and white lamp")
        rows = {r["id"]: r for r in A.check(b, {"colours": ["Matte white",
                                                             "Signal red"]})}
        self.assertEqual(rows["colours"]["state"], A.MET)

    def test_sabotage_other_product_colours_are_not_met(self):
        b = self.brief()
        rows = {r["id"]: r for r in A.check(b, {"colours": ["#1F4FA0",
                                                             "Matte white"]})}
        self.assertEqual(rows["colours"]["state"], A.NOT_MET)
        self.assertEqual(rows["colours"]["detail"],
                         "no part in the style's body and accent colour")

    def test_no_part_colours_is_unknown(self):
        res = F.canned_res()
        del res["part_colours"]
        self.assertEqual(self.rows(res)["colours"]["state"], A.UNKNOWN)

    def test_prompt_colours_win_and_clear_is_not_measured(self):
        b = B.brief("a clear and brown lamp", ws=self.style())
        row = [a for a in b["acceptance"] if a["id"] == "colours"][0]
        self.assertEqual(row["colours"], ["clear", "brown"])
        got = {r["id"]: r for r in A.check(b, A.facts_from_check(F.canned_res(),
                                                                  self.ws))}
        self.assertEqual(got["colours"]["state"], A.UNKNOWN)

    def test_personal_text_row(self):
        self.assertEqual(self.rows(F.canned_res())["personal_text"]["state"], A.MET)
        res = F.canned_res()
        res["texts"] = [{"text": "ATECH", "label": None, "missing": []}]
        self.assertEqual(self.rows(res)["personal_text"]["state"], A.NOT_MET)
        res["texts"] = [{"text": "leo", "label": None, "missing": ["e"]}]
        row = self.rows(res)["personal_text"]
        self.assertEqual(row["state"], A.NOT_MET)
        self.assertIn("e", row["detail"])
        del res["texts"]
        self.assertEqual(self.rows(res)["personal_text"]["state"], A.UNKNOWN)

    def test_no_personal_text_no_row(self):
        d = dict(F.STYLE_RETRO, personal={"text": ""})
        b = B.brief("I want a car", ws=self.style(d))
        self.assertNotIn("personal_text", [a["id"] for a in b["acceptance"]])
        b = B.brief("I want a car")
        self.assertNotIn("personal_text", [a["id"] for a in b["acceptance"]])
        self.assertNotIn("colours", [a["id"] for a in b["acceptance"]])


if __name__ == "__main__":
    unittest.main()
