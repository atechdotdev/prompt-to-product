#!/usr/bin/env python3
"""run_tests - the addon's whole test suite, one module per process, with a
record that two runs can be compared by.

    python3 tools/run_tests.py OUT.json                  # every test_*.py
    python3 tools/run_tests.py OUT.json --only pairs,p2p # modules by word
    python3 tools/run_tests.py OUT.json --compare BASE.json

Each module of addon/AcadAgent/tests runs as `python -m unittest -v MODULE`
with the dev tree's own python (PySide6, numpy and Pillow are in it), Qt on
the offscreen platform, $ATECH_FREECADCMD set to the dev tree's freecadcmd
and $ATECH_ARTIFACTS to this checkout's models/, so the FreeCAD tests run
instead of skipping. One at a time by default: several FreeCADs at once
make the timing-sensitive tests fail for no reason of their own.

OUT.json holds, per module: tests run, the ids that failed or errored, the
skips, seconds and the exit code. --compare prints what fails now and did
not before ("new"), and what failed before and passes now. "No new
failures" means this list is empty. A module that timed out or crashed is
reported as such, never as a pass.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(REPO, "addon", "AcadAgent", "tests")
_RESULT = re.compile(r"^(\S+) \((\S+)\)(?: \[[^\]]*\])? \.\.\. (.*)$")
_TOTAL = re.compile(r"^Ran (\d+) tests? in")


def tree():
    t = os.environ.get("ATECH_APP_TREE") or os.path.join(REPO, "dist", "dev")
    py = os.path.join(t, "usr", "bin", "python")
    if not os.path.isfile(py):
        sys.exit("run_tests: no app tree at %s (python3 tools/dev_tree.py)" % t)
    return t, py


def parse(text):
    """(ran, failed ids, errored ids, skipped ids) from unittest -v output."""
    failed, errored, skipped, ran = [], [], [], None
    for ln in text.splitlines():
        m = _RESULT.match(ln)
        if m:
            name = "%s.%s" % (m.group(2), m.group(1))
            verdict = m.group(3).strip()
            if verdict.startswith("FAIL"):
                failed.append(name)
            elif verdict.startswith("ERROR"):
                errored.append(name)
            elif verdict.startswith("skipped"):
                skipped.append(name)
            continue
        m = _TOTAL.match(ln)
        if m:
            ran = int(m.group(1))
    # a verdict printed after a test's own output lands on a later line
    for ln in text.splitlines():
        m = re.match(r"^(FAIL|ERROR): (\S+) \((\S+)\)", ln)
        if m:
            name = "%s.%s" % (m.group(3), m.group(2))
            box = failed if m.group(1) == "FAIL" else errored
            if name not in box:
                box.append(name)
    return ran, sorted(set(failed)), sorted(set(errored)), sorted(set(skipped))


def run_module(py, env, module, timeout):
    t0 = time.time()
    try:
        p = subprocess.run([py, "-m", "unittest", "-v", module], cwd=TESTS,
                           env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        text, rc = p.stdout + "\n" + p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        err = exc.stderr or b""
        text = (out.decode("utf-8", "replace") if isinstance(out, bytes) else out) \
            + "\n" + (err.decode("utf-8", "replace") if isinstance(err, bytes) else err)
        rc = "timeout"
    ran, failed, errored, skipped = parse(text)
    rec = {"ran": ran, "failed": failed, "errored": errored,
           "skipped": len(skipped), "seconds": round(time.time() - t0, 1),
           "rc": rc}
    if rc not in (0, 1) or ran is None:
        rec["tail"] = text[-1500:]
    return rec


def bad(rec):
    out = set(rec.get("failed") or []) | set(rec.get("errored") or [])
    if rec.get("rc") not in (0, 1) or rec.get("ran") is None:
        out.add("(the module did not finish: %s)" % rec.get("rc"))
    return out


def compare(now_path, base_path):
    with open(now_path, encoding="utf-8") as fh:
        now = json.load(fh)["modules"]
    with open(base_path, encoding="utf-8") as fh:
        base = json.load(fh)["modules"]
    new, fixed, only_now = [], [], []
    for mod in sorted(now):
        if mod not in base:
            only_now.append(mod)
            new += ["%s: %s" % (mod, t) for t in sorted(bad(now[mod]))]
            continue
        a, b = bad(base[mod]), bad(now[mod])
        new += ["%s: %s" % (mod, t) for t in sorted(b - a)]
        fixed += ["%s: %s" % (mod, t) for t in sorted(a - b)]
    n_now = sum(len(bad(r)) for r in now.values())
    n_base = sum(len(bad(r)) for r in base.values())
    print("failing: %d before, %d now; %d modules before, %d now"
          % (n_base, n_now, len(base), len(now)))
    print("NEW failures (%d):" % len(new))
    for t in new:
        print("  " + t)
    print("fail before, pass now (%d):" % len(fixed))
    for t in fixed:
        print("  " + t)
    if only_now:
        print("modules only in this run: " + ", ".join(only_now))
    return 1 if new else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--only", default="", help="comma-separated words; a module "
                    "runs when its name holds one")
    ap.add_argument("--compare", help="a run to compare OUT with (no tests run)")
    ap.add_argument("--timeout", type=float, default=2400.0,
                    help="seconds per module")
    a = ap.parse_args(argv)
    if a.compare:
        return compare(a.out, a.compare)
    t, py = tree()
    env = dict(os.environ)
    env.update({
        "QT_QPA_PLATFORM": "offscreen",
        "ATECH_FREECADCMD": os.path.join(t, "usr", "bin", "freecadcmd"),
        "ATECH_ARTIFACTS": os.path.join(REPO, "models"),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    for k in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    words = [w for w in a.only.split(",") if w]
    mods = sorted(f[:-3] for f in os.listdir(TESTS)
                  if f.startswith("test_") and f.endswith(".py"))
    if words:
        mods = [m for m in mods if any(w in m for w in words)]
    res = {"repo": REPO, "tree": t, "modules": {}}
    try:
        res["commit"] = subprocess.run(
            ["git", "-C", REPO, "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, encoding="utf-8").stdout.strip()
    except OSError:
        pass
    t0 = time.time()
    for i, mod in enumerate(mods, 1):
        rec = run_module(py, env, mod, a.timeout)
        res["modules"][mod] = rec
        n_bad = len(bad(rec))
        print("[%d/%d] %-44s ran %-5s bad %-3d %6.1f s%s" % (
            i, len(mods), mod, rec["ran"], n_bad, rec["seconds"],
            "" if rec["rc"] in (0, 1) else "  rc=%s" % rec["rc"]), flush=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    total = sum((r["ran"] or 0) for r in res["modules"].values())
    n_bad = sum(len(bad(r)) for r in res["modules"].values())
    print("ran %d tests in %d modules, %d failing, %.0f s"
          % (total, len(mods), n_bad, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
