#!/usr/bin/env python3
"""bench_check - how long ./check takes on a set of models, stage by stage.

Each model is a chat folder (model.py, and intent.json / style.json when it
has them) or a single .py file. Every one is copied to a scratch folder, so
the original is never written, the workspace kit is laid in as the app does
(build.prepare_workspace), and the real ./check runs there: the same
sandbox, the same check.py, with the dev tree's freecadcmd
(tools/dev_tree.py).

    python3 tools/bench_check.py OUT MODEL [MODEL ...] [--label NAME]
    python3 tools/bench_check.py OUT --compare OTHER_OUT

OUT gets, per model: <name>.out (all of ./check's output), <name>.json
(ATECH_CHECK), <name>.verdict.txt (the CHECK line, then the problems,
warnings and notes, sorted, with seconds and scratch paths taken out) and
one table, bench.md / bench.json. --compare prints the times side by side
and says whether each model's verdict file is the same: an optimisation
must change the times and nothing else.

Runs are one at a time, on purpose: a second FreeCAD on the machine makes
both slower. No agent and no tokens are involved.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON = os.path.join(REPO, "addon", "AcadAgent")
#: what a model may bring along from its chat folder
CARRY = ("model.py", "intent.json", "style.json", "brief.json", "BRIEF.md",
         "project.yaml", "fit_user.json", "plan.json")
STAGES = ("run_seconds", "overlap_seconds", "joints_seconds",
          "floating_seconds", "face_open_seconds", "gears_seconds",
          "archetype_seconds", "fastening_seconds", "holders_seconds",
          "atech_check_seconds", "vehicle_seconds", "render_seconds",
          "geometry_seconds", "seconds")


def dev_tree():
    tree = os.environ.get("ATECH_APP_TREE") or os.path.join(REPO, "dist", "dev")
    fc = os.path.join(tree, "usr", "bin", "freecadcmd")
    if not os.path.isfile(fc):
        sys.exit("bench_check: no app tree at %s. Run python3 tools/dev_tree.py "
                 "first, or set ATECH_APP_TREE." % tree)
    return tree, fc


def stage(src, dst):
    """Copy the model at `src` (a folder or a .py file) into `dst`."""
    os.makedirs(dst)
    if os.path.isdir(src):
        for name in CARRY:
            p = os.path.join(src, name)
            if os.path.isfile(p) and not os.path.islink(p):
                shutil.copyfile(p, os.path.join(dst, name))
        refs = os.path.join(src, "refs")
        if os.path.isdir(refs) and not os.path.islink(refs):
            shutil.copytree(refs, os.path.join(dst, "refs"), symlinks=False)
    else:
        shutil.copyfile(src, os.path.join(dst, "model.py"))
    if not os.path.isfile(os.path.join(dst, "model.py")):
        sys.exit("bench_check: %s has no model.py" % src)


def write_check(ws, tree, fc):
    sys.path.insert(0, ADDON)
    from acadagent import build, sandbox
    os.environ.setdefault("ATECH_PROMPT_MODE", "quality")
    # the checkout's own library and readers, by their real paths: the
    # sandbox shows the child these folders and nothing else of the home
    models = os.path.join(REPO, "models")
    os.environ["ATECH_ARTIFACTS"] = models
    build.prepare_workspace(ws, reset_intent=False)
    text = sandbox.wrapper_script(
        ws, extra_path=[os.path.join(REPO, "projects"), models],
        freecadcmd=fc)
    if text is None:
        sys.exit("bench_check: no ./check could be written (no freecadcmd)")
    path = os.path.join(ws, "check")
    if os.path.lexists(path):
        os.chmod(path, 0o755)
        os.unlink(path)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, 0o755)
    return sandbox.isolation()


_SECONDS = re.compile(r"\b\d+(?:\.\d+)? ?s\b")
_NUMBER_OF = re.compile(r"\(\d+ sampled rays[^)]*\)")


def verdict_text(out, ws):
    """The lines that say what the check FOUND, in a stable form."""
    keep = []
    for ln in out.splitlines():
        if ln.startswith(("CHECK ", "PROBLEM", "WARNING", "NOTE", "FIT ",
                          "JOINT", "ERROR", "OPEN ", "ATECH ", "WIRING",
                          "ELECTRICAL", "MARGIN", "CHANNEL", "WALL")):
            ln = ln.replace(ws, "<ws>")
            ln = _NUMBER_OF.sub("(sampled)", ln)
            ln = _SECONDS.sub("<t> s", ln)
            keep.append(ln[:600])
    head = [ln for ln in keep if ln.startswith("CHECK ")]
    rest = sorted(ln for ln in keep if not ln.startswith("CHECK "))
    return "\n".join(head + rest) + "\n"


def run_one(name, src, out_dir, tree, fc, tier=None):
    base = tempfile.mkdtemp(prefix="atech-bench-")
    ws = os.path.join(base, "ws")
    try:
        stage(src, ws)
        iso = write_check(ws, tree, fc)
        argv = ["./check"] + ([tier] if tier else [])
        t0 = time.time()
        p = subprocess.run(argv, cwd=ws, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=3600)
        wall = time.time() - t0
        out = p.stdout + p.stderr
        with open(os.path.join(out_dir, name + ".out"), "w",
                  encoding="utf-8") as fh:
            fh.write(out)
        data = {}
        for ln in out.splitlines():
            if ln.startswith("ATECH_CHECK="):
                try:
                    data = json.loads(ln[len("ATECH_CHECK="):])
                except ValueError:
                    data = {}
        report = os.path.join(ws, "check_report.json")
        if not data and os.path.isfile(report):
            try:
                with open(report, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                data = {}
        with open(os.path.join(out_dir, name + ".json"), "w",
                  encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        # every line of the check: the report file when ./check printed a
        # digest (R1705), else its own output
        full = out
        text_report = os.path.join(ws, "check_report.txt")
        if os.path.isfile(text_report):
            with open(text_report, encoding="utf-8", errors="replace") as fh:
                full = fh.read()
        with open(os.path.join(out_dir, name + ".verdict.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(verdict_text(full, ws))
        last = [ln for ln in out.splitlines() if ln.startswith("CHECK ")]
        row = {"name": name, "wall_s": round(wall, 1), "exit": p.returncode,
               "isolation": iso, "stdout_bytes": len(p.stdout.encode("utf-8")),
               "check": (last[-1] if last else "(no CHECK line)")[:200],
               "parts": len(data.get("objects") or [])}
        for k in STAGES:
            v = data.get(k)
            if isinstance(v, (int, float)):
                row[k] = round(float(v), 1)
        return row
    finally:
        shutil.rmtree(base, ignore_errors=True)


def table(rows):
    cols = ["name", "parts", "wall_s", "run_seconds", "overlap_seconds",
            "joints_seconds", "archetype_seconds", "atech_check_seconds",
            "render_seconds", "stdout_bytes", "check"]
    head = ["model", "parts", "wall s", "model.py", "overlaps", "joints",
            "archetype", "ports", "pictures", "stdout bytes", "verdict"]
    lines = ["| " + " | ".join(head) + " |",
             "|" + "|".join(["---"] * len(head)) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(
            str(r.get(c, "")) if c != "check" else str(r.get(c, ""))[:60]
            for c in cols) + " |")
    return "\n".join(lines) + "\n"


def compare(out_dir, other):
    with open(os.path.join(out_dir, "bench.json"), encoding="utf-8") as fh:
        new = {r["name"]: r for r in json.load(fh)["rows"]}
    with open(os.path.join(other, "bench.json"), encoding="utf-8") as fh:
        old = {r["name"]: r for r in json.load(fh)["rows"]}
    bad = 0
    print("| model | wall s before | wall s now | verdict file |")
    print("|---|---|---|---|")
    for name in sorted(set(new) | set(old)):
        a, b = old.get(name), new.get(name)
        if not a or not b:
            print("| %s | %s | %s | only in one run |" % (
                name, a and a["wall_s"], b and b["wall_s"]))
            continue
        try:
            with open(os.path.join(other, name + ".verdict.txt"),
                      encoding="utf-8") as fh:
                va = fh.read()
            with open(os.path.join(out_dir, name + ".verdict.txt"),
                      encoding="utf-8") as fh:
                vb = fh.read()
            same = "same" if va == vb else "DIFFERENT"
        except OSError:
            same = "CANNOT DETERMINE"
        bad += same != "same"
        print("| %s | %s | %s | %s |" % (name, a["wall_s"], b["wall_s"], same))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("models", nargs="*")
    ap.add_argument("--compare", help="another OUT folder to compare with")
    ap.add_argument("--tier", help="an argument for ./check (e.g. full)")
    a = ap.parse_args(argv)
    if a.compare:
        return compare(a.out, a.compare)
    if not a.models:
        ap.error("give at least one model")
    tree, fc = dev_tree()
    os.makedirs(a.out, exist_ok=True)
    rows = []
    for src in a.models:
        name, _, path = src.rpartition("=")
        path = os.path.abspath(path)
        name = name or os.path.splitext(os.path.basename(path.rstrip("/")))[0]
        print("bench_check: %s ..." % name, flush=True)
        row = run_one(name, path, a.out, tree, fc, a.tier)
        print("  %s s  %s" % (row["wall_s"], row["check"][:100]), flush=True)
        rows.append(row)
    with open(os.path.join(a.out, "bench.json"), "w", encoding="utf-8") as fh:
        json.dump({"tree": tree, "rows": rows}, fh, indent=1)
    text = table(rows)
    with open(os.path.join(a.out, "bench.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
