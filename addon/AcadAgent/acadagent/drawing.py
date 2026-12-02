"""drawing - one drawing sheet per printed part (R1520).

The product pack and the Share folder get a `drawings/` folder: one A4
landscape SVG per part (it opens in any browser), with

    three views     Front, Top and Right, third-angle (Top above Front,
                    Right to the right of Front), hidden lines dashed
    overall sizes   width and height on Front, depth on Top, in mm
    a hole table    one row per hole size and direction: letter, size,
                    count, through or not; each hole's letter is marked on
                    the view that looks along it
    a title block   part, product, scale, mm, date, sheet n of N

How: TechDraw.projectEx works without a window. Its 2D frame turns for a
side direction, so the part is turned into a fixed view frame first and
always projected along +Z.

Time: projectEx is one C++ call that cannot be stopped half way, and one
part can take minutes (measured: a vase with 44 dimples, 51 faces, 97 s;
skin_pattern dimples on a cylinder, 797 faces, more than 10 minutes). So each
sheet is drawn by freecadcmd in a child process (_sheet_in_child) that is
killed when time is up. The budget decides whether a part may start; a
started part may run until the budget plus DRAW_GRACE_S, then it is killed
and listed as "took too long". While other parts still wait, a part must
leave them some of the budget (_until). So a pack never blocks
for longer than its budget plus DRAW_GRACE_S and the child's clean-up.
Without a freecadcmd the sheet is drawn in this process, and only a part
under the cost limit (too_detailed: measured on real parts) is drawn.

    sheet_svg(shape, label, product="", sheet=(1, 1), date=None) -> str
    hole_rows(shape) -> [{"id", "d", "axis", "count", "through", "at"}]
    write_sheets(objs, folder, product="", budget_s=DRAW_BUDGET_S, progress=None)
        -> {"written": [...], "skipped": [(label, why)], "seconds": s}
    pack_extra(doc, product="", budget_s=PACK_DRAW_BUDGET_S, progress=None)
        -> {"drawings/<Part>.svg": (what, writer(path))} for product.write_pack

Nothing here raises out of an export: a part that cannot be drawn is listed
in "skipped" and logged. FreeCAD is imported only when a sheet is drawn, so
the pure parts (scale, names, hole grouping) run in any Python.
"""
import datetime
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

DRAW_BUDGET_S = 20.0      # Share and p2p_make
PACK_DRAW_BUDGET_S = 10.0  # the Make it pack (runs on the GUI thread)
#: a part started inside the budget may run this much longer; then its
#: child is killed. The child's own start is 0.15 s on Linux (measured).
DRAW_GRACE_S = 3.0
#: while other parts wait, a part leaves this much of the budget for each
#: of them (a simple part takes 0.2 to 0.4 s in its child, measured), and
#: gets at least PART_FLOOR_S (_until)
PART_RESERVE_S = 0.5
PART_FLOOR_S = 2.0
#: the cost limit, used only when no freecadcmd can draw in a child: a part
#: with more faces than FACE_CAP, or more than FREEFORM_CAP faces that are
#: not plane, cylinder or cone, is not drawn ("too detailed to draw").
#: Measured (2026-12-02, the three views and the holes, one core, Linux):
#: with 8 freeform faces or fewer every part took 0.2 s or less (a box with
#: every edge rounded, a vase, the weather station's keys); with 30 or
#: more, 1.8 s to more than 150 s (the weather station's front 1.8 s and
#: foot 8.9 s; a vase with 28 flutes 6 s; a cylinder with 50 sphere dimples
#: 5.7 s, with 100 18.7 s; a vase with 44 dimples 97 s; skin_pattern
#: dimples on a cylinder, 792 spheres, more than 150 s). Plane and
#: cylinder faces are cheap: 40 flutes on a cylinder (205 faces) 0.25 s, a
#: 60-hole plate 0.5 s.
FACE_CAP = 300
FREEFORM_CAP = 16
_PLAIN_SURFACES = ("Plane", "Cylinder", "Cone")
#: the child's marker line, and its own alarm past the parent's limit
_CHILD_MARK = "ATECH_DRAW_CHILD_OK"
_CHILD_ALARM_S = 5
MAX_SHEETS = 12
HIDDEN_CAP = 400          # hidden edges per view above this: hidden lines dropped, the view says "hidden lines left out"
SCALES = (5, 2, 1, 0.5, 0.2, 0.1, 0.05)
SHEET_INK = "#111111"     # design-ok: drawing sheet ink
HIDDEN_INK = "#777777"    # design-ok: drawing sheet ink
PAPER = "#ffffff"         # design-ok: drawing sheet ink

#: A4 landscape, mm
SHEET_W, SHEET_H = 297.0, 210.0
#: the frame is this far in; the views and the table keep MARGIN from the edge
FRAME_IN = 5.0
MARGIN = 10.0
#: the right column (hole table) and the bottom band (title block)
TABLE_W = 90.0
TITLE_H = 30.0
#: gap between two views, and for the dimension lines outside them
GAP = 15.0
#: line widths (mm), dashes and edge discretisation (mm, model units)
VISIBLE_W = 0.35
HIDDEN_W = 0.18
HIDDEN_DASH = "1.2,0.8"
THIN_W = 0.18
DEFLECTION = 0.05
#: hole grouping: diameter (mm), axis (degrees), one hole's two halves on
#: one axis line (mm); a hole must go all the way round (fraction of 360)
D_TOL = 0.01
AXIS_DEG = 2.0
LINE_TOL = 0.01
FULL_TURN = 0.98
MAX_ROWS = 20
#: the view frames: rows = (right, up, toward the viewer), det +1
FRAMES = (("Front", ((1, 0, 0), (0, 0, 1), (0, -1, 0))),
          ("Top", ((1, 0, 0), (0, 1, 0), (0, 0, 1))),
          ("Right", ((0, 1, 0), (0, 0, 1), (1, 0, 0))))
#: which model axes a view shows (right, up), and the axis it looks along
VIEW_AXES = {"Front": (0, 2), "Top": (0, 1), "Right": (1, 2)}
LOOKS_ALONG = {"z": "Top", "y": "Front", "x": "Right"}
FONT = "sans-serif"
CREDIT = "Made with Prompt2Product"


_CLOCK = []


def _now():
    """Own time (agent_kit/atech_clock, R1320: a busy computer draws the
    same parts as an idle one); time.monotonic when the kit's clock cannot
    be loaded."""
    if not _CLOCK:
        try:
            from . import product
            fn = product.kit("atech_clock").now
            fn()
        except Exception:                                 # noqa: BLE001
            fn = time.monotonic
        _CLOCK.append(fn)
    return _CLOCK[0]()


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("Atech drawing: %s\n" % msg)
    except Exception:                                     # noqa: BLE001
        sys.stderr.write("Atech drawing: %s\n" % msg)


# ------------------------------------------------------------------ pure parts
def choose_scale(front, top, right):
    """The largest scale in SCALES at which the three views (each (w, h) in
    mm) and their gaps fit the views' area of the sheet; the smallest one
    when nothing fits."""
    avail_w = SHEET_W - 2 * MARGIN - TABLE_W
    avail_h = SHEET_H - 2 * MARGIN - TITLE_H
    need_w = float(front[0]) + float(right[0])
    need_h = float(top[1]) + float(front[1])
    for s in SCALES:
        if need_w * s + 2 * GAP <= avail_w and need_h * s + 2 * GAP <= avail_h:
            return s
    return SCALES[-1]


def scale_text(s):
    """'2:1', '1:1', '1:20'."""
    if s >= 1:
        return "%g:1" % s
    return "1:%g" % round(1.0 / s, 6)


def clean_name(label):
    """A file name from a part's label: anything outside [A-Za-z0-9_-]
    becomes '_'."""
    s = re.sub(r"[^A-Za-z0-9_-]", "_", str(label or ""))
    return s or "part"


def file_names(labels):
    """clean_name for each label, made unique with _2, _3 (ignoring letter
    case: two names that differ only in case would be one file on macOS and
    Windows)."""
    out, seen = [], set()
    for lab in labels:
        base = clean_name(lab)
        name, n = base, 1
        while name.lower() in seen:
            n += 1
            name = "%s_%d" % (base, n)
        seen.add(name.lower())
        out.append(name)
    return out


def size_text(v):
    """A size in mm: one decimal at most ('60', '4.5')."""
    return "%g" % round(float(v), 1)


def _vec(v):
    return tuple(float(x) for x in tuple(v)[:3])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _unit(v):
    n = math.sqrt(_dot(v, v))
    return (v[0] / n, v[1] / n, v[2] / n) if n else v


def _canon(a):
    """The axis with its largest component positive (a hole has no sign)."""
    a = _unit(_vec(a))
    k = max(range(3), key=lambda i: abs(a[i]))
    return a if a[k] >= 0 else (-a[0], -a[1], -a[2])


def axis_name(a):
    """'x', 'y' or 'z' for an axis within AXIS_DEG of one, else 'tilted'."""
    a = _canon(a)
    cos = math.cos(math.radians(AXIS_DEG))
    for i, n in enumerate("xyz"):
        if abs(a[i]) >= cos:
            return n
    return "tilted"


def _off_line(p, c, a):
    """Distance of point p from the line through c along unit a."""
    r = _sub(p, c)
    t = _dot(r, a)
    q = _add(r, a, -t)
    return math.sqrt(_dot(q, q))


def group_holes(cyls, through=None):
    """Hole rows from concave cylinder faces.

    cyls: [{"r", "a" axis, "c" a point on it, "t0", "t1" extent along a
    from c, "span" angle the face covers (radians), "through" (used when
    `through` is None)}]. Faces of one hole (same diameter, the same axis
    line within LINE_TOL, overlapping extents) are merged first; a merged
    hole that does not go all the way round (an inside fillet, a slot's
    end) is not a hole. through(centre, axis, t0, t1) -> bool decides
    "through" for a merged hole. Holes are then grouped by diameter
    (D_TOL), axis (AXIS_DEG) and through into rows lettered A, B, ...:
    [{"id", "d", "axis", "count", "through", "at": [(x, y, z), ...]}]."""
    cos = math.cos(math.radians(AXIS_DEG))
    holes = []
    for cy in cyls:
        r = float(cy["r"])
        a = _canon(cy["a"])
        sign = 1.0 if _dot(_unit(_vec(cy["a"])), a) >= 0 else -1.0
        c = _vec(cy["c"])
        lo, hi = sorted((sign * float(cy["t0"]), sign * float(cy["t1"])))
        span = float(cy.get("span", 2 * math.pi))
        for h in holes:
            if abs(h["r"] - r) > D_TOL / 2 or abs(_dot(h["a"], a)) < cos:
                continue
            if _off_line(c, h["c"], h["a"]) > LINE_TOL:
                continue
            off = _dot(_sub(c, h["c"]), h["a"])
            if lo + off > h["t1"] + LINE_TOL or hi + off < h["t0"] - LINE_TOL:
                continue
            h["t0"], h["t1"] = min(h["t0"], lo + off), max(h["t1"], hi + off)
            h["span"] += span
            h["thr"].append(bool(cy.get("through")))
            break
        else:
            holes.append({"r": r, "a": a, "c": c, "t0": lo, "t1": hi, "span": span,
                          "thr": [bool(cy.get("through"))]})
    rows = []
    for h in holes:
        if h["span"] < 2 * math.pi * FULL_TURN:
            continue
        if through is not None:
            try:
                thr = bool(through(h["c"], h["a"], h["t0"], h["t1"]))
            except Exception:                             # noqa: BLE001
                thr = all(h["thr"])
        else:
            thr = all(h["thr"])
        d = round(2 * h["r"], 2)
        centre = _add(h["c"], h["a"], (h["t0"] + h["t1"]) / 2)
        at = tuple(round(x, 2) for x in centre)
        for row in rows:
            if abs(row["d"] - d) <= D_TOL + 1e-9 and abs(_dot(row["_a"], h["a"])) >= cos \
                    and row["through"] == thr:
                row["count"] += 1
                row["at"].append(at)
                break
        else:
            rows.append({"d": d, "axis": axis_name(h["a"]), "count": 1, "through": thr,
                         "at": [at], "_a": h["a"]})
    rows.sort(key=lambda r: (r["d"], r["axis"], not r["through"]))
    out = []
    for i, row in enumerate(rows):
        row.pop("_a")
        out.append(dict(id=_letter(i), **row))
    return out


def _letter(i):
    """A, B, ... Z, AA, AB, ..."""
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# ------------------------------------------------------------------ FreeCAD parts
def _cylinder_faces(shape):
    """The concave cylinder faces of a shape, as group_holes wants them
    (the concave test is atech_fitcheck.cylinders'; its radius window is
    not used: every round hole is listed)."""
    out = []
    for f in shape.Faces:
        s = f.Surface
        if type(s).__name__ != "Cylinder":
            continue
        try:
            r = float(s.Radius)
            if r < 0.1 or f.Area < 1e-3:
                continue
            a = _unit(_vec(s.Axis))
            c = _vec(s.Center)
            u0, u1, v0, v1 = f.ParameterRange
            p = _vec(f.valueAt((u0 + u1) / 2, (v0 + v1) / 2))
            n = _vec(f.normalAt((u0 + u1) / 2, (v0 + v1) / 2))
        except Exception:                                 # noqa: BLE001
            continue
        pv = _sub(p, c)
        radial = _add(pv, a, -_dot(pv, a))
        if _dot(n, radial) >= 0:
            continue                                      # convex: a pin, a round
        ts = [_dot(_sub(_vec(v.Point), c), a) for v in f.Vertexes] or [v0, v1]
        out.append({"r": r, "a": a, "c": c, "t0": min(ts), "t1": max(ts),
                    "span": abs(u1 - u0)})
    return out


def _through_fn(shape):
    """through(centre, axis, t0, t1): both ends of the hole open into air."""
    import FreeCAD

    def through(c, a, t0, t1):
        for t in (t0 - 0.05, t1 + 0.05):
            p = FreeCAD.Vector(*_add(c, a, t))
            if shape.isInside(p, 1e-4, True):
                return False
        return True
    return through


def hole_rows(shape):
    """The hole table of a part: [{"id": "A", "d": 4.5, "axis": "z",
    "count": 4, "through": True, "at": [(x, y, z), ...]}], sizes as
    modelled."""
    return group_holes(_cylinder_faces(shape), through=_through_fn(shape))


def _box(shape):
    try:
        bb = shape.optimalBoundingBox(False, False)
    except Exception:                                     # noqa: BLE001
        bb = shape.BoundBox
    return (bb.XMin, bb.YMin, bb.ZMin), (bb.XMax, bb.YMax, bb.ZMax)


def _project(shape, frame):
    """(visible polylines, hidden polylines or None when capped, hidden
    edge count) of one view, in the view's (right, up) coordinates."""
    import FreeCAD
    import TechDraw
    r, u, w = frame
    m = FreeCAD.Matrix(r[0], r[1], r[2], 0, u[0], u[1], u[2], 0, w[0], w[1], w[2], 0,
                       0, 0, 0, 1)
    s = shape.copy()
    s.transformShape(m)                                   # a rotation only
    ex = TechDraw.projectEx(s, FreeCAD.Vector(0, 0, 1))

    def edges(idx):
        out = []
        for i in idx:
            c = ex[i]
            if c is not None and not c.isNull():
                out.extend(c.Edges)
        return out

    def polys(es):
        out = []
        for e in es:
            try:
                pts = (e.discretize(Deflection=DEFLECTION) if e.Length > DEFLECTION
                       else [v.Point for v in e.Vertexes])
            except Exception:                             # noqa: BLE001
                pts = [v.Point for v in e.Vertexes]
            if len(pts) >= 2:
                out.append([(p.x, p.y) for p in pts])
        return out
    vis = edges((0, 1, 3))                                # V, V1 (smooth), VO (outline)
    hid = edges((5, 8))                                   # H, HO
    if len(hid) > HIDDEN_CAP:
        return polys(vis), None, len(hid)
    return polys(vis), polys(hid), len(hid)


# ------------------------------------------------------------------ the sheet
def _t(x, y, text, size=3.0, anchor="start", weight=None, cls=None, rotate=None, extra=""):
    attrs = ['x="%.2f" y="%.2f"' % (x, y), 'font-family="%s"' % FONT,
             'font-size="%g"' % size, 'fill="%s"' % SHEET_INK]
    if anchor != "start":
        attrs.append('text-anchor="%s"' % anchor)
    if weight:
        attrs.append('font-weight="%s"' % weight)
    if cls:
        attrs.append('class="%s"' % cls)
    if rotate is not None:
        attrs.append('transform="rotate(%g %.2f %.2f)"' % (rotate, x, y))
    if extra:
        attrs.append(extra)
    return "<text %s>%s</text>" % (" ".join(attrs), html.escape(str(text)))


def _line(x0, y0, x1, y1, width=THIN_W):
    return ('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%g"/>'
            % (x0, y0, x1, y1, SHEET_INK, width))


def _arrow(x, y, dx, dy):
    """A filled arrow head with its tip at (x, y), pointing along (dx, dy)."""
    n = math.hypot(dx, dy) or 1.0
    dx, dy = dx / n, dy / n
    ln, half = 2.0, 0.6
    bx, by = x - dx * ln, y - dy * ln
    return ('<path d="M %.2f %.2f L %.2f %.2f L %.2f %.2f Z" fill="%s"/>'
            % (x, y, bx - dy * half, by + dx * half, bx + dy * half, by - dx * half, SHEET_INK))


def _dim(x0, y0, x1, y1, value, name, side):
    """A dimension line from (x0, y0) to (x1, y1) with arrow heads and the
    size in mm; side "below" (horizontal) or "left" (vertical)."""
    out = [_line(x0, y0, x1, y1), _arrow(x0, y0, x0 - x1, y0 - y1),
           _arrow(x1, y1, x1 - x0, y1 - y0)]
    text = size_text(value)
    extra = 'data-size="%s" data-value="%.3f"' % (name, value)
    if side == "below":
        out.append(_t((x0 + x1) / 2, y0 - 1.0, text, 3.0, "middle", cls="dim", extra=extra))
    else:
        cx, cy = x0 - 1.0, (y0 + y1) / 2
        out.append(_t(cx, cy, text, 3.0, "middle", cls="dim", rotate=-90, extra=extra))
    return out


def _path(polys, P, stroke, width, dash=None):
    if not polys:
        return ""
    d = []
    for poly in polys:
        pts = [P(x, y) for x, y in poly]
        d.append("M " + " L ".join("%.2f %.2f" % q for q in pts))
    dash_attr = ' stroke-dasharray="%s"' % dash if dash else ""
    return ('<path d="%s" fill="none" stroke="%s" stroke-width="%g" stroke-linecap="round" '
            'stroke-linejoin="round"%s/>' % (" ".join(d), stroke, width, dash_attr))


def sheet_svg(shape, label, product="", sheet=(1, 1), date=None):
    """One A4 landscape drawing sheet of a part, as SVG text."""
    lo, hi = _box(shape)
    size = [hi[i] - lo[i] for i in range(3)]
    views = {}
    for name, frame in FRAMES:
        vis, hid, nhid = _project(shape, frame)
        ia, ib = VIEW_AXES[name]
        views[name] = {"vis": vis, "hid": hid, "nhid": nhid,
                       "x0": lo[ia], "y0": lo[ib], "w": size[ia], "h": size[ib], "ia": ia,
                       "ib": ib}
    fr, tp, rt = views["Front"], views["Top"], views["Right"]
    s = choose_scale((fr["w"], fr["h"]), (tp["w"], tp["h"]), (rt["w"], rt["h"]))
    used_w = 2 * GAP + (fr["w"] + rt["w"]) * s
    used_h = 2 * GAP + (tp["h"] + fr["h"]) * s
    area_w = SHEET_W - 2 * MARGIN - TABLE_W
    area_h = SHEET_H - 2 * MARGIN - TITLE_H
    ox = MARGIN + max(0.0, (area_w - used_w) / 2)
    oy = MARGIN + max(0.0, (area_h - used_h) / 2)
    left = ox + GAP
    tp["left"], tp["top"] = left, oy
    fr["left"], fr["top"] = left, oy + tp["h"] * s + GAP
    rt["left"], rt["top"] = left + fr["w"] * s + GAP, fr["top"]
    try:
        rows = hole_rows(shape)
    except Exception as exc:                              # noqa: BLE001
        _log("holes of %s: %r" % (label, exc))
        rows = None

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" '
           'viewBox="0 0 297 210" data-scale="%g">' % s,
           "<title>%s</title>" % html.escape("%s, drawing sheet" % label),
           '<rect x="0" y="0" width="297" height="210" fill="%s"/>' % PAPER,
           '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" '
           'stroke-width="0.5"/>' % (FRAME_IN, FRAME_IN, SHEET_W - 2 * FRAME_IN,
                                     SHEET_H - 2 * FRAME_IN, SHEET_INK)]
    for name, _frame in FRAMES:
        v = views[name]

        def P(x, y, v=v):
            return (v["left"] + (x - v["x0"]) * s, v["top"] + (v["y0"] + v["h"] - y) * s)
        out.append('<g class="view" data-view="%s">' % name)
        if v["hid"]:
            out.append(_path(v["hid"], P, HIDDEN_INK, HIDDEN_W, HIDDEN_DASH))
        out.append(_path(v["vis"], P, SHEET_INK, VISIBLE_W))
        # each hole's letter on the view that looks along it
        for row in rows or []:
            if LOOKS_ALONG.get(row["axis"]) != name:
                continue
            off = 0.71 * row["d"] / 2 * s + 0.6         # the letter sits outside the hole
            for at in row["at"]:
                x, y = P(at[v["ia"]], at[v["ib"]])
                out.append(_line(x - 1.2, y, x + 1.2, y, THIN_W))
                out.append(_line(x, y - 1.2, x, y + 1.2, THIN_W))
                out.append(_t(x + off, y - off, row["id"], 2.5, cls="hole-mark"))
        bottom = v["top"] + v["h"] * s
        label_y = bottom + (12.5 if name == "Front" else 5.0)
        out.append(_t(v["left"], label_y, name, 3.5, weight="bold", cls="view-name"))
        if v["hid"] is None:
            out.append(_t(v["left"], label_y + 3.5, "hidden lines left out", 2.5,
                          cls="view-note"))
        out.append("</g>")
    # overall sizes: width and height on Front, depth on Top
    fb = fr["top"] + fr["h"] * s
    out += _dim(fr["left"], fb + 7.0, fr["left"] + fr["w"] * s, fb + 7.0, fr["w"], "width",
                "below")
    out += _dim(fr["left"] - 7.0, fb, fr["left"] - 7.0, fr["top"], fr["h"], "height", "left")
    tb = tp["top"] + tp["h"] * s
    out += _dim(tp["left"] - 7.0, tb, tp["left"] - 7.0, tp["top"], tp["h"], "depth", "left")
    for x in (fr["left"], fr["left"] + fr["w"] * s):
        out.append(_line(x, fb + 1.0, x, fb + 8.5))
    for y in (fr["top"], fb):
        out.append(_line(fr["left"] - 1.0, y, fr["left"] - 8.5, y))
    for y in (tp["top"], tb):
        out.append(_line(tp["left"] - 1.0, y, tp["left"] - 8.5, y))
    out += _hole_table(rows)
    out += _title_block(label, product, s, sheet, date)
    out.append("</svg>")
    return "\n".join(x for x in out if x) + "\n"


def _hole_table(rows):
    x0 = SHEET_W - MARGIN - TABLE_W + 5.0
    cols = (x0, x0 + 20.0, x0 + 45.0, x0 + 62.0)
    y = MARGIN + 6.0
    out = [_t(x0, y, "Holes", 4.0, weight="bold")]
    y += 7.0
    if rows is None:
        out.append(_t(x0, y, "The holes could not be measured.", 3.0, cls="no-holes"))
        return out
    if not rows:
        out.append(_t(x0, y, "No holes", 3.0, cls="no-holes"))
        return out
    for x, head in zip(cols, ("Hole", "Size (mm)", "Count", "Through")):
        out.append(_t(x, y, head, 3.0, weight="bold"))
    out.append(_line(x0, y + 1.5, x0 + TABLE_W - 10.0, y + 1.5))
    for row in rows[:MAX_ROWS]:
        y += 5.5
        out.append('<g class="hole-row" data-d="%g" data-axis="%s" data-count="%d" '
                   'data-through="%s">' % (row["d"], row["axis"], row["count"],
                                           "yes" if row["through"] else "no"))
        for x, text in zip(cols, (row["id"], "%g" % row["d"], "%d" % row["count"],
                                  "yes" if row["through"] else "no")):
            out.append(_t(x, y, text, 3.0))
        out.append("</g>")
    if len(rows) > MAX_ROWS:
        y += 5.5
        out.append(_t(x0, y, "and %d more" % (len(rows) - MAX_ROWS), 3.0, cls="more-holes"))
    y += 7.0
    out.append(_t(x0, y, "Sizes are the diameters as modelled.", 2.5))
    return out


def _title_block(label, product, s, sheet, date):
    y0 = SHEET_H - MARGIN - TITLE_H + 5.0
    x0, x1 = FRAME_IN, SHEET_W - FRAME_IN
    when = date or datetime.date.today().isoformat()
    n, of = sheet
    out = [_line(x0, y0, x1, y0, 0.35)]
    cells = (("Part", label), ("Product", product or ""), ("Scale", scale_text(s)),
             ("Units", "mm"), ("Date", when), ("Sheet", "%d of %d" % (n, of)))
    widths = (80.0, 70.0, 30.0, 22.0, 35.0, 30.0)
    x = x0 + 3.0
    for (head, value), w in zip(cells, widths):
        out.append(_t(x, y0 + 6.0, head, 2.5))
        out.append(_t(x, y0 + 13.0, value, 4.0 if head == "Part" else 3.5,
                      weight="bold" if head == "Part" else None,
                      cls="title-%s" % head.lower()))
        x += w
    out.append(_t(x0 + 3.0, y0 + 21.0, "Third-angle projection. Sizes in mm.", 2.5))
    out.append(_t(x1 - 3.0, y0 + 21.0, CREDIT, 2.5, "end"))
    return out


# ------------------------------------------------------------------ time
class TooLong(Exception):
    """The child drawing a sheet was killed: its time was up."""


class TooDetailed(Exception):
    """Drawn in this process, the part is over the cost limit."""


def cost(shape):
    """(faces, freeform faces) of a shape: a freeform face is any face
    that is not a plane, cylinder or cone (spheres, tori, B-splines,
    offset and revolved surfaces), which is what makes projectEx slow."""
    faces = list(shape.Faces)
    free = 0
    for f in faces:
        try:
            if type(f.Surface).__name__ not in _PLAIN_SURFACES:
                free += 1
        except Exception:                                 # noqa: BLE001
            free += 1
    return len(faces), free


def too_detailed(shape):
    """True when the part is over the cost limit (FACE_CAP faces or
    FREEFORM_CAP freeform faces)."""
    n, free = cost(shape)
    return n > FACE_CAP or free > FREEFORM_CAP


def _freecadcmd():
    """The freecadcmd that draws in a child (sandbox.find_freecadcmd), or
    None."""
    try:
        from . import sandbox
        return sandbox.find_freecadcmd()
    except Exception as exc:                              # noqa: BLE001
        _log("freecadcmd: %r" % (exc,))
        return None


def _kill(p):
    try:
        from . import proc_util
        import signal
        proc_util.signal_group(p, getattr(signal, "SIGKILL", 9))
    except Exception:                                     # noqa: BLE001
        try:
            p.kill()
        except Exception:                                 # noqa: BLE001
            pass


_RUNNER = """import importlib.util, sys
spec = importlib.util.spec_from_file_location("atech_drawing_child", %r)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod._child_main(%r)
"""


def _sheet_in_child(shape, label, product, sheet, timeout_s, fc):
    """sheet_svg drawn by `fc` (freecadcmd) in a child process. Raises
    TooLong when the child had to be killed after timeout_s, RuntimeError
    when it failed, OSError when it could not start."""
    d = tempfile.mkdtemp(prefix="atech-draw-")
    try:
        brep = os.path.join(d, "part.brep")
        shape.exportBrep(brep)
        out = os.path.join(d, "sheet.svg")
        job = os.path.join(d, "job.json")
        with open(job, "w", encoding="utf-8") as fh:
            json.dump({"brep": brep, "label": str(label), "product": str(product or ""),
                       "sheet": list(sheet), "out": out,
                       "alarm": int(math.ceil(max(0.0, timeout_s))) + _CHILD_ALARM_S}, fh)
        run = os.path.join(d, "run.py")
        with open(run, "w", encoding="utf-8") as fh:
            fh.write(_RUNNER % (os.path.abspath(__file__), job))
        env = dict(os.environ, HOME=d, TMPDIR=d, QT_QPA_PLATFORM="offscreen")
        if sys.platform == "darwin":
            env["FREECAD_USER_HOME"] = d
        p = subprocess.Popen([fc, run], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=env, cwd=d,
                             start_new_session=True)
        try:
            text, _e = p.communicate(timeout=max(0.01, float(timeout_s)))
        except subprocess.TimeoutExpired:
            _kill(p)
            try:
                p.communicate(timeout=5)
            except Exception:                             # noqa: BLE001
                pass
            raise TooLong()
        text = text.decode("utf-8", "replace")
        if _CHILD_MARK not in text.splitlines() or not os.path.isfile(out):
            tail = [ln for ln in text.splitlines() if ln.strip()][-3:]
            raise RuntimeError("the drawing child failed (exit %s): %s"
                               % (p.returncode, " | ".join(tail)))
        with open(out, encoding="utf-8") as fh:
            return fh.read()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _child_main(job_path):
    """In the child (freecadcmd): draw the job's sheet into its "out"
    file and print _CHILD_MARK. Its own alarm ends it even when the parent
    is gone."""
    with open(job_path, encoding="utf-8") as fh:
        job = json.load(fh)
    try:
        import signal
        if hasattr(signal, "alarm"):
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.alarm(int(job.get("alarm") or 60))
    except Exception:                                     # noqa: BLE001
        pass
    import Part
    shape = Part.Shape()
    shape.read(job["brep"])
    svg = sheet_svg(shape, job["label"], job["product"], sheet=tuple(job["sheet"]))
    _write(job["out"], svg)
    print(_CHILD_MARK, flush=True)


def _until(wall, budget_end, hard, waiting):
    """When a part's child is killed. The last part may run to `hard`
    (the budget plus DRAW_GRACE_S). While `waiting` parts still wait, the
    part must leave PART_RESERVE_S of the budget for each of them (it gets
    PART_FLOOR_S at least), so one very detailed part cannot leave the
    others no time."""
    if waiting <= 0:
        return hard
    return min(hard, max(wall + PART_FLOOR_S, budget_end - PART_RESERVE_S * waiting))


def _draw(shape, label, product, sheet, until, fc):
    """One sheet's SVG text: in a child killed at `until` (time.monotonic)
    when fc is set, else in this process under the cost limit."""
    if fc:
        try:
            return _sheet_in_child(shape, label, product, sheet, until - time.monotonic(), fc)
        except OSError as exc:
            _log("child for %s did not start: %r" % (label, exc))
    if too_detailed(shape):
        raise TooDetailed()
    return sheet_svg(shape, label, product, sheet=sheet)


# ------------------------------------------------------------------ the folders
def parts(doc):
    """The parts that get a sheet: export_tools.agent_parts (the agent's
    bodies), or, for a design no agent built (a saved file opened headless,
    an example), every visible top-level solid that is not Atech hardware."""
    from . import export_tools as et
    objs = et.agent_parts(doc)
    if not objs:
        objs = et.export_targets(doc, "parts")[0]
    return objs


def _bought(label):
    """A part the user buys, not prints (a modelled screw, nut, magnet):
    the Share bill's own test (share.BUY_RE)."""
    try:
        from .share import BUY_RE
    except Exception:                                     # noqa: BLE001
        return False
    return bool(BUY_RE.search(str(label or "").replace("_", " ")))


def _solids(objs):
    """The printed solid parts of objs, sorted by Label."""
    out = []
    for o in objs or []:
        try:
            sh = o.Shape
            if sh.isNull() or not sh.Solids or _bought(o.Label):
                continue
        except Exception:                                 # noqa: BLE001
            continue
        out.append(o)
    return sorted(out, key=lambda o: str(getattr(o, "Label", "") or ""))


def _say(progress, text):
    if progress is None:
        return
    try:
        progress(text)
    except Exception as exc:                              # noqa: BLE001
        _log("progress: %r" % (exc,))


def _write(path, text):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_sheets(objs, folder, product="", budget_s=DRAW_BUDGET_S, progress=None):
    """One sheet per part into folder (made when the first sheet is
    written). Parts are the printed solids of objs (not a modelled screw or
    nut), sorted by Label; above MAX_SHEETS the rest are skipped. No part
    starts once budget_s has passed (wall time, or own time _now); a
    started part is killed at budget_s + DRAW_GRACE_S. progress(text) is
    called before each part. Returns {"written": ["drawings/<Part>.svg",
    ...], "skipped": [(label, why)], "seconds": wall seconds}; why is "took
    too long", "too detailed to draw", "could not be drawn" or "more than
    12 parts"."""
    t0, w0 = _now(), time.monotonic()
    hard = w0 + budget_s + DRAW_GRACE_S
    written, skipped, late = [], [], []
    try:
        items = _solids(objs)
    except Exception as exc:                              # noqa: BLE001
        _log("parts: %r" % (exc,))
        items = []
    draw, rest = items[:MAX_SHEETS], items[MAX_SHEETS:]
    names = file_names([o.Label for o in draw])
    sub = os.path.basename(os.path.normpath(folder)) or "drawings"
    fc = _freecadcmd() if draw and budget_s > 0 else None
    for i, (o, name) in enumerate(zip(draw, names)):
        if _now() - t0 >= budget_s or time.monotonic() - w0 >= budget_s:
            skipped.append((o.Label, "took too long"))
            continue
        _say(progress, "Drawing %d of %d: %s" % (i + 1, len(draw), o.Label))
        try:
            until = _until(time.monotonic(), w0 + budget_s, hard, len(draw) - 1 - i)
            svg = _draw(o.Shape, o.Label, product, (i + 1, len(draw)), until, fc)
            os.makedirs(folder, exist_ok=True)
            _write(os.path.join(folder, name + ".svg"), svg)
            written.append("%s/%s.svg" % (sub, name))
        except TooLong:
            _log("sheet %s: stopped, out of time" % o.Label)
            skipped.append((o.Label, "took too long"))
        except TooDetailed:
            _log("sheet %s: over the cost limit %r" % (o.Label, cost(o.Shape)))
            skipped.append((o.Label, "too detailed to draw"))
        except Exception as exc:                          # noqa: BLE001
            _log("sheet %s: %r" % (o.Label, exc))
            skipped.append((o.Label, "could not be drawn"))
    for o in rest:
        late.append((o.Label, "more than %d parts" % MAX_SHEETS))
    return {"written": written, "skipped": skipped + late,
            "seconds": round(time.monotonic() - w0, 2)}


def pack_extra(doc, product="", budget_s=PACK_DRAW_BUDGET_S, progress=None):
    """{"drawings/<Part>.svg": (what, writer(path))} for product.write_pack.
    The writers share one deadline that starts at the first writer call: a
    writer called after it writes nothing (write_pack then leaves the file
    out of the list) and removes that part's sheet of an earlier pack in the
    same folder, so an old drawing is never listed as this pack's. A part
    started before the deadline is killed at the deadline plus
    DRAW_GRACE_S, so all the writers together block for at most budget_s
    + DRAW_GRACE_S and a child's clean-up. Parts are numbered in the order
    write_pack calls the writers (sorted paths)."""
    try:
        draw = _solids(parts(doc))[:MAX_SHEETS]
    except Exception as exc:                              # noqa: BLE001
        _log("pack parts: %r" % (exc,))
        return {}
    names = file_names([o.Label for o in draw])
    pairs = sorted(zip(draw, names), key=lambda p: os.path.join("drawings", p[1] + ".svg"))
    clock = {"deadline": None, "wall": None, "hard": None, "fc": None}
    out = {}

    def drop(path):
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError as exc:
            _log("old sheet %s: %r" % (path, exc))

    for i, (o, name) in enumerate(pairs):
        def writer(path, o=o, i=i):
            now, wall = _now(), time.monotonic()
            if clock["deadline"] is None:
                clock["deadline"] = now + budget_s
                clock["wall"] = wall + budget_s
                clock["hard"] = wall + budget_s + DRAW_GRACE_S
                clock["fc"] = _freecadcmd() if budget_s > 0 else None
            if now >= clock["deadline"] or wall >= clock["wall"]:
                _log("sheet %s: out of time" % o.Label)
                drop(path)
                return
            _say(progress, "Drawing %d of %d: %s" % (i + 1, len(pairs), o.Label))
            try:
                until = _until(time.monotonic(), clock["wall"], clock["hard"],
                               len(pairs) - 1 - i)
                _write(path, _draw(o.Shape, o.Label, product, (i + 1, len(pairs)),
                                   until, clock["fc"]))
            except TooLong:
                _log("sheet %s: stopped, out of time" % o.Label)
                drop(path)
            except TooDetailed:
                _log("sheet %s: over the cost limit %r" % (o.Label, cost(o.Shape)))
                drop(path)
            except Exception as exc:                      # noqa: BLE001
                _log("sheet %s: %r" % (o.Label, exc))
                drop(path)
        out[os.path.join("drawings", name + ".svg")] = (
            "the drawing of %s: three views, sizes and holes" % o.Label, writer)
    return out
