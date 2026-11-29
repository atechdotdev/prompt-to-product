"""R1409: the eval harness runs styled items, and style_compare judges them
(SPEC-style j.1, j.2).

What is pinned:
  items       tests/eval/style_items.json: car_none (no style), car_retro,
              car_bubbly_mia (bubbly, "MIA", for my daughter Mia, star) and
              hook_workshop (workshop, "levels": false); item_style() turns
              each into a style.json dict set by "eval"; an unknown preset
              is an error before any agent turn
  job fields  production_argv puts "style" and "prompt_off": "levels" in the
              fc job only when the item asks; run_prompt passes them only
              then (older fakes without the keywords still work)
  real argv   (freecadcmd) fc_build's argv mode saves style.json BEFORE
              _turn_args computes the system prompt: the STYLE block names
              the retro palette; with levels off no ladder starts.
              SABOTAGE: with no style there is no STYLE block.
  dest        run_prompt copies the workspace's style.json into the item's
              folder; rescore_result's build workspace holds it too
  max level   --max-level 1 ends the item on its passing level 1: no level 2
              message, the marker stays at 1, model_level1.py is kept.
              SABOTAGE: with no limit, level 2 is sent.
  compare     style_compare's palette share is by AREA; verdicts are PASS /
              FAIL / CANNOT DETERMINE. With freecadcmd, on a canned run: a
              model that wears S.color passes palette, S.color and the free
              recolour; SABOTAGE: the same model with hard-coded colours
              FAILS all three; a model that kills the check before its
              ATECH_CHECK= line, and a freecadcmd that prints nothing, are
              CANNOT DETERMINE.

    cd addon/AcadAgent/tests && <built python> -m unittest test_style_eval_hooks_r1409 -v
"""
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import test_eval_harness_r280 as L  # noqa: E402  (run_eval on the path, ladder fakes)
R = L.R
T = L.T
EVAL = os.path.join(HERE, "eval")
sys.path.insert(0, EVAL)
import style_compare as C  # noqa: E402
import atech_levels as lv  # noqa: E402
import atech_style as S  # noqa: E402

FC = T.FC
ARTIFACTS = os.environ.get("ATECH_ARTIFACTS") or ""

MODEL = """import FreeCAD as App
import Part
import atech_cad as cad

S = cad.style()
doc = App.ActiveDocument or App.newDocument("M")
body = doc.addObject("Part::Feature", "Body")
body.Shape = S.edges(Part.makeBox(60, 40, 30))
body.ViewObject.ShapeColor = %s
cap = doc.addObject("Part::Feature", "Cap")
cap.Shape = Part.makeBox(60, 40, 6, App.Vector(0, 0, 30))
cap.ViewObject.ShapeColor = %s
doc.recompute()
"""
STYLED = MODEL % ('S.color("body")', 'S.color("accent")')
HARD = MODEL % ("(1.0, 0.0, 0.0)", "(0.0, 0.0, 1.0)")
DIES = "import os\nos._exit(0)\n"
BROKEN = "import FreeCAD\nraise RuntimeError('broken on purpose')\n"


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ------------------------------------------------------------------ items
class Items(unittest.TestCase):

    def test_the_tracked_items(self):
        items = {i["id"]: i for i in R.load_style_items(R.STYLE_ITEMS)}
        self.assertEqual(sorted(items), ["car_bubbly_mia", "car_none", "car_retro",
                                         "hook_workshop"])
        for iid in ("car_none", "car_retro", "car_bubbly_mia"):
            self.assertEqual(items[iid]["prompt"], "I want a car")
        self.assertEqual(items["hook_workshop"]["prompt"], "a wall hook for headphones")
        self.assertIs(items["hook_workshop"]["levels"], False)
        self.assertIsNone(R.item_style(items["car_none"]["style"]))
        retro = R.item_style(items["car_retro"]["style"])
        self.assertEqual((retro["preset"], retro["set_by"]), ("retro", "eval"))
        mia = R.item_style(items["car_bubbly_mia"]["style"])
        self.assertEqual(mia["preset"], "bubbly")
        self.assertEqual(mia["personal"]["text"], "MIA")
        self.assertEqual(mia["personal"]["for"], "my daughter Mia")
        self.assertEqual(mia["personal"]["motif"], "star")
        self.assertEqual(mia["palette"], S.from_preset("bubbly")["palette"])
        self.assertEqual(R.item_style("workshop")["edges"], "chamfer")
        with open(R.STYLE_ITEMS, encoding="utf-8") as fh:
            raw = fh.read()
        self.assertNotIn("/home/", raw)
        self.assertNotIn("/Users/", raw)

    def test_bad_styles_fail_early(self):
        with self.assertRaises(ValueError):
            R.item_style("no_such_look")
        with self.assertRaises(ValueError):
            R.item_style({"preset": "no_such_look"})
        with self.assertRaises(ValueError):
            R.item_style(42)

    def test_expectations_include_the_style_items(self):
        self.assertIn("car_retro", R.load_expectations())


# ------------------------------------------------------------- job fields
class JobFields(unittest.TestCase):

    def setUp(self):
        self.saved = R.fc_job
        self.jobs = []

        def job(j):
            self.jobs.append(dict(j))
            return ({"workspace": "/ws", "first": ["claude", R.MSG_PH],
                     "resume": ["claude", R.SID_PH, R.MSG_PH], "source": "fake",
                     "document_brief": "B", "private_dirs": []}, "")
        R.fc_job = job

    def tearDown(self):
        R.fc_job = self.saved

    def test_style_and_levels_reach_the_job(self):
        st = R.item_style("retro")
        R.production_argv("/root", None, "I want a car", style=st, levels=False)
        j = self.jobs[-1]
        self.assertEqual(j["style"], st)
        self.assertEqual(j["prompt_off"], "levels")
        self.assertEqual(j["mode"], "argv")

    def test_no_style_no_fields(self):
        R.production_argv("/root", None, "I want a car")
        self.assertNotIn("style", self.jobs[-1])
        self.assertNotIn("prompt_off", self.jobs[-1])


@unittest.skipIf(FC is None, "freecadcmd not found")
class RealArgv(unittest.TestCase):
    """fc_build's argv mode, for real: the style is in the workspace before
    the system prompt is computed."""

    def argv(self, **kw):
        root = tempfile.mkdtemp(prefix="r1409-argv-")
        self.addCleanup(shutil.rmtree, root, True)
        p = R.production_argv(root, None, "I want a car", **kw)
        for d in p.get("private_dirs") or []:
            self.addCleanup(shutil.rmtree, d, True)
        return p, R.system_prompt_of(p["first"]) or ""

    def test_style_block_and_no_ladder(self):
        p, sp = self.argv(style=R.item_style("retro"), levels=False)
        ws = p["workspace"]
        self.assertTrue(os.path.isfile(os.path.join(ws, "style.json")))
        self.assertEqual(S.load(ws)["preset"], "retro")
        self.assertIn("STYLE, the user's choice", sp)
        self.assertIn("#2F7F86", sp)
        self.assertIsNone(R.ladder_level(ws), "levels were not switched off")
        self.assertTrue(p["acadagent_file"].startswith(R.ADDON),
                        "the run did not load this tree's addon")

    def test_sabotage_no_style_no_block(self):
        p, sp = self.argv()
        self.assertFalse(os.path.isfile(os.path.join(p["workspace"], "style.json")))
        self.assertNotIn("STYLE, the user's choice", sp)

    def test_levels_off_against_a_ladder_that_starts(self):
        """The ladder only starts in quality mode with the Atech library
        (the suite runs in fast mode), so "no ladder" above cannot fail by
        itself. Here the same item with levels on starts LEVEL 1 (the
        control) and with "levels": false does not."""
        models = os.path.join(R.REPO, "models")
        if not os.path.isfile(os.path.join(models, R.LIBRARY_MARKER)):
            self.skipTest("no Atech module library here")
        saved = {k: os.environ.get(k) for k in ("ATECH_PROMPT_MODE", R.LIBRARY_ENV)}

        def restore():
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(restore)
        os.environ["ATECH_PROMPT_MODE"] = "quality"
        os.environ.setdefault(R.LIBRARY_ENV, models)
        on, sp_on = self.argv(style=R.item_style("retro"))
        if R.ladder_level(on["workspace"]) is None:
            self.skipTest("the ladder does not start here (no library in the child)")
        off, sp_off = self.argv(style=R.item_style("retro"), levels=False)
        self.assertIsNone(R.ladder_level(off["workspace"]), "levels were not switched off")
        self.assertIn("STYLE, the user's choice", sp_off)
        self.assertLess(len(sp_off), len(sp_on), "the levels text is still in the prompt")


# ------------------------------------------------------- dest and rescore
class StyleIntoDest(T._Faked):

    def setUp(self):
        super().setUp()
        ws = self.ws
        self.calls = []

        def argv(root, seed=None, request=None, **kw):
            self.calls.append(kw)
            if kw.get("style"):
                S.save(ws, kw["style"])
            return {"workspace": ws, "first": ["claude", R.MSG_PH],
                    "resume": ["claude", "--resume", R.SID_PH, R.MSG_PH],
                    "document_brief": "BRIEF", "source": "fake", "private_dirs": []}
        R.production_argv = argv

    def test_style_json_is_kept_with_the_item(self):
        self.script([("A = 1\n", T._turn())], [(True, "")])
        r = self.run_item(item={"id": "spk", "prompt": "a car", "style": "retro",
                                "levels": False, "expect": {}})
        kw = self.calls[-1]
        self.assertEqual(kw["style"]["preset"], "retro")
        self.assertIs(kw["levels"], False)
        kept = os.path.join(self.out, "spk", "style.json")
        self.assertTrue(os.path.isfile(kept))
        with open(kept, encoding="utf-8") as fh:
            self.assertEqual(S.normalize(json.load(fh))["preset"], "retro")
        self.assertEqual(r["style"], "retro")
        self.assertTrue(r["levels_off"])

    def test_no_style_passes_no_keywords(self):
        self.script([("A = 1\n", T._turn())], [(True, "")])
        self.run_item()
        self.assertEqual(self.calls[-1], {})
        self.assertFalse(os.path.isfile(os.path.join(self.out, "spk", "style.json")))


class RescoreWorkspace(unittest.TestCase):

    def test_the_rescore_build_sees_style_json(self):
        run = tempfile.mkdtemp(prefix="r1409-rescore-")
        self.addCleanup(shutil.rmtree, run, True)
        d = os.path.join(run, "car_retro")
        _write(os.path.join(d, "model.py"), "A = 1\n")
        S.save(d, S.from_preset("retro", 1))
        seen = []

        def build_fn(job):
            p = os.path.join(job["workspace"], "style.json")
            seen.append(S.load(job["workspace"]) if os.path.isfile(p) else None)
            return {"ok": True, "failures": "", "checks": [], "fitness": []}, ""
        r = {"id": "car_retro", "prompt": "I want a car", "built": True, "builds": [{}]}
        R.rescore_result(r, run, {"car_retro": {"id": "car_retro"}}, build_fn=build_fn)
        self.assertTrue(seen)
        self.assertTrue(all(s is not None and s["palette"]["name"] == "Walnut" for s in seen),
                        seen)


# -------------------------------------------------------------- max level
class MaxLevel(L._Ladder):

    def run_capped(self, max_level):
        self.budget_after = 2           # no level 3: the budget ends the item
        self.script([("L1 = 1\n", T._turn()), ("L2 = 2\n", T._turn())], [L.OK, L.OK])
        item = {"id": "spk", "prompt": "a smart speaker", "expect": {"overall_z": [1, 100]}}
        return R.run_prompt(item, self.out, render=True, max_level=max_level)

    def test_level_one_ends_the_item(self):
        r = self.run_capped(1)
        self.assertEqual(len(self.argvs), 1, "a level 2 turn was sent")
        self.assertEqual(r["outcome"], "built")
        self.assertTrue(r["built"])
        self.assertEqual(r["max_level_stop"], 1)
        self.assertEqual(r["levels_reached"], 1)
        self.assertEqual(lv.read(self.ws)["level"], 1, "the marker moved on")
        self.assertTrue(os.path.isfile(self.dest("model_level1.py")))

    def test_sabotage_no_limit_sends_level_two(self):
        r = self.run_capped(None)
        self.assertEqual(len(self.argvs), 2)
        self.assertTrue(self.stdins[1].startswith("LEVEL 2") or "LEVEL 2" in self.stdins[1])
        self.assertNotIn("max_level_stop", r)


# ----------------------------------------------------- round 1's wording fix
class LevelOneColour(unittest.TestCase):
    """Round 1: every styled car kept the seed's colours at level 1. A
    styled LEVEL 1 now asks for S.color on every part; plain chats are
    unchanged."""

    def test_styled_level_one_asks_for_the_palette(self):
        for seed in (None, "toy_car.py"):
            for pid in ("retro", "bubbly", "workshop"):
                t = lv.level_text(1, seed=seed, style=S.normalize({"preset": pid}))
                self.assertIn("- S.color(role) on every part. Squint test: the front", t)
                self.assertNotIn("Squint test: look at", t)

    def test_plain_level_one_unchanged(self):
        for seed in (None, "toy_car.py"):
            self.assertNotIn("S.color(role) on every part", lv.level_text(1, seed=seed))


# ----------------------------------------------------------------- compare
def _rgb(h):
    return [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]


class CompareMeasures(unittest.TestCase):

    def test_palette_share_is_by_area(self):
        retro = S.from_preset("retro", 0)
        res = {"part_colours": [
            {"label": "Body", "rgb": _rgb("#2F7F86"), "area_mm2": 900.0},
            {"label": "Back", "rgb": [1.0, 0.0, 0.0], "area_mm2": 100.0}]}
        p = C.palette_share(res, retro)
        self.assertAlmostEqual(p["share"], 0.9)
        # by part count it would be 0.5: the area is what is measured
        self.assertEqual([x["role"] for x in p["parts"]], ["body", None])
        self.assertIsNone(C.palette_share({}, retro))

    def test_verdicts(self):
        m = {"palette": {"share": 0.85}, "edges": {"ok": True},
             "text": {"state": "found"}, "used": ["body"], "recolour_delta": 0.2}
        self.assertEqual(C.verdicts(m), {"palette": "PASS", "edges": "PASS", "text": "PASS",
                                         "S.color": "PASS", "recolour": "PASS"})
        m = {"palette": {"share": 0.5}, "edges": {"ok": False},
             "text": {"state": "not found"}, "used": [], "recolour_delta": 0.01}
        self.assertEqual(set(C.verdicts(m).values()), {"FAIL"})
        self.assertEqual(set(C.verdicts({"text": {"state": "x"}}).values()),
                         {"CANNOT DETERMINE"})

    def test_code_facts(self):
        retro = S.from_preset("retro", 0)
        c = C.code_facts(STYLED, retro)
        self.assertTrue(c["style"])
        self.assertEqual(c["calls"], {"color": 2, "edges": 1})
        self.assertEqual(c["hex"], [])
        c = C.code_facts(HARD.replace("(1.0, 0.0, 0.0)", 'cad.color("#2F7F86")'), retro)
        self.assertEqual(c["calls"], {"edges": 1}, "cad.color is not a style call")
        self.assertEqual(c["hex"], ["#2F7F86"])
        self.assertEqual(C.code_facts("A = 1\n", retro),
                         {"style": False, "calls": {}, "hex": []})

    def test_mark_parsing(self):
        self.assertEqual(C.parse_mark('noise\nATECH_CHECK={"ok": true}\nCHECK PASS\n'),
                         {"ok": True})
        self.assertIsNone(C.parse_mark("CHECK PASS\n"))

    def test_silent_freecadcmd_cannot_determine(self):
        tmp = tempfile.mkdtemp(prefix="r1409-silent-")
        self.addCleanup(shutil.rmtree, tmp, True)
        fake = os.path.join(tmp, "freecadcmd")
        _write(fake, "#!/bin/sh\necho 'no result line'\n")
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        _write(os.path.join(tmp, "model.py"), STYLED)
        c = C.recheck(os.path.join(tmp, "model.py"), S.from_preset("retro"),
                      freecadcmd=fake)
        self.assertIsNone(c["res"])
        self.assertIn("ATECH_CHECK=", c["why"])

    def test_result_file_without_the_line_cannot_determine(self):
        """A result.json on disk is not enough: a check that wrote it and
        then died (no ATECH_CHECK= line) is CANNOT DETERMINE, not a pass."""
        tmp = tempfile.mkdtemp(prefix="r1409-noline-")
        self.addCleanup(shutil.rmtree, tmp, True)
        fake = os.path.join(tmp, "freecadcmd")
        _write(fake, '#!/bin/sh\nmkdir -p "$ATECH_CHECK_OUT"\n'
                     'echo \'{"ok": true, "objects": [{"valid": true}]}\' '
                     '> "$ATECH_CHECK_OUT/result.json"\necho "CHECK PASS"\n')
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        _write(os.path.join(tmp, "model.py"), STYLED)
        c = C.recheck(os.path.join(tmp, "model.py"), S.from_preset("retro"),
                      freecadcmd=fake)
        self.assertIsNone(c["res"], "result.json was read with no ATECH_CHECK= line")
        self.assertIn("ATECH_CHECK=", c["why"])


@unittest.skipIf(FC is None, "freecadcmd not found")
@unittest.skipIf(C._pil() is None, "PIL missing (run with the built python)")
class CompareCanned(unittest.TestCase):
    """style_compare on a canned run dir with the real freecadcmd."""

    @classmethod
    def setUpClass(cls):
        cls.rundir = tempfile.mkdtemp(prefix="r1409-run-")
        retro = R.item_style("retro")
        for iid, text in (("styled", STYLED), ("hard", HARD), ("dies", DIES),
                          ("broken", BROKEN)):
            d = os.path.join(cls.rundir, iid)
            _write(os.path.join(d, "model.py"), text)
            S.save(d, retro)
        cls.ms = {m["id"]: m for m in C.main([cls.rundir, "--quiet", "--out",
                                              os.path.join(cls.rundir, "out")])}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.rundir, ignore_errors=True)

    def test_styled_model_passes(self):
        m = self.ms["styled"]
        v = C.verdicts(m)
        self.assertEqual(v["palette"], "PASS", m.get("palette"))
        self.assertEqual(v["S.color"], "PASS", m.get("used"))
        self.assertEqual(v["recolour"], "PASS", m.get("recolour_delta"))
        self.assertEqual(v["edges"], "PASS", m.get("edges"))

    def test_sabotage_hard_coded_colours_fail(self):
        m = self.ms["hard"]
        v = C.verdicts(m)
        self.assertEqual(v["palette"], "FAIL")
        self.assertEqual(v["S.color"], "FAIL")
        self.assertEqual(v["recolour"], "FAIL", m.get("recolour_delta"))

    def test_no_result_line_cannot_determine(self):
        m = self.ms["dies"]
        self.assertIsNone(m["check"]["res"])
        self.assertIn("ATECH_CHECK=", m["check"]["why"])
        with open(os.path.join(self.rundir, "out", "style_compare.md"), encoding="utf-8") as fh:
            md = fh.read()
        row = [ln for ln in md.splitlines() if "| dies |" in ln]
        self.assertTrue(row and "CANNOT DETERMINE" in row[0], row)
        self.assertNotIn("PASS", row[0])
        self.assertEqual(C.verdicts(m)["recolour"], "CANNOT DETERMINE")

    def test_nothing_built_recolour_cannot_determine(self):
        # round 1: two error pictures "moved" 0.00 and read as a FAIL
        m = self.ms["broken"]
        self.assertIsNotNone(m["check"]["res"])
        self.assertIsNone(m["recolour"])
        self.assertEqual(C.verdicts(m)["recolour"], "CANNOT DETERMINE")
        self.assertIsNone(m.get("recolour_delta"))

    def test_outputs_written(self):
        out = os.path.join(self.rundir, "out")
        for name in ("style_compare.md", "style_compare.json", "style_compare.png"):
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)


if __name__ == "__main__":
    unittest.main()
