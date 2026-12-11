"""R1500: strength by FEA (agent_kit/atech_fea.py), its NOTE line in
./check, and the pack's strength paper.

    cd addon/AcadAgent/tests && python3 -m unittest test_fea_r1500

What is pinned:
  - the agent's line and the person's sentence (formats; the sentence has
    no MPa, layers, MEASURE, ./check or em-dash), the safety factor, the
    hand-formula flag, the lettering rules
  - the cache key (force and FEA_VERSION change it, a temporary path does
    not), reset(), Studio mode (cache only, no line), a failed check
    (nothing started, strength.json kept), a cached time-out
  - the pack paper strength.md and its pictures (and a planted path is
    refused); Share carries the paper
  - with the bundled freecadcmd: fc_fea_r1500.py (real meshes and solves,
    every sabotage there); a headless re-run declares a case once (and a
    check.py without the reset declares it twice); in the bwrap sandbox, a
    2000 N bracket prints NOTE STRENGTH ... FAIL after the picture with the
    last line CHECK PASS, and the next ./check is a cache hit

Plain Python with fakes, plus the FreeCAD classes (skipped without
freecadcmd; the sandbox class also without bwrap).
"""
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
sys.path.insert(0, KIT)
sys.path.insert(0, ADDON)

import atech_fea as fea  # noqa: E402
import atech_mech as mech  # noqa: E402

BANNED_USER_WORDS = ("MPa", "layer", "MEASURE", "./check", "torque", "\u2014")


def banned(text):
    """The agent's words in a text for the person: MPa, layers, MEASURE (the
    agent's capital keyword; "measured" is plain English), ./check, torque,
    an em-dash."""
    low = text.lower()
    return [w for w in BANNED_USER_WORDS
            if (w in text if w == "MEASURE" else w.lower() in low)]


def _raw(stress=8.2, across=0.4, decor=None, place="near the hold", defl=0.21):
    return {"ok": True, "nodes": 12325, "h_mm": 3.2, "seconds": 1.9, "stress_MPa": stress,
            "stress_at": [17.9, 30.4, 5.0], "place": place, "decor_MPa": decor,
            "peak_hold_MPa": 12.6, "across_MPa": across, "deflection_mm": defl}


def _skeleton(force=50.0, hand=None, label="Bracket", name="hook load"):
    r = fea._base(name, label, force, [0, 0, -1], "PLA")
    r.update(material="PLA", allowable_xy=mech.allowable_stress("PLA", "xy"),
             allowable_z=mech.allowable_stress("PLA", "z"),
             sf_required=mech.SAFETY_FACTORS["static"],
             fixed="the 4 holes of 4.5 mm along z", load="the 2 holes of 4.5 mm along x",
             load_plain="its top holes",
             hand_MPa=None if hand is None else hand)
    return r


class Words(unittest.TestCase):

    def test_line_reads_like_the_spec(self):
        r = fea._compose(_skeleton(hand=6.75), _raw())
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(
            fea.line(r),
            "STRENGTH Bracket (hook load): 50 N on the 2 holes of 4.5 mm along x. Stress "
            "8.2 MPa near the hold (limit 44, and 26 across the layers). Safety factor 5.4, "
            "needs 2. Bends 0.21 mm. PASS. Hand formula: 6.8 MPa.")
        self.assertEqual(fea.sentence(r), "The Bracket holds 50 N on its top holes with a "
                                          "safety factor of 5.")

    def test_sentences_are_plain(self):
        rows = [fea._compose(_skeleton(), _raw()),
                fea._compose(_skeleton(force=2000), _raw(stress=330)),
                fea._compose(_skeleton(), _raw(decor=50.0)),
                fea._compose(_skeleton(), _raw(decor=30.0)),
                fea._cd(_skeleton(), "the strength tools are missing (ccx)"),
                fea._not_measured({"name": "c", "part": "Hook", "force_N": 5}, "time",
                                  "the check had too little time left")]
        for r in rows:
            s = fea.sentence(r)
            self.assertEqual(banned(s), [], s)
            self.assertNotIn("\u2014", fea.line(r))
            self.assertTrue(s.endswith("."), s)
        self.assertEqual(fea.sentence(rows[1]), "The Bracket may break under 2000 N on its "
                         "top holes: the safety factor is 0.1 and should be 2.")
        self.assertEqual(fea.sentence(rows[4]), "The strength of the Bracket under 50 N was "
                         "not measured for this version.")
        # review of R1500: a force that is not a number, and a tiny safety
        # factor, still read as plain sentences ("under its N", "is 0" before)
        bad = fea._not_measured({"name": "c", "part": "Hook", "force_N": "lots"}, "")
        self.assertEqual(fea.sentence(bad), "The strength of the Hook was not measured for "
                         "this version.")
        weak = fea._compose(_skeleton(force=2000), _raw(stress=1100))
        self.assertEqual(fea.sentence(weak), "The Bracket may break under 2000 N on its top "
                         "holes: the safety factor is 0.04 and should be 2.")

    def test_safety_factor_takes_the_weak_direction(self):
        r = fea._compose(_skeleton(), _raw(stress=4.0, across=8.8))
        # in-plane 44 / 4 = 11, across 26.4 / 8.8 = 3: the smaller
        self.assertAlmostEqual(r["sf"], 3.0, places=2)
        r = fea._compose(_skeleton(), _raw(stress=4.0, across=0.0))
        self.assertAlmostEqual(r["sf"], 11.0, places=2)
        r = fea._compose(_skeleton(), _raw(stress=30.0, across=0.0))
        self.assertEqual(r["verdict"], "FAIL")              # 44 / 30 < 2

    def test_hand_flag(self):
        self.assertEqual(fea.HAND_FLAG, (0.5, 2.0))
        r = fea._compose(_skeleton(hand=6.75), _raw(stress=8.2))
        self.assertEqual(r["flag"], "")
        r = fea._compose(_skeleton(hand=3.0), _raw(stress=8.2, place="near the load"))
        self.assertIn("the computer finds 8.2 MPa near the load, the hand formula 3 MPa",
                      r["flag"])
        self.assertIn("The computer finds 8.2 MPa near the load", fea.line(r))
        self.assertEqual(r["verdict"], "PASS")              # a flag is not a verdict

    def test_lettering_rules(self):
        r = fea._compose(_skeleton(), _raw(stress=8.0, decor=44.0 / 0.9))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertEqual(r["why"], "it may crack at the lettering")
        self.assertEqual(fea.sentence(r), "The Bracket may crack at its lettering under 50 N.")
        self.assertIn("make it shallower or move it", fea.line(r))
        r = fea._compose(_skeleton(), _raw(stress=8.0, decor=44.0 / 1.5))
        self.assertEqual(r["verdict"], "PASS")
        self.assertIn("At the lettering: 29 MPa, safety factor 1.5.", fea.line(r))
        self.assertIn("make it shallower or move it", fea.line(r))
        self.assertNotIn("remove", fea.line(r))
        self.assertTrue(fea.sentence(r).endswith(
            "The lettering sits where it bends most, so it is the weakest place."))
        r = fea._compose(_skeleton(), _raw(stress=8.0, decor=10.0))
        self.assertNotIn("shallower", fea.line(r))

    def test_cannot_determine_and_not_measured_lines(self):
        r = fea._cd(_skeleton(), "the load selection found no faces")
        self.assertEqual(fea.line(r), "STRENGTH Bracket (hook load): CANNOT DETERMINE. The "
                         "load selection found no faces.")
        r = fea._not_measured({"name": "hook load", "part": "Bracket", "force_N": 50},
                              "problems")
        self.assertEqual(fea.line(r), "STRENGTH Bracket (hook load): not measured: fix the "
                         "problems first.")
        t = fea._compose(_skeleton(), {"verdict": fea.CD, "timed_out": True,
                                       "why": "it took longer than 40 s (the computer "
                                              "may be busy)"})
        self.assertEqual(fea.line(t), "STRENGTH Bracket (hook load): not measured this time: "
                         "it took longer than 40 s (the computer may be busy).")
        t["cached"] = True
        self.assertTrue(fea.line(t).endswith("(not tried again for this same part)."))
        self.assertNotIn("./check", fea.line(t))

    def test_numbers(self):
        self.assertEqual([fea._sig2(x) for x in (8.21, 44.0, 26.4, 0.214, 123.0, 6.75, 2.0)],
                         ["8.2", "44", "26", "0.21", "120", "6.8", "2"])


class Cases(unittest.TestCase):

    def tearDown(self):
        fea.reset()

    def test_case_keeps_the_label_and_reset_forgets(self):
        class Obj(object):
            Label = "Hook"
        fea.case("hang", Obj(), [1], [2], 5)
        fea.case("pull", "Hook", [1], [3], 5)
        self.assertEqual([(c["name"], c["part"]) for c in fea.cases()],
                         [("hang", "Hook"), ("pull", "Hook")])
        fea.reset()
        self.assertEqual(fea.cases(), [])

    def test_decor_boxes_read_tolerantly(self):
        saved = {k: sys.modules.get(k) for k in ("atech_detail", "atech_look")}
        try:
            for k in saved:
                sys.modules.pop(k, None)
            self.assertEqual(fea.decor_boxes(), [])
            sys.modules["atech_detail"] = mock.Mock(_TEXTS=[
                {"text": "MIA", "box": [1, 2, 3, 4, 5, 6]}, {"text": "no box"}, "junk",
                {"box": [1, 2]}])
            sys.modules["atech_look"] = mock.Mock(_PATTERNS=[{"kind": "pattern",
                                                              "box": [0, 0, 0, 1, 1, 1]}])
            self.assertEqual(fea.decor_boxes(), [[1, 2, 3, 4, 5, 6], [0, 0, 0, 1, 1, 1]])
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


class _BB(object):
    DiagonalLength = 80.0


class FakeShape(object):
    """What _prepare needs of a part when the selections are face numbers."""

    def __init__(self, brep="BREP-1"):
        self.brep = brep
        self.Faces = [object()] * 8
        self.BoundBox = _BB()

    @property
    def Solids(self):
        return [self]

    def isValid(self):
        return True

    def isNull(self):
        return False

    def exportBrepToString(self):
        return self.brep


class FakeDoc(object):
    def __init__(self, **objs):
        self.objs = objs

    def getObjectsByLabel(self, label):
        o = self.objs.get(label)
        return [o] if o is not None else []


def _obj(label, brep="BREP-1"):
    return mock.Mock(Label=label, Shape=FakeShape(brep))


class Running(unittest.TestCase):

    def setUp(self):
        fea.reset()
        self.ws = tempfile.mkdtemp(prefix="fea-r1500-")
        self.saved_ccx = list(fea._CCX_VERSION)
        fea._CCX_VERSION[:] = ["test"]
        self.calls = []

    def tearDown(self):
        fea.reset()
        fea._CCX_VERSION[:] = self.saved_ccx
        shutil.rmtree(self.ws, ignore_errors=True)

    def fake_execute(self, raw):
        def run(job, brep, budget_s, picture=None):
            self.calls.append((job, brep, budget_s, picture))
            if picture and raw.get("picture"):
                with open(picture, "wb") as fh:
                    fh.write(b"\x89PNG fake")
            return dict(raw)
        return run

    def prep(self, force=50.0, brep="BREP-1"):
        r, (job, b) = fea._prepare(FakeShape(brep), [1, 2], [5], force, (0, 0, -1), "PLA",
                                   "static", None, (0, 0, -1), "c", "Part", [])
        return job, b

    def test_cache_key(self):
        job, brep = self.prep()
        k = fea._key(job, brep)
        self.assertEqual(k, fea._key(dict(job, brep="/tmp/atech-fea-1/part.brep",
                                          picture="/tmp/x.png"), brep))
        self.assertEqual(k, fea._key(dict(job, brep="/tmp/atech-fea-2/part.brep"), brep))
        self.assertNotEqual(k, fea._key(self.prep(force=60.0)[0], brep))
        self.assertNotEqual(k, fea._key(job, "BREP-2"))
        with mock.patch.object(fea, "FEA_VERSION", 3):
            self.assertNotEqual(k, fea._key(job, brep))

    def test_selection_rules_start_nothing(self):
        r, prep = fea._prepare(FakeShape(), [1], [1], 5, (0, 0, -1), "PLA", "static", None,
                               None, "c", "P", None)
        self.assertIsNone(prep)
        self.assertEqual(r["why"], "the load and the hold are the same faces")
        for args, want in ((([], [2], 5), "nothing holds the part"),
                           (([1], [], 5), "the load selection found no faces"),
                           (([1], [2], 0), "above 0"), (([1], [2], "x"), "above 0")):
            r, prep = fea._prepare(FakeShape(), *args, (0, 0, -1), "PLA", "static", None,
                                   None, "c", "P", None)
            self.assertIsNone(prep)
            self.assertIn(want, r["why"])
        r, prep = fea._prepare(FakeShape(), [1], [2], 5, (0, 0, -1), "WOOD", "static", None,
                               None, "c", "P", None)
        self.assertIn("no data for the material", r["why"])
        r, prep = fea._prepare(FakeShape(), [1], [2], 5, (0, 0, -1), "PLA", "gentle", None,
                               None, "c", "P", None)
        self.assertIn("safety factor kind", r["why"])

    def test_run_cases_caches_and_studio_reads_only(self):
        doc = FakeDoc(Bracket=_obj("Bracket"))
        fea.case("hook load", "Bracket", [1, 2], [5], 50, direction=(0, 0, -1))
        raw = dict(_raw(), picture=True)
        with mock.patch.object(fea, "_execute", side_effect=AssertionError("no child")):
            st = fea.run_cases(doc, self.ws, studio=True)
        self.assertEqual(st[0]["why"], "not measured for this version")
        with open(os.path.join(self.ws, ".atech_strength", "strength.json")) as fh:
            js = json.load(fh)
        self.assertEqual(js["version"], 2)
        self.assertEqual(js["cases"][0]["skipped"], "version")
        with mock.patch.object(fea, "_execute", side_effect=self.fake_execute(raw)):
            a = fea.run_cases(doc, self.ws)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(a[0]["verdict"], "PASS")
        self.assertFalse(a[0]["cached"])
        self.assertEqual(a[0]["picture"], ".atech_strength/hook-load.png")
        self.assertTrue(os.path.isfile(os.path.join(self.ws, ".atech_strength",
                                                    "hook-load.png")))
        with mock.patch.object(fea, "_execute", side_effect=AssertionError("no child")):
            b = fea.run_cases(doc, self.ws)
            s2 = fea.run_cases(doc, self.ws, studio=True)
        self.assertTrue(b[0]["cached"])
        self.assertEqual(b[0]["stress_MPa"], a[0]["stress_MPa"])
        self.assertEqual(s2[0]["verdict"], "PASS")
        # a renamed case reuses the result and gets its picture under its new name
        fea.reset()
        fea.case("Hook Load 2", "Bracket", [1, 2], [5], 50, direction=(0, 0, -1))
        with mock.patch.object(fea, "_execute", side_effect=AssertionError("no child")):
            c = fea.run_cases(doc, self.ws)
        self.assertEqual(c[0]["picture"], ".atech_strength/hook-load-2.png")
        self.assertFalse(os.path.exists(os.path.join(self.ws, ".atech_strength",
                                                     "hook-load.png")))

    def test_cached_time_out_is_not_tried_again(self):
        doc = FakeDoc(Bracket=_obj("Bracket"))
        fea.case("hook load", "Bracket", [1, 2], [5], 50, direction=(0, 0, -1))
        late = {"verdict": fea.CD, "timed_out": True,
                "why": "it took longer than 40 s (the computer may be busy)"}
        with mock.patch.object(fea, "_execute", side_effect=self.fake_execute(late)):
            a = fea.run_cases(doc, self.ws)
            b = fea.run_cases(doc, self.ws)
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(a[0]["timed_out"])
        self.assertFalse(fea.line(a[0]).endswith("(not tried again for this same part)."))
        self.assertTrue(fea.line(b[0]).endswith("(not tried again for this same part)."))

    def test_too_little_time_is_not_cached(self):
        doc = FakeDoc(Bracket=_obj("Bracket"))
        fea.case("hook load", "Bracket", [1, 2], [5], 50, direction=(0, 0, -1))
        with mock.patch.object(fea, "_execute", side_effect=AssertionError("no child")):
            a = fea.run_cases(doc, self.ws, deadline=time.time() + 2)
        self.assertEqual(a[0]["why"], "the check had too little time left")
        self.assertIn("not measured this time", fea.line(a[0]))
        with mock.patch.object(fea, "_execute", side_effect=self.fake_execute(_raw())):
            b = fea.run_cases(doc, self.ws)
        self.assertEqual(b[0]["verdict"], "PASS")
        self.assertEqual(len(self.calls), 1)
        # the budget of one child: the case budget, within the wall-clock deadline
        self.assertEqual(self.calls[0][2], fea.CASE_BUDGET_S)

    def test_case_limits_and_missing_part(self):
        doc = FakeDoc(Bracket=_obj("Bracket"))
        for i in range(fea.MAX_CASES + 1):
            fea.case("c%d" % i, "Bracket", [1], [2 + i], 10, direction=(0, 0, -1))
        fea.case("ghost", "Nothing", [1], [2], 10, direction=(0, 0, -1))
        with mock.patch.object(fea, "_execute", side_effect=self.fake_execute(_raw())):
            got = fea.run_cases(doc, self.ws)
        self.assertEqual(len(self.calls), fea.MAX_CASES)
        self.assertEqual(got[fea.MAX_CASES]["why"], "only 3 cases are measured")
        self.assertEqual(got[-1]["why"], "only 3 cases are measured")
        fea.reset()
        fea.case("ghost", "Nothing", [1], [2], 10, direction=(0, 0, -1))
        got = fea.run_cases(doc, self.ws)
        self.assertEqual(got[0]["why"], "no part is called Nothing")

    def test_one_wrong_case_keeps_the_others_and_rewrites_strength_json(self):
        # review of R1500: a selection that is not one (a bare "Face1") raised
        # out of run_cases, so the good case was not measured either and
        # strength.json kept an older shape's numbers for the pack
        sdir = os.path.join(self.ws, ".atech_strength")
        os.makedirs(sdir)
        with open(os.path.join(sdir, "strength.json"), "w") as fh:
            fh.write('{"version": 2, "cases": ["an older shape"]}')
        doc = FakeDoc(Bracket=_obj("Bracket"))
        fea.case("good", "Bracket", [1, 2], [5], 50, direction=(0, 0, -1))
        fea.case("bad", "Bracket", "Face1", [5], 50, direction=(0, 0, -1))
        fea.case("bad names", "Bracket", [1, "x"], [5], 50, direction=(0, 0, -1))
        with mock.patch.object(fea, "_execute", side_effect=self.fake_execute(_raw())):
            got = fea.run_cases(doc, self.ws)
        self.assertEqual([r["verdict"] for r in got], ["PASS", fea.CD, fea.CD])
        self.assertIn("the case could not be read: atech_fea: a selection is", got[1]["why"])
        self.assertTrue(fea.line(got[1]).startswith("STRENGTH Bracket (bad): CANNOT DETERMINE."))
        with open(os.path.join(sdir, "strength.json")) as fh:
            js = json.load(fh)
        self.assertEqual([r["case"] for r in js["cases"]], ["good", "bad", "bad names"])

    def test_child_is_found_through_sys_path(self):
        d = tempfile.mkdtemp(prefix="readable-", dir=self.ws)
        shutil.copyfile(os.path.join(KIT, "atech_fea.py"), os.path.join(d, "atech_fea.py"))
        spec = importlib.util.spec_from_file_location("atech_fea_copy",
                                                      os.path.join(d, "atech_fea.py"))
        copy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(copy)
        self.assertEqual(copy._child(), os.path.join(KIT, "atech_fea_child.py"))
        with mock.patch.object(sys, "path", [d]):
            self.assertIsNone(copy._child())


def _load_check():
    spec = importlib.util.spec_from_file_location("check_r1500", os.path.join(KIT, "check.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class CheckStage(unittest.TestCase):
    """check._strength with fakes: where its lines go, Studio, a failed check."""

    @classmethod
    def setUpClass(cls):
        cls.check = _load_check()

    def setUp(self):
        fea.reset()
        self.ws = tempfile.mkdtemp(prefix="fea-r1500-chk-")
        self.doc = FakeDoc(Bracket=_obj("Bracket"))
        fea.case("hook load", "Bracket", [1, 2], [5], 50, direction=(0, 0, -1))
        self.saved_ccx = list(fea._CCX_VERSION)
        fea._CCX_VERSION[:] = ["test"]

    def tearDown(self):
        fea.reset()
        fea._CCX_VERSION[:] = self.saved_ccx
        shutil.rmtree(self.ws, ignore_errors=True)

    def res(self, **kw):
        r = {"notes": [], "problems": [], "warnings": []}
        r.update(kw)
        return r

    def test_studio_writes_strength_json_and_prints_nothing(self):
        res = self.res()
        with mock.patch.dict(os.environ, {"ATECH_CHECK_OUT": self.ws}), \
                mock.patch.object(fea, "_execute", side_effect=AssertionError("no child")):
            self.check._strength(res, self.doc, self.ws)
        self.assertEqual(res["notes"], [])
        self.assertEqual(res["strength"][0]["why"], "not measured for this version")
        with open(os.path.join(self.ws, ".atech_strength", "strength.json")) as fh:
            self.assertEqual(json.load(fh)["cases"][0]["skipped"], "version")

    def test_failed_check_starts_nothing_and_keeps_strength_json(self):
        sdir = os.path.join(self.ws, ".atech_strength")
        os.makedirs(sdir)
        with open(os.path.join(sdir, "strength.json"), "w") as fh:
            fh.write('{"version": 2, "cases": ["the earlier one"]}')
        res = self.res(problems=["a wall is too thin"])
        env = {k: v for k, v in os.environ.items() if k != "ATECH_CHECK_OUT"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(fea, "_execute", side_effect=AssertionError("no child")):
            self.check._strength(res, self.doc, self.ws)
        self.assertEqual(res["notes"], ["STRENGTH Bracket (hook load): not measured: fix "
                                        "the problems first."])
        self.assertEqual(res["problems"], ["a wall is too thin"])
        with open(os.path.join(sdir, "strength.json")) as fh:
            self.assertEqual(fh.read(), '{"version": 2, "cases": ["the earlier one"]}')

    def test_agent_check_adds_a_note_never_a_problem(self):
        res = self.res(printability=[{"label": "Bracket", "down": [0, 0, -1]}])
        env = {k: v for k, v in os.environ.items() if k != "ATECH_CHECK_OUT"}
        env.update(ATECH_CHECK_PATIENCE="540", ATECH_CHECK_ASKED=str(int(time.time())))
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(fea, "_execute", return_value=_raw(stress=300.0)) as ex:
            self.check._strength(res, self.doc, self.ws)
        self.assertEqual(ex.call_count, 1)
        self.assertEqual(len(res["notes"]), 1)
        self.assertTrue(res["notes"][0].startswith("STRENGTH Bracket (hook load): 50 N"))
        self.assertTrue(res["notes"][0].endswith("FAIL."))
        self.assertNotIn("layers assumed flat", res["notes"][0])
        self.assertEqual(res["problems"], [])
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["strength"][0]["verdict"], "FAIL")
        # the budget: the case budget, inside the patience less RESERVE_S
        self.assertLessEqual(ex.call_args[0][2], fea.CASE_BUDGET_S)

    def test_no_cases_no_key(self):
        fea.reset()
        res = self.res()
        self.check._strength(res, self.doc, self.ws)
        self.assertNotIn("strength", res)
        self.assertEqual(res["notes"], [])

    def test_hooks_are_where_the_contract_says(self):
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('    _reset_details()                                    # R400\n'
                      '    _reset_fea()                                        # R1500\n', src)
        # R1704: the stage times are noted between the two
        self.assertIn('    _at("strength")\n    _strength(res, doc, ws)'
                      '                            # R1500\n'
                      '    _at("writing the report")\n'
                      '    res["stage_seconds"] = dict(_STAGE_S)               # R1704\n'
                      '    res["seconds"] = round(time.time() - t0, 2)\n'
                      '    _say_summary(res)\n', src)
        # the last stage: after the review picture
        self.assertLess(src.index('    _at("review pictures")\n    res["ok"] = True'),
                        src.index('    _at("strength")\n'))


class Pack(unittest.TestCase):

    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="fea-r1500-pack-")
        self.sdir = os.path.join(self.ws, ".atech_strength")
        os.makedirs(self.sdir)
        from acadagent import p2p_product
        self.p = p2p_product

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def write(self, rows):
        with open(os.path.join(self.sdir, "strength.json"), "w") as fh:
            json.dump({"version": 2, "cases": rows}, fh)

    def test_paper_is_plain_and_carries_the_pictures(self):
        a = fea._compose(_skeleton(), _raw())
        a["picture"] = ".atech_strength/hook-load.png"
        b = fea._compose(_skeleton(force=2000, name="drop"), _raw(stress=330))
        b["picture"] = "../../outside.png"                 # planted: refused
        c = fea._cd(_skeleton(name="third"), "the strength tools are missing (ccx)")
        with open(os.path.join(self.sdir, "hook-load.png"), "wb") as fh:
            fh.write(b"\x89PNG")
        with open(os.path.join(self.ws, "outside.png"), "wb") as fh:
            fh.write(b"\x89PNG")
        self.write([a, b, c])
        text, pics = self.p.strength_paper(self.ws)
        self.assertIn("# How strong it is", text)
        self.assertIn("The Bracket holds 50 N on its top holes with a safety factor of 5.",
                      text)
        self.assertIn("may break under 2000 N", text)
        self.assertIn("was not measured for this version", text)
        self.assertIn("Plastic: PLA.", text)
        self.assertIn("Test a real part before you trust it", text)
        self.assertEqual(banned(text), [], text)
        self.assertEqual(banned("MEASURE the layers"), ["layer", "MEASURE"])
        self.assertEqual([n for n, _s in pics], ["hook-load.png"])
        out = tempfile.mkdtemp(prefix="pack-", dir=self.ws)
        with mock.patch.object(self.p, "firmware_from_brief", return_value=(None, [])):
            files = self.p.papers({"ws": self.ws, "project": "Hook"}, out)
        self.assertIn(("strength.md", "how strong it is, and how it drives"), files)
        self.assertIn(("strength/hook-load.png", "where the part is under the most stress"),
                      files)
        self.assertTrue(os.path.isfile(os.path.join(out, "strength", "hook-load.png")))
        self.assertFalse(os.path.exists(os.path.join(out, "strength", "outside.png")))

    def test_no_rows_no_paper(self):
        self.assertEqual(self.p.strength_paper(self.ws), (None, []))
        self.assertEqual(self.p.strength_paper(None), (None, []))
        with open(os.path.join(self.sdir, "strength.json"), "w") as fh:
            fh.write("not json")
        self.assertEqual(self.p.strength_paper(self.ws), (None, []))

    def test_share_carries_the_paper_and_the_pictures(self):
        from acadagent import share
        self.assertIn(("strength.md", "how strong it is, and how it drives"), share.P2P_PAPERS)
        with open(share.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('os.path.join(tmp, "strength"), os.path.join(folder, "strength")', src)


def _fc():
    from acadagent import sandbox
    return sandbox.find_freecadcmd()


FC = _fc()

BEAM_MODEL = '''import Part
import atech_fea as fea
obj = doc.addObject("Part::Feature", "Beam")
obj.Shape = Part.makeBox(50, 10, 2)
fea.case("tip push", obj, fea.faces_at(obj, "xmin"), fea.faces_at(obj, "xmax"), 2,
         direction=(0, 0, -1))
import FreeCADGui
FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
'''


def _payload(out):
    for ln in reversed(out.splitlines()):
        if ln.startswith("ATECH_CHECK="):
            return json.loads(ln[len("ATECH_CHECK="):])
    return None


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
class RealFea(unittest.TestCase):

    def test_fc_fea(self):
        p = subprocess.run([FC, os.path.join(HERE, "fc_fea_r1500.py")], capture_output=True,
                           text=True, timeout=900, cwd=tempfile.gettempdir(),
                           env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        out = p.stdout + p.stderr
        self.assertIn("\nFC_FEA_OK", out, out[-6000:])
        self.assertGreaterEqual(out.count("\nPASS "), 30, out[-3000:])

    def _check(self, check_py, ws, extra_path=""):
        env = dict(os.environ, ATECH_CHECK_SCRIPT=os.path.join(ws, "model.py"),
                   ATECH_CHECK_PNG="", ATECH_CHECK_TIMEOUT="120", QT_QPA_PLATFORM="offscreen",
                   ATECH_CHECK_PATH=extra_path)
        env.pop("ATECH_CHECK_OUT", None)
        p = subprocess.run([FC, check_py], env=env, cwd=ws, capture_output=True, text=True,
                           timeout=300)
        return p.stdout + p.stderr

    def _stale_ws(self, tmp, model):
        """A workspace holding an earlier build's results (strength.json,
        vehicle.json, a strength picture, a cache entry) and `model`."""
        ws = os.path.join(tmp, "ws")
        sdir = os.path.join(ws, fea.STRENGTH_DIR)
        os.makedirs(os.path.join(sdir, "cache"))
        for rel, text in (("strength.json", '{"version": 2, "cases": [{"case": "old"}]}'),
                          ("vehicle.json", '{"version": 1, "vehicle": {"speed_m_s": 0.1}}'),
                          ("tip-push.png", "png"), ("cache/abc.json", "{}")):
            with open(os.path.join(sdir, rel), "w") as fh:
                fh.write(text)
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write(model)
        return ws, sdir

    def test_failed_build_drops_the_older_results(self):
        """model.py raises: check.py stops before the vehicle and strength
        stages, so it must remove what an earlier build left there (the
        pack would show an older shape's numbers). The cache stays.
        Sabotage: check.py without the drop keeps them."""
        tmp = tempfile.mkdtemp(prefix="fea-r1500-stale-")
        self.addCleanup(shutil.rmtree, tmp, True)
        model = "import Part\nraise ValueError('a broken edit')\n"
        ws, sdir = self._stale_ws(os.path.join(tmp, "a"), model)
        out = self._check(os.path.join(KIT, "check.py"), ws)
        res = _payload(out)
        self.assertIsNotNone(res, out[-3000:])
        self.assertIn("a broken edit", res.get("error") or "")
        self.assertEqual(sorted(os.listdir(sdir)), ["cache"], out[-2000:])
        self.assertTrue(os.path.isfile(os.path.join(sdir, "cache", "abc.json")))
        # a build that finishes keeps writing them as before (nothing to drop)
        ok_ws, ok_dir = self._stale_ws(os.path.join(tmp, "b"), BEAM_MODEL)
        out_ok = self._check(os.path.join(KIT, "check.py"), ok_ws)
        self.assertIsNotNone(_payload(out_ok), out_ok[-3000:])
        with open(os.path.join(ok_dir, "strength.json")) as fh:
            self.assertEqual(json.load(fh)["cases"][0]["case"], "tip push")
        self.assertFalse(os.path.exists(os.path.join(ok_dir, "vehicle.json")))  # no vehicle
        # sabotage: the drop taken out of _emit
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            src = fh.read()
        line = "        _drop_results(payload.get(\"script\"))           # R1510/R1500\n"
        self.assertIn(line, src)
        bad = os.path.join(tmp, "nodrop")
        os.makedirs(bad)
        with open(os.path.join(bad, "check.py"), "w", encoding="utf-8") as fh:
            fh.write(src.replace(line, "        pass\n"))
        ws2, sdir2 = self._stale_ws(os.path.join(tmp, "c"), model)
        out2 = self._check(os.path.join(bad, "check.py"), ws2, extra_path=KIT)
        self.assertIsNotNone(_payload(out2), out2[-3000:])
        self.assertIn("vehicle.json", os.listdir(sdir2))
        self.assertIn("strength.json", os.listdir(sdir2))

    def test_headless_rerun_declares_the_case_once(self):
        tmp = tempfile.mkdtemp(prefix="fea-r1500-rerun-")
        try:
            ws = os.path.join(tmp, "ws")
            os.makedirs(ws)
            with open(os.path.join(ws, "model.py"), "w") as fh:
                fh.write(BEAM_MODEL)
            out = self._check(os.path.join(KIT, "check.py"), ws)
            res = _payload(out)
            self.assertIsNotNone(res, out[-3000:])
            self.assertTrue(res.get("headless_rerun"), out[-3000:])
            self.assertEqual(len(res.get("strength") or []), 1, out[-3000:])
            self.assertEqual(len([ln for ln in out.splitlines()
                                  if ln.startswith("NOTE STRENGTH")]), 1)
            # sabotage: check.py without the reset counts the case twice
            bad = os.path.join(tmp, "nocheck")
            os.makedirs(bad)
            with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
                src = fh.read()
            line = "    _reset_fea()                                        # R1500\n"
            self.assertIn(line, src)
            with open(os.path.join(bad, "check.py"), "w", encoding="utf-8") as fh:
                fh.write(src.replace(line, ""))
            out2 = self._check(os.path.join(bad, "check.py"), ws, extra_path=KIT)
            res2 = _payload(out2)
            self.assertIsNotNone(res2, out2[-3000:])
            self.assertEqual(len(res2.get("strength") or []), 2, out2[-3000:])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def _bwrap():
    try:
        from acadagent import sandbox
        return sandbox.isolation() == "bwrap"
    except Exception:                                   # noqa: BLE001
        return False


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
@unittest.skipUnless(_bwrap(), "the sandbox test needs bwrap")
class SandboxCheck(unittest.TestCase):

    def test_bracket_2000_n_fails_as_a_note_after_the_picture(self):
        from acadagent import sandbox
        tmp = tempfile.mkdtemp(prefix="fea-r1500-sbx-")
        try:
            ws = os.path.join(tmp, "ws")
            os.makedirs(ws)
            with open(os.path.join(KIT, "examples", "bracket.py"), encoding="utf-8") as fh:
                model = fh.read()
            # R1539: the example declares its own 50 N case; the same case at 2000 N
            self.assertEqual(model.count("force_N=50,"), 1)
            self.assertEqual(model.count("F=50,"), 1)
            model = model.replace("force_N=50,", "force_N=2000,").replace("F=50,", "F=2000,")
            with open(os.path.join(ws, "model.py"), "w") as fh:
                fh.write(model)
            text = sandbox.wrapper_script(ws, freecadcmd=FC, mode="bwrap")
            path = os.path.join(ws, "check")
            with open(path, "w") as fh:
                fh.write(text)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

            def run():
                p = subprocess.run(["./check"], cwd=ws, capture_output=True, text=True,
                                   timeout=600, env=dict(os.environ, TMPDIR=tmp, ATECH_CHECK_DIGEST="0"))
                return p.stdout + p.stderr
            out = run()
            lines = [ln for ln in out.splitlines() if ln.strip()]
            res = _payload(out)
            self.assertIsNotNone(res, out[-4000:])
            notes = [ln for ln in lines if ln.startswith("NOTE STRENGTH")]
            self.assertEqual(len(notes), 1, out[-4000:])
            self.assertIn("FAIL.", notes[0])
            self.assertEqual(lines[-1], "CHECK PASS", out[-2000:])
            png = os.path.join(ws, "check.png")
            self.assertTrue(os.path.isfile(png), out[-2000:])
            self.assertLessEqual(os.path.getmtime(png), res["strength_started"] + 0.01)
            self.assertFalse(res["strength"][0]["cached"])
            self.assertTrue(os.path.isfile(os.path.join(ws, ".atech_strength",
                                                        "hook-load.png")))
            out2 = run()
            res2 = _payload(out2)
            self.assertIsNotNone(res2, out2[-4000:])
            self.assertTrue(res2["strength"][0]["cached"], out2[-3000:])
            self.assertLess(res2["strength_seconds"], 1.0)
            self.assertEqual([ln for ln in out2.splitlines() if ln.strip()][-1], "CHECK PASS")
            print("\nR1500 sandbox: first strength stage %.2f s, cached %.2f s"
                  % (res["strength_seconds"], res2["strength_seconds"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


#: the extras folder (manifold3d) for the atech_mesh case: $ATECH_P2P_EXTRAS,
#: else this checkout's dist/extras/<platform> (atech_mesh.extras_dir's rule)
def _extras():
    sys.path.insert(0, KIT)
    try:
        import atech_mesh
        return atech_mesh.extras_dir(), atech_mesh
    except Exception:                                   # noqa: BLE001
        return "", None
    finally:
        sys.path.remove(KIT)


WS_FEA_MODEL = '''import os
import Part
import atech_fea as fea
print("FEA_FROM %s" % os.path.realpath(fea.__file__))
print("FEA_CHILD %s" % fea._child())
obj = doc.addObject("Part::Feature", "Beam")
obj.Shape = Part.makeBox(50, 10, 2)
fea.case("tip push", obj, fea.faces_at(obj, "xmin"), fea.faces_at(obj, "xmax"), 2,
         direction=(0, 0, -1))
'''

WS_MESH_MODEL = '''import os
import FreeCAD
import Part
import atech_mesh
ok, why = atech_mesh.available()
print("MESH_FROM %s" % os.path.realpath(atech_mesh.__file__))
print("MESH_CHILD %s" % atech_mesh._child())
print("MESH_AVAILABLE %s %s" % (ok, why))
base = Part.makeBox(20, 20, 20)
tool = Part.makeBox(10, 10, 40, FreeCAD.Vector(5, 5, -10))
s = atech_mesh.cut(base, tool)
print("MESH_RESULT valid=%s solids=%d volume=%.1f" % (s.isValid(), len(s.Solids), s.Volume))
doc.addObject("Part::Feature", "Block").Shape = s
'''


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
@unittest.skipUnless(_bwrap(), "the workspace ./check needs bwrap")
class WorkspaceCopies(unittest.TestCase):
    """build.KIT_READABLE copies atech_fea.py and atech_mesh.py into the
    chat workspace. A real build.prepare_workspace, then the real ./check
    on a model.py: model.py imports the COPY (the workspace comes first on
    sys.path), and the copy still finds the kit's child process."""

    def prepared(self, model, env=None):
        from acadagent import build
        tmp = tempfile.mkdtemp(prefix="fea-r1500-ws-")
        self.addCleanup(shutil.rmtree, tmp, True)
        ws = os.path.join(tmp, "ws")
        home = os.path.join(tmp, "home")
        os.makedirs(ws)
        os.makedirs(home)
        with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write(model)
        with mock.patch.dict(os.environ, dict(env or {}, HOME=home)):
            written = build.prepare_workspace(ws)
        self.assertIn(build.CHECK_CMD, written)
        return tmp, ws, written

    def check(self, tmp, ws):
        p = subprocess.run(["./check"], cwd=ws, capture_output=True, text=True, timeout=600,
                           env=dict(os.environ, TMPDIR=tmp, ATECH_CHECK_DIGEST="0"))
        return p.stdout + p.stderr

    @staticmethod
    def said(out, key):
        """What model.py printed after `key` (check.py keeps model.py's
        own prints in the result's "stdout")."""
        res = _payload(out) or {}
        for ln in (res.get("stdout") or "").splitlines():
            if ln.startswith(key + " "):
                return ln[len(key) + 1:].strip()
        return None

    def test_copied_fea_finds_the_kit_child_and_measures(self):
        tmp, ws, written = self.prepared(WS_FEA_MODEL)
        self.assertIn("atech_fea.py", written)
        out = self.check(tmp, ws)
        self.assertEqual(self.said(out, "FEA_FROM"),
                         os.path.realpath(os.path.join(ws, "atech_fea.py")), out[-4000:])
        child = self.said(out, "FEA_CHILD") or ""
        self.assertEqual(os.path.basename(child), "atech_fea_child.py", out[-4000:])
        self.assertNotEqual(os.path.dirname(os.path.realpath(child)), os.path.realpath(ws))
        notes = [ln for ln in out.splitlines() if ln.startswith("NOTE STRENGTH")]
        self.assertEqual(len(notes), 1, out[-4000:])
        self.assertIn("PASS.", notes[0])
        # sabotage: a copy that looks for its child only next to itself (the
        # first draft of _child): the same ./check cannot measure
        path = os.path.join(ws, "atech_fea.py")
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        line = "    for d in [here] + [p for p in sys.path if p]:\n"
        self.assertIn(line, src)
        os.chmod(path, 0o644)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src.replace(line, "    for d in [here]:\n"))
        os.chmod(path, 0o444)
        shutil.rmtree(os.path.join(ws, fea.STRENGTH_DIR))      # no cached answer
        bad = self.check(tmp, ws)
        self.assertEqual(self.said(bad, "FEA_CHILD"), "None", bad[-4000:])
        notes = [ln for ln in bad.splitlines() if ln.startswith("NOTE STRENGTH")]
        self.assertEqual(len(notes), 1, bad[-4000:])
        self.assertIn("CANNOT DETERMINE", notes[0])
        self.assertIn("not in this kit", notes[0])

    def test_copied_mesh_finds_the_kit_child(self):
        extras, mesh = _extras()
        if not extras or mesh is None:
            self.skipTest("the mesh tool (manifold3d) is not here: set ATECH_P2P_EXTRAS")
        if mesh.platform_id() not in mesh.PROVEN:
            self.skipTest("atech_mesh is proven only on %s" % ", ".join(mesh.PROVEN))
        tmp, ws, written = self.prepared(WS_MESH_MODEL, {"ATECH_P2P_EXTRAS": extras})
        self.assertIn("atech_mesh.py", written)
        out = self.check(tmp, ws)
        self.assertEqual(self.said(out, "MESH_FROM"),
                         os.path.realpath(os.path.join(ws, "atech_mesh.py")), out[-4000:])
        child = self.said(out, "MESH_CHILD") or ""
        self.assertEqual(os.path.basename(child), "atech_mesh_child.py", out[-4000:])
        self.assertNotEqual(os.path.dirname(os.path.realpath(child)), os.path.realpath(ws))
        self.assertEqual(self.said(out, "MESH_AVAILABLE"), "True", out[-4000:])
        res = self.said(out, "MESH_RESULT") or ""
        m = re.match(r"valid=True solids=1 volume=([0-9.]+)$", res)
        self.assertIsNotNone(m, out[-4000:])
        self.assertAlmostEqual(float(m.group(1)), 20 ** 3 - 10 * 10 * 20, delta=8.0)


if __name__ == "__main__":
    unittest.main()
