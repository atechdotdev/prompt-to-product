"""R1320: the analysis budgets and the fillets count own time.

docs/BUSY_COMPUTER.md. Every time budget of the kit (PRINT, the bed,
walls, floating, holders, motion, gears, the fillet ladder, soften, the
OCCT hang guard) reads atech_clock, so a busy computer judges and builds
the same parts as an idle one.

- each module's clock follows atech_clock.now() (a fake clock);
- atech_print.reports skips parts when own time runs out, not wall time;
- no budget in those modules compares against the wall clock any more;
- with freecadcmd: soften() on a body where its budget decides how much
  is rounded gives the idle result with a busy loop four times over on
  every core (the wall-clock code stopped early: MEASURED 173767 mm3
  against 173162 idle).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_agent_kit import FC, KIT  # noqa: E402
from test_busy_r1310 import stop  # noqa: E402

sys.path.insert(0, KIT)
sys.path.insert(0, os.path.dirname(KIT))
import atech_clock  # noqa: E402
import atech_print  # noqa: E402
import atech_geom  # noqa: E402

MODULES = ("atech_geom.py", "atech_gears.py", "atech_print.py", "atech_form.py",
           "atech_detail.py", os.path.join("..", "p2p_product.py"))
#: a budget compared against the wall clock (R1320 removed every one)
WALL_BUDGET = re.compile(
    r"time\.time\(\)\s*(-\s*t0\s*)?[<>]=?\s*(budget|budget_s|t_end|deadline|FILLET_BUDGET_S)\b"
    r"|time\.time\(\)\s*\+\s*(budget_s|BED_BUDGET_S)")


class FakeOwn(object):
    """atech_clock.now() replaced: own time the test sets."""

    def __init__(self):
        self.t = 0.0

    def __enter__(self):
        self.saved = atech_clock.now
        atech_clock.now = lambda: self.t
        return self

    def __exit__(self, *a):
        atech_clock.now = self.saved


class Clocks(unittest.TestCase):
    def test_each_module_reads_own_time(self):
        with FakeOwn() as own:
            own.t = 1234.5
            self.assertEqual(atech_geom._own_now(), 1234.5)
            self.assertEqual(atech_print._own_now(), 1234.5)

    def test_gears_reads_own_time(self):
        with open(os.path.join(KIT, "atech_gears.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("from atech_clock import now as _own_now", src)
        self.assertIn("budget = _own_now() + budget_s", src)

    def test_no_budget_is_on_the_wall_clock(self):
        for name in MODULES:
            with open(os.path.join(KIT, name), encoding="utf-8") as fh:
                for i, line in enumerate(fh, 1):
                    self.assertIsNone(WALL_BUDGET.search(line),
                                      "%s:%d still on the wall clock: %s"
                                      % (name, i, line.strip()))

    def test_the_pattern_finds_the_old_code(self):
        for old in ("if time.time() - t0 > budget_s:", "if time.time() > t_end:",
                    "deadline = time.time() + BED_BUDGET_S",
                    "if _rung_on('split') and time.time() - t0 < FILLET_BUDGET_S:"):
            self.assertIsNotNone(WALL_BUDGET.search(old), old)


class PrintBudget(unittest.TestCase):
    def test_parts_past_own_time_are_skipped(self):
        seen = []
        real = atech_print.shape_report

        def fake(shape, label="", deflection=None, deadline=None):
            seen.append(label)
            own.t += 4.0                        # each part costs 4 s of own time
            return {"label": label, "flags": []}
        atech_print.shape_report = fake
        try:
            with FakeOwn() as own:
                t0 = time.time()
                rows = atech_print.reports([{"label": c, "shape": None} for c in "ABC"],
                                           budget_s=6.0)
        finally:
            atech_print.shape_report = real
        self.assertEqual(seen, ["A", "B"])
        self.assertEqual(rows[2]["skipped"], "time budget")
        self.assertLess(time.time() - t0, 1.0)     # no wall time passed

    def test_wall_time_alone_never_skips(self):
        real = atech_print.shape_report
        atech_print.shape_report = lambda s, label="", **k: {"label": label, "flags": []}
        try:
            with FakeOwn():                     # own time stands still
                rows = atech_print.reports([{"label": "A", "shape": None}], budget_s=0.0)
        finally:
            atech_print.shape_report = real
        self.assertNotIn("skipped", rows[0])


def soften_run(budget, burn=0):
    procs = [subprocess.Popen(["timeout", "300", "sh", "-c", "while :; do :; done"])
             for _ in range(burn)]
    try:
        if procs:
            time.sleep(2)
        p = subprocess.run([FC, os.path.join(HERE, "fc_busy_r1320.py")],
                           env=dict(os.environ, BUSY_BUDGET=str(budget)),
                           capture_output=True, text=True, timeout=600)
    finally:
        stop(procs)
    for line in (p.stdout + p.stderr).splitlines():
        if line.startswith("BUSY_R1320="):
            return json.loads(line.split("=", 1)[1])
    raise AssertionError("no result:\n" + p.stdout[-2000:] + p.stderr[-2000:])


@unittest.skipIf(FC is None, "freecadcmd not found")
@unittest.skipUnless(shutil.which("timeout") and os.path.isdir("/proc/self/task"),
                     "Linux, GNU timeout")
class SoftenUnderLoad(unittest.TestCase):
    def test_a_busy_computer_rounds_as_much_as_an_idle_one(self):
        budget = 8.0
        # 70 % of the budget, idle: what the busy run must at least reach
        # (own time counts two hyperthreads on one core as both running,
        # docs/BUSY_COMPUTER.md, so it may stop somewhat early - never at
        # the wall clock's half or quarter)
        ref = soften_run(0.7 * budget)
        nothing = soften_run(1.0)
        self.assertLess(ref["volume"], nothing["volume"] - 1.0,
                        "the budget does not decide the result here: the test proves nothing")
        busy = soften_run(budget, burn=4 * (os.cpu_count() or 2))
        self.assertGreater(busy["wall"], 1.5 * budget,
                           "the computer was not busy: %r" % (busy,))
        self.assertLessEqual(busy["volume"], ref["volume"] + 1e-3,
                             "rounded less under load: %r, idle at 70 %%: %r" % (busy, ref))


if __name__ == "__main__":
    unittest.main()
