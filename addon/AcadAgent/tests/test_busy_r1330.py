"""R1330: CHECK UNFINISHED - a check the computer was too busy to finish.

docs/BUSY_COMPUTER.md. The agent's command line gives ./check at most
600 s. ./check answers within CHECK_PATIENCE_S of being asked; when the
computer is too busy to finish by then the last line is CHECK UNFINISHED
(exit 4), never CHECK FAIL, and never "make the build lighter".

- the wrapper (a fake freecadcmd, plain Python): the lock wait and the
  hard stop say UNFINISHED with the check's last sign of life; a crash or a
  CPU runaway still FAILs; no fixed 240 s lock wait;
- check.py (freecadcmd): the patience ends a check whose model.py already
  built with UNFINISHED, naming the stage; the heartbeat file says where
  the check is.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import sandbox  # noqa: E402
from test_agent_kit import FC, KIT, fc  # noqa: E402


class Wrapper(unittest.TestCase):
    def setUp(self):
        self.saved = sandbox.CHECK_PATIENCE_S, sandbox.CHECK_HARD_AFTER_S

    def tearDown(self):
        sandbox.CHECK_PATIENCE_S, sandbox.CHECK_HARD_AFTER_S = self.saved

    def make(self, body, patience=None, hard_after=None):
        if patience is not None:
            sandbox.CHECK_PATIENCE_S = patience
        if hard_after is not None:
            sandbox.CHECK_HARD_AFTER_S = hard_after
        d = tempfile.mkdtemp(prefix="atech-r1330-")
        self.addCleanup(shutil.rmtree, d, True)
        fake = os.path.join(d, "freecadcmd")
        with open(fake, "w") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(fake, 0o755)
        ws = os.path.join(d, "ws")
        os.makedirs(ws)
        path = os.path.join(ws, "check")
        with open(path, "w") as fh:
            fh.write(sandbox.wrapper_script(ws, freecadcmd=fake, mode="none", timeout=180))
        os.chmod(path, 0o755)
        return ws, path

    def run_check(self, path, env=None):
        t0 = time.time()
        p = subprocess.run([path], capture_output=True, text=True, timeout=200,
                           env=dict(os.environ, **(env or {})))
        return p.returncode, p.stdout + p.stderr, time.time() - t0

    def test_the_hard_stop_is_unfinished_with_the_last_sign_of_life(self):
        _ws, path = self.make('echo "\\"walls\\", 3 s in" > "$ATECH_CHECK_BEAT.txt"; '
                              'sleep 300', patience=3, hard_after=2)
        rc, out, took = self.run_check(path)
        last = out.strip().splitlines()[-1]
        self.assertTrue(last.startswith("CHECK UNFINISHED: the computer is busy"), out)
        self.assertIn('"walls", 3 s in', last)
        self.assertIn("not a fault in model.py", last)
        self.assertNotIn("lighter", out)
        self.assertEqual(rc, sandbox.CHECK_UNFINISHED_EXIT)
        self.assertLess(took, 3 + 20 + 15)          # the 20 s floor after the lock

    def test_a_held_lock_is_unfinished_not_exit_1(self):
        ws, path = self.make('echo "CHECK PASS"', patience=2)
        holder = subprocess.Popen(["flock", os.path.join(ws, ".check.lock"), "sleep", "30"])
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        time.sleep(0.5)
        rc, out, took = self.run_check(path)
        self.assertIn("CHECK UNFINISHED", out)
        self.assertIn("another ./check held .check.lock", out)
        self.assertEqual(rc, sandbox.CHECK_UNFINISHED_EXIT)
        self.assertLess(took, 15)

    def test_check_py_saying_unfinished_passes_through(self):
        _ws, path = self.make('echo "CHECK UNFINISHED: the computer is busy - x"; exit 4')
        rc, out, _t = self.run_check(path)
        self.assertEqual(rc, 4)
        self.assertNotIn("ERROR:", out)

    def test_a_crash_still_fails(self):
        _ws, path = self.make('kill -SEGV $$')
        rc, out, _t = self.run_check(path)
        self.assertIn("CHECK FAIL: no result", out)
        self.assertIn("crashed inside FreeCAD", out)
        self.assertNotEqual(rc, 0)
        self.assertNotEqual(rc, sandbox.CHECK_UNFINISHED_EXIT)

    def test_the_patience_reaches_check_py(self):
        _ws, path = self.make('echo "P=$ATECH_CHECK_PATIENCE A=$ATECH_CHECK_ASKED B=$ATECH_CHECK_BEAT"; '
                              'echo "CHECK PASS"')
        asked = int(time.time()) - 30
        rc, out, _t = self.run_check(path, {"ATECH_CHECK_ASKED": str(asked)})
        self.assertIn("P=%d A=%d B=" % (sandbox.CHECK_PATIENCE_S, asked), out)
        self.assertRegex(out, r"lock_wait_s=3[01] ")   # counted from the ask (30 s ago)
        # nonsense, or a time in the future, is not taken
        rc, out, _t = self.run_check(path, {"ATECH_CHECK_ASKED": "$(id)"})
        self.assertNotIn("A=$(id)", out)
        rc, out, _t = self.run_check(path, {"ATECH_CHECK_ASKED": str(int(time.time()) + 999)})
        self.assertNotIn("A=%d" % (int(time.time()) + 999), out)

    def test_no_fixed_lock_wait_and_no_lighter(self):
        text = sandbox.wrapper_script("/tmp", freecadcmd="/bin/true", mode="none", timeout=180)
        self.assertNotIn("flock -w 240", text)
        self.assertNotIn("Make the build lighter", text)
        self.assertIn("ATECH_CHECK_PATIENCE=%d" % sandbox.CHECK_PATIENCE_S, text)

    def test_the_agents_600_s_are_enough(self):
        # patience + hard stop + the kill's 5 s + the wrapper's own work
        self.assertLessEqual(sandbox.CHECK_PATIENCE_S + sandbox.CHECK_HARD_AFTER_S + 5, 595)


SLOW_ANALYSIS = """import FreeCAD as App, Part
for i in range(3):
    doc.addObject('Part::Feature', 'B%d' % i).Shape = Part.makeBox(10, 10, 10, App.Vector(30 * i, 0, 0))
"""


@unittest.skipIf(FC is None, "freecadcmd not found")
class CheckPy(unittest.TestCase):
    def check(self, env):
        ws = tempfile.mkdtemp(prefix="atech-r1330-ws-")
        self.addCleanup(shutil.rmtree, ws, True)
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write(SLOW_ANALYSIS)
        beat = os.path.join(ws, "beat")
        e = {"ATECH_CHECK_SCRIPT": os.path.join(ws, "model.py"), "ATECH_CHECK_PNG": "",
             "ATECH_CHECK_BEAT": beat, "ATECH_CHECK_TIMEOUT": "60"}
        e.update(env)
        t0 = time.time()
        out = fc(os.path.join(KIT, "check.py"), e)
        return out, beat, time.time() - t0

    def test_patience_ends_a_built_model_as_unfinished(self):
        # the walls stage sleeps (as a starved computer would make it): the
        # patience, not a limit on model.py, ends the check
        out, beat, took = self.check({
            "ATECH_CHECK_PATIENCE": "4", "ATECH_CHECK_ASKED": str(int(time.time())),
            "ATECH_R1330_SLOW_STAGE": "walls"})
        last = [ln for ln in out.splitlines() if ln.startswith("CHECK ")][-1]
        self.assertTrue(last.startswith("CHECK UNFINISHED: the computer is busy"), out[-2000:])
        self.assertIn("model.py had built in", last)
        self.assertIn('"walls"', last)
        res = json.loads([ln for ln in out.splitlines()
                          if ln.startswith("ATECH_CHECK=")][-1].split("=", 1)[1])
        self.assertEqual(res["stage"], "walls")
        self.assertTrue(res["model_done"])
        self.assertFalse(res["timed_out"])
        self.assertLess(took, 40)

    def test_without_patience_the_beat_follows_the_stages(self):
        out, beat, _t = self.check({})
        self.assertIn("CHECK PASS", out)
        with open(beat) as fh:
            rec = json.loads(fh.read())
        self.assertEqual(rec["stage"], "done")                 # the last beat
        self.assertTrue(rec["model_done"])
        self.assertGreater(rec["model_own_s"], 0)
        with open(beat + ".txt") as fh:
            self.assertIn("the check has finished", fh.read())


if __name__ == "__main__":
    unittest.main()
