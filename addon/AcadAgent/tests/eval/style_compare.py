#!/usr/bin/env python3
"""style_compare - R1409: did the agent follow the person's style?

    style_compare.py <run_dir> [<run_dir> ...] [--out DIR] [--no-recolour]

A run dir is what run_eval.py --style-file writes
(docs/verification/eval/<tag>_<n>/), one folder per item with model.py,
intent.json, style.json (a styled item) and levels/render_level<N>.png.

For each item, model.py is checked again with the built freecadcmd and
acadagent/agent_kit/check.py, in a temp workspace holding model.py,
intent.json and the item's style.json, with the environment the agent's
./check uses (ATECH_CHECK_SCRIPT, ATECH_CHECK_PNG, ATECH_CHECK_TIMEOUT) plus
ATECH_CHECK_OUT. The result is read from result.json AND the ATECH_CHECK=
line must be on stdout (freecadcmd exits 0 even when the script raised): no
line is CANNOT DETERMINE.

Measured per item (SPEC-style j.2, j.4):
  palette     the share of the designed parts' AREA whose recorded colour is
              on the style's palette (atech_style.ON_PALETTE); PASS >= 0.8.
              An item with no style is measured against the retro palette
              (expected near 0), with no verdict.
  edges       the style's edge language: rounded styles want most outer
              edges round, crisp ones most sharp (atech_style.facts' rule)
  text        the owner's text found in the lettering record (when set)
  S.color     model.py asked the style for at least one colour role
  recolour    the free recolour, with no agent turn: model.py is checked a
              second time under atech_style.with_palette(style, 1); the mean
              colour of the model's pixels in the two review pictures must
              move by dRGB >= 0.15 (PASS), else FAIL ("the model hard-codes
              its colours")
Distinctness: the mean colour of the model's pixels in each item's level
render; every pair of styled items, and each styled item against the item
with no style, should differ by dRGB >= 0.15.

Every verdict is PASS, FAIL or CANNOT DETERMINE; nothing is asserted.
Output: a markdown report (printed, and written as style_compare.md into
--out, default the last run dir) and a contact sheet style_compare.png (3
columns, each item's level render with its label). Needs PIL for the
pictures: with a python that has none it re-runs itself with the built
python (dist/build/squashfs-root/usr/bin/python).
"""
import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.normpath(os.path.join(HERE, "..", ".."))
REPO = os.path.normpath(os.path.join(ADDON, "..", ".."))
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
CHECK = os.path.join(KIT, "check.py")
SQUASH = os.path.join(REPO, "dist", "build", "squashfs-root")
FREECADCMD = os.environ.get("FREECADCMD") or os.path.join(SQUASH, "usr", "bin", "freecadcmd")
BUILT_PYTHON = os.path.join(SQUASH, "usr", "bin", "python")
OUT_DIR = os.path.join(REPO, "docs", "verification", "eval")
MARK = "ATECH_CHECK="                       # check.py's result line (check.MARK)
CHECK_TIMEOUT_S = 180                       # quality mode's ./check timeout
PASS, FAIL, CD = "PASS", "FAIL", "CANNOT DETERMINE"
ADHERENCE_MIN = 0.8
DELTA_MIN = 0.15
#: the palette an item with no style is measured against (j.4: car_none is
#: expected near 0 against the retro palette)
REFERENCE_PRESET = "retro"
#: the review picture's 3/4 hero panel (fractions of the sheet), where the
#: model's pixels are averaged; the header bar above it is left out
HERO_BOX = (0.0, 0.12, 0.33, 0.46)
#: a pixel is the model's when it differs from the panel's corner colour by
#: more than this (0-1, the largest channel difference)
BODY_DIFF = 0.12
LEVEL_RENDERS = ("levels/render_level1.png", "render_level1.png", "render.png")

if KIT not in sys.path:
    sys.path.insert(0, KIT)
import atech_style  # noqa: E402  (pure python)


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
        return Image, ImageDraw, ImageFont
    except ImportError:
        return None


# ------------------------------------------------------------- the check
def _check_env(ws, png, out, timeout):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("ATECH_") and k not in ("PYTHONHOME", "PYTHONPATH")}
    env.update({"QT_QPA_PLATFORM": "offscreen", "LANG": "C.UTF-8",
                "ATECH_CHECK_SCRIPT": os.path.join(ws, "model.py"),
                "ATECH_CHECK_PNG": png, "ATECH_CHECK_TIMEOUT": str(timeout),
                "ATECH_CHECK_OUT": out})
    extra = [os.path.join(REPO, "projects")]
    lib = (os.environ.get("ATECH_ARTIFACTS") or "").strip()
    if not lib:
        bundled = os.path.join(SQUASH, "usr", "Mod", "AcadAgent", "data")
        dev = os.path.normpath(os.path.join(REPO, "..", "..", "atech-artifacts"))
        lib = next((p for p in (dev, bundled) if os.path.isdir(p)), "")
    if lib:
        env["ATECH_ARTIFACTS"] = lib
    env["ATECH_CHECK_PATH"] = os.pathsep.join(p for p in extra if os.path.isdir(p))
    for k in ("ATECH_PROMPT_MODE",):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def parse_mark(stdout):
    """The JSON of the last ATECH_CHECK= line on stdout, or None."""
    found = None
    for line in (stdout or "").splitlines():
        if line.startswith(MARK):
            try:
                found = json.loads(line[len(MARK):])
            except ValueError:
                found = None
    return found


def recheck(model, style=None, intent=None, keep=None, freecadcmd=None,
            timeout=CHECK_TIMEOUT_S):
    """Check `model` (a model.py path) once in a temp workspace with
    `style` (a style dict saved as style.json, or None) and `intent` (a
    path or None). Returns {"res": result dict or None, "mark": bool,
    "verdict": "PASS"/"FAIL"/None, "picture": the kept review picture or
    None, "why": reason when res is None}."""
    fc = freecadcmd or FREECADCMD
    ws = tempfile.mkdtemp(prefix="style-compare-")
    try:
        shutil.copyfile(model, os.path.join(ws, "model.py"))
        if intent and os.path.isfile(intent):
            shutil.copyfile(intent, os.path.join(ws, "intent.json"))
        if style is not None and atech_style.save(ws, style) is None:
            return {"res": None, "mark": False, "verdict": None, "picture": None,
                    "why": "the style could not be saved"}
        out = os.path.join(ws, "out")
        png = os.path.join(ws, "check.png")
        try:
            p = subprocess.run([fc, CHECK], cwd=ws, env=_check_env(ws, png, out, timeout),
                               capture_output=True, text=True, timeout=timeout + 120)
            stdout = p.stdout + "\n" + p.stderr
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"res": None, "mark": False, "verdict": None, "picture": None,
                    "why": "freecadcmd did not finish: %s" % type(exc).__name__}
        mark = parse_mark(p.stdout)
        verdict = "PASS" if "\nCHECK PASS" in "\n" + stdout else (
            "FAIL" if "CHECK FAIL" in stdout else None)
        res = None
        rpath = os.path.join(out, "result.json")
        if mark is not None and os.path.isfile(rpath):
            try:
                with open(rpath, encoding="utf-8") as fh:
                    res = json.load(fh)
            except ValueError:
                res = None
        picture = None
        for name in ("review.png", "check.png"):
            src = os.path.join(ws, name)
            if os.path.isfile(src):
                if keep:
                    os.makedirs(os.path.dirname(keep), exist_ok=True)
                    shutil.copyfile(src, keep)
                    picture = keep
                else:
                    picture = src
                break
        if res is None:
            why = "no %s line on stdout" % MARK if mark is None else "no result.json"
            return {"res": None, "mark": mark is not None, "verdict": verdict,
                    "picture": picture if keep else None, "why": why,
                    "tail": stdout[-600:]}
        return {"res": res, "mark": True, "verdict": verdict,
                "picture": picture if keep else None, "why": ""}
    finally:
        shutil.rmtree(ws, ignore_errors=True)


# ------------------------------------------------------------- measuring
def palette_share(res, style):
    """(share of the designed parts' area on `style`'s palette, on area,
    total area, by part) or None when there is no colour record."""
    pc = (res or {}).get("part_colours")
    if not isinstance(pc, list) or style is None:
        return None
    pal = {r: atech_style._hex_rgb(h) for r, h in atech_style.palette_hex(style).items()}
    on = tot = 0.0
    parts = []
    for p in pc:
        rgb = p.get("rgb") if isinstance(p, dict) else None
        if not (isinstance(rgb, (list, tuple)) and len(rgb) >= 3):
            continue
        area = float(p.get("area_mm2") or 0.0)
        best = min(atech_style.ROLES, key=lambda r: atech_style._dist(rgb, pal[r]))
        hit = atech_style._dist(rgb, pal[best]) <= atech_style.ON_PALETTE
        tot += area
        on += area if hit else 0.0
        parts.append({"label": p.get("label"), "rgb": list(rgb[:3]), "area": area,
                      "role": best if hit else None})
    if tot <= 0:
        return None
    return {"share": on / tot, "on": on, "total": tot, "parts": parts}


def edges_of(res, style):
    se = (res or {}).get("style_edges")
    if not isinstance(se, dict) or style is None:
        return None
    rnd = sum(int(v.get("round") or 0) for v in se.values() if isinstance(v, dict))
    shp = sum(int(v.get("sharp") or 0) for v in se.values() if isinstance(v, dict))
    soft = atech_style.is_soft(style)
    ok = None if rnd + shp == 0 else ((rnd if soft else shp) * 2 >= rnd + shp)
    return {"round": rnd, "sharp": shp, "soft": soft, "ok": ok}


def text_of(res, style):
    want = ((style or {}).get("personal") or {}).get("text") or ""
    if not want:
        return {"want": "", "state": "none"}
    texts = (res or {}).get("texts")
    if not isinstance(texts, list):
        return {"want": want, "state": "cannot determine"}
    for t in texts:
        if isinstance(t, dict) and want.lower() in str(t.get("text", "")).lower():
            return {"want": want, "state": "missing letters" if t.get("missing") else "found"}
    return {"want": want, "state": "not found"}


def roles_used(res):
    used = (res or {}).get("style_used")
    if not isinstance(used, list):
        return None
    return [r for r in atech_style.ROLES if r in used]


_STYLE_CALL = re.compile(r"\b(\w+)\.(color|edges|radius|surface|mark|feet|motif|transparency)\(")


def code_facts(text, style=None):
    """What model.py's code asks for, read without running it (a model that
    never built still shows whether it reads the style): {"style": the
    script calls cad.style(), "calls": {method: count} on any name but cad
    (S.color ...), "hex": the style's palette colours written into the code
    as literals (they would not follow a recolour)}."""
    text = text or ""
    calls = {}
    if "style()" in text:
        for m in _STYLE_CALL.finditer(text):
            if m.group(1) in ("cad", "App", "Part", "FreeCAD"):
                continue
            calls[m.group(2)] = calls.get(m.group(2), 0) + 1
    hexes = []
    if style is not None:
        low = text.lower()
        for role, h in atech_style.palette_hex(style).items():
            if h.lower() in low and h not in hexes:
                hexes.append(h)
    return {"style": "style()" in text, "calls": calls, "hex": hexes}


def body_mean(path, box=HERO_BOX):
    """The mean RGB (0-1) of the model's pixels in the hero panel of a
    review picture, or None (no picture, no PIL, no model pixels)."""
    pil = _pil()
    if pil is None or not path or not os.path.isfile(path):
        return None
    Image = pil[0]
    with Image.open(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        crop = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
        crop = crop.resize((max(1, crop.size[0] // 2), max(1, crop.size[1] // 2)))
        px = list(crop.getdata())
        corner = px[0]
        lim = BODY_DIFF * 255
        body = [p for p in px if max(abs(p[i] - corner[i]) for i in range(3)) > lim]
    if len(body) < 50:
        return None
    n = float(len(body))
    return [sum(p[i] for p in body) / n / 255.0 for i in range(3)]


def delta(a, b):
    if a is None or b is None:
        return None
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def verdicts(m):
    """PASS / FAIL / CANNOT DETERMINE per measure of a styled item `m`."""
    out = {}
    pal = m.get("palette")
    out["palette"] = CD if pal is None else (PASS if pal["share"] >= ADHERENCE_MIN else FAIL)
    e = m.get("edges")
    out["edges"] = CD if e is None or e["ok"] is None else (PASS if e["ok"] else FAIL)
    t = m.get("text") or {}
    out["text"] = {"none": "n/a", "found": PASS, "not found": FAIL,
                   "missing letters": FAIL}.get(t.get("state"), CD)
    used = m.get("used")
    out["S.color"] = CD if used is None else (PASS if used else FAIL)
    d = m.get("recolour_delta")
    if m.get("recolour") is False:
        out["recolour"] = "not run"
    else:
        out["recolour"] = CD if d is None else (PASS if d >= DELTA_MIN else FAIL)
    return out


# ------------------------------------------------------------- items
def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def run_record(run_dir):
    """{id: result} from <run_dir>.json (run_eval's record), or {}."""
    data = _load_json(os.path.normpath(run_dir) + ".json") or {}
    return {r.get("id"): r for r in data.get("results") or [] if isinstance(r, dict)}


def level_render(d):
    for rel in LEVEL_RENDERS:
        p = os.path.join(d, rel)
        if os.path.isfile(p):
            return p
    return None


def measure_item(run_dir, iid, record=None, recolour=True, pictures=None,
                 freecadcmd=None):
    """Every measure of one item folder. `pictures`: a folder the review
    pictures are kept in (the recolour pair)."""
    d = os.path.join(run_dir, iid)
    run = os.path.basename(os.path.normpath(run_dir))
    m = {"run": run, "id": iid, "dir": d, "render": level_render(d)}
    rec = record or {}
    for k in ("prompt", "outcome", "wall_s", "cost_usd", "levels_reached",
              "system_prompt_chars"):
        m[k] = rec.get(k)
    style_path = os.path.join(d, "style.json")
    style = None
    if os.path.isfile(style_path):
        style = atech_style.normalize(_load_json(style_path))
        if style is not None and style.get("fallback"):
            m["style_problem"] = style.get("problem")
            style = None
    m["style"] = style
    m["styled"] = style is not None
    judge = style if style is not None else atech_style.from_preset(REFERENCE_PRESET)
    m["judged_against"] = (judge.get("label") or "") + " · " + judge["palette"]["name"]
    model = os.path.join(d, "model.py")
    if not os.path.isfile(model):
        m["check"] = {"res": None, "why": "no model.py"}
        m["recolour"] = False
        return m
    intent = os.path.join(d, "intent.json")
    try:
        with open(model, encoding="utf-8") as fh:
            m["code"] = code_facts(fh.read(), judge)
    except OSError:
        m["code"] = None
    tmp = None
    if not pictures:
        pictures = tmp = tempfile.mkdtemp(prefix="style-compare-pictures-")
    try:
        return _measure(m, run, iid, model, style, judge, intent, recolour, pictures,
                        freecadcmd)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def _measure(m, run, iid, model, style, judge, intent, recolour, pictures, freecadcmd):
    keep = os.path.join(pictures, run, iid, "review_palette0.png")
    c = recheck(model, style, intent, keep=keep, freecadcmd=freecadcmd)
    m["check"] = c
    res = c["res"]
    if res is not None:
        objs = res.get("objects") or []
        m["built"] = bool(res.get("ok"))
        m["valid"] = bool(objs) and all(o.get("valid") for o in objs)
        m["verdict"] = c.get("verdict")
        m["palette"] = palette_share(res, judge)
        m["edges"] = edges_of(res, judge)
        m["text"] = text_of(res, style)
        m["used"] = roles_used(res)
    m["recolour"] = bool(recolour and style is not None)
    if m["recolour"] and (res is None or not res.get("objects")):
        # nothing was built: two error pictures of the same nothing would
        # "move" by 0.00 and read as a FAIL that was never measured
        m["recolour"] = None
    if m["recolour"]:
        other = atech_style.with_palette(style, 1)
        m["recolour_palette"] = other["palette"]["name"]
        keep2 = os.path.join(pictures, run, iid, "review_palette1.png")
        c2 = recheck(model, other, intent, keep=keep2, freecadcmd=freecadcmd)
        m["recolour_check"] = {k: c2.get(k) for k in ("mark", "verdict", "why")}
        a = body_mean(c.get("picture"))
        b = body_mean(c2.get("picture")) if c2.get("res") is not None else None
        m["recolour_means"] = [a, b]
        m["recolour_delta"] = delta(a, b)
        if c2.get("res") is not None:
            p2 = palette_share(c2["res"], other)
            m["recolour_share"] = p2["share"] if p2 else None
    m["render_mean"] = body_mean(m["render"])
    return m


def items_of(run_dir):
    return sorted(n for n in os.listdir(run_dir)
                  if os.path.isfile(os.path.join(run_dir, n, "model.py"))
                  or os.path.isfile(os.path.join(run_dir, n, "transcript.txt")))


# ------------------------------------------------------------- report
def _pct(x):
    return "-" if x is None else "%d %%" % round(100 * x)


def _f(x, nd=2):
    return "-" if x is None else ("%.*f" % (nd, x))


def _rgb(x):
    return "-" if x is None else "(%s)" % ", ".join("%.2f" % v for v in x)


def launch_car_row():
    """car_none against the newest local launch_simple_car result (the
    pre-trim prompt), or None when there is none (gitignored, so it may
    not exist)."""
    best = None
    for path in glob.glob(os.path.join(OUT_DIR, "*.json")):
        data = _load_json(path) or {}
        for r in data.get("results") or []:
            if isinstance(r, dict) and r.get("id") == "launch_simple_car":
                t = os.path.getmtime(path)
                if best is None or t > best[0]:
                    best = (t, os.path.basename(path), r)
    return best


def report(ms):
    lines = ["# Style compare (R1409)", ""]
    lines += ["Each item's model.py was checked again with the built freecadcmd and "
              "check.py, with its own style.json. Verdicts are PASS, FAIL or CANNOT "
              "DETERMINE; palette is the share of the designed parts' area on the "
              "palette (PASS >= %d %%); the free recolour is the same model.py checked "
              "under palette 2 of its style, with no agent turn (PASS when the model's "
              "mean colour moves by dRGB >= %.2f)." % (ADHERENCE_MIN * 100, DELTA_MIN), ""]
    lines += ["| run | item | outcome | built / valid / check | palette | edges | "
              "owner's text | S.color roles | free recolour |",
              "|---|---|---|---|---|---|---|---|---|"]
    for m in ms:
        c = m.get("check") or {}
        if c.get("res") is None:
            lines.append("| %s | %s | %s | %s: %s | %s | %s | %s | %s | %s |" % (
                m["run"], m["id"], m.get("outcome") or "-", CD, c.get("why") or "-",
                CD, CD, CD, CD, CD if m["styled"] else "-"))
            continue
        v = verdicts(m) if m["styled"] else {}
        pal = m.get("palette")
        pal_s = "%s of %d mm2 (%s)" % (_pct(pal["share"]), round(pal["total"]),
                                       v.get("palette", "against %s, no verdict"
                                             % m["judged_against"])) if pal else CD
        e = m.get("edges")
        e_s = CD if not e or e["ok"] is None else "%d round / %d sharp (%s)" % (
            e["round"], e["sharp"], v.get("edges", "-"))
        t = m.get("text") or {}
        t_s = "-" if t.get("state") == "none" else '"%s" %s (%s)' % (
            t.get("want"), t.get("state"), v.get("text", "-"))
        used = m.get("used")
        u_s = CD if used is None else "%s (%s)" % (", ".join(used) or "none",
                                                   v.get("S.color", "-"))
        if m["styled"] and m.get("recolour") is None:
            r_s = "%s (nothing was built)" % CD
        elif m["styled"]:
            r_s = "dRGB %s to %s (%s)" % (_f(m.get("recolour_delta")),
                                          m.get("recolour_palette") or "-",
                                          v.get("recolour"))
        else:
            r_s = "-"
        lines.append("| %s | %s | %s | %s / %s / %s | %s | %s | %s | %s | %s |" % (
            m["run"], m["id"], m.get("outcome") or "-", "yes" if m.get("built") else "no",
            "yes" if m.get("valid") else "no", m.get("verdict") or "-",
            pal_s, e_s, t_s, u_s, r_s))
    lines += ["", "## What model.py asks for (read, not run)", ""]
    lines += ["| run | item | cad.style() | style calls | palette colours written as literals |",
              "|---|---|---|---|---|"]
    for m in ms:
        c = m.get("code")
        if not c:
            continue
        calls = ", ".join("%s x%d" % kv for kv in sorted(c["calls"].items())) or "none"
        lines.append("| %s | %s | %s | %s | %s |" % (
            m["run"], m["id"], "yes" if c["style"] else "no", calls,
            ", ".join(c["hex"]) or "none"))
    lines += ["", "## Off-palette parts", ""]
    for m in ms:
        pal = m.get("palette")
        if not pal:
            lines.append("- %s / %s: CANNOT DETERMINE (the check gave no part colours)"
                         % (m["run"], m["id"]))
            continue
        off = [p for p in pal["parts"] if p["role"] is None]
        lines.append("- %s / %s (against %s): %d of %d parts off palette%s" % (
            m["run"], m["id"], m["judged_against"], len(off), len(pal["parts"]),
            (": " + ", ".join('%s %s' % (p["label"], atech_style._rgb_hex(p["rgb"]))
                              for p in off[:8]) + (", ..." if len(off) > 8 else ""))
            if off else ""))
    lines += ["", "## Distinctness (mean colour of the model in the level render; "
              "pairs with the same prompt)", ""]
    lines += ["| run / item | mean RGB |", "|---|---|"]
    for m in ms:
        lines.append("| %s / %s | %s |" % (m["run"], m["id"], _rgb(m.get("render_mean"))))
    lines += ["", "| pair | dRGB | verdict |", "|---|---|---|"]
    for i, a in enumerate(ms):
        for b in ms[i + 1:]:
            if not (a["styled"] or b["styled"]) or a["id"] == b["id"]:
                continue
            if a.get("prompt") != b.get("prompt"):
                continue        # a car and a hook differ by what they are
            d = delta(a.get("render_mean"), b.get("render_mean"))
            lines.append("| %s/%s vs %s/%s | %s | %s |" % (
                a["run"], a["id"], b["run"], b["id"], _f(d),
                CD if d is None else (PASS if d >= DELTA_MIN else FAIL)))
    same = {}
    for m in ms:
        same.setdefault(m["id"], []).append(m)
    pairs = {k: v for k, v in same.items() if len(v) > 1}
    if pairs:
        lines += ["", "## The same item in two runs", ""]
        lines += ["| item | run | outcome | palette | edges | S.color roles | "
                  "free recolour dRGB | wall s | cost USD |", "|---|---|---|---|---|---|---|---|---|"]
        for iid, group in pairs.items():
            for m in group:
                pal, e = m.get("palette"), m.get("edges")
                lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    iid, m["run"], m.get("outcome") or "-",
                    _pct(pal["share"]) if pal else CD,
                    CD if not e or e["ok"] is None else "%d / %d" % (e["round"], e["sharp"]),
                    CD if m.get("used") is None else ", ".join(m["used"]) or "none",
                    _f(m.get("recolour_delta")), _f(m.get("wall_s"), 0),
                    _f(m.get("cost_usd"), 2)))
    lines += ["", "## Prompt size", ""]
    for m in ms:
        if not m["styled"]:
            lines.append("- %s / %s: system prompt %s characters, %s" % (
                m["run"], m["id"], m.get("system_prompt_chars") or "-",
                m.get("outcome") or "-"))
    best = launch_car_row()
    if best is None:
        lines.append("- the newest local launch_simple_car result: CANNOT DETERMINE "
                     "(there is none in docs/verification/eval/)")
    else:
        r = best[2]
        lines.append("- the newest local launch_simple_car result (%s): system prompt %s "
                     "characters, %s" % (best[1], r.get("system_prompt_chars"),
                                         r.get("outcome")))
    return "\n".join(lines) + "\n"


def contact_sheet(ms, path, cols=3, cell=600):
    """The 3/4 hero view of every item, 3 columns, each with its label: the
    level render, else the re-check's review picture (a model that never
    passed has no level render)."""
    pil = _pil()
    if pil is None:
        return None
    Image, ImageDraw, ImageFont = pil
    shots = []
    for m in ms:
        src, how = m.get("render"), ""
        if not (src and os.path.isfile(src)):
            src, how = (m.get("check") or {}).get("picture"), " re-check"
        shots.append((m, src, how))
    if not shots:
        return None
    rows = (len(shots) + cols - 1) // cols
    label_h = 34
    cell_h = int(cell * 0.62)
    sheet = Image.new("RGB", (cols * cell, rows * (cell_h + label_h)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=20)
    except TypeError:
        font = ImageFont.load_default()
    for i, (m, src, how) in enumerate(shots):
        x, y = (i % cols) * cell, (i // cols) * (cell_h + label_h)
        style = m.get("style")
        label = "%s / %s  (%s)%s" % (m["run"], m["id"],
                                     (style or {}).get("label") or "no style", how)
        draw.text((x + 8, y + 6), label, fill=(20, 20, 20), font=font)
        if src and os.path.isfile(src):
            with Image.open(src) as im:
                im = im.convert("RGB")
                w, h = im.size
                # the 3/4 hero panel (top left of the six views)
                im = im.crop((0, int(0.09 * h), int(0.334 * w), int(0.5 * h)))
                im.thumbnail((cell - 8, cell_h - 4))
                sheet.paste(im, (x + 4, y + label_h))
        else:
            draw.text((x + 8, y + label_h + 20), "no render", fill=(160, 0, 0), font=font)
    sheet.save(path)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+", help="run dirs (docs/verification/eval/<tag>_<n>)")
    ap.add_argument("--out", default=None, help="folder for style_compare.md/.png "
                    "(default: the last run dir)")
    ap.add_argument("--no-recolour", action="store_true",
                    help="skip the free recolour check")
    ap.add_argument("--only", default="", help="item ids, comma-separated")
    ap.add_argument("--quiet", action="store_true", help="do not print the report")
    args = ap.parse_args(argv)
    if _pil() is None and os.path.isfile(BUILT_PYTHON) \
            and os.path.realpath(sys.executable) != os.path.realpath(BUILT_PYTHON) \
            and not os.environ.get("STYLE_COMPARE_REEXEC"):
        env = dict(os.environ, STYLE_COMPARE_REEXEC="1")
        os.execve(BUILT_PYTHON, [BUILT_PYTHON, os.path.abspath(__file__)]
                  + list(argv if argv is not None else sys.argv[1:]), env)
    if not os.path.isfile(FREECADCMD):
        sys.exit("freecadcmd not found at %s (set FREECADCMD)" % FREECADCMD)
    out = args.out or os.path.normpath(args.runs[-1])
    os.makedirs(out, exist_ok=True)
    pictures = os.path.join(out, "style_compare_pictures")
    only = set(x for x in args.only.split(",") if x)
    ms = []
    for run in args.runs:
        rec = run_record(run)
        for iid in items_of(run):
            if only and iid not in only:
                continue
            if not args.quiet:
                print("checking %s / %s ..." % (os.path.basename(os.path.normpath(run)), iid),
                      file=sys.stderr, flush=True)
            ms.append(measure_item(run, iid, rec.get(iid), not args.no_recolour,
                                   pictures))
    md = report(ms)
    with open(os.path.join(out, "style_compare.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    slim = []
    for m in ms:
        s = {k: v for k, v in m.items() if k not in ("check", "style")}
        s["check_why"] = (m.get("check") or {}).get("why")
        s["verdicts"] = verdicts(m) if m["styled"] and (m.get("check") or {}).get(
            "res") is not None else None
        slim.append(s)
    with open(os.path.join(out, "style_compare.json"), "w", encoding="utf-8") as fh:
        json.dump(slim, fh, indent=1, default=str)
    sheet = contact_sheet(ms, os.path.join(out, "style_compare.png"))
    if args.quiet:
        return ms
    print(md)
    print("written: %s%s" % (os.path.join(out, "style_compare.md"),
                             ", " + sheet if sheet else " (no PIL: no contact sheet)"))
    return ms


if __name__ == "__main__":
    main()
