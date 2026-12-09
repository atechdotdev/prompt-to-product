"""atech_pairs - the slow booleans of ./check, run beside it, several at a
time, each with a time limit (R1703).

WHY
    ./check asks, for every two parts whose boxes meet, how much volume
    they share (a.common(b).Volume). MEASURED on a saved car, 32 parts,
    2026-12-09: 148 such measurements took 303 s on one core, and 242 s of
    that were ONE pair measured four times - the body shell against a tail
    light that sits in a pocket cut with its own surfaces. OCCT's boolean
    on faces that lie exactly on each other is erratic: the same pair took
    0.7 s, 14 s, 58 s and 134 s with a clip box 0.5, 2 or 5 mm larger, or
    a fuzzy tolerance of 1e-4 .. 1e-2 (tools notes in
    docs/PRODUCTION_READY_PLAN.md). No setting made it reliably fast.

    A boolean cannot be stopped from inside its own process, and a forked
    copy of a process that has used OCCT hangs in its first boolean
    (MEASURED: 74 of 74 forked children timed out). So the pairs go to
    HELPERS: fresh freecadcmd processes that load the parts from BREP files
    and print one line per pair. A pair that takes longer than
    PAIR_LIMIT_S is stopped with its helper ("slow"), and the caller judges
    it on sampled points instead and says so. Helpers are plain child
    processes with pipes: no fork, no POSIX-only call, so the same code
    runs on Windows.

    common_volumes(shapes, pairs)   the parent's side
    worker_main()                   the helper's side (this file run by
                                    freecadcmd with $ATECH_PAIRS_JOB set)

When helpers cannot be started (no freecadcmd found, a sandbox that
forbids it) nothing is measured here and the caller does what it did
before: the boolean in its own process, however long it takes.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

try:
    import queue
except ImportError:                                     # pragma: no cover
    queue = None

#: One pair's boolean may take this long (wall clock, in its helper).
PAIR_LIMIT_S = 10.0
#: Helpers at once, at most; and never more than half the machine's cores.
WORKERS_MAX = 8
#: Fewer pairs than this are measured in the caller's own process: a helper
#: costs about half a second to start.
MIN_PAIRS = 4
#: All helpers together may take this long; what is left is not measured.
TOTAL_LIMIT_S = 180.0
#: A helper that says nothing for this long after it was started is stopped
#: (it could not load FreeCAD or a part) and not started again.
START_LIMIT_S = 40.0
#: How often a helper may be started again after one of its pairs was slow.
RESTARTS_MAX = 12

MARK = "ATECH_PAIR "
JOB_ENV = "ATECH_PAIRS_JOB"
FC_ENV = "ATECH_CHECK_FC"
OFF_ENV = "ATECH_PAIRS_OFF"

OK, SLOW, ERR = "ok", "slow", "err"


def env_limit():
    """PAIR_LIMIT_S, or $ATECH_PAIR_LIMIT_S when it is a number (tests)."""
    try:
        v = float(os.environ.get("ATECH_PAIR_LIMIT_S") or 0)
    except ValueError:
        v = 0.0
    return v if v > 0 else PAIR_LIMIT_S


def freecadcmd():
    """The freecadcmd this process runs in, or None: $ATECH_CHECK_FC, the
    process's own executable when it is a FreeCAD, else bin/ under
    FreeCAD's home folder."""
    seen = []
    env = (os.environ.get(FC_ENV) or "").strip()
    if env:
        seen.append(env)
    try:
        seen.append(os.readlink("/proc/self/exe"))
    except (OSError, AttributeError):
        pass
    seen.append(sys.executable or "")
    try:
        import FreeCAD as App
        home = App.getHomePath()
        for name in ("freecadcmd", "FreeCADCmd", "FreeCADCmd.exe",
                     "freecadcmd.exe"):
            seen.append(os.path.join(home, "bin", name))
    except Exception:                                   # noqa: BLE001
        pass
    for path in seen:
        base = os.path.basename(path or "").lower()
        if base.startswith("freecadcmd") and os.path.isfile(path):
            return path
    return None


def _workers(n_pairs, workers=None):
    if workers is None:
        try:
            cores = len(os.sched_getaffinity(0))
        except (AttributeError, OSError):
            cores = os.cpu_count() or 2
        workers = max(1, min(WORKERS_MAX, cores // 2))
    return max(1, min(int(workers), (n_pairs + 1) // 2))


class _Helper(object):
    """One helper process and the pairs it still has to measure."""

    def __init__(self, wid, fc, folder, shape_files, pairs, events):
        self.wid = wid
        self.fc = fc
        self.folder = folder
        self.shape_files = shape_files
        self.pairs = list(pairs)        # [(n, ia, ib)] still to measure
        self.events = events
        self.proc = None
        self.current = None             # (n, monotonic start) or None
        self.spoke = None               # monotonic time of its last line
        self.runs = 0

    def start(self):
        self.runs += 1
        job = os.path.join(self.folder, "job_%d_%d.json" % (self.wid, self.runs))
        need = sorted({i for _n, a, b in self.pairs for i in (a, b)})
        with open(job, "w", encoding="utf-8") as fh:
            json.dump({"shapes": {str(i): self.shape_files[i] for i in need},
                       "pairs": self.pairs}, fh)
        env = dict(os.environ)
        env[JOB_ENV] = job
        env.pop("ATECH_CHECK_OUT", None)
        kw = {}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flags:
            kw["creationflags"] = flags
        self.current = None
        self.spoke = time.monotonic()
        self.proc = subprocess.Popen(
            [self.fc, os.path.abspath(__file__)], env=env, cwd=self.folder,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, **kw)
        t = threading.Thread(target=self._read, args=(self.proc, self.runs))
        t.daemon = True
        t.start()

    def _read(self, proc, run):
        try:
            for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith(MARK):
                    continue
                try:
                    rec = json.loads(line[len(MARK):])
                except ValueError:
                    continue
                self.events.put((self.wid, run, rec))
        except Exception:                               # noqa: BLE001
            pass
        self.events.put((self.wid, run, None))          # it ended

    def stop(self):
        p = self.proc
        if p is None:
            return
        try:
            p.kill()
        except OSError:
            pass
        try:
            p.wait(timeout=5)
        except Exception:                               # noqa: BLE001
            pass
        try:
            if p.stdout is not None:
                p.stdout.close()
        except Exception:                               # noqa: BLE001
            pass

    def drop(self, n):
        self.pairs = [p for p in self.pairs if p[0] != n]


def common_volumes(shapes, pairs, limit=None, workers=None,
                   total=TOTAL_LIMIT_S, fc=None, stats=None):
    """The volume each pair of shapes shares, measured in helper processes.

    shapes: a list of Part.Shape; pairs: [(ia, ib)] indices into it.
    Returns {pair index: (OK, mm3) | (SLOW, None) | (ERR, text)}. A pair
    that is not in the result was NOT measured (helpers could not run, or
    the total ran out): the caller measures it itself. `stats`, a dict, is
    filled with {"pairs", "ok", "slow", "err", "left", "helpers", "wall_s",
    "why"}."""
    stats = {} if stats is None else stats
    stats.update({"pairs": len(pairs), "ok": 0, "slow": 0, "err": 0,
                  "left": len(pairs), "helpers": 0, "wall_s": 0.0, "why": ""})
    out = {}
    if queue is None or os.environ.get(OFF_ENV):
        stats["why"] = "switched off"
        return out
    if len(pairs) < MIN_PAIRS:
        stats["why"] = "few pairs"
        return out
    fc = fc or freecadcmd()
    if not fc:
        stats["why"] = "no freecadcmd found for the helpers"
        return out
    limit = float(limit or env_limit())
    t0 = time.monotonic()
    folder = tempfile.mkdtemp(prefix="atech-pairs-")
    helpers = []
    try:
        files = {}
        for i in sorted({i for ab in pairs for i in ab}):
            path = os.path.join(folder, "s%d.brep" % i)
            shapes[i].exportBrep(path)
            files[i] = path
        n_w = _workers(len(pairs), workers)
        events = queue.Queue()
        todo = [(n, a, b) for n, (a, b) in enumerate(pairs)]
        for w in range(n_w):
            mine = todo[w::n_w]
            if mine:
                helpers.append(_Helper(w, fc, folder, files, mine, events))
        try:
            for h in helpers:
                h.start()
        except OSError as exc:
            stats["why"] = "helpers could not start: %s" % exc
            return out
        stats["helpers"] = len(helpers)
        alive = {h.wid: h for h in helpers}
        restarts = 0
        while alive:
            now = time.monotonic()
            if now - t0 > total:
                stats["why"] = "the helpers' total time ran out"
                break
            try:
                wid, run, rec = events.get(timeout=0.1)
            except queue.Empty:
                wid = None
            if wid is not None and wid in alive and run == alive[wid].runs:
                h = alive[wid]
                h.spoke = time.monotonic()
                if rec is None:
                    # the helper ended: done, or it died on its current pair
                    if h.current is not None:
                        n = h.current[0]
                        out[n] = (ERR, "the helper stopped while measuring it")
                        h.drop(n)
                        h.current = None
                    h.stop()
                    if h.pairs and restarts < RESTARTS_MAX:
                        restarts += 1
                        h.start()
                    else:
                        del alive[wid]
                elif len(rec) >= 2 and rec[1] == "start":
                    h.current = (rec[0], time.monotonic())
                elif len(rec) >= 3 and rec[1] in (OK, ERR):
                    out[rec[0]] = (OK, float(rec[2])) if rec[1] == OK \
                        else (ERR, str(rec[2])[:200])
                    h.drop(rec[0])
                    h.current = None
            now = time.monotonic()
            for wid, h in list(alive.items()):
                if h.current is not None and now - h.current[1] > limit:
                    n = h.current[0]
                    out[n] = (SLOW, None)
                    h.drop(n)
                    h.current = None
                    h.stop()
                    if h.pairs and restarts < RESTARTS_MAX:
                        restarts += 1
                        h.start()
                    else:
                        del alive[wid]
                elif h.current is None and now - h.spoke > START_LIMIT_S:
                    h.stop()            # it never got going: not again
                    del alive[wid]
                    stats["why"] = stats["why"] or "a helper did not start working"
    except Exception as exc:                            # noqa: BLE001
        stats["why"] = "helpers failed: %s" % (str(exc)[:160],)
    finally:
        for h in helpers:
            h.stop()
        try:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)
        except Exception:                               # noqa: BLE001
            pass
    for st, _v in out.values():
        stats[st] = stats.get(st, 0) + 1
    stats["left"] = len(pairs) - len(out)
    stats["wall_s"] = round(time.monotonic() - t0, 2)
    return out


# ------------------------------------------------------------- the helper
def worker_main():
    """Measure the pairs of $ATECH_PAIRS_JOB, one line each."""
    out = sys.__stdout__ or sys.stdout

    def say(rec):
        out.write("\n" + MARK + json.dumps(rec) + "\n")
        out.flush()
    try:
        import Part
        with open(os.environ[JOB_ENV], encoding="utf-8") as fh:
            job = json.load(fh)
        loaded = {}

        def shape(i):
            if i not in loaded:
                s = Part.Shape()
                s.read(job["shapes"][str(i)])
                loaded[i] = s
            return loaded[i]
        for n, ia, ib in job["pairs"]:
            say([n, "start"])
            try:
                v = float(shape(ia).common(shape(ib)).Volume)
                say([n, OK, v])
            except Exception as exc:                    # noqa: BLE001
                say([n, ERR, str(exc)[:200]])
    except BaseException:                               # noqa: BLE001
        pass
    finally:
        try:
            out.flush()
        except Exception:                               # noqa: BLE001
            pass
        os._exit(0)


if os.environ.get(JOB_ENV) and __name__ in ("__main__", "atech_pairs"):
    worker_main()
