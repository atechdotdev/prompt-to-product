"""R1310: own time - a busy computer never makes model.py "too heavy".

docs/BUSY_COMPUTER.md. The clock (agent_kit/atech_clock.py) against fake
schedstat readings, and check.py's limit on model.py against real runs:
an endless loop and a sleep are still stopped; a script that is slow only
because every core is busy is not.

Plain Python for the clock; the check.py runs need freecadcmd (skipped
without it, as test_agent_kit).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_agent_kit import FC, KIT, run_check  # noqa: E402

sys.path.insert(0, KIT)
import atech_clock  # noqa: E402


class FakeProc(object):
    """A /proc with one process ("self" or a pid) whose threads' schedstat
    lines the test writes, and a monotonic clock the test moves."""

    def __init__(self, pid="self"):
        self.root = tempfile.mkdtemp(prefix="fakeproc-")
        self.pid = str(pid)
        self.t = 1000.0

    def set(self, tid, run_s, wait_s):
        d = os.path.join(self.root, self.pid, "task", str(tid))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "schedstat"), "w") as fh:
            fh.write("%d %d 7\n" % (int(run_s * 1e9), int(wait_s * 1e9)))

    def drop(self, tid):
        shutil.rmtree(os.path.join(self.root, self.pid, "task", str(tid)))

    def monotonic(self):
        return self.t

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


class ClockUnit(unittest.TestCase):
    def setUp(self):
        self.fake = FakeProc()
        self.saved = (atech_clock.PROC, atech_clock.time.monotonic,
                      atech_clock.share_from_load)
        atech_clock.PROC = self.fake.root
        atech_clock.time.monotonic = self.fake.monotonic
        self.load_share = 1.0
        atech_clock.share_from_load = lambda: self.load_share

    def tearDown(self):
        (atech_clock.PROC, atech_clock.time.monotonic,
         atech_clock.share_from_load) = self.saved
        self.fake.close()

    def clock(self):
        self.fake.set(1, 0, 0)
        return atech_clock.Clock()

    def test_idle_own_time_is_wall_time(self):
        c = self.clock()
        self.fake.t += 10
        self.fake.set(1, 10, 0)
        self.assertAlmostEqual(c.now(), 10.0, places=3)

    def test_half_starved_counts_half(self):
        # every thread waited in the run queue as long as it ran
        c = self.clock()
        self.fake.set(2, 0, 0)
        c.now()
        self.fake.t += 10
        self.fake.set(1, 5, 5)
        self.fake.set(2, 5, 5)
        self.assertAlmostEqual(c.now(), 5.0, places=3)
        self.assertAlmostEqual(c.rate(), 0.5, places=3)

    def test_sleeping_counts_the_full_wall_time(self):
        # nothing runnable: a sleep is not slowed by a busy computer, so a
        # sleeping script reaches its limit on time
        c = self.clock()
        self.load_share = 0.5
        self.fake.t += 10
        self.assertAlmostEqual(c.now(), 10.0, places=3)

    def test_mostly_asleep_counts_only_its_waits(self):
        # a loop of short sleeps on a busy computer: awake 10 % of the time,
        # and then mostly queued - own time loses only the queueing
        c = self.clock()
        self.fake.t += 10
        self.fake.set(1, 0.1, 0.9)
        self.assertAlmostEqual(c.now(), 9.1, places=3)

    def test_waiting_for_a_followed_child_counts_its_share(self):
        # atech_form's forked OCCT call: the parent waits (nothing runnable),
        # the child is starved to a quarter - the parent's budget follows it
        c = self.clock()
        kid = os.path.join(self.fake.root, "777", "task", "777")
        os.makedirs(kid)

        def kid_at(run_s, wait_s):
            with open(os.path.join(kid, "schedstat"), "w") as fh:
                fh.write("%d %d 1\n" % (int(run_s * 1e9), int(wait_s * 1e9)))
        kid_at(0, 0)
        c.follow(777)
        self.fake.t += 8
        kid_at(2, 6)
        self.assertAlmostEqual(c.now(), 2.0, places=3)
        c.unfollow()
        self.fake.t += 4                        # asleep again, not following
        self.assertAlmostEqual(c.now(), 6.0, places=3)

    def test_a_thread_that_ends_is_not_negative(self):
        c = self.clock()
        self.fake.set(2, 3, 0)
        c.now()
        self.fake.t += 4
        self.fake.drop(2)
        self.fake.set(1, 4, 0)
        self.assertAlmostEqual(c.now(), 4.0, places=3)

    def test_a_thread_that_starts_counts_from_zero(self):
        c = self.clock()
        self.fake.t += 4
        self.fake.set(1, 2, 2)          # 2 s run, 2 s queued
        self.fake.set(5, 2, 2)          # new thread, same
        self.assertAlmostEqual(c.now(), 2.0, places=3)

    def test_without_schedstat_the_load_decides(self):
        c = self.clock()
        shutil.rmtree(os.path.join(self.fake.root, "self"))
        self.load_share = 0.25
        self.fake.t += 8
        self.assertAlmostEqual(c.now(), 2.0, places=3)

    def test_between_readings_it_runs_on_at_the_last_rate(self):
        c = self.clock()
        self.fake.t += 10
        self.fake.set(1, 5, 5)
        self.assertAlmostEqual(c.now(), 5.0, places=3)
        self.fake.t += atech_clock.READ_EVERY_S / 2
        self.assertAlmostEqual(c.now(), 5.0 + atech_clock.READ_EVERY_S / 4, places=4)

    def test_child_reads_another_pid(self):
        child = FakeProc(pid=4242)
        try:
            atech_clock.PROC = child.root
            atech_clock.time.monotonic = child.monotonic
            child.set(4242, 0, 0)
            c = atech_clock.Child(4242)
            child.t += 6
            child.set(4242, 2, 4)
            self.assertAlmostEqual(c.now(), 2.0, places=3)
        finally:
            child.close()


class LoadShare(unittest.TestCase):
    def test_cores_over_load(self):
        self.assertEqual(atech_clock.share_from_load(load=4, cores=8), 1.0)
        self.assertAlmostEqual(atech_clock.share_from_load(load=16, cores=8), 0.5)
        self.assertGreater(atech_clock.share_from_load(load=1e6, cores=1), 0)


class DeadlineUnit(unittest.TestCase):
    def test_deadline_is_own_time(self):
        saved = atech_clock.now
        own = [0.0]
        atech_clock.now = lambda: own[0]
        try:
            d = atech_clock.Deadline(0.0)        # wall budget already run
            own[0] = 0.0
            self.assertFalse(d.passed())
            own[0] = 0.1
            self.assertTrue(d.passed())
            self.assertAlmostEqual(d.left(), -0.1)
        finally:
            atech_clock.now = saved

    def test_deadline_not_passed_before_its_wall_time(self):
        d = atech_clock.Deadline(3600)
        self.assertFalse(d.passed())


class RealClock(unittest.TestCase):
    @unittest.skipUnless(os.path.isdir("/proc/self/task"), "Linux /proc")
    def test_this_process_alone_is_about_wall_time(self):
        w0, o0 = time.monotonic(), atech_clock.now()
        while time.monotonic() - w0 < 0.5:
            pass
        own = atech_clock.now() - o0
        self.assertGreater(own, 0.2)
        self.assertLessEqual(own, time.monotonic() - w0 + 0.01)


def burners(n=None, seconds=60):
    """A busy loop on every core, twice over: the computer is occupied."""
    n = n or 2 * (os.cpu_count() or 2)
    return [subprocess.Popen(["timeout", str(seconds), "sh", "-c",
                              "while :; do :; done"]) for _ in range(n)]


def stop(procs):
    for p in procs:
        p.kill()
    for p in procs:
        p.wait()


@unittest.skipIf(FC is None, "freecadcmd not found")
class ModelLimit(unittest.TestCase):
    def test_an_endless_loop_is_still_stopped(self):
        t0 = time.time()
        r = run_check("x = 0\nwhile True:\n    x += 1\n", {"ATECH_CHECK_TIMEOUT": "2"})
        self.assertFalse(r["ok"])
        self.assertTrue(r["timed_out"])
        self.assertIn("own time", r["error"])
        self.assertLess(time.time() - t0, 30)

    def test_a_sleep_is_still_stopped(self):
        t0 = time.time()
        r = run_check("import time\ntime.sleep(600)\n", {"ATECH_CHECK_TIMEOUT": "2"})
        self.assertFalse(r["ok"])
        self.assertTrue(r["timed_out"])
        self.assertLess(time.time() - t0, 40)

    @unittest.skipUnless(shutil.which("timeout") and os.path.isdir("/proc/self/task"),
                         "Linux, GNU timeout")
    def test_slow_only_because_the_computer_is_busy_is_not_stopped(self):
        # 2.5 s of one core's work against a 4 s limit, with a busy loop on
        # every core twice over: the wall clock runs well past 4 s (the
        # script gets about half a core), own time does not
        code = ("import time, FreeCAD as App, Part\n"
                "t = time.process_time()\n"
                "while time.process_time() - t < 2.5:\n"
                "    pass\n"
                "WALL = time.time()\n"
                "doc.addObject('Part::Feature', 'Block').Shape = Part.makeBox(10, 10, 10)\n")
        procs = burners()
        try:
            time.sleep(1)
            t0 = time.time()
            r = run_check(code, {"ATECH_CHECK_TIMEOUT": "4"})
            wall = time.time() - t0
        finally:
            stop(procs)
        self.assertTrue(r["ok"], r.get("error"))
        self.assertFalse(r.get("timed_out"))
        self.assertGreater(r["run_seconds"], 4.0,
                           "the burners did not slow the script past its limit "
                           "(%.1f s): the test proves nothing" % r["run_seconds"])
        self.assertLess(wall, 120)


if __name__ == "__main__":
    unittest.main()
