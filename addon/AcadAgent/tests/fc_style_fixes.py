"""The style fixes of the final review, under freecadcmd (each case fails
on the code before the fix). test_style_kit_r1403.py (class StyleFixes)
runs it.

Prints "CASE <name> PASS|FAIL <detail>" per case, then the marker
FC_STYLE_FIXES_OK or FC_STYLE_FIXES_FAILED=<n>. freecadcmd exits 0 even
when this script raises, so the caller looks for the marker.

  - feet_<preset>: S.feet's treads end flat at z - h, each foot reaches
    0.5 mm up into the body (so a fuse shares volume), and
    S.feet(..., body=body) gives one valid solid standing on z - h
    (before: legs went 0.64 mm below z - h, the others only touched);
  - refused_surface / refused_edges: a pattern or an edge language S.*
    could not make is recorded in atech_style.REFUSED (./check prints it
    as a NOTE); the chamfer on an already rounded body names the fix;
  - facet_compound: cad.facet of two solids keeps both (before: one);
  - dimples_default: skin_pattern(vase, "dimples") at its defaults keeps
    to its own-time budget and to DIMPLES_MAX (before: 792 dimples, 43 s);
  - dimples_too_many: an explicit pitch that would need too many dimples
    is refused at once, with a reason that names the pitch;
  - drawing_name: the drawing the style names (personal.drawing) is the
    one traced, and the UI's file name is atech_style.DRAWING_FILE;
  - edges_verdict_*: check.py's edge measure on a rounded body with
    lettering and flutes reads "rounded" (before: "sharp"); a plain box
    under a chamfer style is not "as the style asks", a chamfered one is.
"""
import importlib.util
import json
import math
import os
import shutil
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.normpath(os.path.join(HERE, "..", "acadagent", "agent_kit"))
sys.path.insert(0, KIT)
sys.dont_write_bytecode = True

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import atech_cad as cad  # noqa: E402
import atech_clock  # noqa: E402
import atech_look as look  # noqa: E402
import atech_style  # noqa: E402

V = App.Vector
WS = tempfile.mkdtemp(prefix="style-fixes-ws-")
os.environ["ATECH_STYLE_WS"] = WS
FAILS = []
FOOT_H = 4.0


def run(name, fn):
    try:
        ok, detail = fn()
    except Exception:                                   # noqa: BLE001
        ok, detail = False, "raised: " + traceback.format_exc().strip().splitlines()[-1]
    print("CASE %s %s %s" % (name, "PASS" if ok else "FAIL", detail), flush=True)
    if not ok:
        FAILS.append(name)


def write_style(d):
    p = os.path.join(WS, "style.json")
    if os.path.lexists(p):
        os.chmod(p, 0o644)
        os.unlink(p)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(d, fh)


def style(pid, **extra):
    d = {"v": 1, "preset": pid}
    d.update(extra)
    write_style(d)
    return cad.style()


def one_solid(s):
    return s is not None and not s.isNull() and s.isValid() and len(s.Solids) == 1


# ------------------------------------------------------------------- feet
def feet_case(pid):
    def fn():
        S = style(pid)
        box = Part.makeBox(80, 60, 40, V(-40, -30, FOOT_H))
        pts = [(x, y, FOOT_H) for x in (-30, 30) for y in (-20, 20)]
        feet = S.feet(pts, h=FOOT_H, d=10)
        if len(feet) != 4 or not all(one_solid(f) for f in feet):
            return False, "%d feet, valid %s" % (len(feet), [one_solid(f) for f in feet])
        zmin = [f.BoundBox.ZMin for f in feet]
        zmax = [f.BoundBox.ZMax for f in feet]
        shared = [f.common(box).Volume for f in feet]
        tread = [max((g.Area for g in f.Faces if "Plane" in type(g.Surface).__name__
                      and g.BoundBox.ZLength < 1e-6 and abs(g.BoundBox.ZMin) < 1e-6),
                     default=0.0) for f in feet]
        fused = S.feet(pts, h=FOOT_H, d=10, body=box)
        bad = []
        if max(abs(z) for z in zmin) > 0.05:
            bad.append("treads at z %s, not 0" % ["%.2f" % z for z in zmin])
        if max(zmax) > FOOT_H + 0.55 or min(zmax) < FOOT_H + 0.3:
            bad.append("tops at z %s, not %.1f + 0.5" % (["%.2f" % z for z in zmax], FOOT_H))
        if min(shared) < 1.0:
            bad.append("shared with the body %s mm3" % ["%.1f" % v for v in shared])
        if min(tread) < 12.0:
            bad.append("flat treads %s mm2" % ["%.1f" % a for a in tread])
        if not one_solid(fused) or abs(fused.BoundBox.ZMin) > 0.05 \
                or fused.Volume <= box.Volume + 1.0:
            bad.append("fused: one solid %s, z min %.2f, volume +%.0f" % (
                one_solid(fused), fused.BoundBox.ZMin, fused.Volume - box.Volume))
        return not bad, "; ".join(bad) or "4 %s feet on z 0, 0.5 mm into the body, fused " \
            "to one solid" % atech_style.PRESETS[pid]["feet"]
    return fn


# --------------------------------------------------------------- refusals
def refused_surface():
    del atech_style.REFUSED[:]
    S = style("workshop")                    # ribs where the hand grips
    cup = Part.makeCylinder(20, 40).cut(Part.makeCylinder(18.5, 40, V(0, 0, 3)))
    out = S.surface(cup)                     # a 1.5 mm wall: depth 0.8 is refused
    rows = [r for r in atech_style.REFUSED if r[0] == "S.surface"]
    ok = out is cup and rows and "skin_pattern" in rows[0][1]
    return ok, "returned the input %s, recorded %r" % (out is cup, rows[:1])


def refused_edges():
    del atech_style.REFUSED[:]
    S = style("workshop")                    # 2 mm chamfers
    body = cad.soften(Part.makeBox(60, 40, 30), 6)
    out = S.edges(body)
    rows = [r for r in atech_style.REFUSED if r[0] == "S.edges"]
    hint = rows and "without fillet" in rows[0][1]
    del atech_style.REFUSED[:]
    S.edges(Part.makeBox(60, 40, 30))        # a plain box chamfers: nothing recorded
    clean = atech_style.REFUSED == []
    return bool(out is body and hint and clean), "recorded %r; a plain box recorded %s" % (
        rows[:1], "nothing" if clean else atech_style.REFUSED)


# ------------------------------------------------------------------ facet
def facet_compound():
    a = Part.makeSphere(30, V(0, 0, 30))
    b = Part.makeSphere(30, V(100, 0, 30))
    c = Part.makeCompound([a, b])
    out = look.facet(c, 5)
    S = style("faceted")
    out2 = S.edges(c)
    ok = len(out.Solids) == 2 and abs(out.Volume - c.Volume) < 0.15 * c.Volume and \
        len(out2.Solids) == 2 and abs(out2.Volume - c.Volume) < 0.15 * c.Volume
    return ok, "facet: %d solids, %.0f of %.0f mm3; S.edges: %d solids, %.0f mm3" % (
        len(out.Solids), out.Volume, c.Volume, len(out2.Solids), out2.Volume)


# ---------------------------------------------------------------- dimples
def vase(r, h, t):
    prof = Part.makePolygon([V(0, 0, 0), V(r, 0, 0), V(r, 0, h), V(r - t, 0, h),
                             V(r - t, 0, t), V(0, 0, t), V(0, 0, 0)])
    return Part.Face(prof).revolve(V(0, 0, 0), V(0, 0, 1), 360)


def dimples_default():
    v = vase(40, 150, 4)
    o0, w0 = atech_clock.now(), time.time()
    out = look.skin_pattern(v, "dimples")
    own = atech_clock.now() - o0
    n = look._LAST_COUNT[0]
    ok = out is not v and one_solid(out) and n is not None and n <= look.DIMPLES_MAX \
        and own <= look.BUDGET["skin_pattern"]
    return ok, "%s dimples (max %d), own %.1f s (budget %.0f), wall %.1f s, changed %s, %s" % (
        n, look.DIMPLES_MAX, own, look.BUDGET["skin_pattern"], time.time() - w0,
        out is not v, cad.last_reason())


def dimples_too_many():
    v = vase(30, 200, 4)
    o0 = atech_clock.now()
    out = look.skin_pattern(v, "dimples", pitch=2.0, depth=0.4)
    own = atech_clock.now() - o0
    why = cad.last_reason() or ""
    ok = out is v and "pitch" in why and own < 2.0
    return ok, "returned the input %s in %.2f s own, reason %r" % (out is v, own, why[:140])


# ---------------------------------------------------------------- drawing
def drawing_name():
    from PIL import Image, ImageDraw
    rows = []
    for name in ("my_drawing.png", atech_style.DRAWING_FILE):
        for f in os.listdir(WS):
            if f.endswith(".png"):
                os.unlink(os.path.join(WS, f))
        img = Image.new("L", (200, 200), 255)
        ImageDraw.Draw(img).ellipse((40, 40, 160, 160), fill=0)
        img.save(os.path.join(WS, name))
        S = style("retro", personal={"motif": "drawing", "drawing": name})
        f = S.motif(20)
        rows.append((name, f is not None and f.isValid() and f.Area > 4,
                     cad.last_reason()))
    ok = all(r[1] for r in rows) and atech_style.DRAWING_FILE == "style_drawing.png"
    return ok, "; ".join("%s traced %s (%s)" % r for r in rows)


# ---------------------------------------------------------- edge verdict
def load_check():
    spec = importlib.util.spec_from_file_location("atech_check_fixes",
                                                  os.path.join(KIT, "check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CHECK = None


def verdict(pid, shapes):
    """atech_style.facts' edge verdict for {label: shape} under preset pid
    (the decor boxes atech_detail and atech_look recorded are left out)."""
    style(pid)
    se = {k: CHECK._edge_counts(s, time.time() + 30, time.time, CHECK._decor_boxes())
          for k, s in shapes.items()}
    f = atech_style.facts({"style_edges": se}, WS)
    lines = atech_style.check_lines({"style_edges": se}, WS)
    return f["edges"], [ln for ln in lines if "edges:" in ln]


def edges_verdict_rounded():
    cad.reset_details()
    S = style("retro")
    body = S.edges(Part.makeBox(90, 60, 50))
    body = S.surface(body)                  # flutes on the band
    body = cad.text(body, "ATECH", (45, 0, 32), (0, -1, 0), 8, depth=0.6, mode="deboss",
                    up=(0, 0, 1))
    e, lines = verdict("retro", {"Body": body})
    cad.reset_details()
    return bool(e["ok"]), "%s | %s" % (lines, {k: e[k] for k in ("round", "sharp")})


def edges_verdict_chamfer():
    plain = Part.makeBox(60, 40, 30)
    e1, l1 = verdict("workshop", {"Body": plain})
    ch = cad.chamfer_safe(plain, 2.0)
    e2, l2 = verdict("workshop", {"Body": ch})
    e3, l3 = verdict("retro", {"Body": ch})
    ok = e1["ok"] is False and e2["ok"] is True and e3["ok"] is False
    return ok, "plain box %s | chamfered %s | chamfered under a rounded style %s" % (
        l1, l2, l3)


CHECK = load_check()
for pid in atech_style.PRESET_IDS:
    if atech_style.FOOT_STYLE.get(atech_style.PRESETS[pid]["feet"]):
        run("feet_" + pid, feet_case(pid))
run("refused_surface", refused_surface)
run("refused_edges", refused_edges)
run("facet_compound", facet_compound)
run("dimples_default", dimples_default)
run("dimples_too_many", dimples_too_many)
run("drawing_name", drawing_name)
run("edges_verdict_rounded", edges_verdict_rounded)
run("edges_verdict_chamfer", edges_verdict_chamfer)
shutil.rmtree(WS, ignore_errors=True)
print("FC_STYLE_FIXES_OK" if not FAILS else "FC_STYLE_FIXES_FAILED=%d %s" % (
    len(FAILS), ",".join(FAILS)), flush=True)
sys.stdout.flush()
os._exit(0)
