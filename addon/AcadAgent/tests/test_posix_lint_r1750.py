"""R1750: nothing new may block the Windows port.

Windows is not built or tested yet (docs/WINDOWS_PORT.md), and it must
not get harder to reach while it waits. This test counts, per source file
of the addon, the calls and imports that only exist on POSIX (process
groups, fork, fcntl, pty, /bin/sh, dir_fd ...) and compares the counts
with posix_calls_baseline.json:

- a count may go DOWN (then lower it in the baseline: run this file with
  --write and commit the result);
- a count may not go up, and a file that is not in the baseline may have
  none - put what is needed behind acadagent/proc_util.py (the one place
  that knows both kinds of system) or give the code a path without it.

A use that is guarded (hasattr(os, "fchmod"), a try/except around
os.killpg) still counts: the count is of places a reader must check, not
of crashes.
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(os.path.dirname(HERE), "acadagent")
BASELINE = os.path.join(HERE, "posix_calls_baseline.json")

PATTERNS = {
    "os.killpg": r"\bos\.killpg\b",
    "os.fork": r"\bos\.fork\(",
    "os.getuid": r"\bos\.get(e)?uid\(",
    "os.fchmod": r"\bos\.fchmod\(",
    "import fcntl": r"^\s*(import|from)\s+fcntl\b",
    "import pty": r"^\s*(import|from)\s+pty\b",
    "import resource": r"^\s*(import|from)\s+resource\b",
    "import termios": r"^\s*(import|from)\s+termios\b",
    "/bin/sh": r"[\"']/bin/(ba)?sh[\"']",
    "preexec_fn": r"\bpreexec_fn\s*=",
    "dir_fd": r"\bdir_fd\s*=",
    "os.O_NOFOLLOW": r"\bos\.O_NOFOLLOW\b",
    "/proc/": r"[\"']/proc/",
    "start_new_session": r"\bstart_new_session\s*=\s*True",
}
SKIP_DIRS = ("__pycache__", "third_party")


def count():
    """{relative file: {pattern name: n}} for every file with a hit."""
    out = {}
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(d, f)
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            with open(path, encoding="utf-8", errors="replace") as fh:
                src = fh.read()
            for name, pat in PATTERNS.items():
                n = len(re.findall(pat, src, re.M))
                if n:
                    out.setdefault(rel, {})[name] = n
    return out


class PosixCalls(unittest.TestCase):
    def test_no_count_went_up(self):
        with open(BASELINE, encoding="utf-8") as fh:
            base = json.load(fh)["files"]
        now = count()
        worse = []
        for rel, hits in sorted(now.items()):
            for name, n in sorted(hits.items()):
                was = (base.get(rel) or {}).get(name, 0)
                if n > was:
                    worse.append("%s: %s %d (was %d)" % (rel, name, n, was))
        self.assertEqual(worse, [], "POSIX-only calls were added:\n  " + "\n  ".join(worse)
                         + "\nPut them behind acadagent/proc_util.py, or give the "
                           "code a path that works without them.")

    def test_the_baseline_is_not_stale(self):
        """A count that went down must be lowered in the baseline too, so
        it cannot creep back up unseen."""
        with open(BASELINE, encoding="utf-8") as fh:
            base = json.load(fh)["files"]
        now = count()
        slack = []
        for rel, hits in sorted(base.items()):
            for name, was in sorted(hits.items()):
                n = (now.get(rel) or {}).get(name, 0)
                if n < was:
                    slack.append("%s: %s %d (baseline %d)" % (rel, name, n, was))
        self.assertEqual(slack, [], "Counts went down - good. Now run\n  python3 "
                         "tests/test_posix_lint_r1750.py --write\nand commit the "
                         "baseline:\n  " + "\n  ".join(slack))

    def test_the_patterns_find_what_they_name(self):
        samples = {
            "os.killpg": "os.killpg(pid, 9)", "os.fork": "pid = os.fork()",
            "os.getuid": "os.getuid()", "os.fchmod": "os.fchmod(fd, 0o444)",
            "import fcntl": "import fcntl", "import pty": "    import pty",
            "import resource": "from resource import setrlimit",
            "import termios": "import termios", "/bin/sh": 'run(["/bin/sh", "-c", x])',
            "preexec_fn": "Popen(a, preexec_fn=f)", "dir_fd": "os.open(p, f, dir_fd=d)",
            "os.O_NOFOLLOW": "os.O_NOFOLLOW", "/proc/": 'open("/proc/self/stat")',
            "start_new_session": "Popen(a, start_new_session=True)",
        }
        self.assertEqual(sorted(samples), sorted(PATTERNS))
        for name, text in samples.items():
            self.assertTrue(re.search(PATTERNS[name], text, re.M), name)
        self.assertFalse(re.search(PATTERNS["os.fork"], "os.forkpty_like = 1", re.M))
        self.assertFalse(re.search(PATTERNS["import pty"], "import ptyprocess", re.M))


if __name__ == "__main__":
    if "--write" in sys.argv:
        with open(BASELINE, "w", encoding="utf-8") as fh:
            json.dump({"_doc": "POSIX-only calls per file of acadagent/, counted by "
                               "test_posix_lint_r1750.py. Counts may only go down.",
                       "files": count()}, fh, indent=1, sort_keys=True)
            fh.write("\n")
        print("wrote %s" % BASELINE)
    else:
        unittest.main()
