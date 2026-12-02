"""atech_style (STYLE-1) and atech_look (STYLE-2) together, under freecadcmd:
the Style methods of every preset on real FreeCAD shapes.

test_style_kit_r1403.py (class StylePresets) runs it. One line per preset,
"PRESET <id> PASS|FAIL <detail>", with the time it took; one line per
extra case, "CASE <name> PASS|FAIL <detail>"; then the marker
FC_STYLE_PRESETS_OK or FC_STYLE_PRESETS_FAILED=<n>. freecadcmd exits 0 even
when this script raises, so the caller looks for the marker.

Per preset (style.json {"preset": id, "personal": {"motif": ...}}):
  - cad.style() is atech_style's Style for that preset (not atech_look's
    stand-in);
  - radius(20) is > 0 and <= 0.45 x 20;
  - edges() on a 40 x 30 x 20 box: one valid solid, material taken off
    (rounded, chamfered or faceted edges);
  - surface() on a hollow cup: one valid solid; material taken off when
    the preset has a pattern, the cup itself when it has none;
  - feet() on 4 points: one valid solid per point, each touching its
    point; a leg is tilted 12 degrees and its bottom moves OUTWARD (away
    from the centre of the points);
  - motif(12): a valid flat face with an area.
Extra cases (each must be able to fail):
  - house_unreachable: with atech_style's load_style broken, cad.style()
    is still atech_style's Style (atech_look's stand-in is not used);
  - leg_splay_sabotage: legs splayed the other way (-12 degrees) are
    caught by the same direction check.
"""
import json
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
WS = tempfile.mkdtemp(prefix="style-presets-ws-")
os.environ["ATECH_STYLE_WS"] = WS
FAILS = []
PTS = [(-30, -20, 0), (30, -20, 0), (30, 20, 0), (-30, 20, 0)]


def write_style(d):
    p = os.path.join(WS, "style.json")
    if os.path.lexists(p):
        os.chmod(p, 0o644)
        os.unlink(p)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(d, fh)


def one_solid(s):
    return s is not None and isinstance(s, Part.Shape) and not s.isNull() and s.isValid() \
        and len(s.Solids) == 1


def cup():
    return Part.makeCylinder(20, 40).cut(Part.makeCylinder(17, 40, V(0, 0, 3)))


def leg_problems(feet, splay):
    """What is wrong with the legs' tilt and direction (empty: right)."""
    cx = sum(p[0] for p in PTS) / len(PTS)
    cy = sum(p[1] for p in PTS) / len(PTS)
    bad = []
    for p, f in zip(PTS, feet):
        bot = min(f.Faces, key=lambda g: g.CenterOfMass.z).CenterOfMass
        axis = V(*p) - bot
        tilt = axis.getAngle(V(0, 0, 1)) * 180.0 / 3.141592653589793
        away = (bot.x - p[0]) * (p[0] - cx) + (bot.y - p[1]) * (p[1] - cy)
        if not (abs(tilt - splay) < 1.0 and away > 0):
            bad.append("tilt %.1f, outward %.2f" % (tilt, away))
    return bad


def preset(pid):
    p = atech_style.PRESETS[pid]
    write_style({"v": 1, "preset": pid, "personal": {"motif": p.get("motif") or "star"}})
    o0, w0 = atech_clock.now(), time.time()
    bad = []
    S = cad.style()
    if not isinstance(S, atech_style.Style) or S.preset != pid:
        return ["cad.style() gave %r" % (S,)], "", 0.0, 0.0
    r = S.radius(20)
    if not 0 < r <= 0.45 * 20 + 1e-9:
        bad.append("radius(20) %r" % r)
    box = Part.makeBox(40, 30, 20)
    e = S.edges(box)
    if not one_solid(e) or e.Volume >= box.Volume - 1.0:
        bad.append("edges: %s, volume %.0f of %.0f (%s)" % (
            one_solid(e), getattr(e, "Volume", 0), box.Volume, cad.last_reason()))
    c = cup()
    s = S.surface(c)
    if p["surface"] in ("none", None):
        if s is not c:
            bad.append("surface: no pattern, yet the cup changed")
    elif not one_solid(s) or s.Volume >= c.Volume - 1.0:
        bad.append("surface %s: %s, removed %.0f mm3 (%s)" % (
            p["surface"], one_solid(s), c.Volume - getattr(s, "Volume", c.Volume),
            cad.last_reason()))
    feet = S.feet(PTS, h=8, d=10)
    if len(feet) != len(PTS) or not all(one_solid(f) for f in feet):
        bad.append("feet: %d of %d valid solids" % (sum(one_solid(f) for f in feet), len(PTS)))
    else:
        far = [f.distToShape(Part.Vertex(V(*q)))[0] for f, q in zip(feet, PTS)]
        if max(far) > 0.05:
            bad.append("feet: %.2f mm from their point" % max(far))
        # review fix: every tread flat at z - h (a splayed leg went 0.64 mm
        # below it), every top 0.5 mm into the body (a fuse shares volume)
        lo = [f.BoundBox.ZMin - (q[2] - 8) for f, q in zip(feet, PTS)]
        hi = [f.BoundBox.ZMax - q[2] for f, q in zip(feet, PTS)]
        if max(abs(x) for x in lo) > 0.05 or max(hi) > 0.55 or min(hi) < 0.3:
            bad.append("feet: treads %s mm off z - h, tops %s mm over the point" % (
                ["%.2f" % x for x in lo], ["%.2f" % x for x in hi]))
        if p["feet"] == "leg":
            bad += leg_problems(feet, atech_style.LEG_SPLAY)
    m = S.motif(12)
    if m is None or not m.isValid() or not m.Faces or m.Area <= 1.0:
        bad.append("motif %r: %r" % (p.get("motif") or "star", m))
    info = "%s edges -%.0f mm3, %s -%.0f mm3, %d %s feet, motif %.0f mm2, r %.2f" % (
        p["edges"], box.Volume - getattr(e, "Volume", box.Volume), p["surface"],
        c.Volume - getattr(s, "Volume", c.Volume), len(feet), p["feet"],
        getattr(m, "Area", 0.0), r)
    return bad, info, atech_clock.now() - o0, time.time() - w0


def run(name, fn):
    try:
        ok, detail = fn()
    except Exception:                                   # noqa: BLE001
        ok, detail = False, "raised: " + traceback.format_exc().strip().splitlines()[-1]
    print("CASE %s %s %s" % (name, "PASS" if ok else "FAIL", detail), flush=True)
    if not ok:
        FAILS.append(name)


def house_unreachable():
    saved = atech_style.load_style

    def broken(ws=None):
        raise RuntimeError("sabotage")
    atech_style.load_style = broken
    try:
        S = look.style(WS)
    finally:
        atech_style.load_style = saved
    real = look.style(WS)
    ok = isinstance(S, atech_style.Style) and isinstance(real, atech_style.Style) \
        and not isinstance(S, look._HouseStyle)
    return ok, "broken load_style -> %s, real -> %s" % (type(S).__name__, type(real).__name__)


def leg_splay_sabotage():
    write_style({"v": 1, "preset": "retro"})
    saved = atech_style.LEG_SPLAY
    atech_style.LEG_SPLAY = -saved
    try:
        feet = cad.style().feet(PTS, h=8, d=10)
    finally:
        atech_style.LEG_SPLAY = saved
    bad = leg_problems(feet, saved)
    return len(bad) == len(PTS), "legs splayed inward: %s" % "; ".join(bad)


t_all = atech_clock.now()
for pid in atech_style.PRESETS:
    try:
        bad, info, own, wall = preset(pid)
    except Exception:                                   # noqa: BLE001
        bad, info, own, wall = ["raised: " + traceback.format_exc().strip().splitlines()[-1]], \
            "", 0, 0
    print("PRESET %s %s %s (own %.2f s, wall %.2f s)" % (
        pid, "FAIL" if bad else "PASS", "; ".join(bad + [info]), own, wall), flush=True)
    if bad:
        FAILS.append(pid)
run("house_unreachable", house_unreachable)
run("leg_splay_sabotage", leg_splay_sabotage)
print("PRESETS %d OWN_TOTAL %.2f" % (len(atech_style.PRESETS), atech_clock.now() - t_all))
shutil.rmtree(WS, ignore_errors=True)
print("FC_STYLE_PRESETS_OK" if not FAILS else "FC_STYLE_PRESETS_FAILED=%d %s" % (
    len(FAILS), ",".join(FAILS)), flush=True)
sys.stdout.flush()
os._exit(0)
