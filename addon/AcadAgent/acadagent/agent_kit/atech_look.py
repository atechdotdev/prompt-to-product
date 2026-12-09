"""atech_look - the look helpers a design style asks for (R1403).

    import atech_cad as cad          # atech_cad re-exports everything here
    S = cad.style()                  # the workspace's style.json (or the house look)
    body = cad.skin_pattern(vase, "flutes", zone="band", count=28)
    feet = cad.tiers(30, [4, 3, 2], [0, 3, 3], chamfer=0.8)

Rules, the same for every helper here:

  * each helper checks its input; a wrong type raises cad.CadError;
  * each runs under an own-time budget (atech_clock, R1320);
  * when a print-safety rule refuses the job, the budget runs out or OCCT
    fails, it does NOT raise: it returns its input (a builder returns None),
    prints one "name: ..." line and keeps the reason in cad.last_reason();
  * a pattern's edges are never softened afterwards (MEASURED: 0 of 474
    flute edges rounded, 10 s lost).

This file is not on the helper card (build.KIT_MODULES): its docstrings are
read on demand. MEASURED on FreeCAD 1.1.3 (Linux bundle) in the R1403
design step and in tests/fc_style_kit.py.
"""
import glob
import math
import os
import time

import FreeCAD as App
import Part

# Only these come from atech_cad at import time: atech_cad does
# `from atech_look import *` at its END, when they already exist.
from atech_cad import CadError, V  # noqa: F401

__all__ = [
    "style", "skin_pattern", "facet", "tiers", "chamfer_body", "ring_text",
    "outline_from_image", "motif", "FONTS", "font_file",
]

MIN_WALL = 1.2          # mm a pattern or a facet must leave everywhere
RING_EDGE = 2.0         # ring_text: the letters stay this far inside the edge
#: own-time budgets in seconds (MEASURED in the design step: a vase with 28
#: flutes 7.7 s, ribs 1.4 s, a solid facet 0.43 s, 4 tiers 0.09 s, 9 ring
#: glyphs 0.54-0.72 s, a traced picture 0.00-0.22 s)
BUDGET = {"skin_pattern": 12.0, "facet": 4.0, "tiers": 2.0, "chamfer_body": 2.0,
          "ring_text": 4.0, "outline_from_image": 3.0, "motif": 1.0}
#: skin_pattern: the most dimples one call cuts. MEASURED (review, a vase
#: r 40): 792 dimples took 43 s own time, 360 about 18 s, 91 up to 10 s on a busy
#: machine; the booleans grow with the count. A default pitch grows to fit; an
#: explicit pitch or count that needs more is refused at once.
DIMPLES_MAX = 80
#: the number of dimples the last skin_pattern call made (a test hook)
_LAST_COUNT = [None]


class _TooMany(Exception):
    """skin_pattern: the pattern asked for needs more cutters than the
    budget allows (refused before any boolean)."""

# ------------------------------------------------------------------ fonts
#: d.4: a key -> candidate paths under App.getHomePath(), first that exists.
#: atech_style.FONT_CANDIDATES is the master copy; this one is used only
#: while that module is missing (an older kit copy).
_FONT_CANDIDATES = {
    "sans": ("fonts/DejaVuSans.ttf",),
    "sans_bold": ("lib/python3*/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans-Bold.ttf",),
    "rounded": ("fonts/Ubuntu-B.ttf",),
    "light": ("fonts/Ubuntu-L.ttf", "fonts/Ubuntu-Th.ttf"),
    "condensed": ("fonts/Ubuntu-C.ttf",),
    "mono": ("fonts/SourceCodePro-Black.ttf",),
    "serif": ("lib/python3*/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSerif-Bold.ttf",),
    "technical": ("share/Mod/TechDraw/Resources/fonts/osifont-lgpl3fe.ttf",),
}
#: d.4: where a key that does not resolve falls back to
_FONT_FALLBACK = {"rounded": "sans", "light": "sans", "condensed": "sans",
                  "mono": "sans", "technical": "sans", "serif": "sans",
                  "sans_bold": "sans"}


def _style_mod():
    """atech_style (STYLE-1), or None in a kit copy without it."""
    try:
        import atech_style
    except ImportError:
        return None
    return atech_style


def _fonts():
    m = _style_mod()
    cands = getattr(m, "FONT_CANDIDATES", None) if m is not None else None
    return dict(cands) if isinstance(cands, dict) and cands else dict(_FONT_CANDIDATES)


FONTS = _fonts()


def _home():
    try:
        return App.getHomePath()
    except Exception:                                   # noqa: BLE001
        return ""


def _font_own(key, home=None):
    """The key's OWN font file under `home` (no fallback), or None."""
    home = _home() if home is None else home
    for rel in FONTS.get(key, ()):
        pat = os.path.join(home, rel)
        hits = sorted(glob.glob(pat)) if any(c in rel for c in "*?[") else [pat]
        for p in hits:
            if os.path.isfile(p) and os.access(p, os.R_OK):
                return p
    return None


def font_file(key):
    """The font file for a style font key (sans, rounded, light, condensed, mono, serif, sans_bold, technical), resolved in this FreeCAD's own tree; None when neither it nor its fallback exists.

    Resolved when the model is BUILT, never written into model.py (the
    app's folder changes on every launch). Pass the key itself to
    cad.text(..., font="rounded"); this is for the rare direct use."""
    m = _style_mod()
    fn = getattr(m, "font_file", None) if m is not None else None
    if fn is not None:
        try:
            return fn(key, _home())
        except Exception:                               # noqa: BLE001
            pass
    p = _font_own(key)
    if p is None and key in _FONT_FALLBACK:
        p = _font_own(_FONT_FALLBACK[key])
    return p


# ------------------------------------------------------------------ style
class _HouseStyle(object):
    """The house look, for a kit copy without atech_style (never used once
    STYLE-1's module is there)."""
    chosen = False
    fallback = False
    preset = None
    label = ""
    words = ()
    palette = {"body": "matte_white", "second": "graphite", "accent": "coral",
               "trim": "chrome", "lens": "smoked", "name": "House"}
    font = "sans"
    case = "upper"

    def color(self, role="body"):
        import atech_detail
        name = self.palette.get(role, role)
        try:
            return atech_detail.color(name)
        except Exception:                               # noqa: BLE001
            return atech_detail.color(self.palette["body"])

    def transparency(self, role="lens"):
        return {"lens": 50}.get(role, 0)

    def mark(self, default=""):
        return str(default or "").upper()


def style(ws=None):
    """The design style of this workspace (style.json) as a Style object; with no style.json it is the house look and S.chosen is False.

        S = cad.style()
        obj.ViewObject.ShapeColor = S.color("body")    # body, second, accent, trim, lens
        body = S.edges(body)                           # the style's edge language
        cad.text(body, S.mark(), at, n, 6, font=S.font)
    Never raises."""
    m = _style_mod()
    if m is not None and hasattr(m, "load_style"):
        try:
            return m.load_style(ws)
        except Exception:                               # noqa: BLE001
            pass
        try:
            return m.Style(None)                        # its own house look
        except Exception:                               # noqa: BLE001
            pass
    return _HouseStyle()


# ---------------------------------------------------------------- helpers
def _own_now():
    import atech_detail
    return atech_detail._own_now()


def _cad():
    import atech_cad
    return atech_cad


def _num(x, what, lo=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise CadError("%s must be a number, got %r" % (what, x))
    if v != v or (lo is not None and v < lo):
        raise CadError("%s must be >= %g, got %r" % (what, lo, x))
    return v


#: Review fix: (helper, reason) of every refusal this run, so ./check can
#: name a pattern or facet that silently did nothing (a NOTE line, never a
#: failure). check.py clears it before each run.
_REFUSED = []
_REFUSED_MAX = 50


class _Run(object):
    """One helper call: its own-time budget, its printed line, its reason."""

    def __init__(self, name):
        self.name = name
        self.t0 = time.time()
        self.own0 = _own_now()
        self.budget = BUDGET.get(name, 4.0)

    def over(self):
        return _own_now() - self.own0 > self.budget

    def own(self):
        return _own_now() - self.own0

    def refuse(self, why, give_back):
        _cad()._LAST_REASON[0] = "%s: %s" % (self.name, why)
        kept = "the input was kept unchanged" if give_back is not None else "nothing was built"
        if len(_REFUSED) < _REFUSED_MAX:
            _REFUSED.append((self.name, "%s - %s" % (why, kept)))
        print("%s: %s - %s (%.2f s)" % (self.name, why, kept, time.time() - self.t0))
        return give_back

    def done(self, shape, msg):
        _cad()._LAST_REASON[0] = None
        print("%s: %s (%.2f s)" % (self.name, msg, time.time() - self.t0))
        return shape


def _solid_ok(shape, n=1):
    return shape is not None and not shape.isNull() and shape.isValid() \
        and len(shape.Solids) == n


def _one(shape):
    return shape.Solids[0] if len(shape.Solids) == 1 else shape


def _unsplit(shape):
    try:
        out = shape.removeSplitter()
        if out.isValid() and len(out.Solids) == len(shape.Solids):
            return _one(out)
    except Exception:                                   # noqa: BLE001
        pass
    return _one(shape)


def _rays(shape, origins, d, length):
    import atech_detail
    return atech_detail._rays(shape, origins, d, length)


def _axis_of(body):
    bb = body.BoundBox
    return bb.Center.x, bb.Center.y


def _zone_z(body, zone, depth):
    """(z0, z1) the pattern covers. zone: None/"" (the whole side), band,
    grip, front, base, top, or a (z0, z1) pair in mm. The top and bottom
    skins (a rim, a floor) are left out: a vertical cutter there would
    groove the flat face."""
    bb = body.BoundBox
    lo, hi = bb.ZMin + depth + 0.6, bb.ZMax - depth - 0.6
    H = hi - lo
    if isinstance(zone, (tuple, list)) and len(zone) == 2:
        z0, z1 = _num(zone[0], "zone z0"), _num(zone[1], "zone z1")
        return max(lo, min(z0, z1)), min(hi, max(z0, z1))
    frac = {None: (0.0, 1.0), "": (0.0, 1.0), "all": (0.0, 1.0),
            "band": (0.36, 0.64), "grip": (0.2, 0.7), "front": (0.12, 0.88),
            "base": (0.0, 0.25), "top": (0.75, 1.0)}
    key = zone.strip().lower() if isinstance(zone, str) else zone
    if key not in frac:
        raise CadError("skin_pattern: zone must be '', band, grip, front, base, top "
                       "or a (z0, z1) pair, got %r" % (zone,))
    f0, f1 = frac[key]
    return lo + f0 * H, lo + f1 * H


def _zone_angles(zone):
    """(a0, a1) in radians around +Z the pattern covers: all round, or
    the front (+-60 degrees about -Y, the side the default view faces)."""
    if isinstance(zone, str) and zone.strip().lower() == "front":
        return -math.pi / 2 - math.radians(60), -math.pi / 2 + math.radians(60)
    return 0.0, 2 * math.pi


def _wall_rays(body, z0, z1, a0, a1, nz=8, na=8):
    """Thickness of the outermost wall along horizontal rays from the
    body's axis: 64 rays (8 heights x 8 angles), one boolean per angle.
    Returns (min wall, [(origin, dir, runs)])."""
    cx, cy = _axis_of(body)
    L = body.BoundBox.DiagonalLength + 5.0
    out, walls = [], []
    zs = [z0 + (z1 - z0) * (j + 0.5) / nz for j in range(nz)]
    for i in range(na):
        a = a0 + (a1 - a0) * (i + 0.5) / na
        d = V((math.cos(a), math.sin(a), 0))
        origins = [V((cx, cy, z)) for z in zs]
        for o, runs in zip(origins, _rays(body, origins, d, L)):
            out.append((o, d, runs))
            if runs:
                walls.append(runs[-1][1] - runs[-1][0])
    return (min(walls) if walls else None), out


def min_wall(shape, z0=None, z1=None, nz=8, na=8):
    """The thinnest outer wall of `shape` along nz x na horizontal rays from its axis (fc_style_kit's measure; not exported)."""
    bb = shape.BoundBox
    z0 = bb.ZMin + 0.1 * bb.ZLength if z0 is None else z0
    z1 = bb.ZMax - 0.1 * bb.ZLength if z1 is None else z1
    return _wall_rays(shape, z0, z1, 0.0, 2 * math.pi, nz, na)[0]


def _surface_points(body, z0, z1, a0, a1, rows, per_row):
    """Points on the outer surface (the far end of each horizontal ray's
    last material run) with the face normal there."""
    cx, cy = _axis_of(body)
    L = body.BoundBox.DiagonalLength + 5.0
    pts = []
    for j in range(rows):
        z = z0 + (z1 - z0) * (j + 0.5) / rows
        for i in range(per_row):
            a = a0 + (a1 - a0) * (i + 0.5 * (j % 2) + 0.5) / per_row
            d = V((math.cos(a), math.sin(a), 0))
            o = V((cx, cy, z))
            runs = _rays(body, [o], d, L)[0]
            if not runs:
                continue
            p = o + d * runs[-1][1]
            n = None
            try:
                _dist, _pairs, infos = body.distToShape(Part.Vertex(p))
                for info in infos:
                    if info[0] == "Face":
                        f = body.Faces[info[1]]
                        u, v = info[2]
                        n = f.normalAt(u, v)
                        break
            except Exception:                           # noqa: BLE001
                n = None
            if n is None or n.Length < 1e-9:
                n = d
            n.normalize()
            if n.dot(d) < 0:
                n = n * -1
            pts.append((p, n))
    return pts


def _cutters(body, kind, z0, z1, a0, a1, depth, pitch, count, rout=None):
    cx, cy = _axis_of(body)
    bb = body.BoundBox
    R = 0.5 * math.hypot(bb.XLength, bb.YLength) + 5.0
    span = a1 - a0
    full = span > 2 * math.pi - 1e-6
    if kind in ("flutes", "ribs"):
        if count is None:
            pitch = pitch or (6.0 if kind == "flutes" else 8.0)
            count = max(3, int(round(span * (R - 5.0) / pitch)))
        count = int(count)
        if count < 2 or count > 400:
            raise CadError("skin_pattern: count must be 2..400, got %r" % count)
        step = span / count
        # a flute is a narrow groove; ribs are what is left between wide ones
        half = 0.5 * step * (0.5 if kind == "flutes" else 0.62)
        tools = []
        for i in range(count):
            a = a0 + step * (i + (0.5 if not full else 0.0))
            p1 = V((cx + R * math.cos(a - half), cy + R * math.sin(a - half), z0))
            p2 = V((cx + R * math.cos(a + half), cy + R * math.sin(a + half), z0))
            c0 = V((cx, cy, z0))
            w = Part.Face(Part.makePolygon([c0, p1, p2, c0]))
            tools.append(w.extrude(V((0, 0, z1 - z0))))
        return tools
    # dimples. Review fix: around the body's real outer radius (the rays'
    # `rout`), not the bounding box's half-diagonal, and at most DIMPLES_MAX
    explicit = pitch is not None or count is not None
    pitch = pitch or 8.0
    circ = span * (rout if rout else R - 5.0)

    def layout(pt):
        r_ = max(1, int(round((z1 - z0) / pt)))
        c_ = int(count) if count is not None else max(3, int(round(circ / pt)))
        return r_, c_
    rows, count_ = layout(pitch)
    if rows * count_ > DIMPLES_MAX:
        if explicit:
            need = pitch * math.sqrt(rows * count_ / float(DIMPLES_MAX))
            raise _TooMany("pitch %g mm needs %d dimples (%d rows x %d), more than the "
                           "%d one call can cut within its %.0f s budget: use pitch >= "
                           "%.1f, a smaller count or a zone such as 'band'"
                           % (pitch, rows * count_, rows, count_, DIMPLES_MAX,
                              BUDGET["skin_pattern"], need))
        while rows * count_ > DIMPLES_MAX:
            pitch *= max(1.02, math.sqrt(rows * count_ / float(DIMPLES_MAX)))
            rows, count_ = layout(pitch)
    count = count_
    if count < 1 or count > 200:
        raise CadError("skin_pattern: count must be 1..200, got %r" % count)
    dia = 0.7 * pitch
    rs = (dia * dia / 4.0 + depth * depth) / (2.0 * depth)
    tools = []
    for p, n in _surface_points(body, z0, z1, a0, a1, rows, count):
        c = p + n * (rs - depth)
        # the pole on the face normal: the sphere's seam and poles stay out
        # of the skin it cuts
        tools.append(Part.makeSphere(rs, c, n))
    _LAST_COUNT[0] = len(tools)
    return tools


def _outer_tools(body, tools_shape, depth):
    """The solids of skin & cutters that lie at the OUTER surface: a cup's
    inner skin is cut by the same cutters and is dropped here. A tool's
    point farthest from the axis is ON the outer surface when the tool is
    an outer one (a step outward from it is in the air); an inner tool's
    is on the core, a whole wall short of the outside (MEASURED: the
    tools' centres do not tell them apart on a curved vase)."""
    cx, cy = _axis_of(body)
    keep = []
    for s in tools_shape.Solids:
        pts = [x.Point for x in s.Vertexes]
        pts += [e.valueAt(0.5 * (e.FirstParameter + e.LastParameter)) for e in s.Edges]
        if not pts:
            continue
        p = max(pts, key=lambda q: (q.x - cx) ** 2 + (q.y - cy) ** 2)
        d = V((p.x - cx, p.y - cy, 0))
        if d.Length < 1e-6:
            continue
        d.normalize()
        try:
            outside = not body.isInside(p + d * 0.4, 1e-4, True)
        except Exception:                               # noqa: BLE001
            outside = False
        if outside:
            keep.append(s)
    return keep


#: test hook (fc_style_kit's sabotage): a function applied to the cut
#: result before it is checked (it can break it)
_SPOIL_RESULT = [None]

#: GUSTAV contract 9: every surface pattern skin_pattern cut this run,
#: [{"kind": "pattern", "box": [xmin, ymin, zmin, xmax, ymax, zmax]}], the
#: world bounding box (mm) of the patterned zone (atech_fea.decor_boxes
#: leaves it out of the body stress). atech_cad.reset_details() clears it.
_PATTERNS = []
_PATTERNS_MAX = 200


def _record_pattern(tools):
    """Note the box of the cutters skin_pattern used (never raises)."""
    try:
        import atech_detail
        b = atech_detail._box_of(Part.makeCompound(list(tools)).BoundBox)
    except Exception:                                   # noqa: BLE001
        b = None
    if b is not None and len(_PATTERNS) < _PATTERNS_MAX:
        _PATTERNS.append({"kind": "pattern", "box": b})


def skin_pattern(body, kind, zone=None, core=None, depth=None, pitch=None, count=None):
    """Cut a surface pattern into a body's outer skin: kind 'flutes' (vertical grooves), 'ribs' (vertical ribs) or 'dimples'; returns the body, or the input unchanged with the reason in cad.last_reason().

        vase = cad.skin_pattern(vase, "flutes", zone="band", count=28)
    zone: '' (the whole side), band, grip, front, base, top, or (z0, z1).
    depth (default 0.8 mm) must leave a 1.2 mm wall (measured by rays from
    the axis). core: the body's smooth inner part when you have it (a
    profile_body(..., inset=depth)); otherwise it is offset here (on a
    hollow body pass core=, or pattern it before cad.hollow). Never
    soften the pattern's edges afterwards. Budget 12 s own time; dimples
    at most DIMPLES_MAX (80): a default pitch grows to fit, an explicit
    pitch or count that needs more is refused."""
    run = _Run("skin_pattern")
    if kind not in ("flutes", "ribs", "dimples"):
        raise CadError("skin_pattern: kind must be 'flutes', 'ribs' or 'dimples', got %r"
                       % (kind,))
    if body is None or not isinstance(body, Part.Shape) or body.isNull() or not body.Solids:
        raise CadError("skin_pattern: body must be a solid shape")
    depth = 0.8 if depth is None else _num(depth, "skin_pattern: depth", 0)
    if depth < 0.3:
        return run.refuse("depth %.2f mm is too shallow to print (>= 0.3)" % depth, body)
    if pitch is not None:
        pitch = _num(pitch, "skin_pattern: pitch", 1.0)
    z0, z1 = _zone_z(body, zone, depth)
    a0, a1 = _zone_angles(zone)
    if z1 - z0 < 2 * depth + 1.0:
        return run.refuse("the zone is %.1f mm tall: too short for a pattern" % (z1 - z0),
                          body)
    try:
        wall, _r = _wall_rays(body, z0, z1, a0, a1)
    except Exception as exc:                            # noqa: BLE001
        return run.refuse("the wall could not be measured (%s)" % exc, body)
    outs = [runs[-1][1] for _o, _d, runs in _r if runs]
    rout = sum(outs) / len(outs) if outs else None
    if wall is None:
        return run.refuse("no wall met the rays from the axis in that zone", body)
    if depth > wall - MIN_WALL + 1e-6:
        return run.refuse("depth %.2f mm leaves less than %.1f mm of the %.2f mm wall "
                          "(use depth <= %.2f)" % (depth, MIN_WALL, wall,
                                                   max(0.0, wall - MIN_WALL)), body)
    _LAST_COUNT[0] = None
    try:
        cutters = _cutters(body, kind, z0, z1, a0, a1, depth, pitch, count, rout)
    except _TooMany as exc:
        return run.refuse(str(exc), body)
    except CadError:
        raise
    except Exception as exc:                            # noqa: BLE001
        return run.refuse("the cutters could not be made (%s)" % exc, body)
    if not cutters:
        return run.refuse("no cutter met the surface", body)
    comp = Part.makeCompound(cutters)
    rungs = []
    if core is not None:
        rungs.append(("the given core", lambda: core))
    rungs.append(("offset, arc joins", lambda: body.makeOffsetShape(-depth, 1e-3, join=0)))
    rungs.append(("offset, intersection joins",
                  lambda: body.makeOffsetShape(-depth, 1e-3, join=2)))
    why = []
    for label, make in rungs:
        if run.over():
            why.append("own-time budget %.0f s used up" % run.budget)
            break
        try:
            c = make()
            if c is None or c.isNull() or not c.isValid() or not c.Solids:
                why.append("%s: no valid core" % label)
                continue
            if c.Volume >= body.Volume - 1e-6:
                why.append("%s: the core is not inside the body" % label)
                continue
            skin = body.cut(c)
            raw = skin.common(comp)
            if run.over():                              # review fix: inside the work too
                why.append("own-time budget %.0f s used up" % run.budget)
                break
            tools = _outer_tools(body, raw, depth)
            if not tools:
                why.append("%s: the cutters met no outer skin" % label)
                continue
            tv = sum(t.Volume for t in tools)
            res = body.cut(Part.makeCompound(tools))
            if _SPOIL_RESULT[0] is not None:
                res = _SPOIL_RESULT[0](res)
            n0 = len(body.Solids)
            if not _solid_ok(res, n0):
                why.append("%s: the result is invalid or not %d solid" % (label, n0))
                continue
            if run.over():
                why.append("own-time budget %.0f s used up" % run.budget)
                break
            removed = body.Volume - res.Volume
            if not 0.5 * tv <= removed <= 1.5 * tv:
                why.append("%s: removed %.1f mm3, the cutters hold %.1f mm3"
                           % (label, removed, tv))
                continue
            res = _unsplit(res)
            if not res.isValid():
                why.append("%s: invalid after merging faces" % label)
                continue
            _record_pattern(tools)                      # contract 9
            return run.done(res, "%d %s cut %.2f mm deep, %s, %.0f mm3 removed, wall was "
                            "%.2f mm" % (len(tools), kind, depth, label, removed, wall))
        except Exception as exc:                        # noqa: BLE001
            why.append("%s: %s" % (label, " ".join(str(exc).split())[:80]
                                   or type(exc).__name__))
    return run.refuse("; ".join(why[-2:]) or "every core failed", body)


#: test hook (fc_style_kit's sabotage): take the slow path that hollows the
#: faceted body itself; the guard below must refuse it
_HOLLOW_FACETED = [False]


def _faceted(shape, size):
    import MeshPart
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=size,
                                  AngularDeflection=0.7, Relative=False)
    sh = Part.Shape()
    sh.makeShapeFromMesh(mesh.Topology, 0.05)
    sol = Part.Solid(Part.Shell(sh.Faces))
    if sol.Volume < 0:
        sol.reverse()
    return sol.removeSplitter()


def facet(body, size, core=None, t=None):
    """Turn a smooth body into flat facets about `size` mm across (a low-poly look); with t (a wall) it is hollow: the OUTSIDE is faceted, then a smooth core is cut out, so the wall stays >= t.

        shell = cad.facet(body, 5, t=2, core=lambda t: cad.profile_body(side, plan, inset=t))
    core: a shape, or a function of the inset (called with t + size, then
    t + 1.5 size when the measured wall is still under t); without one the
    smooth body is offset. Never hollow a faceted body
    (35 s): hollow the smooth core instead. Returns the input unchanged,
    with the reason in cad.last_reason(), when it fails. Budget 4 s."""
    run = _Run("facet")
    if body is None or not isinstance(body, Part.Shape) or body.isNull() or not body.Solids:
        raise CadError("facet: body must be a solid shape")
    size = _num(size, "facet: size", 0)
    if not 2.0 <= size <= 12.0:
        return run.refuse("size %.1f mm is outside 2-12 mm" % size, body)
    if t is not None:
        t = _num(t, "facet: t", 0)
        if t < MIN_WALL:
            return run.refuse("wall t %.2f mm is under %.1f mm" % (t, MIN_WALL), body)
    n = len(body.Solids)
    if n > 1:
        # review fix: each solid is faceted on its own (it took only the
        # first and dropped the rest without a word)
        if t is not None or core is not None:
            return run.refuse("%d solids: a hollow facet takes one solid (facet each "
                              "part on its own)" % n, body)
        parts = []
        for k, so in enumerate(body.Solids):
            if run.over():
                return run.refuse("own-time budget %.0f s used up at solid %d of %d"
                                  % (run.budget, k + 1, n), body)
            p = facet(so, size)
            if p is so or _cad()._LAST_REASON[0]:
                return run.refuse("solid %d of %d could not be faceted (%s)"
                                  % (k + 1, n, _cad()._LAST_REASON[0]), body)
            parts.append(p)
        res = Part.makeCompound(parts)
        return run.done(res, "%d solids, %d flat faces about %g mm" % (n, len(res.Faces), size))
    try:
        solid = body.Solids[0]
        outer = Part.Solid(solid.OuterShell) if len(solid.Shells) > 1 else solid
        voids = [Part.Solid(s) for s in solid.Shells if not s.isSame(solid.OuterShell)] \
            if len(solid.Shells) > 1 else []
        if t is not None and _HOLLOW_FACETED[0]:
            return run.refuse("hollowing a faceted body takes about 35 s: hollow the "
                              "smooth core instead (pass t= or core=)", body)
        fac = _faceted(outer, size)
        if not _solid_ok(fac):
            return run.refuse("the faceted shell is not one valid solid", body)
        if run.over():
            return run.refuse("own-time budget %.0f s used up" % run.budget, body)
        cut_out = []
        wall = None
        if t is not None:
            # The facets cut up to `size` into the smooth surface (MEASURED on
            # the R1403 car, t 2: a core inset t + size/2 left a 1.24 mm wall
            # at size 2 and broke through the skin at size 5; t + size left
            # 2.24-5.4 mm at sizes 2-8). So the true wall (the faceted skin's
            # distance to the core) is measured, and the core goes deeper
            # until it is >= t.
            insets = (t + size, t + 1.5 * size)
            for k, inset in enumerate(insets):
                if core is None:
                    c = None
                    for join in (0, 2):
                        try:
                            c = outer.makeOffsetShape(-inset, 1e-3, join=join)
                            break
                        except Exception:               # noqa: BLE001
                            c = None
                    if c is None:
                        return run.refuse("the smooth body could not be offset for its core: "
                                          "pass core=lambda t: cad.profile_body(..., inset=t)",
                                          body)
                elif callable(core):
                    c = core(inset)
                else:
                    c = core
                if c is None or c.isNull() or not c.isValid() or not c.Solids:
                    return run.refuse("the smooth core is not a valid solid", body)
                wall = min(fac.Shells[0].distToShape(s)[0] for s in c.Shells)
                if wall >= t - 1e-3 or not (core is None or callable(core)) \
                        or k == len(insets) - 1 or run.over():
                    break
            if wall < t - 1e-3:
                return run.refuse("the faceted skin would be only %.2f mm thick over the "
                                  "core (t is %g mm): use smaller facets or a smaller core"
                                  % (wall, t), body)
            cut_out.append(c)
        cut_out += voids
        res = fac.cut(Part.makeCompound(cut_out)) if cut_out else fac
        if not _solid_ok(res):
            return run.refuse("the hollow faceted body is not one valid solid", body)
        res = _one(res)
        if run.over():
            return run.refuse("own-time budget %.0f s used up" % run.budget, body)
        return run.done(res, "%d flat faces about %g mm%s" % (
            len(res.Faces), size,
            ", hollow, wall %.2f mm (t %g)" % (wall, t) if t is not None else ""))
    except Exception as exc:                            # noqa: BLE001
        return run.refuse(" ".join(str(exc).split())[:120] or type(exc).__name__, body)


def _plan_face(plan, what):
    """A closed XY outline: a Face, a closed Wire, or a list of (x, y)."""
    if isinstance(plan, Part.Face):
        return plan
    if isinstance(plan, Part.Wire):
        if not plan.isClosed():
            raise CadError("%s: the plan wire is not closed" % what)
        return Part.Face(plan)
    if isinstance(plan, (list, tuple)) and len(plan) >= 3:
        pts = [V((float(p[0]), float(p[1]), 0)) for p in plan]
        if (pts[0] - pts[-1]).Length > 1e-9:
            pts.append(pts[0])
        return Part.Face(Part.makePolygon(pts))
    raise CadError("%s: plan must be a radius, a closed wire / face or a list of (x, y) "
                   "points" % what)


def tiers(plan_or_r, heights, steps, chamfer=0):
    """Stacked tiers (an art deco plinth or crown): each tier `heights[i]` tall and inset `steps[i]` mm more than the one under it, each top edge chamfered; returns one solid, or None with the reason in cad.last_reason().

        plinth = cad.tiers(30, [4, 3, 2], [0, 3, 3], chamfer=0.8)   # round, r 30
        crown = cad.tiers([(0, 0), (60, 0), (60, 40), (0, 40)], [5, 4], [0, 4])
    The first tier stands on z = 0 (move the result with .translate).
    Steps go inward going up (none negative); chamfer <= each tier's
    height / 2 and <= the step it sits on. Budget 2 s."""
    run = _Run("tiers")
    try:
        hs = [float(h) for h in heights]
        st = [float(s) for s in steps]
    except (TypeError, ValueError):
        raise CadError("tiers: heights and steps must be lists of numbers")
    if not hs:
        raise CadError("tiers: no heights given")
    if len(st) == len(hs) - 1:
        st = [0.0] + st
    if len(st) != len(hs):
        raise CadError("tiers: give one step per tier (or one fewer: the first is 0)")
    chamfer = _num(chamfer, "tiers: chamfer", 0)
    if min(hs) <= 0:
        return run.refuse("every tier height must be > 0", None)
    if any(s < 0 for s in st):
        return run.refuse("a step goes outward (%s): steps go inward going up"
                          % ", ".join("%g" % s for s in st if s < 0), None)
    if chamfer > 0 and chamfer > min(hs) / 2.0 + 1e-9:
        return run.refuse("chamfer %g mm is more than half the lowest tier (%g mm)"
                          % (chamfer, min(hs)), None)
    if isinstance(plan_or_r, (int, float)) and not isinstance(plan_or_r, bool):
        base = Part.Face(Part.Wire(Part.makeCircle(float(plan_or_r))))
    else:
        base = _plan_face(plan_or_r, "tiers")
    try:
        parts, z, inset = [], 0.0, 0.0
        for i, (h, s) in enumerate(zip(hs, st)):
            inset += s
            f = base if inset <= 1e-9 else base.makeOffset2D(-inset, join=0)
            if not f.Faces or f.Area < 1.0:
                return run.refuse("tier %d is inset %g mm: nothing is left of the plan"
                                  % (i + 1, inset), None)
            f = f.Faces[0].copy()
            f.translate(V((0, 0, z - f.BoundBox.ZMin)))
            # each tier reaches 0.2 mm down into the one under it, so they fuse
            sink = 0.2 if i else 0.0
            f.translate(V((0, 0, -sink)))
            b = f.extrude(V((0, 0, h + sink)))
            if chamfer > 0:
                c = min(chamfer, st[i + 1] if i + 1 < len(st) and st[i + 1] > 0 else chamfer)
                top = [e for e in b.Edges if e.BoundBox.ZMin > z + h - 1e-6]
                b2 = _cad().chamfer_safe(b, c, top)
                b = b2
            parts.append(b)
            z += h
            if run.over():
                return run.refuse("own-time budget %.0f s used up" % run.budget, None)
        res = parts[0] if len(parts) == 1 else parts[0].multiFuse(parts[1:])
        res = _unsplit(res)
        if not _solid_ok(res):
            return run.refuse("the tiers did not fuse into one valid solid", None)
        return run.done(res, "%d tiers, %g mm tall" % (len(hs), sum(hs)))
    except Exception as exc:                            # noqa: BLE001
        return run.refuse(" ".join(str(exc).split())[:120] or type(exc).__name__, None)


def chamfer_body(side, plan, chamfer, at=(0, 0, 0), inset=0.0):
    """A sculpted body like profile_body (side outline XZ, plan outline XY) with straight segments and every edge chamfered `chamfer` mm: the workshop and deco edge language.

        body = cad.chamfer_body(side, plan, 2.0)
    chamfer >= 0.4. When the chamfer does not fit (more than half the
    thinnest part) the unchamfered body comes back with the reason in
    cad.last_reason(). Budget 2 s."""
    run = _Run("chamfer_body")
    chamfer = _num(chamfer, "chamfer_body: chamfer", 0)
    if chamfer < 0.4:
        return run.refuse("chamfer %.2f mm is under 0.4 mm (it does not print)" % chamfer,
                          None)
    import atech_form
    body = atech_form.profile_body(side, plan, spline=False, at=at, inset=inset)
    bb = body.BoundBox
    thin = min(bb.XLength, bb.YLength, bb.ZLength)
    if chamfer > thin / 2.0:
        return run.refuse("chamfer %g mm is more than half the thinnest part (%.1f mm)"
                          % (chamfer, thin), body)
    try:
        res = _cad().chamfer_safe(body, chamfer)
    except Exception as exc:                            # noqa: BLE001
        return run.refuse(" ".join(str(exc).split())[:120], body)
    reason = _cad().last_reason()
    if reason or res is body or len(res.Edges) <= len(body.Edges):
        return run.refuse("the chamfer did not fit (%s)" % (reason or "no edge changed"),
                          body)
    if not _solid_ok(res):
        return run.refuse("the chamfered body is invalid", body)
    return run.done(_one(res), "%d edges chamfered %g mm" % (len(body.Edges), chamfer))


# ------------------------------------------------------------------- text
def _glyph_faces(ch, fpath, size):
    """Faces of one character (holes cut by containment), or []."""
    wires = [w for c in Part.makeWireString(ch, fpath, size) for w in c]
    fs = [Part.Face(w) for w in wires if w.isClosed()]
    fs.sort(key=lambda f: -f.Area)
    used = [False] * len(fs)
    faces = []
    for i, f in enumerate(fs):
        if used[i]:
            continue
        face = f
        used[i] = True
        for j in range(i + 1, len(fs)):
            if not used[j] and f.common(fs[j]).Area > 0.99 * fs[j].Area:
                face = face.cut(fs[j])
                used[j] = True
        faces.extend(face.Faces)
    return faces


def ring_text(shape, text, center, r, size, depth, face="top", font=None, repeats=1):
    """Deboss text around a circle of radius r on the top (or bottom) face of a round shape, each letter turned along the ring; returns the shape, or the input unchanged with the reason in cad.last_reason().

        disc = cad.ring_text(disc, "LEO", (0, 0), 18.5, 7, 1.0, font=S.font)
    size >= 5 mm, depth 0.6-1.2 mm; the letters stay 2 mm inside the edge.
    repeats=3 writes the text three times round. font: a style key or a
    .ttf path. Letters the font cannot draw are listed by ./check."""
    run = _Run("ring_text")
    import atech_detail
    if shape is None or not isinstance(shape, Part.Shape) or not shape.Solids:
        raise CadError("ring_text: shape must be a solid shape")
    text = "" if text is None else str(text)
    if not text.strip():
        # R1779: as cad.text - no text (S.mark() without an owner's text),
        # no lettering; not a refusal, so ./check has nothing to report
        print("ring_text: no text given, nothing added")
        return shape
    r = _num(r, "ring_text: r", 0)
    size = _num(size, "ring_text: size", 0)
    depth = _num(depth, "ring_text: depth", 0)
    repeats = int(_num(repeats, "ring_text: repeats", 1))
    if face not in ("top", "bottom"):
        raise CadError("ring_text: face must be 'top' or 'bottom'")
    if size < 5.0:
        return run.refuse("letters %.1f mm high are too small to print (>= 5)" % size, shape)
    if not 0.6 - 1e-9 <= depth <= 1.2 + 1e-9:
        return run.refuse("depth %.2f mm is outside 0.6-1.2 mm" % depth, shape)
    if r - size / 2.0 < 2.0:
        return run.refuse("r %.1f mm is too small for %.1f mm letters" % (r, size), shape)
    fpath = atech_detail._font(font)
    cx, cy = float(center[0]), float(center[1])
    bb = shape.BoundBox
    top = face == "top"
    zf = bb.ZMax if top else bb.ZMin
    # the letters' outer edge plus RING_EDGE must still be on that face:
    # vertical rays at 24 angles on that circle meet it at the face height
    ro = r + size / 2.0 + RING_EDGE
    origins = [V((cx + ro * math.cos(2 * math.pi * k / 24), cy + ro * math.sin(2 * math.pi * k / 24),
                  zf + (1.0 if top else -1.0))) for k in range(24)]
    runs = _rays(shape, origins, V((0, 0, -1 if top else 1)), bb.ZLength + 2.0)
    if any(not rl or rl[0][0] > 1.0 + 0.05 for rl in runs):
        return run.refuse("the ring (r %.1f + %.1f mm letters + %.0f mm) runs off the %s face"
                          % (r, size / 2.0, RING_EDGE, face), shape)
    chars = list(text)
    n = len(chars) * repeats + repeats
    step = 360.0 / n
    k = 0
    tools = []
    for _rep in range(repeats):
        for ch in chars:
            ang = 90.0 - k * step if top else 90.0 + k * step
            k += 1
            if ch.isspace():
                continue
            faces = _glyph_faces(ch, fpath, size)
            if not faces:
                continue
            g = Part.makeCompound([f.extrude(V((0, 0, depth + 0.5))) for f in faces])
            gb = g.BoundBox
            g.translate(V((-gb.Center.x, -size / 2.0, 0)))
            if not top:
                g.rotate(V((0, 0, 0)), V((0, 1, 0)), 180)
                g.translate(V((0, 0, depth + 0.5)))
            g.translate(V((0, 0, zf - depth if top else zf - 0.5)))
            g.rotate(V((0, 0, 0)), V((0, 0, 1)), ang - 90.0)
            g.translate(V((cx + r * math.cos(math.radians(ang)),
                           cy + r * math.sin(math.radians(ang)), 0)))
            tools.append(g)
        k += 1
        if run.over():
            return run.refuse("own-time budget %.0f s used up" % run.budget, shape)
    if not tools:
        return run.refuse("no letter of %r could be drawn" % text, shape)
    try:
        res = shape.cut(Part.makeCompound(tools))
        if not _solid_ok(res, len(shape.Solids)) or shape.Volume - res.Volume <= 1e-6:
            return run.refuse("the cut letters left an invalid shape", shape)
        res = _unsplit(res)
    except Exception as exc:                            # noqa: BLE001
        return run.refuse(" ".join(str(exc).split())[:120], shape)
    # ./check's text record; the box is the cut letters' (the tools reach
    # 0.5 mm into the air above the face: clipped to the shape in z)
    tb, sb = Part.makeCompound(tools).BoundBox, shape.BoundBox
    box = [tb.XMin, tb.YMin, max(tb.ZMin, sb.ZMin), tb.XMax, tb.YMax, min(tb.ZMax, sb.ZMax)]
    atech_detail._record_text(text, fpath, size, box)
    return run.done(res, "%r x %d, %d letters, %g mm high, %g mm deep" % (
        text, repeats, len(tools), size, depth))


# ---------------------------------------------------------------- pictures
def _workspace():
    for key in ("ATECH_STYLE_WS",):
        v = os.environ.get(key)
        if v:
            return v
    s = os.environ.get("ATECH_CHECK_SCRIPT")
    if s:
        return os.path.dirname(os.path.abspath(s))
    return os.getcwd()


def _inside_ws(path, ws=None):
    ws = os.path.realpath(ws or _workspace())
    p = os.path.realpath(path if os.path.isabs(path) else os.path.join(ws, path))
    return (p if p == ws or p.startswith(ws + os.sep) else None), ws


_MS_TABLE = {1: (("L", "B"),), 2: (("B", "R"),), 3: (("L", "R"),), 4: (("T", "R"),),
             5: (("L", "T"), ("B", "R")), 6: (("T", "B"),), 7: (("L", "T"),),
             8: (("L", "T"),), 9: (("T", "B"),), 10: (("T", "R"), ("L", "B")),
             11: (("T", "R"),), 12: (("L", "R"),), 13: (("B", "R"),), 14: (("L", "B"),)}


#: outline_from_image traces at most this many pixels across (a bigger
#: picture is scaled down first: MEASURED, a 1500 px noisy picture took
#: 117 s own time unscaled; 400 px across is 0.05 mm a pixel at 20 mm)
TRACE_MAX_PX = 400
#: and keeps at most this many outlines (the outer one and its holes)
TRACE_MAX_LOOPS = 64


def _trace(path, size_mm, threshold, max_pts, over=lambda: False):
    """Marching squares on the dark pixels: loops of (x, y) mm, largest
    first. None when over() turns True (the own-time budget)."""
    import numpy as np
    from PIL import Image
    img = Image.open(path).convert("L")
    if max(img.size) > TRACE_MAX_PX:
        k = TRACE_MAX_PX / float(max(img.size))
        img = img.resize((max(1, int(round(img.size[0] * k))),
                          max(1, int(round(img.size[1] * k)))), Image.BILINEAR)
    a = np.asarray(img, dtype=np.float32)
    h, w = a.shape
    m = np.pad(a < threshold, 1).astype(np.uint8)
    c = (m[:-1, :-1] << 3) | (m[:-1, 1:] << 2) | (m[1:, 1:] << 1) | m[1:, :-1]
    ys, xs = np.nonzero((c != 0) & (c != 15))
    adj = {}
    for y, x in zip(ys.tolist(), xs.tolist()):
        P = {"T": (2 * x + 1, 2 * y), "R": (2 * x + 2, 2 * y + 1),
             "B": (2 * x + 1, 2 * y + 2), "L": (2 * x, 2 * y + 1)}
        for s, e in _MS_TABLE[int(c[y, x])]:
            adj.setdefault(P[s], []).append(P[e])
            adj.setdefault(P[e], []).append(P[s])
    seen, loops = set(), []
    for s in list(adj):
        if s in seen:
            continue
        if over():
            return None
        loop, prev, cur = [s], None, s
        seen.add(s)
        while True:
            nxt = [q for q in adj[cur] if q != prev and q not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) > 8:
            loops.append(loop)
    # the longest outlines only: a speckled picture gives thousands of
    # specks, each a face to build and test for holes
    loops.sort(key=len, reverse=True)
    loops = loops[:TRACE_MAX_LOOPS]
    scale = size_mm / float(max(w, h))
    out = []
    for loop in loops:
        stp = max(1, int(math.ceil(len(loop) / float(max_pts))))
        pts = loop[::stp]
        out.append([((x / 2.0 - 1) * scale, (h - (y / 2.0 - 1)) * scale) for x, y in pts])
    out.sort(key=len, reverse=True)
    return out


def _loops_face(loops):
    faces = []
    for pts in loops:
        if len(pts) < 3:
            continue
        wire = Part.makePolygon([V((x, y, 0)) for x, y in pts] + [V((pts[0][0], pts[0][1], 0))])
        try:
            f = Part.Face(wire)
        except Exception:                               # noqa: BLE001
            continue
        if f.isValid() and f.Area > 1e-6:
            faces.append(f)
    if not faces:
        return None
    faces.sort(key=lambda f: -f.Area)
    f = faces[0]
    holes = [g for g in faces[1:] if f.common(g).Area > 0.98 * g.Area]
    if holes:
        f = f.cut(Part.makeCompound(holes))
    return f.Faces[0] if len(f.Faces) == 1 else f


def outline_from_image(path, size_mm, threshold=128, max_pts=200):
    """A flat Face traced from a picture in the workspace (dark = inside), size_mm across its longer side, with its holes; None and a reason in cad.last_reason() when there is nothing to trace.

        f = cad.outline_from_image("style_drawing.png", 20)
        plate = cad.cut(plate, f.extrude(V((0, 0, 1.0))))   # deboss <= 1.2 mm
    The picture must be inside the workspace. Features under 1 mm close up.
    Budget 3 s."""
    run = _Run("outline_from_image")
    size_mm = _num(size_mm, "outline_from_image: size_mm", 0)
    if size_mm < 2.0:
        return run.refuse("size %.1f mm is too small (>= 2)" % size_mm, None)
    if not isinstance(path, str) or not path:
        raise CadError("outline_from_image: path must be a file name")
    p, _ws = _inside_ws(path)
    if p is None:
        return run.refuse("%r is outside the workspace: only the user's own pictures there "
                          "are traced" % path, None)
    if not os.path.isfile(p):
        return run.refuse("%r was not found in the workspace" % os.path.basename(p), None)
    try:
        loops = _trace(p, size_mm, float(threshold), max(16, int(max_pts)), run.over)
    except Exception as exc:                            # noqa: BLE001
        return run.refuse("the picture could not be read (%s)" % exc, None)
    if loops is None:
        return run.refuse("own-time budget %.0f s used up: the picture is too busy to "
                          "trace (use a simple dark drawing on white)" % run.budget, None)
    if not loops:
        return run.refuse("the picture has no dark shape to trace", None)
    f = _loops_face(loops)
    if f is None or not f.isValid() or f.Area < 4.0:
        return run.refuse("the traced shape is smaller than 4 mm2", None)
    bb = f.BoundBox
    f.translate(V((-bb.Center.x, -bb.Center.y, 0)))
    return run.done(f, "%d outline(s), %.1f mm2" % (len(f.Wires), f.Area))


# ------------------------------------------------------------------ motifs
def _disc(r, c=(0, 0)):
    return Part.Face(Part.Wire(Part.makeCircle(r, V((c[0], c[1], 0)))))


def _poly(pts):
    pts = [V((x, y, 0)) for x, y in pts]
    return Part.Face(Part.makePolygon(pts + [pts[0]]))


def _motif_star(s):
    R, ri = s / 2.0, 0.382 * s / 2.0
    pts = []
    for i in range(10):
        a = math.pi / 2 + i * math.pi / 5
        rr = R if i % 2 == 0 else ri
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    return _poly(pts)


def _motif_heart(s):
    # a square on its corner and two half discs on its upper sides
    a = 0.55 * s
    sq = _poly([(0, 0), (a, 0), (a, a), (0, a)])
    d1 = _disc(a / 2.0, (a / 2.0, a))
    d2 = _disc(a / 2.0, (a, a / 2.0))
    f = sq.fuse([d1, d2]).removeSplitter()
    f.rotate(V((0, 0, 0)), V((0, 0, 1)), 45)
    return f.Faces[0] if len(f.Faces) == 1 else f


_BOLT = ((0.10, 0.50), (-0.22, -0.02), (0.02, -0.02), (-0.10, -0.50), (0.24, 0.08),
         (0.00, 0.08), (0.18, 0.50))


def _motif_bolt(s):
    return _poly([(x * s, y * s) for x, y in _BOLT])


def _motif_leaf(s):
    # the common lens of two discs r apart: r * sqrt(3) long, r wide
    r = s / math.sqrt(3)
    f = _disc(r, (-r / 2.0, 0)).common(_disc(r, (r / 2.0, 0)))
    f.rotate(V((0, 0, 0)), V((0, 0, 1)), 45)
    return f.Faces[0]


def _motif_moon(s):
    R = s / 2.0
    f = _disc(R).cut(_disc(0.8 * R, (0.45 * R, 0.25 * R)))
    return f.Faces[0]


def _motif_drop(s):
    r = s / 3.0
    L = 2.0 * r                   # the tip is 2r from the circle's centre
    b = math.acos(r / L)
    t1 = (r * math.cos(b), r * math.sin(b))
    t2 = (r * math.cos(b), -r * math.sin(b))
    kite = _poly([(0, 0), t2, (L, 0), t1])
    f = _disc(r).fuse(kite).removeSplitter()
    f.rotate(V((0, 0, 0)), V((0, 0, 1)), 90)
    return f.Faces[0] if len(f.Faces) == 1 else f


def _motif_flower(s):
    rc = 0.2 * s
    rp = 0.15 * s
    d = 0.33 * s
    f = _disc(rc)
    f = f.fuse([_disc(rp, (d * math.cos(2 * math.pi * k / 6), d * math.sin(2 * math.pi * k / 6)))
                for k in range(6)]).removeSplitter()
    return f.Faces[0] if len(f.Faces) == 1 else f


_MOTIFS = {"star": _motif_star, "heart": _motif_heart, "bolt": _motif_bolt,
           "leaf": _motif_leaf, "moon": _motif_moon, "drop": _motif_drop,
           "flower": _motif_flower}


def _drawing_name(name=None):
    """The drawing's file name: `name` when it is a plain PNG name, else
    atech_style.DRAWING_FILE (style_drawing.png)."""
    import re
    m = _style_mod()
    default = getattr(m, "DRAWING_FILE", None) or "style_drawing.png"
    if isinstance(name, str) and re.match(r"^[A-Za-z0-9_-]{1,40}\.png$", name):
        return name
    return default


def motif(name, size, ws=None, drawing=None):
    """A flat motif Face about `size` mm across, centred on the origin in XY: star, heart, bolt, leaf, moon, drop, flower, or "drawing" (the user's drawing traced); None and a reason when it cannot be made.

        f = cad.motif("star", 12)
        tool = f.extrude(V((0, 0, 1.0)))          # inlay or deboss <= 1.2 mm
    Place it with .rotate / .translate (or atech_detail.inlay). drawing:
    the picture's file name in the workspace (S.motif passes the style's
    own); default atech_style.DRAWING_FILE, style_drawing.png."""
    run = _Run("motif")
    size = _num(size, "motif: size", 0)
    if size < 4.0:
        return run.refuse("size %.1f mm is too small (>= 4)" % size, None)
    key = str(name).strip().lower() if name is not None else ""
    if key == "drawing":
        prev = os.environ.get("ATECH_STYLE_WS")
        try:
            if ws:
                os.environ["ATECH_STYLE_WS"] = ws
            return outline_from_image(_drawing_name(drawing), size)
        finally:
            if ws:
                if prev is None:
                    os.environ.pop("ATECH_STYLE_WS", None)
                else:
                    os.environ["ATECH_STYLE_WS"] = prev
    make = _MOTIFS.get(key)
    if make is None:
        return run.refuse("unknown motif %r (one of: %s, drawing)"
                          % (name, ", ".join(sorted(_MOTIFS))), None)
    try:
        f = make(size)
        bb = f.BoundBox
        f.translate(V((-bb.Center.x, -bb.Center.y, 0)))
    except Exception as exc:                            # noqa: BLE001
        return run.refuse(" ".join(str(exc).split())[:120], None)
    if not f.isValid() or f.Area < 4.0:
        return run.refuse("the %s came out invalid" % key, None)
    return run.done(f, "%s, %.1f mm2" % (key, f.Area))


def _register():
    """When atech_look is imported BEFORE atech_cad, atech_cad's
    `from atech_look import *` runs while this file is half loaded; hand
    the names over now (only names atech_cad does not already have)."""
    import sys
    m = sys.modules.get("atech_cad")
    if m is None:
        return
    g = globals()
    for name in __all__:
        if not hasattr(m, name):
            setattr(m, name, g[name])
    all_ = getattr(m, "__all__", None)
    if isinstance(all_, list):
        all_.extend(n for n in __all__ if n not in all_)


_register()
