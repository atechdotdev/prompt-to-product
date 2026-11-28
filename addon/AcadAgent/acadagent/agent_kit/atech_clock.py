"""atech_clock - own time: the time a build had the processor (R1310).

A time limit exists to stop a runaway (an endless loop, a script that
sleeps, an operation that will never end). It must not measure how busy
the computer is: the same model.py, checked at load 27, ran past every
limit it had; at load 15 it passed in 130 s (docs/BUSY_COMPUTER.md). Every
limit and budget of the build and of ./check therefore reads this clock.

    now()      seconds of own time since this process started
    rate()     own time per wall second over the last reading (1 = idle)

Own time grows with the wall clock, slowed by the share of the time this
process's runnable threads waited for a processor:

- Linux: the kernel keeps, per thread, the time it ran and the time it
  waited in the run queue (/proc/self/task/*/schedstat, nanoseconds).
  Between two readings own time grows by wall x run / (run + wait),
  summed over the threads.
- nothing runnable in between (asleep, blocked, waiting for a child), and
  on systems without that record (macOS): wall x cores / load average, at
  most 1. A script that sleeps still reaches its limit (at the computer's
  pace), and a parent waiting for a forked OCCT child counts about what the
  child got.

Read at most every READ_EVERY_S; in between, now() moves on at the last
rate, so it is cheap enough for a loop. A thread that ends between two
readings drops out of the next one. Child(pid) is the same clock for
another process (the forked fillet child of atech_form._guarded).

What it does not see: two threads on one physical core (hyperthreads) both
count as running. MEASURED (24 logical cores, one spinning thread beside 48
busy loops): the loop made 51 % of its idle progress, own time said 71 %.
The budgets leave room for that (model.py: 180 s against ~40 s of work).

Plain Python, no FreeCAD; thread-safe.
"""
import glob
import os
import threading
import time

READ_EVERY_S = 0.1
PROC = "/proc"


def _schedstat(pid="self"):
    """{tid: (run ns, wait ns)} of a process's threads, or None where the
    kernel does not keep it (or the process is gone)."""
    tasks = os.path.join(PROC, str(pid), "task")
    if not os.path.isdir(tasks):
        return None
    out = {}
    for path in glob.glob(os.path.join(tasks, "*", "schedstat")):
        try:
            with open(path) as fh:
                f = fh.read().split()
            out[path.split(os.sep)[-2]] = (int(f[0]), int(f[1]))
        except (OSError, ValueError, IndexError):
            continue                    # the thread ended while we looked
    return out or None


def share_from_threads(before, after):
    """The share of the interval the process could use: run / (run + wait)
    over the threads present in both readings and the ones that started in
    between (counted from zero). None when no thread was runnable."""
    run = wait = 0
    for tid, (r1, w1) in after.items():
        r0, w0 = before.get(tid, (0, 0))
        run += max(0, r1 - r0)
        wait += max(0, w1 - w0)
    if run + wait <= 0:
        return None
    return run / float(run + wait)


def share_from_load(load=None, cores=None):
    """Where no thread record exists: cores / load average, at most 1."""
    try:
        load = os.getloadavg()[0] if load is None else load
    except (OSError, AttributeError):
        return 1.0
    cores = cores or os.cpu_count() or 1
    if load <= cores:
        return 1.0
    return max(0.05, cores / float(load))


class Clock(object):
    """Own time of one process (`pid`, default this one), from the first
    reading on. Thread-safe."""

    def __init__(self, pid="self"):
        self.pid = pid
        self._lock = threading.Lock()
        self._wall = None       # time.monotonic() of the last reading
        self._own = 0.0         # own seconds at that reading
        self._rate = 1.0        # own per wall second over the last interval
        self._threads = {}      # tid -> (run ns, wait ns) at the last reading
        self.now()

    def _read(self, t):
        if self._wall is None:
            self._wall = t
            self._threads = _schedstat(self.pid) or {}
            return
        dt = t - self._wall
        if dt <= 0:
            return
        threads = _schedstat(self.pid)
        share = None
        if threads is not None:
            share = share_from_threads(self._threads, threads)
            self._threads = threads
        if share is None:
            share = share_from_load()
        self._own += dt * share
        self._rate = share
        self._wall = t

    def now(self):
        t = time.monotonic()
        with self._lock:
            if self._wall is None or t - self._wall >= READ_EVERY_S:
                self._read(t)
                return self._own
            return self._own + (t - self._wall) * self._rate

    def rate(self):
        self.now()
        with self._lock:
            return self._rate


_SELF = Clock()


def now():
    """Seconds of own time since this module was imported."""
    return _SELF.now()


def rate():
    """Own seconds per wall second over the last reading (1.0 = the
    process had the processor whenever it wanted it)."""
    return _SELF.rate()


def Child(pid):
    """The own clock of another process, e.g. a forked child: its now()
    counts from this call."""
    return Clock(pid)


class Deadline(object):
    """`budget_s` seconds of own time from now. passed() is cheap: until the
    wall clock has run the budget, own time cannot have."""

    def __init__(self, budget_s):
        self.budget = float(budget_s)
        self.t0 = now()
        self.w0 = time.monotonic()

    def spent(self):
        return now() - self.t0

    def passed(self):
        if time.monotonic() - self.w0 < self.budget:
            return False
        return self.spent() > self.budget

    def left(self):
        return self.budget - self.spent()
