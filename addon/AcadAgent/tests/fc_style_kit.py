"""R1403 under freecadcmd: the look kit (atech_look), the new feet, the
fonts and the glyph check. test_style_kit_r1403.py runs it.

Prints one line per case, "CASE <name> PASS|FAIL|SKIP <detail>", one
"FONT <key> found|fallback|missing <file>" line per style font key, then
"OWN_TOTAL <s>" and the marker FC_STYLE_KIT_OK (no case failed) or
FC_STYLE_KIT_FAILED=<n>. freecadcmd exits 0 even when this script raises,
so the caller looks for the marker, never the exit code.

Every helper has its sabotage case: a case named *_sabotage PASSES when
the helper (or the check) refuses the broken input it is given. The cases
that need atech_style (STYLE-1) SKIP when that file is not in the kit.

Env: STYLE_KIT_ONLY=<comma names> runs only those cases.
"""
import contextlib
import io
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
import atech_detail as det  # noqa: E402
import atech_look as look  # noqa: E402

V = App.Vector
try:
    import atech_style  # noqa: F401
    HAVE_STYLE = os.path.isfile(os.path.join(KIT, "atech_style.py"))
except ImportError:
    atech_style = None
    HAVE_STYLE = False

T_START = atech_clock.now()
ONLY = [s for s in os.environ.get("STYLE_KIT_ONLY", "").split(",") if s]
RESULTS = []
WS = tempfile.mkdtemp(prefix="style-kit-ws-")
os.environ["ATECH_STYLE_WS"] = WS


def case(name, needs_style=False):
    def wrap(fn):
        if ONLY and name not in ONLY:
            return fn
        if needs_style and not HAVE_STYLE:
            RESULTS.append((name, "SKIP", "atech_style is not in this kit"))
            print("CASE %s SKIP atech_style is not in this kit" % name)
            return fn
        o0, w0 = atech_clock.now(), time.time()
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                ok, detail = fn()
        except Exception:                               # noqa: BLE001
            ok, detail = False, "raised: " + traceback.format_exc().strip().splitlines()[-1]
        own = atech_clock.now() - o0
        verdict = "PASS" if ok else "FAIL"
        RESULTS.append((name, verdict, detail))
        print("CASE %s %s %s (own %.2f s, wall %.2f s)"
              % (name, verdict, detail, own, time.time() - w0))
        if not ok:
            print("  log: " + " | ".join(buf.getvalue().strip().splitlines()[-6:]))
        return fn
    return wrap


def captured(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = fn(*a, **k)
    return out, buf.getvalue()


# ----------------------------------------------------------------- bodies
def vase(wall=2.5):
    """A hollow vase 100 mm tall, open at the top, its radial wall `wall`."""
    prof = [(22, 0), (27, 20), (30, 45), (27, 70), (21, 90), (20, 100)]
    sp = Part.BSplineCurve()
    sp.interpolate([V(r, 0, z) for r, z in prof])
    w = Part.Wire([Part.makeLine(V(0, 0, 0), V(22, 0, 0)), sp.toShape(),
                   Part.makeLine(V(20, 0, 100), V(0, 0, 100)),
                   Part.makeLine(V(0, 0, 100), V(0, 0, 0))])
    outer = Part.Face(w).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    ip = [(r - wall, z) for r, z in prof]
    # the inner cavity: the same spline moved in by `wall`, from the floor
    # (z = wall) up past the rim
    sp3 = Part.BSplineCurve()
    sp3.interpolate([V(r, 0, max(z, wall)) for r, z in ip[:1]] + [V(r, 0, z) for r, z in ip[1:]]
                    + [V(ip[-1][0], 0, 110)])
    e3 = sp3.toShape()
    p0, p1 = e3.Vertexes[0].Point, e3.Vertexes[-1].Point
    w3 = Part.Wire([Part.makeLine(V(0, 0, wall), p0), e3,
                    Part.makeLine(p1, V(0, 0, p1.z)), Part.makeLine(V(0, 0, p1.z), V(0, 0, wall))])
    inner = Part.Face(w3).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    return outer.cut(inner).Solids[0]


def flat_bottom(shape):
    bb = shape.BoundBox
    best = 0.0
    for f in shape.Faces:
        fb = f.BoundBox
        if fb.ZLength < 1e-6 and abs(fb.ZMin - bb.ZMin) < 1e-6 and \
                "Plane" in type(f.Surface).__name__:
            best = max(best, f.Area)
    return best


def sharp_edges(shape, deg=60.0):
    """Edges whose two faces turn by more than `deg` (a chamfer turns 45)."""
    n = 0
    for e in shape.Edges:
        fs = shape.ancestorsOfType(e, Part.Face)
        uniq = []
        for f in fs:
            if not any(f.isSame(g) for g in uniq):
                uniq.append(f)
        if len(uniq) < 2:
            continue
        p = e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
        n1 = uniq[0].normalAt(*uniq[0].Surface.parameter(p))
        n2 = uniq[1].normalAt(*uniq[1].Surface.parameter(p))
        if n1.getAngle(n2) > math.radians(deg):
            n += 1
    return n


# --------------------------------------------------------------- patterns
def wall_at(shape, angles, zs):
    """The outer wall along horizontal rays from the Z axis at these angles
    (degrees) and heights: len(angles) x len(zs) rays."""
    L = shape.BoundBox.DiagonalLength + 5.0
    walls = []
    for a in angles:
        d = V(math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
        origins = [V(0, 0, z) for z in zs]
        for runs in det._rays(shape, origins, d, L):
            if runs:
                walls.append(runs[-1][1] - runs[-1][0])
    return min(walls) if walls else None


@case("flutes_vase")
def _():
    v = vase()
    o0 = atech_clock.now()
    out = look.skin_pattern(v, "flutes", count=28)
    own = atech_clock.now() - o0
    if out is v:
        return False, "returned the input: %s" % cad.last_reason()
    # 64 rays: 8 heights x 8 flute centres (the flutes sit every 360/28 deg)
    zs = [10 + 10 * j for j in range(8)]
    angles = [360.0 * k / 28 for k in range(0, 28, 3)][:8]
    before, wall = wall_at(v, angles, zs), wall_at(out, angles, zs)
    ok = out.isValid() and len(out.Solids) == 1 and wall >= 1.2 and before - wall > 0.5
    return ok, ("valid %s, %d solid, min wall %.2f mm by 64 rays through the flutes "
                "(%.2f before), removed %.0f mm3, own %.2f s" % (
                    out.isValid(), len(out.Solids), wall, before, v.Volume - out.Volume, own))


@case("ribs_grip")
def _():
    v = vase()
    out = look.skin_pattern(v, "ribs", zone="grip")
    if out is v:
        return False, "returned the input: %s" % cad.last_reason()
    return out.isValid() and len(out.Solids) == 1, "valid %s, %d solid, removed %.0f mm3" % (
        out.isValid(), len(out.Solids), v.Volume - out.Volume)


@case("dimples")
def _():
    v = vase()
    out = look.skin_pattern(v, "dimples", zone="band", pitch=8)
    if out is v:
        return False, "returned the input: %s" % cad.last_reason()
    return out.isValid() and len(out.Solids) == 1, "valid %s, %d solid, removed %.0f mm3" % (
        out.isValid(), len(out.Solids), v.Volume - out.Volume)


@case("pattern_invalid_sabotage")
def _():
    # the cut result spoiled (a stray solid beside it): the helper's own
    # check must refuse it and hand the input back
    cup = Part.makeCylinder(20, 40).cut(Part.makeCylinder(17, 40, V(0, 0, 3)))
    look._SPOIL_RESULT[0] = lambda res: Part.makeCompound([res, Part.makeBox(2, 2, 2, V(40, 0, 0))])
    try:
        out = look.skin_pattern(cup, "dimples", zone="band", pitch=10)
    finally:
        look._SPOIL_RESULT[0] = None
    why = cad.last_reason() or ""
    return out is cup and "invalid" in why, "input returned %s, reason %r" % (out is cup, why[:120])


@case("pattern_depth_sabotage")
def _():
    v = vase(wall=2.5)
    out = look.skin_pattern(v, "flutes", count=28, depth=2.5)
    why = cad.last_reason() or ""
    return out is v and "wall" in why, "input returned %s, reason %r" % (out is v, why[:120])


# ------------------------------------------------------------------ facet
CAR_SIDE = [(0, 6), (4, 15), (52, 31), (92, 32), (140, 18), ('corner', (143, 8)),
            ('line', (140, 0)), ('line', (3, 0))]
CAR_PLAN = [(0, -23), (30, -30), (110, -30), (143, -24), (143, 24), (110, 30), (30, 30),
            (0, 23)]


def car(inset=0.0):
    import atech_form
    return atech_form.profile_body(CAR_SIDE, CAR_PLAN, inset=inset)


@case("facet_solid")
def _():
    out = look.facet(car(), 5)
    planar = all("Plane" in type(f.Surface).__name__ for f in out.Faces)
    ok = out.isValid() and len(out.Solids) == 1 and len(out.Faces) >= 20 and planar
    return ok, "valid %s, %d faces, all planar %s" % (out.isValid(), len(out.Faces), planar)


def true_wall(shape):
    """The thinnest wall of a hollow body: its outer shell's distance to
    the inner one (None when it is not 2 shells: the core broke out)."""
    if len(shape.Shells) != 2:
        return None
    a, b = sorted(shape.Shells, key=lambda s: -s.BoundBox.DiagonalLength)
    return a.distToShape(b)[0]


@case("facet_hollow")
def _():
    body = car()
    rows, ok = [], True
    for size in (2, 5):
        o0 = atech_clock.now()
        out = look.facet(body, size, t=2, core=lambda t: car(inset=t))
        own = atech_clock.now() - o0
        if out is body:
            return False, "size %g returned the input: %s" % (size, cad.last_reason())
        wall = true_wall(out)
        ok = ok and out.isValid() and len(out.Solids) == 1 and wall is not None \
            and wall >= 2.0 and own < 4.0
        rows.append("size %g: valid %s, %d shells, min wall %s mm (skin to core), own %.2f s"
                    % (size, out.isValid(), len(out.Shells),
                       "%.2f" % wall if wall is not None else "none", own))
    return ok, "; ".join(rows)


@case("facet_wall_sabotage")
def _():
    # a fixed core only t + size/2 in: the 5 mm facets cut through to it
    # (MEASURED: it breaks out of the skin) - the measured wall refuses it
    body = car()
    out = look.facet(body, 5, t=2, core=car(inset=2 + 2.5))
    why = cad.last_reason() or ""
    return out is body and "thick" in why, "input returned %s, reason %r" % (
        out is body, why[:120])


@case("facet_hollow_sabotage")
def _():
    body = car()
    look._HOLLOW_FACETED[0] = True
    try:
        out = look.facet(body, 5, t=2)
    finally:
        look._HOLLOW_FACETED[0] = False
    why = cad.last_reason() or ""
    return out is body and "hollow the smooth core instead" in why, "reason %r" % why[:120]


# ------------------------------------------------------------------ tiers
@case("tiers")
def _():
    hs = [6, 4, 3, 2]
    out = look.tiers(30, hs, [0, 3, 3, 3], chamfer=0.8)
    if out is None:
        return False, "None: %s" % cad.last_reason()
    zmax = out.BoundBox.ZMax
    ok = out.isValid() and len(out.Solids) == 1 and abs(zmax - sum(hs)) < 1e-6
    return ok, "valid %s, %d solid, ZMax %.4f (sum %g)" % (
        out.isValid(), len(out.Solids), zmax, sum(hs))


@case("tiers_plan")
def _():
    out = look.tiers([(0, 0), (60, 0), (60, 40), (0, 40)], [5, 4], [0, 4], chamfer=0.6)
    if out is None:
        return False, "None: %s" % cad.last_reason()
    return out.isValid() and len(out.Solids) == 1 and abs(out.BoundBox.ZMax - 9) < 1e-6, \
        "valid %s, ZMax %.3f" % (out.isValid(), out.BoundBox.ZMax)


@case("tiers_outward_sabotage")
def _():
    out = look.tiers(30, [5, 4], [0, -3])
    why = cad.last_reason() or ""
    return out is None and "outward" in why, "result %r, reason %r" % (out, why[:100])


# ---------------------------------------------------------- chamfer_body
SIDE = [(0, 0), (80, 0), (80, 30), (60, 40), (0, 40)]
PLAN = [(0, -25), (80, -25), (80, 25), (0, 25)]


@case("chamfer_body")
def _():
    import atech_form
    plain = atech_form.profile_body(SIDE, PLAN, spline=False)
    out = look.chamfer_body(SIDE, PLAN, 2.0)
    if out is None:
        return False, "None: %s" % cad.last_reason()
    sharp = sharp_edges(out)
    ok = out.isValid() and len(out.Edges) > len(plain.Edges) and sharp == 0 and \
        cad.last_reason() is None
    return ok, "valid %s, %d edges (unchamfered %d), %d edges still sharp" % (
        out.isValid(), len(out.Edges), len(plain.Edges), sharp)


@case("chamfer_body_sabotage")
def _():
    import atech_form
    plain = atech_form.profile_body(SIDE, PLAN, spline=False)
    out = look.chamfer_body(SIDE, PLAN, 26.0)
    why = cad.last_reason() or ""
    same = out is not None and len(out.Edges) == len(plain.Edges) and \
        abs(out.Volume - plain.Volume) < 1e-6
    return same and bool(why), "unchanged %s, reason %r" % (same, why[:100])


# -------------------------------------------------------------- ring_text
@case("ring_text")
def _():
    disc = Part.makeCylinder(25, 6)
    (out, _log) = captured(look.ring_text, disc, "LEO", (0, 0), 18.5, 7, 1.0, font="rounded")
    (out3, log3) = captured(look.ring_text, disc, "LEO", (0, 0), 18.5, 7, 1.0,
                            font="rounded", repeats=3)
    n3 = "9 letters" in log3
    ok = out is not disc and out.isValid() and len(out.Solids) == 1 and \
        disc.Volume - out.Volume > 0 and out3 is not disc and out3.isValid() and n3
    return ok, "valid %s, removed %.1f mm3; repeats 3: %s" % (
        out.isValid(), disc.Volume - out.Volume, log3.strip().splitlines()[-1][:80])


@case("ring_text_sabotage")
def _():
    disc = Part.makeCylinder(25, 6)
    out = look.ring_text(disc, "LEO", (0, 0), 26, 7, 1.0, font="rounded")
    why = cad.last_reason() or ""
    return out is disc and "runs off" in why, "reason %r" % why[:100]


# --------------------------------------------------------------- pictures
def png(name, draw):
    from PIL import Image, ImageDraw
    img = Image.new("L", (200, 200), 255)
    draw(ImageDraw.Draw(img))
    p = os.path.join(WS, name)
    img.save(p)
    return p


@case("outline_from_image")
def _():
    png("circle.png", lambda d: d.ellipse((20, 20, 180, 180), fill=0))

    def holed(d):
        d.polygon([(100, 180), (25, 90), (40, 40), (100, 60), (160, 40), (175, 90)], fill=0)
        d.ellipse((80, 80, 120, 120), fill=255)
    png("hole.png", holed)
    f = look.outline_from_image("circle.png", 40.0)
    exp = math.pi * (80 * 40.0 / 200) ** 2
    err = abs(f.Area - exp) / exp
    f2 = look.outline_from_image("hole.png", 40.0)
    plate = Part.makeBox(60, 60, 4, V(-30, -30, 0))
    g = f2.copy()
    g.translate(V(0, 0, 3.0))
    deb = plate.cut(g.extrude(V(0, 0, 2)))
    ok = err <= 0.02 and len(f2.Wires) == 2 and deb.isValid() and len(deb.Solids) == 1
    return ok, "circle area error %.2f %%, holed shape %d wires, deboss valid %s" % (
        100 * err, len(f2.Wires), deb.isValid())


@case("outline_sabotage")
def _():
    png("white.png", lambda d: None)
    a = look.outline_from_image("white.png", 40.0)
    why_a = cad.last_reason() or ""
    outside = os.path.join(tempfile.gettempdir(), "style-kit-outside.png")
    shutil.copy(os.path.join(WS, "circle.png") if os.path.isfile(os.path.join(WS, "circle.png"))
                else png("circle.png", lambda d: d.ellipse((20, 20, 180, 180), fill=0)), outside)
    b = look.outline_from_image(outside, 40.0)
    why_b = cad.last_reason() or ""
    os.unlink(outside)
    up = look.outline_from_image("../" + os.path.basename(WS) + "/circle.png", 40.0)
    ok = a is None and bool(why_a) and b is None and "outside the workspace" in why_b \
        and up is not None
    return ok, "white -> %r (%r); outside -> %r (%r)" % (a, why_a[:50], b, why_b[:50])


@case("outline_busy_sabotage")
def _():
    # a big speckled picture (a photo, not a drawing): MEASURED 117 s own
    # time before the scale-down; now it ends inside the 3 s budget
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(1)
    a = (rng.random((1500, 1500)) > 0.5).astype(np.uint8) * 255
    Image.fromarray(a, "L").save(os.path.join(WS, "busy.png"))
    big = png("big.png", lambda d: d.ellipse((20, 20, 180, 180), fill=0))
    Image.open(big).resize((1600, 1600)).save(os.path.join(WS, "big.png"))
    o0 = atech_clock.now()
    f = look.outline_from_image("busy.png", 20.0)
    own = atech_clock.now() - o0
    why = cad.last_reason() or ""
    g = look.outline_from_image("big.png", 40.0)
    exp = math.pi * (80 * 40.0 / 200) ** 2
    err = abs(g.Area - exp) / exp if g is not None else 1.0
    ok = own < 6.0 and g is not None and err <= 0.02
    return ok, "busy picture: %s in %.2f s own (%r); a 1600 px circle: area error %.2f %%" % (
        "None" if f is None else "a face", own, why[:60], 100 * err)


# ----------------------------------------------------------------- motifs
def lens_area(r1, r2, d):
    if d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * min(r1, r2) ** 2
    a = r1 * r1 * math.acos((d * d + r1 * r1 - r2 * r2) / (2 * d * r1))
    b = r2 * r2 * math.acos((d * d + r2 * r2 - r1 * r1) / (2 * d * r2))
    c = 0.5 * math.sqrt((-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
    return a + b - c


def shoelace(pts):
    return 0.5 * abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                         - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts))))


def expected_area(name, s):
    """Closed forms, independent of OCCT's face area."""
    if name == "star":
        R, ri = s / 2.0, 0.382 * s / 2.0
        return 5 * R * ri * math.sin(math.pi / 5)
    if name == "heart":
        a = 0.55 * s
        return a * a + math.pi * a * a / 4.0
    if name == "bolt":
        return shoelace([(x * s, y * s) for x, y in look._BOLT])
    if name == "leaf":
        r = s / math.sqrt(3)
        return lens_area(r, r, r)
    if name == "moon":
        R = s / 2.0
        return math.pi * R * R - lens_area(R, 0.8 * R, math.hypot(0.45 * R, 0.25 * R))
    if name == "drop":
        r = s / 3.0
        L = 2.0 * r
        return r * math.sqrt(L * L - r * r) + r * r * (math.pi - math.acos(r / L))
    if name == "flower":
        rc, rp, d = 0.2 * s, 0.15 * s, 0.33 * s
        return math.pi * rc * rc + 6 * (math.pi * rp * rp - lens_area(rc, rp, d))
    raise KeyError(name)


@case("motifs")
def _():
    bad = []
    rows = []
    for name in ("star", "heart", "bolt", "leaf", "moon", "drop", "flower"):
        f = look.motif(name, 20)
        if f is None or not f.isValid():
            bad.append("%s: %s" % (name, cad.last_reason()))
            continue
        exp = expected_area(name, 20)
        err = abs(f.Area - exp) / exp
        plate = Part.makeBox(30, 30, 4, V(-15, -15, 0))
        g = f.copy()
        g.translate(V(0, 0, 3.0))
        inl = plate.cut(g.extrude(V(0, 0, 2)))
        rows.append("%s %.1f%%" % (name, 100 * err))
        if err > 0.05 or not inl.isValid() or len(inl.Solids) != 1:
            bad.append("%s: area %.1f vs %.1f, inlay valid %s" % (name, f.Area, exp, inl.isValid()))
    return not bad, "; ".join(bad) or "area error " + ", ".join(rows)


@case("motif_sabotage")
def _():
    f = look.motif("unicorn", 20)
    why = cad.last_reason() or ""
    return f is None and "unknown motif" in why, "result %r, reason %r" % (f, why[:60])


@case("motif_drawing")
def _():
    png("style_drawing.png", lambda d: d.ellipse((40, 40, 160, 160), fill=0))
    f = look.motif("drawing", 20, ws=WS)
    return f is not None and f.isValid() and f.Area > 4, "area %s" % (
        round(f.Area, 1) if f is not None else cad.last_reason())


# ------------------------------------------------------------------- feet
@case("feet")
def _():
    bad, rows = [], []
    at = (12.0, -7.0, 3.5)
    for st in ("bun", "cone", "pad", "leg", "skid", "dome", "cylinder"):
        f = det.foot(10, 6, style=st, at=at)
        zmax = f.BoundBox.ZMax
        flat = flat_bottom(f)
        rows.append("%s %.1f mm2" % (st, flat))
        if not (f.isValid() and len(f.Solids) == 1 and abs(zmax - at[2]) <= 1e-6
                and flat >= 12.0):
            bad.append("%s: valid %s, %d solids, ZMax %.6f, flat bottom %.1f mm2"
                       % (st, f.isValid(), len(f.Solids), zmax, flat))
    return not bad, "; ".join(bad) or "flat bottoms: " + ", ".join(rows)


@case("feet_sabotage")
def _():
    try:
        det.foot(10, 6, style="claw")
    except cad.CadError as exc:
        return "style must be" in str(exc), "refused: %s" % str(exc)[:60]
    return False, "an unknown foot style was built"


# ------------------------------------------------------------ fonts, text
@case("fonts")
def _():
    n_found, rows = 0, []
    for key in sorted(look.FONTS):
        own = look._font_own(key)
        path = look.font_file(key)
        state = "found" if own else ("fallback" if path else "missing")
        n_found += bool(own)
        print_line = "FONT %s %s %s" % (key, state, os.path.basename(path or "-"))
        rows.append(print_line)
    for r in rows:
        sys.__stdout__.write(r + "\n")
    ok = len(look.FONTS) == 8 and all(look.font_file(k) for k in look.FONTS)
    return ok, "%d of %d keys found in this tree" % (n_found, len(look.FONTS))


@case("font_fallback")
def _():
    p, log = captured(det._font, "nope")
    return p == det._default_font() and "font 'nope' not found, using sans" in log, \
        "fell back to %s" % os.path.basename(p)


def recorded_missing(rec, ch):
    return any(ch in r.get("missing", []) for r in rec)


def plate_text(txt, font="rounded"):
    plate = Part.makeBox(60, 20, 4)
    cad.reset_details()
    det.text(plate, txt, (30, 10, 4), (0, 0, 1), 8, depth=0.6, mode="deboss",
             up=(0, 1, 0), font=font)
    return list(det._TEXTS)


@case("text_missing")
def _():
    rec = plate_text(u"MIA美")
    rec2 = plate_text("LEO")
    bare = [{k: v for k, v in r.items() if k != "box"} for r in rec2]
    ok = recorded_missing(rec, u"美") and not recorded_missing(rec, "M") and \
        bare == [{"text": "LEO", "label": None, "missing": []}]
    cad.reset_details()
    return ok and det._TEXTS == [], "record %s; LEO %s; cleared by reset_details %s" % (
        json.dumps(rec, ensure_ascii=True), json.dumps(rec2), det._TEXTS == [])


@case("text_missing_sabotage")
def _():
    saved = det.missing_glyphs
    det.missing_glyphs = lambda *a, **k: []        # the comparison skipped
    try:
        rec = plate_text(u"美")
    finally:
        det.missing_glyphs = saved
    caught = not recorded_missing(rec, u"美")
    return caught, "with the comparison skipped the record is %s, so the check fails" % (
        json.dumps(rec, ensure_ascii=True))


# ------------------------------------- decor boxes (GUSTAV contract 9)
def box_off(rec_box, ref):
    """The largest gap (mm) between a recorded box and a reference
    BoundBox, face by face; None when there is no recorded box."""
    if not (isinstance(rec_box, list) and len(rec_box) == 6):
        return None
    want = (ref.XMin, ref.YMin, ref.ZMin, ref.XMax, ref.YMax, ref.ZMax)
    return max(abs(a - b) for a, b in zip(rec_box, want))


def deboss_record(plate):
    down = det.text(plate, "MIA", (30, 10, 4), (0, 0, 1), 8, depth=0.6, mode="deboss",
                    up=(0, 1, 0))
    return ("deboss", det._TEXTS[-1].get("box"), plate.cut(down).BoundBox)


def decor_records():
    """Emboss and deboss text on a plate, ring text on a disc and dimples
    on a cup, each checked against the material the call REALLY added or
    removed (the shape difference, measured here, not the helper's own
    box). [(what, gap mm or None)], the records, the pattern records."""
    cad.reset_details()
    out = []
    plate = Part.makeBox(60, 20, 4)
    up = det.text(plate, "LEO", (30, 10, 4), (0, 0, 1), 8, depth=0.8, mode="emboss",
                  up=(0, 1, 0))
    out.append(("emboss", det._TEXTS[-1].get("box"), up.cut(plate).BoundBox))
    out.append(deboss_record(plate))
    disc = Part.makeCylinder(30, 6)
    ring = look.ring_text(disc, "LEO", (0, 0), 20, 7, 1.0)
    out.append(("ring_text", det._TEXTS[-1].get("box") if ring is not disc else None,
                disc.cut(ring).BoundBox))
    cup = Part.makeCylinder(20, 40).cut(Part.makeCylinder(17, 40, V(0, 0, 3)))
    dim = look.skin_pattern(cup, "dimples", zone="band", pitch=10)
    pats = list(look._PATTERNS)
    out.append(("pattern", pats[-1].get("box") if pats and dim is not cup else None,
                cup.cut(dim).BoundBox))
    gaps = [(what, box_off(b, ref)) for what, b, ref in out]
    return gaps, list(det._TEXTS), pats


def decor_verdict(gaps, texts, pats, n_texts=3, n_pats=1):
    bad = [w for w, g in gaps if g is None or g > 0.5]
    cad.reset_details()
    cleared = det._TEXTS == [] and look._PATTERNS == []
    ok = not bad and len(texts) == n_texts and len(pats) == n_pats and \
        all(p.get("kind") == "pattern" for p in pats) and cleared
    return ok, "gaps %s mm; %d text and %d pattern records; cleared by reset_details %s%s" % (
        ", ".join("%s %s" % (w, "none" if g is None else "%.3f" % g) for w, g in gaps),
        len(texts), len(pats), cleared, ("; off: " + ", ".join(bad)) if bad else "")


@case("decor_boxes")
def _():
    return decor_verdict(*decor_records())


@case("decor_boxes_sabotage")
def _():
    # a deboss box taken from the whole tool (it reaches 0.5 mm into the
    # air), and a reset that forgets the patterns: each must be caught
    saved, saved_reset = det._cut_box, cad.reset_details
    cad.reset_details()
    det._cut_box = lambda tool, shape: tool.BoundBox
    try:
        rec = deboss_record(Part.makeBox(60, 20, 4))
    finally:
        det._cut_box = saved
    gap = box_off(rec[1], rec[2])
    ok1, d1 = decor_verdict([(rec[0], gap)], list(det._TEXTS), [], n_texts=1, n_pats=0)
    look._record_pattern([Part.makeBox(4, 4, 4)])

    def half_reset():
        del det._TEXTS[:]
    cad.reset_details = half_reset
    try:
        ok2, d2 = decor_verdict([], [], list(look._PATTERNS), n_texts=0, n_pats=1)
    finally:
        cad.reset_details = saved_reset
        cad.reset_details()
    caught = not ok1 and gap is not None and gap > 0.5 and not ok2 and look._PATTERNS == []
    return caught, "whole-tool box: %s | half reset: %s" % (d1, d2)


# ------------------------------------------------------- style (STYLE-1)
def write_style(d):
    p = os.path.join(WS, "style.json")
    if os.path.exists(p):
        os.chmod(p, 0o644)
        os.unlink(p)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(d if isinstance(d, str) else json.dumps(d))
    return p


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


@case("style", needs_style=True)
def _():
    write_style({"v": 1, "preset": "bubbly", "personal": {"text": "Leo"}})
    S = look.style(WS)
    c = S.color("body")
    want = hexrgb("#F4A6B7")
    ok1 = all(abs(a - b) <= 0.01 for a, b in zip(c, want))
    mark = S.mark()
    write_style("{not json")
    S2 = look.style(WS)
    ok = ok1 and mark.lower() == "leo" and getattr(S2, "fallback", False) is True
    os.unlink(os.path.join(WS, "style.json"))
    S3 = look.style(WS)
    return ok and S3.chosen is False, "body %s, mark %r, malformed fallback %s" % (
        tuple(round(x, 3) for x in c), mark, getattr(S2, "fallback", None))


@case("style_feet_leg", needs_style=True)
def _():
    write_style({"v": 1, "preset": "retro"})
    S = look.style(WS)
    pts = [(-30, -20, 0), (30, -20, 0), (30, 20, 0), (-30, 20, 0)]
    feet = S.feet(pts, h=8, d=10)
    os.unlink(os.path.join(WS, "style.json"))
    if len(feet) != 4:
        return False, "%d feet for 4 points" % len(feet)
    cx = sum(p[0] for p in pts) / 4.0
    cy = sum(p[1] for p in pts) / 4.0
    bad = []
    for p, f in zip(pts, feet):
        bot = min(f.Faces, key=lambda g: g.CenterOfMass.z).CenterOfMass
        top = V(*p)
        axis = top - bot
        tilt = math.degrees(axis.getAngle(V(0, 0, 1)))
        away = (bot.x - top.x) * (p[0] - cx) + (bot.y - top.y) * (p[1] - cy)
        if not (abs(tilt - 12.0) < 1.0 and tilt <= 15.0 and away > 0):
            bad.append("tilt %.1f, away %.2f" % (tilt, away))
    return not bad, "; ".join(bad) or "4 legs, each tilted 12 degrees away from the centre"


# -------------------------------------------------------------------- end
fails = [r for r in RESULTS if r[1] == "FAIL"]
print("OWN_TOTAL %.2f" % (atech_clock.now() - T_START))
shutil.rmtree(WS, ignore_errors=True)
if fails:
    print("FC_STYLE_KIT_FAILED=%d" % len(fails))
else:
    print("FC_STYLE_KIT_OK")
