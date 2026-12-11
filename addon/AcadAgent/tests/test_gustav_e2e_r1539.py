"""R1539: Gustav's features of this round, end to end (GUS-6).

    cd addon/AcadAgent/tests && <bundled python> -m unittest -v test_gustav_e2e_r1539

No agent runs here: every step is scripted, the way the agent's turn would
do it.

Plain Python (system or bundled python):
  - the knowledge reaches the agent: LEVEL 1 of a real levels prompt has
    the INT-C5 REJECTED line, and a real prepare_workspace puts
    reference/REJECTED.md (and STRENGTH.md, MESH.md) in the workspace;
    sabotage: with the file gone, the line is gone
  - the detail target is STYLE's (INT-C4), read through the real prompt:
    detail_targets({"detail": "minimal"}) is (12, 8); a workspace with a
    minimal style gets "about 12 items" in its prompt and "at least 12
    items, at least 8 on the outside" in LEVEL 1; sabotage: a balanced
    style says 18, not 12
  - TRAPS R45 points at atech_mesh, and every call it names exists
  - examples/bracket.py declares the strength case of reference/STRENGTH.md
    (same numbers)
  - the two read-out helpers (a NOTE VEHICLE speed against rpm / 60 x pi x
    d, a NOTE STRENGTH line with a verdict) and their sabotage lines

With the bundled freecadcmd and bubblewrap (skipped otherwise):
  - the real ./check of a prepared workspace on examples/bracket.py prints
    NOTE STRENGTH ... PASS after the picture, never a problem, CHECK PASS
    last; the second ./check is a cache hit; the bracket has no VEHICLE line
  - the real ./check of examples/toy_car.py prints a NOTE VEHICLE line whose
    speed is rpm / 60 x pi x d. If toy_car.py does not build (it did not
    before R1605, under the port rules), the rear axle of toy_car
    (fc_vehicle_r1510's MINI_CAR: the same board, motors and wheel call) is
    checked instead, and the test says so
  - p2p_make's pack of the bracket, with that workspace, has strength.md
    (both headings, no MPa, layer, MEASURE, torque or em-dash),
    strength/<case>.png and drawings/Bracket.svg; sabotage: the same pack
    from a workspace with no strength results has no strength.md
"""
import ast
import json
import math
import os
# R1730: the DetailTargets tests pin the nine-level ladder's level 1; the
# ladder stays behind ATECH_LADDER=nine.
os.environ["ATECH_LADDER"] = "nine"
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
REPO = os.path.dirname(os.path.dirname(ADDON))
PROJECTS = os.path.join(REPO, "projects")
for _p in (KIT, ADDON):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import atech_levels as lv  # noqa: E402
import atech_style as S  # noqa: E402

BANNED_USER_WORDS = ("MPa", "layer", "MEASURE", "./check", "torque", "—")
STRENGTH_VERDICTS = ("PASS.", "FAIL.", "CANNOT DETERMINE")


def banned(text):
    """The agent's words in a text for the person (test_fea_r1500's rule):
    MPa, layers, MEASURE (capital: "measured" is plain English), ./check,
    torque, an em-dash."""
    low = text.lower()
    return [w for w in BANNED_USER_WORDS
            if (w in text if w == "MEASURE" else w.lower() in low)]


_DRIVE = re.compile(r"drives at about ([0-9.]+) m/s \(([0-9.]+) km/h\) on ([0-9.]+) mm "
                    r"wheels at ([0-9.]+) rpm")


def vehicle_speed(line):
    """(ok, speed in the line, rpm / 60 x pi x d) for a NOTE VEHICLE line;
    ok is None when the line has no speed. The line rounds its numbers, so
    the tolerance is half its last printed digit plus 2 % (the wheel size
    is printed to the millimetre)."""
    m = _DRIVE.search(line or "")
    if not m:
        return None, None, None
    said, d, rpm = float(m.group(1)), float(m.group(3)), float(m.group(4))
    want = rpm / 60.0 * math.pi * d / 1000.0
    dec = len(m.group(1).split(".")[1]) if "." in m.group(1) else 0
    tol = 0.5 * 10 ** -dec + 0.02 * want
    return abs(said - want) <= tol, said, want


def strength_note(line):
    """(verdict word or None, safety factor text or None) of a NOTE
    STRENGTH line. None for "stopped without an answer" (the child died)."""
    if "stopped without an answer" in (line or ""):
        return None, None
    verdict = next((v.rstrip(".") for v in STRENGTH_VERDICTS if v in (line or "")), None)
    m = re.search(r"Safety factor ([^,]+), needs", line or "")
    return verdict, (m.group(1) if m else None)


def _flat(text):
    return " ".join(text.split())


def _call(src, attr):
    """The first `<x>.attr(...)` call in python source `src` (ast)."""
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == attr:
            return node
    return None


def _kw(call, name):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


# ----------------------------------------------------------------- plain
class _Home(unittest.TestCase):
    """A temporary HOME and an empty workspace (prepare_workspace writes
    the person's fit numbers and settings under HOME)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gus-e2e-r1539-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        p = mock.patch.dict(os.environ, {"HOME": home})
        p.start()
        self.addCleanup(p.stop)
        from acadagent import build
        self.build = build

    def workspace(self, style=None, name="ws"):
        ws = os.path.join(self.tmp, name)
        os.makedirs(ws)            # no model.py yet: a new product starts the levels
        if style is not None:
            S.save(ws, S.from_preset(style))
        self.written = self.build.prepare_workspace(ws, request="a desk lamp")
        return ws

    def levels_prompt(self, ws, request="a desk lamp"):
        ladder, seed = self.build.start_levels(ws, request, True)
        return self.build.quality_prompt(ws, True, ladder, seed, request=request)

    def one_turn_prompt(self, ws, request="a desk lamp"):
        with mock.patch.dict(os.environ, {"ATECH_PROMPT_OFF": "levels"}):
            return self.build.system_prompt(ws, request=request, atech=True)


class Knowledge(_Home):

    def test_level_one_has_the_rejected_line_and_the_workspace_the_file(self):
        ws = self.workspace()
        for name in ("REJECTED.md", "STRENGTH.md", "MESH.md"):
            self.assertTrue(os.path.isfile(os.path.join(ws, "reference", name)), name)
        sp = self.levels_prompt(ws)
        self.assertIn(lv.REJECTED_LINE + "\n", sp)
        self.assertEqual(len(lv.REJECTED_LINE), 68)
        # it sits in LEVEL 1's checklist, and only there
        self.assertIn(lv.REJECTED_LINE, lv.level_text(1))
        self.assertNotIn("REJECTED.md", lv.level_text(2))

    def test_sabotage_no_file_no_line(self):
        ws = self.workspace()
        with mock.patch.object(lv, "REJECTED_FILE", os.path.join(self.tmp, "gone.md")):
            self.assertNotIn("REJECTED.md", self.levels_prompt(ws))

    def test_traps_r45_points_at_atech_mesh(self):
        with open(os.path.join(KIT, "examples", "TRAPS.md"), encoding="utf-8") as fh:
            traps = fh.read()
        r45 = traps.split("R45. ", 1)[1]
        flat = _flat(r45)
        self.assertIn("Never Mesh.difference, Mesh.union or Mesh.intersection.", flat)
        self.assertIn("Cut and join meshes with atech_mesh (cut, union, intersect; "
                      "reference/MESH.md): the result is a normal solid.", flat)
        import atech_mesh
        named = re.search(r"atech_mesh \(([a-z, ]+);", flat).group(1).split(", ")
        self.assertEqual(named, ["cut", "union", "intersect"])
        missing = [n for n in named if not callable(getattr(atech_mesh, n, None))]
        self.assertEqual(missing, [])
        self.assertTrue(os.path.isfile(os.path.join(KIT, "reference", "MESH.md")))
        # sabotage: a name the module does not have is caught by the same rule
        self.assertEqual([n for n in named + ["subtract"]
                          if not callable(getattr(atech_mesh, n, None))], ["subtract"])

    def test_bracket_example_declares_the_strength_md_case(self):
        with open(os.path.join(KIT, "examples", "bracket.py"), encoding="utf-8") as fh:
            ex = fh.read()
        with open(os.path.join(KIT, "reference", "STRENGTH.md"), encoding="utf-8") as fh:
            card = re.findall(r"```python\n(.*?)```", fh.read(), re.S)[0]
        a, b = _call(ex, "case"), _call(card, "case")
        self.assertIsNotNone(a, "examples/bracket.py declares no fea.case")
        self.assertEqual(ast.literal_eval(a.args[0]), ast.literal_eval(b.args[0]))
        for k in ("force_N", "direction", "material", "sf"):
            self.assertEqual(ast.literal_eval(_kw(a, k)), ast.literal_eval(_kw(b, k)), k)
        ha, hb = _kw(a, "hand"), _kw(b, "hand")
        self.assertEqual([ast.literal_eval(_kw(ha, k)) for k in ("F", "L")],
                         [ast.literal_eval(_kw(hb, k)) for k in ("F", "L")])
        self.assertIn("import atech_fea as fea", ex)


class DetailTargets(_Home):
    """INT-C4: STYLE's numbers, read through the real prompt (never GUS's)."""

    def test_minimal_is_12_and_8(self):
        self.assertEqual(S.detail_targets({"detail": "minimal"}), (12, 8))
        self.assertEqual(S.from_preset("nordic")["detail"], "minimal")
        ws = self.workspace("nordic")
        self.assertEqual(self.build._level_values(ws)["details"], 12)
        level1 = _flat(self.levels_prompt(ws))          # first: a new product
        self.assertIn("at least 12 items, at least 8 on the outside", level1)
        self.assertIn(lv.REJECTED_LINE, level1)
        self.assertIn("about 12 items, the hero feature first, at least 8 on the outside",
                      _flat(self.one_turn_prompt(ws)))

    def test_sabotage_balanced_says_18(self):
        self.assertEqual(S.from_preset("retro")["detail"], "balanced")
        ws = self.workspace("retro")
        level1 = _flat(self.levels_prompt(ws))
        self.assertIn("at least 18 items, at least 12 on the outside", level1)
        self.assertNotIn("at least 12 items", level1)
        one = _flat(self.one_turn_prompt(ws))
        self.assertIn("about 18 items", one)
        self.assertNotIn("about 12 items", one)


class ReadOut(unittest.TestCase):
    """The helpers that read real ./check lines (here and in the real-agent
    read-out of the round notes)."""

    LINE = ("VEHICLE: drives at about 0.11 m/s (0.4 km/h) on 48 mm wheels at 45 rpm "
            "(the motor's data). Tips over at 41 degrees to the side.")

    def test_vehicle_speed(self):
        ok, said, want = vehicle_speed(self.LINE)
        self.assertTrue(ok, (said, want))
        self.assertAlmostEqual(want, 45 / 60.0 * math.pi * 0.048, places=6)
        self.assertEqual(vehicle_speed("VEHICLE: FAIL: no wheels")[0], None)

    def test_sabotage_wrong_speed_is_caught(self):
        self.assertFalse(vehicle_speed(self.LINE.replace("0.11 m/s", "0.22 m/s"))[0])
        self.assertFalse(vehicle_speed(self.LINE.replace("48 mm", "96 mm"))[0])

    def test_strength_note(self):
        line = ("STRENGTH Bracket (hook load): 50 N on the 2 holes. Stress 8.1 MPa near "
                "the hold (limit 25). Safety factor 3.1, needs 2. Bends 0.05 mm. PASS.")
        self.assertEqual(strength_note(line), ("PASS", "3.1"))
        self.assertEqual(strength_note("STRENGTH Hook (h): CANNOT DETERMINE. The part is "
                                       "not one solid."), ("CANNOT DETERMINE", None))
        self.assertEqual(strength_note("STRENGTH Hook (h): CANNOT DETERMINE. It stopped "
                                       "without an answer."), (None, None))

    def test_banned_words(self):
        self.assertEqual(banned("The Bracket holds 50 N with a safety factor of 3."), [])
        self.assertEqual(banned("8 MPa across the layers, MEASURE it — torque"),
                         ["MPa", "layer", "MEASURE", "torque", "—"])


# --------------------------------------------------------------- FreeCAD
def _fc():
    try:
        from acadagent import sandbox
        return sandbox.find_freecadcmd()
    except Exception:                                   # noqa: BLE001
        return None


def _bwrap():
    try:
        from acadagent import sandbox
        return sandbox.isolation() == "bwrap"
    except Exception:                                   # noqa: BLE001
        return False


FC = _fc()


def _payload(out):
    for ln in reversed(out.splitlines()):
        if ln.startswith("ATECH_CHECK="):
            return json.loads(ln[len("ATECH_CHECK="):])
    return None


def _mini_car():
    """fc_vehicle_r1510.MINI_CAR (toy_car's rear axle) and toy_car's R,
    read from the files (the fc script imports FreeCAD at its top)."""
    with open(os.path.join(HERE, "fc_vehicle_r1510.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    tmpl = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                and any(getattr(t, "id", "") == "MINI_CAR" for t in n.targets))
    with open(os.path.join(KIT, "examples", "toy_car.py"), encoding="utf-8") as fh:
        src = fh.read()
    r = next(float(ast.literal_eval(n.value)) for n in ast.parse(src).body
             if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "R" for t in n.targets))
    return tmpl % {"R": r}, r, src


PACK_SCRIPT = r'''
import json, os, sys
sys.path.insert(0, %(addon)r)
argv0 = sys.argv[0] if sys.argv else ""
if sys.argv:
    sys.argv[0] = "gustav_e2e_pack.py"   # p2p_make runs its main() under "freecadcmd"
from acadagent import p2p_make
if sys.argv:
    sys.argv[0] = argv0
try:
    p2p_make._paths()
    from acadagent import product_view
    doc = p2p_make.build_example("bracket", "Hook bracket")
    for key, ws, extra in (("PACK", %(ws)r, True), ("BARE", %(bare)r, False)):
        product_view.workspace_of = lambda d, ws=ws: ws     # headless: no panel
        out = os.path.join(%(tmp)r, "out_" + key.lower())
        folder, files, _st = p2p_make.make(doc, out=out, extra_files=extra)
        print("E2E_%%s=%%s" %% (key, json.dumps({"folder": folder,
                                                 "files": [r for r, _w in files]})))
except Exception:
    import traceback
    traceback.print_exc()
    print("E2E_RAISED")
print("E2E_DONE")
sys.stdout.flush()
sys.stderr.flush()
os._exit(0)
'''


@unittest.skipIf(FC is None, "bundled freecadcmd not found")
@unittest.skipUnless(_bwrap(), "the workspace ./check needs bwrap")
class EndToEnd(unittest.TestCase):
    """One workspace for the bracket and one for the car, each prepared by
    the real build.prepare_workspace and checked by its real ./check (the
    agent's sandboxed one), then the pack. Runs once for the class."""

    @classmethod
    def prepare(cls, name, model, intent=None):
        from acadagent import build
        ws = os.path.join(cls.tmp, name)
        os.makedirs(ws)
        with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write(model)
        if intent is not None:
            with open(os.path.join(ws, "intent.json"), "w", encoding="utf-8") as fh:
                json.dump(intent, fh)
        child = build._child_path()
        if not child and os.path.isfile(os.path.join(PROJECTS, "atech_ports.py")):
            # outside FreeCAD acadagent.projects cannot load, so the child
            # would miss the module library; give it what the app gives it
            # (build._child_path: the projects folder and the models' parent)
            child = [PROJECTS, os.path.dirname(os.path.abspath(
                os.environ.get("ATECH_ARTIFACTS") or os.path.join(REPO, "models")))]
        with mock.patch.dict(os.environ, {"HOME": cls.home}), \
                mock.patch.object(build, "_child_path", lambda: list(child)):
            build.prepare_workspace(ws)
        return ws

    @classmethod
    def check(cls, ws, model=None):
        if model is not None:
            path = os.path.join(ws, "model.py")
            os.chmod(path, os.stat(path).st_mode | stat.S_IWUSR)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(model)
        t = time.time()
        p = subprocess.run(["./check"], cwd=ws, capture_output=True, text=True,
                           timeout=900,
                           # R1768: every line, not the digest (the result
                           # line is read below)
                           env=dict(os.environ, TMPDIR=cls.tmp, ATECH_CHECK_DIGEST="0"))
        out = p.stdout + p.stderr
        return out, _payload(out) or {}, round(time.time() - t, 1)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gus-e2e-r1539-fc-")
        cls.home = os.path.join(cls.tmp, "home")
        os.makedirs(cls.home)
        try:
            cls._run()
        except BaseException:
            shutil.rmtree(cls.tmp, ignore_errors=True)
            raise

    @classmethod
    def _run(cls):
        with open(os.path.join(KIT, "examples", "bracket.py"), encoding="utf-8") as fh:
            bracket = fh.read()
        cls.ws = cls.prepare("bracket", bracket)
        cls.out1, cls.res1, cls.secs1 = cls.check(cls.ws)
        cls.png_mtime = os.path.getmtime(os.path.join(cls.ws, "check.png")) \
            if os.path.isfile(os.path.join(cls.ws, "check.png")) else None
        cls.out2, cls.res2, cls.secs2 = cls.check(cls.ws)
        # the car: toy_car.py itself when it builds, else its rear axle
        mini, cls.R, toy = _mini_car()
        intent = None
        for node in ast.parse(toy).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "INTENT"
                                                    for t in node.targets):
                intent = ast.literal_eval(node.value)
        cls.car = cls.prepare("car", toy, intent)
        cls.car_out, cls.car_res, _s = cls.check(cls.car)
        cls.car_which, cls.car_skip = "toy_car.py", None
        err = (cls.car_res.get("error") or cls.car_out[-300:] or "no result").strip()
        if not cls.car_res.get("ok") and "LibraryMissing" in err:
            # the module library's code without its data (no ATECH_ARTIFACTS)
            cls.car_skip = "the module library's data is missing: %s" % err.splitlines()[-1][:160]
        elif not cls.car_res.get("ok"):
            cls.toy_car_error = err.splitlines()[-1][:200] if err else ""
            sys.stderr.write("\n  [R1539] toy_car.py does not build at this commit (%s): "
                             "its rear axle is checked instead\n" % cls.toy_car_error)
            os.unlink(os.path.join(cls.car, "intent.json"))
            cls.car_out, cls.car_res, _s = cls.check(cls.car, mini)
            cls.car_which = "toy_car's rear axle"
        # the pack: the bracket's workspace with the car's vehicle.json beside
        # its strength results (a product that carries a load and drives)
        vj = os.path.join(cls.car, ".atech_strength", "vehicle.json")
        if os.path.isfile(vj):
            os.makedirs(os.path.join(cls.ws, ".atech_strength"), exist_ok=True)
            shutil.copyfile(vj, os.path.join(cls.ws, ".atech_strength", "vehicle.json"))
        bare = os.path.join(cls.tmp, "bare")
        os.makedirs(bare)
        script = os.path.join(cls.tmp, "pack.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(PACK_SCRIPT % {"addon": ADDON, "ws": cls.ws, "bare": bare,
                                    "tmp": cls.tmp})
        env = dict(os.environ, HOME=cls.home, QT_QPA_PLATFORM="offscreen")
        p = subprocess.run([FC, script], capture_output=True, text=True, timeout=900,
                           env=env, cwd=cls.tmp)
        cls.pack_out = p.stdout + p.stderr
        cls.pack = {}
        for ln in cls.pack_out.splitlines():
            m = re.match(r"E2E_(PACK|BARE)=(.*)$", ln)
            if m:
                cls.pack[m.group(1)] = json.loads(m.group(2))
        sys.stderr.write("\n  [R1539] bracket ./check %.1f s (strength %.2f s), again %.1f s "
                         "(strength %.2f s); car: %s\n"
                         % (cls.secs1, cls.res1.get("strength_seconds") or -1, cls.secs2,
                            cls.res2.get("strength_seconds") or -1, cls.car_which))
        for ln in (cls.out1 + "\n" + cls.car_out).splitlines():
            if ln.startswith(("NOTE STRENGTH", "NOTE VEHICLE")):
                sys.stderr.write("  [R1539] %s\n" % ln)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def lines(out):
        return [ln for ln in out.splitlines() if ln.strip()]

    # ---- strength
    def test_bracket_strength_passes_after_the_picture(self):
        lines = self.lines(self.out1)
        notes = [ln for ln in lines if ln.startswith("NOTE STRENGTH")]
        self.assertEqual(len(notes), 1, self.out1[-4000:])
        verdict, sf = strength_note(notes[0])
        self.assertEqual(verdict, "PASS", notes[0])
        self.assertGreaterEqual(float(sf), 2.0, notes[0])
        self.assertIn("Hand formula:", notes[0])
        self.assertEqual(lines[-1], "CHECK PASS", self.out1[-2000:])
        self.assertEqual(self.res1.get("problems") or [], [], self.res1.get("problems"))
        self.assertFalse(any("STRENGTH" in w for w in self.res1.get("warnings") or ()))
        # the last stage: the picture was written before the strength stage began
        self.assertIsNotNone(self.png_mtime, "no check.png")
        self.assertLessEqual(self.png_mtime, self.res1["strength_started"] + 0.01)
        r = self.res1["strength"][0]
        self.assertFalse(r["cached"])
        self.assertTrue(os.path.isfile(os.path.join(self.ws, ".atech_strength",
                                                    os.path.basename(r["picture"]))))
        # a bracket is not a vehicle
        self.assertFalse([ln for ln in lines if ln.startswith("NOTE VEHICLE")])

    def test_second_check_is_a_cache_hit(self):
        self.assertTrue(self.res2["strength"][0]["cached"], self.out2[-3000:])
        self.assertLess(self.res2["strength_seconds"], 1.0)
        n1 = [ln for ln in self.lines(self.out1) if ln.startswith("NOTE STRENGTH")]
        n2 = [ln for ln in self.lines(self.out2) if ln.startswith("NOTE STRENGTH")]
        self.assertEqual(n1, n2)
        self.assertEqual(self.lines(self.out2)[-1], "CHECK PASS")

    # ---- vehicle
    def test_car_has_a_vehicle_note_with_the_right_speed(self):
        if self.car_skip:
            self.skipTest(self.car_skip)
        notes =[ln for ln in self.lines(self.car_out) if ln.startswith("NOTE VEHICLE")]
        self.assertEqual(len(notes), 1, "%s: %s" % (self.car_which, self.car_out[-3000:]))
        ok, said, want = vehicle_speed(notes[0])
        self.assertTrue(ok, "%s: said %s m/s, rpm / 60 x pi x d = %s" % (notes[0], said, want))
        v = self.car_res["vehicle"]
        self.assertAlmostEqual(v["speed_m_s"], v["rpm"] / 60.0 * math.pi * v["wheel_d_mm"]
                               / 1000.0, places=4)
        self.assertLessEqual(abs(v["wheel_d_mm"] - 2 * self.R), 1.0, v["wheel_d_mm"])
        self.assertFalse(any("VEHICLE" in p for p in self.car_res.get("problems") or ()))

    # ---- the pack
    def test_pack_has_the_strength_paper_its_pictures_and_drawings(self):
        self.assertIn("PACK", self.pack, self.pack_out[-4000:])
        files, folder = self.pack["PACK"]["files"], self.pack["PACK"]["folder"]
        self.assertIn("strength.md", files)
        pics = [f for f in files if f.startswith("strength" + os.sep) and f.endswith(".png")]
        self.assertTrue(pics, files)
        for f in pics:
            self.assertTrue(os.path.isfile(os.path.join(folder, f)), f)
        svgs = [f for f in files if f.startswith("drawings" + os.sep) and f.endswith(".svg")]
        self.assertIn(os.path.join("drawings", "Bracket.svg"), svgs)
        with open(os.path.join(folder, "strength.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("# How strong it is", text)
        self.assertIn("The Bracket holds 50 N", text)
        if not self.car_skip:
            self.assertIn("# How it drives", text)
            self.assertIn("km/h", text)
        self.assertIn("Test a real part before you trust it", text)
        self.assertEqual(banned(text), [], text)

    def test_sabotage_no_strength_results_no_paper(self):
        self.assertIn("BARE", self.pack, self.pack_out[-4000:])
        self.assertNotIn("strength.md", self.pack["BARE"]["files"])
        self.assertFalse(os.path.exists(os.path.join(self.pack["BARE"]["folder"],
                                                     "strength.md")))


if __name__ == "__main__":
    unittest.main()
