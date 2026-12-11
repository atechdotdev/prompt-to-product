"""R1703: atech_pairs - pair booleans in helper processes, each with a time
limit.

Pure: no FreeCAD. The helper is a stand-in program named freecadcmd (a
Python script) that speaks atech_pairs' own protocol and behaves as each
test asks: answers, takes too long on one pair, dies on one, or never
starts. The real thing (FreeCAD helpers on real solids) is measured by
tools/bench_check.py and by fc_pairs_r1703.py.
"""
import json
import os
import stat
import sys
import tempfile
import textwrap
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)

import atech_pairs as P   # noqa: E402

POSIX = os.name == "posix"

FAKE = textwrap.dedent('''\
    #!%(py)s
    # a stand-in freecadcmd for test_pairs_r1703: argv[1] is the helper script
    import json, os, sys, time
    plan = json.load(open(%(plan)r))
    job = json.load(open(os.environ["ATECH_PAIRS_JOB"]))
    log = open(%(log)r, "a")
    log.write("start %%d\\n" %% len(job["pairs"])); log.flush()
    if plan.get("mute"):
        time.sleep(60)
    for n, ia, ib in job["pairs"]:
        sys.stdout.write("\\nATECH_PAIR " + json.dumps([n, "start"]) + "\\n")
        sys.stdout.flush()
        if n in plan.get("slow", []):
            time.sleep(60)
        if n in plan.get("die", []):
            os._exit(3)
        if n in plan.get("err", []):
            rec = [n, "err", "the boolean failed"]
        else:
            # the "volume": read both part files, so a missing file shows
            a = open(job["shapes"][str(ia)]).read()
            b = open(job["shapes"][str(ib)]).read()
            rec = [n, "ok", float(a) + float(b)]
        sys.stdout.write("noise line\\nATECH_PAIR " + json.dumps(rec) + "\\n")
        sys.stdout.flush()
    ''')


class _Shape(object):
    """What common_volumes needs of a shape: exportBrep(path)."""

    def __init__(self, value):
        self.value = value

    def exportBrep(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(repr(float(self.value)))


@unittest.skipUnless(POSIX, "the stand-in helper is a #! script")
class Pool(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="atech-r1703-")
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        self.plan = os.path.join(self.dir, "plan.json")
        self.log = os.path.join(self.dir, "log.txt")
        self.fc = os.path.join(self.dir, "freecadcmd")
        with open(self.fc, "w", encoding="utf-8") as fh:
            fh.write(FAKE % {"py": sys.executable, "plan": self.plan,
                             "log": self.log})
        os.chmod(self.fc, os.stat(self.fc).st_mode | stat.S_IXUSR)
        self.shapes = [_Shape(i) for i in range(6)]
        self.pairs = [(i, j) for i in range(6) for j in range(i + 1, 6)]   # 15

    def _plan(self, **kw):
        with open(self.plan, "w", encoding="utf-8") as fh:
            json.dump(kw, fh)

    def _starts(self):
        try:
            with open(self.log, encoding="utf-8") as fh:
                return len(fh.read().splitlines())
        except OSError:
            return 0

    def test_every_pair_is_answered(self):
        self._plan()
        st = {}
        got = P.common_volumes(self.shapes, self.pairs, fc=self.fc, workers=3,
                               stats=st)
        self.assertEqual(len(got), 15)
        for n, (a, b) in enumerate(self.pairs):
            self.assertEqual(got[n], (P.OK, float(a + b)))
        self.assertEqual((st["ok"], st["slow"], st["err"], st["left"]), (15, 0, 0, 0))
        self.assertEqual(st["helpers"], 3)
        self.assertEqual(self._starts(), 3)

    def test_a_slow_pair_is_stopped_and_the_rest_still_measured(self):
        self._plan(slow=[4])
        st = {}
        t = time.time()
        got = P.common_volumes(self.shapes, self.pairs, fc=self.fc, workers=3,
                               limit=1.0, stats=st)
        took = time.time() - t
        self.assertEqual(got[4], (P.SLOW, None))
        self.assertEqual(sum(1 for v in got.values() if v[0] == P.OK), 14)
        self.assertEqual(st["slow"], 1)
        self.assertEqual(st["left"], 0)
        self.assertLess(took, 20, "the slow pair held the pool up")
        self.assertEqual(self._starts(), 4, "its helper was started again once")

    def test_a_helper_that_dies_costs_only_its_pair(self):
        self._plan(die=[7])
        st = {}
        got = P.common_volumes(self.shapes, self.pairs, fc=self.fc, workers=2,
                               stats=st)
        self.assertEqual(got[7][0], P.ERR)
        self.assertEqual(sum(1 for v in got.values() if v[0] == P.OK), 14)
        self.assertEqual(st["left"], 0)

    def test_a_failed_boolean_is_an_error_not_a_volume(self):
        self._plan(err=[2])
        got = P.common_volumes(self.shapes, self.pairs, fc=self.fc, workers=2)
        self.assertEqual(got[2], (P.ERR, "the boolean failed"))
        self.assertEqual(len(got), 15)

    def test_helpers_that_never_speak_leave_the_pairs_unmeasured(self):
        self._plan(mute=True)
        old = P.START_LIMIT_S
        P.START_LIMIT_S = 1.0
        self.addCleanup(setattr, P, "START_LIMIT_S", old)
        st = {}
        t = time.time()
        got = P.common_volumes(self.shapes, self.pairs, fc=self.fc, workers=2,
                               stats=st)
        self.assertEqual(got, {})
        self.assertEqual(st["left"], 15)
        self.assertTrue(st["why"])
        self.assertLess(time.time() - t, 20)

    def test_the_total_limit_ends_it(self):
        self._plan(slow=list(range(15)))
        st = {}
        t = time.time()
        got = P.common_volumes(self.shapes, self.pairs, fc=self.fc, workers=2,
                               limit=30.0, total=1.5, stats=st)
        self.assertLess(time.time() - t, 15)
        self.assertEqual(got, {})
        self.assertIn("total", st["why"])

    def test_no_helper_program(self):
        self._plan()
        st = {}
        got = P.common_volumes(self.shapes, self.pairs,
                               fc=os.path.join(self.dir, "nothing-here"), stats=st)
        self.assertEqual(got, {})
        self.assertEqual(st["left"], 15)
        self.assertIn("could not start", st["why"])

    def test_few_pairs_are_left_to_the_caller(self):
        self._plan()
        st = {}
        got = P.common_volumes(self.shapes, self.pairs[:P.MIN_PAIRS - 1],
                               fc=self.fc, stats=st)
        self.assertEqual(got, {})
        self.assertEqual(st["why"], "few pairs")
        self.assertEqual(self._starts(), 0)

    def test_the_switch(self):
        self._plan()
        os.environ[P.OFF_ENV] = "1"
        self.addCleanup(os.environ.pop, P.OFF_ENV, None)
        st = {}
        self.assertEqual(P.common_volumes(self.shapes, self.pairs, fc=self.fc,
                                          stats=st), {})
        self.assertEqual(self._starts(), 0)


class Small(unittest.TestCase):
    def test_workers(self):
        self.assertEqual(P._workers(1, 8), 1)
        self.assertEqual(P._workers(7, 8), 4)
        self.assertEqual(P._workers(100, 3), 3)
        self.assertGreaterEqual(P._workers(100), 1)
        self.assertLessEqual(P._workers(100), P.WORKERS_MAX)

    def test_limit_from_the_environment(self):
        os.environ["ATECH_PAIR_LIMIT_S"] = "2.5"
        self.addCleanup(os.environ.pop, "ATECH_PAIR_LIMIT_S", None)
        self.assertEqual(P.env_limit(), 2.5)
        os.environ["ATECH_PAIR_LIMIT_S"] = "soon"
        self.assertEqual(P.env_limit(), P.PAIR_LIMIT_S)

    def test_no_posix_only_calls(self):
        with open(os.path.join(KIT, "atech_pairs.py"), encoding="utf-8") as fh:
            src = fh.read()
        for word in ("os.fork", "os.killpg", "select.", "signal.", "fcntl",
                     "preexec_fn", "/bin/sh"):
            self.assertNotIn(word, src.split('"""', 2)[2], word)


if __name__ == "__main__":
    unittest.main()
