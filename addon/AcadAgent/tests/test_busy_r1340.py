"""R1340: Studio's build is stopped only for a hang; previews run nicer.

docs/BUSY_COMPUTER.md. sandbox.Job.poll() no longer kills at timeout + 5 s
of wall clock for the whole job (model.py and the analysis after it). It
reads check.py's heartbeat and stops the child only when model.py is past
its own-time limit (check.py should have stopped it), when the heartbeat
has not changed for BEAT_LOST_S, or after JOB_MAX_S in all. A live
preview's child runs at PREVIEW_NICE.

Fake heartbeats and a fake freecadcmd (a shell script): no FreeCAD.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import sandbox  # noqa: E402


class Fake(object):
    """A started Job whose child is a shell script (`body`)."""

    def __init__(self, test, body, timeout=3, nice=0):
        d = tempfile.mkdtemp(prefix="atech-r1340-")
        test.addCleanup(shutil.rmtree, d, True)
        fc = os.path.join(d, "freecadcmd")
        with open(fc, "w") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(fc, 0o755)
        ws = os.path.join(d, "ws")
        os.makedirs(ws)
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write("x = 1\n")
        self.job = sandbox.Job(ws, timeout=timeout, freecadcmd=fc, mode="none",
                               nice=nice).start()
        test.addCleanup(self.job.cancel)

    def beat(self, **rec):
        with open(os.path.join(self.job._home, "beat"), "w") as fh:
            fh.write(json.dumps(rec))


class Poll(unittest.TestCase):
    def setUp(self):
        self.saved = sandbox.BEAT_LOST_S, sandbox.JOB_MAX_S

    def tearDown(self):
        sandbox.BEAT_LOST_S, sandbox.JOB_MAX_S = self.saved

    def test_a_slow_analysis_is_not_stopped(self):
        # far past timeout + 5 s of wall clock, model.py done, beating
        f = Fake(self, "sleep 60", timeout=1)
        f.job._t0 -= 120
        f.beat(stage="walls", model_done=True, model_own_s=0.8, t=1)
        self.assertIsNone(f.job.poll())
        self.assertIsNone(f.job.result)

    def test_a_slow_model_under_its_own_limit_is_not_stopped(self):
        f = Fake(self, "sleep 60", timeout=1)
        f.job._t0 -= 120
        f.beat(stage="model.py", model_done=False, model_own_s=0.9, t=1)
        self.assertIsNone(f.job.poll())

    def test_a_model_past_its_own_limit_is_stopped(self):
        f = Fake(self, "sleep 60", timeout=1)
        f.beat(stage="model.py", model_done=False,
               model_own_s=1 + sandbox.MODEL_OVER_S + 1, t=1)
        r = f.job.poll()
        self.assertIsNotNone(r)
        self.assertTrue(r.timed_out)
        self.assertIn("of its own time", r.error)

    def test_a_lost_heartbeat_is_stopped(self):
        sandbox.BEAT_LOST_S = 0.5
        f = Fake(self, "sleep 60")
        f.beat(stage="gears", model_done=True, model_own_s=2, t=1)
        self.assertIsNone(f.job.poll())
        time.sleep(0.8)
        r = f.job.poll()
        self.assertIsNotNone(r)
        self.assertTrue(r.timed_out)
        self.assertIn("no sign of life", r.error)
        self.assertIn('"gears"', r.error)

    def test_a_changing_heartbeat_keeps_it_alive(self):
        sandbox.BEAT_LOST_S = 0.5
        f = Fake(self, "sleep 60")
        for i in range(4):
            f.beat(stage="gears", model_done=True, model_own_s=2, t=i)
            self.assertIsNone(f.job.poll())
            time.sleep(0.3)

    def test_the_whole_job_has_a_ceiling(self):
        f = Fake(self, "sleep 60")
        f.beat(stage="review pictures", model_done=True, model_own_s=2, t=1)
        f.job._t0 -= sandbox.JOB_MAX_S + 1
        r = f.job.poll()
        self.assertIsNotNone(r)
        self.assertIn("minutes", r.error)

    def test_a_planted_heartbeat_is_only_data(self):
        f = Fake(self, "sleep 60")
        with open(os.path.join(f.job._home, "beat"), "w") as fh:
            fh.write('["not", "a", "record"]' + "x" * 10000)
        self.assertIsNone(f.job.heartbeat())
        self.assertIsNone(f.job.poll())


class Nice(unittest.TestCase):
    @unittest.skipUnless(shutil.which("nice"), "no nice(1)")
    def test_a_preview_runs_nicer(self):
        base = os.nice(0)
        for nice, want in ((0, base), (sandbox.PREVIEW_NICE, min(19, base + sandbox.PREVIEW_NICE))):
            f = Fake(self, "echo NICE=$(nice)", nice=nice)
            r = f.job.wait()
            self.assertIn("NICE=%d" % want, r.stdout or r.error)

    def test_the_build_passes_previews_as_nicer(self):
        with open(os.path.join(os.path.dirname(HERE), "acadagent", "build.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("nice=sandbox.PREVIEW_NICE if self.preview else 0", src)


if __name__ == "__main__":
    unittest.main()
