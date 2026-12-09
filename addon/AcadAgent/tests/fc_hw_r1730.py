"""R1730 under freecadcmd: atech_hw's calls and fixtures, measured.

Run by test_hw_r1730.py. Every clearance a fixture claims is measured here
by a probe of its own: the module (or the board) moved by the clearance
less 0.05 must not touch what the fixture built, moved by the clearance
plus 0.05 it must. Every fixture is then broken on purpose (hw._SABOTAGE)
and its own check must refuse it. The last line is ATECH_HW_R1730=<number
of failed checks>.
"""
import contextlib
import io
import math
import os
import re
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
REPO = os.path.dirname(os.path.dirname(ADDON))
for p in (KIT, ADDON, os.path.join(REPO, "projects"), os.path.join(ADDON, "projects")):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("ATECH_ARTIFACTS", os.path.join(REPO, "models"))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import atech_cad as cad  # noqa: E402
import atech_fit  # noqa: E402
import atech_hw as hw  # noqa: E402
import atech_ports as ap  # noqa: E402
import p2p_plan as P  # noqa: E402

V = App.Vector
FAIL = []
PROOFS = os.path.join(HERE, "data", "hw_r1730")


def check(name, ok, detail=""):
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAIL.append(name)


def raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except Exception as exc:                            # noqa: BLE001
        return exc
    return None


@contextlib.contextmanager
def sabotage(**kw):
    hw._SABOTAGE.update(kw)
    try:
        yield
    finally:
        for k in kw:
            hw._SABOTAGE.pop(k, None)


def box_of(obj):
    bb = ap.bbox(obj)
    return Part.makeBox(bb.XLength, bb.YLength, bb.ZLength, V(bb.XMin, bb.YMin, bb.ZMin))


def moved(shape, v, by):
    s = shape.copy()
    s.translate(V(*v) * float(by))
    return s


def touches(a, b):
    return a.common(b).Volume > 1e-4


def free_travel(shape, other, v, want, tol=0.05):
    """True when `shape` moved along v by want - tol is clear of `other`
    and moved by want + tol touches it: the gap that way is want."""
    return (not touches(moved(shape, v, want - tol), other)
            and touches(moved(shape, v, want + tol), other))


def car_doc():
    doc = App.newDocument("hw_car")
    hw.use_plan(os.path.join(PROOFS, "car"))
    hw.board(doc, lie="flat", at=(0, 0, 21.8), usb="-Y")
    hw.seat_all(doc)
    return doc


# ---------------------------------------------------------------- board
def t_board():
    doc = App.newDocument("hw_board")
    hw.use_plan(os.path.join(PROOFS, "car"))
    b = hw.board(doc, lie="flat", at=(5.0, -3.0, 20.0))
    bb = b.Mesh.BoundBox
    check("board: flat - its middle at x 5, y -3 (measured from the mesh)",
          abs((bb.XMin + bb.XMax) / 2 - 5.0) < 0.01 and abs((bb.YMin + bb.YMax) / 2 + 3.0) < 0.01,
          bb)
    check("board: flat - its underside 2.5 under the PCB top at z 20 (board_y)",
          abs(bb.ZMin - (20.0 + atech_fit.value("board_y")[0])) < 0.01, bb.ZMin)
    pl = App.Placement(b.Placement)
    hw.board(doc, lie="flat", at=(5.0, -3.0, 20.0))
    check("board: idempotent", b.Placement.isSame(pl, 1e-9))
    hw.seat_all(doc)
    exc = raises(hw.board, doc, lie="flat", at=(0.0, 0.0, 20.0))
    check("board: moving a board that carries modules is refused",
          isinstance(exc, hw.HwError) and "seat_all" in str(exc), exc)
    App.closeDocument(doc.Name)
    doc = App.newDocument("hw_board2")
    b = hw.board(doc, lie="landscape", at=(0, 0, 60))
    bb = b.Mesh.BoundBox
    check("board: landscape - long side across (X), modules toward -Y",
          bb.XLength > 119 and bb.ZLength < 61 and bb.YMin > -5, bb)
    m = hw.seat(doc, "motor_l")
    check("board: a seated module faces -Y on a landscape board",
          ap.bbox(m).YMax < 0.5, ap.bbox(m))
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- seating
def t_seat_all():
    doc = car_doc()
    objs = hw.objects(doc)
    plan = hw.plan()
    for m in plan["modules"]:
        if m["link"] != "board":
            continue
        o = objs.get(m["id"])
        check("seat_all: %s on its planned port %s" % (m["id"], m["ports"]),
              o is not None and sorted(int(n) for n in o.AtechPorts) == m["ports"]
              and o.Label == m["id"])
    res = ap.check(doc)
    seated = [o for o in objs.values() if o.AtechJoint == "prismatic"]
    check("seat_all: ap.check finds every one seated",
          all(res[o.Name]["seated"]["verdict"] == ap.PASS for o in seated),
          {o.Label: res[o.Name]["seated"]["verdict"] for o in seated})
    exc = raises(hw.seat, doc, "eye")
    check("seat: a cabled module is refused, named hw.mount",
          isinstance(exc, hw.HwError) and "hw.mount" in str(exc), exc)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- mount
def t_mount():
    import atech_geom as G
    doc = car_doc()
    H = 21.8
    lamp, cables = hw.mount(doc, "lamp_l", at=(-33.0, 86.0, H + 24.0), face="+Y", cable="-Z")
    c = cables[0]
    check("mount: ribbon within the stock cable's reach (p2p_plan)",
          c.AtechCableLength <= P.cable_reach_mm(), c.AtechCableLength)
    res = ap.check(doc)[lamp.Name]
    check("mount: ap.check - connected and free of the rest",
          res["seated"]["verdict"] == ap.PASS and res["interference"]["verdict"] == ap.PASS,
          ap.first_why(res))
    items = [{"name": c.Name, "label": c.Label, "shape": c.Shape, "role": None}]
    items += [{"name": o.Name, "label": o.Label, "mesh": o.Mesh,
               "role": getattr(o, "AtechRole", None)} for o in doc.Objects
              if o.TypeId == "Mesh::Feature"]
    hits, _note = G.overlaps(items)
    check("mount: ./check's own overlap test finds the ribbon in nothing", not hits, hits)
    ends = ap.cable_ends(doc, "light", 1, lamp.Placement)
    inside = [c.Shape.isInside(V(*ends[0][k]), 1e-3, True) for k in ("start", "end")]
    check("cable_ends: the made ribbon runs through its start and end points", all(inside),
          inside)
    # the reach, before and as an error
    r = hw.reach(doc, "lamp_r")
    check("reach: the plug's point and the reach", r["reach_mm"] == P.cable_reach_mm()
          and r["free_mm"] < r["reach_mm"] and r["out"] == "+X", r)
    exc = raises(hw.mount, doc, "lamp_r", at=(33.0, 150.0, H + 24.0), face="+Y", cable="-Z")
    msg = str(exc)
    check("mount: too far is a ReachError with the numbers and the move",
          isinstance(exc, hw.ReachError) and "%.0f mm of route" % P.cable_reach_mm() in msg
          and "Move the module at least" in msg and "plug is at (" in msg, msg[:300])
    check("mount: nothing is left of the refused module", "lamp_r" not in hw.objects(doc))
    App.closeDocument(doc.Name)


def t_mount_routes_round():
    """A post where the straight ribbon ran: the router goes round it;
    told about nothing (sabotage) every try meets the post and mount
    refuses."""
    doc = car_doc()
    H = 21.8
    at = (-33.0, 86.0, H + 24.0)
    _m, straight = hw.mount(doc, "lamp_l", at=at, face="+Y", cable="-Z")
    S = straight[0].Shape
    q = min((v.Point for v in S.Vertexes), key=lambda p: abs(p.y - 68.0) + abs(p.z - (H + 4.0)))
    post = Part.makeCylinder(3.0, 10.0, V(q.x, 68.0, H - 3.0))
    check("mount: the post stands where the straight ribbon ran",
          S.common(post).Volume > 1.0, S.common(post).Volume)
    # sabotage: the ribbon through the post, measured the way mount measures
    ends = ap.cable_ends(doc, "light", 1, _m.Placement)
    _rows, worst = hw._ribbon_clearance(straight[0], ends[0],
                                        [("post", "part", hw._tris_of_shape(post))])
    check("mount sabotage: a ribbon through the post is measured as such",
          worst is not None and worst[0] == "post"
          and worst[1] < atech_fit.value("ribbon_gap"), worst)
    ap.remove(doc, 1)
    _lamp, cables = hw.mount(doc, "lamp_l", at=at, face="+Y", cable="-Z", avoid=[post])
    d = cables[0].Shape.distToShape(post)[0]
    check("mount: routed round the post, >= ribbon_gap off it",
          d >= atech_fit.value("ribbon_gap") - 1e-6,
          "%.2f mm, %.1f mm long" % (d, cables[0].AtechCableLength))
    ap.remove(doc, 1)
    with sabotage(no_route=True):
        try:
            _l2, c2 = hw.mount(doc, "lamp_l", at=at, face="+Y", cable="-Z", avoid=[post])
            got = c2[0].Shape.distToShape(post)[0]
        except hw.HwError as exc:
            got = str(exc)[:200]
    check("mount, router blind to the post: never a ribbon in it (refused, or clear of it)",
          isinstance(got, str) or got >= atech_fit.value("ribbon_gap") - 1e-6, got)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- pocket
def t_pocket():
    doc = car_doc()
    H = 21.8
    lamp, _c = hw.mount(doc, "lamp_l", at=(-33.0, 86.0, H + 24.0), face="+Y", cable="-Z")
    r = hw.pocket(doc, "lamp_l", enters="+Z")
    f = r["frame"]
    mod = box_of(lamp)
    c = atech_fit.value("pocket_clear")
    for v in ((1, 0, 0), (-1, 0, 0), (0, -1, 0)):
        check("pocket: free travel %s %.2f (pocket_clear, P)" % (v, c),
              free_travel(mod, f, v, c))
    check("pocket: the floor `stop` under it", free_travel(mod, f, (0, 0, -1),
                                                          atech_fit.value("stop")))
    check("pocket: open toward +Z (it goes in from above)",
          not touches(moved(mod, (0, 0, 1), 40.0), f))
    p0 = V(-33.0, ap.bbox(lamp).YMax + 0.05, H + 24.0)
    ray = f.common(Part.makeLine(p0, p0 + V(0, 10, 0)))
    check("pocket: the face looks out through the frame (a ray meets nothing)",
          not ray.Edges, [e.Length for e in ray.Edges])
    check("pocket: a cap for the part that closes it, `stop` over the module",
          r["cap"] is not None and free_travel(mod, r["cap"], (0, 0, 1), atech_fit.value("stop")))
    with sabotage(pocket_shrink=0.5):
        exc = raises(hw.pocket, doc, "lamp_l", enters="+Z")
    check("pocket sabotage: a 0.4 cavity is measured and refused",
          isinstance(exc, hw.HwError) and "pocket_clear" in str(exc), exc)
    with sabotage(corner_grow=2.0):
        exc = raises(hw.pocket, doc, "lamp_l", enters="+Z")
    check("pocket sabotage: corners rounder than the module's are refused",
          isinstance(exc, hw.HwError) and "corners" in str(exc), exc)
    with sabotage(skip_face=True):
        exc = raises(hw.pocket, doc, "lamp_l", enters="+Z")
    check("pocket sabotage: a frame left closed over the face is measured and refused",
          isinstance(exc, hw.HwError) and "working face" in str(exc), exc)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- board cradle
def t_board_cradle():
    doc = car_doc()
    b = ap.board_object(doc)
    r = hw.board_cradle(doc)
    tray = r["tray"]
    bb = b.Mesh.BoundBox
    c = atech_fit.value("board_recess_clear")
    # the board's box, 5 mm short at each end so only the flat walls count
    core_x = Part.makeBox(bb.XLength, bb.YLength - 10.0, 1.5, V(bb.XMin, bb.YMin + 5.0, bb.ZMin + 0.6))
    core_y = Part.makeBox(bb.XLength - 10.0, bb.YLength, 1.5, V(bb.XMin + 5.0, bb.YMin, bb.ZMin + 0.6))
    for v, core in (((1, 0, 0), core_x), ((-1, 0, 0), core_x), ((0, 1, 0), core_y),
                    ((0, -1, 0), core_y)):
        check("board_cradle: free travel %s %.2f (board_recess_clear, P)" % (v, c),
              free_travel(core, tray, v, c))
    under = Part.makeBox(bb.XLength - 10, bb.YLength - 10, 0.5, V(bb.XMin + 5, bb.YMin + 5, bb.ZMin))
    check("board_cradle: the board rests on the floor (gap 0)",
          not touches(under, tray) and touches(moved(under, (0, 0, -1), 0.05), tray))
    gap = atech_fit.value("module_floor_gap")
    for o in hw.objects(doc).values():
        d = tray.distToShape(box_of(o))[0]
        check("board_cradle: %s's underside %.2f over it (>= module_floor_gap)" % (o.Label, d),
              d >= gap - 0.02)
    for what, sh in hw.keepout(doc):
        if what.startswith("slide"):
            check("board_cradle: %s's way in is free" % what, tray.common(sh).Volume < 1e-3)
    with sabotage(recess_shrink=0.4):
        exc = raises(hw.board_cradle, doc)
    check("board_cradle sabotage: a 0.2 recess is measured and refused",
          isinstance(exc, hw.HwError) and "board_recess_clear" in str(exc), exc)
    with sabotage(cradle_raise=0.5):
        exc = raises(hw.board_cradle, doc)
    check("board_cradle sabotage: walls up into the modules' undersides are refused",
          isinstance(exc, hw.HwError) and "slide in" in str(exc), exc)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- usb-c
def t_usbc():
    doc = car_doc()
    usb = hw.objects(doc)["power"]
    ub = ap.bbox(usb)
    wall = Part.makeBox(60.0, 2.0, 40.0, V(-30.0, ub.YMin - 4.0, ub.ZMin - 12.0))
    r = hw.usbc_opening(doc, wall)
    cut = r["wall"]
    d, u, w, mouth, cu, cw, _s = hw._usbc_mouth(doc, usb)
    pw, ph = atech_fit.value("usbc_plug_body")
    rb = atech_fit.value("usbc_r") - 0.5 * (atech_fit.value("usbc_open")[1] - ph)
    body = hw._rprism((u, w, d), (cu - pw / 2, cw - ph / 2, mouth + 0.05),
                      (cu + pw / 2, cw + ph / 2, mouth + 25.0), rb)
    check("usbc_opening: a USB-IF plug body (12.35 x 6.5) goes in, touching nothing",
          not touches(body, cut))
    W, Hh = atech_fit.value("usbc_open")
    case = box_of(usb)
    case = case.cut(Part.makeBox(100, 0.3, 100, V(-50, ub.YMin - 0.05, -50)))   # not the
    # receptacle's 0.25 that stands proud into the opening
    big = hw._box((u, w, d), (cu - W / 2 - 0.2, cw - 0.5, mouth + 0.05),
                  (cu + W / 2 + 0.2, cw + 0.5, mouth + 25.0))
    check("usbc_opening: no wider than usbc_open (+0.2 meets the wall)", touches(big, cut))
    check("usbc_opening: the module's case stands `stop` off the lands (measured)",
          r["report"]["lands"] >= 1 and free_travel(case, cut, (0, -1, 0),
                                                    atech_fit.value("stop")), r["report"])
    with sabotage(usbc_shrink=1.5):
        exc = raises(hw.usbc_opening, doc, wall)
    check("usbc_opening sabotage: a 12 x 6 opening is measured against the plug and refused",
          isinstance(exc, hw.HwError) and "plug body" in str(exc), exc)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- motor saddle
def t_saddle():
    doc = car_doc()
    mot = hw.objects(doc)["motor_l"]
    r = hw.motor_saddle(doc, "motor_l")
    s = r["saddle"]
    sh = cad.motor_shaft(mot)
    face = sh["tip"] - sh["axis"] * sh["length"]
    gb = ap.bbox(mot)
    gear = Part.makeBox(abs(face.x - (-30.0)) - 1.0, gb.YLength, gb.ZLength,
                        V(face.x + 0.5, gb.YMin, gb.ZMin))
    check("motor_saddle: `stop` under the gearbox",
          free_travel(gear, s, (0, 0, -1), atech_fit.value("stop")))
    check("motor_saddle: it ends at the gearbox's face (the shaft is free)",
          s.BoundBox.XMin >= face.x - 1e-3, (s.BoundBox.XMin, face.x))
    check("motor_saddle: the strap goes over it, `stop` above",
          free_travel(gear, r["strap"], (0, 0, 1), atech_fit.value("stop")))
    corr = [x for w, x in hw.keepout(doc) if w == "slide motor_l"][0]
    check("motor_saddle: the motor's way in is free", s.common(corr).Volume < 1e-3)
    with sabotage(saddle_lift=0.3):
        exc = raises(hw.motor_saddle, doc, "motor_l")
    check("motor_saddle sabotage: a saddle up into the gearbox is refused",
          isinstance(exc, hw.HwError) and "stop" in str(exc), exc)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- stop wall
def t_stop_wall():
    doc = App.newDocument("hw_gadget")
    hw.use_plan(os.path.join(PROOFS, "gadget"))
    hw.board(doc, lie="landscape", at=(0, 0, 57.0))
    hw.seat_all(doc)
    scr = hw.objects(doc)["display"]
    r = hw.stop_wall(doc, "display", part="front")
    check("stop_wall: `stop` off the screen's outboard face (it slides in from +Z)",
          free_travel(box_of(scr), r["wall"], (0, 0, 1), atech_fit.value("stop")))
    exc = raises(hw.stop_wall, doc, "display", part="back")
    check("stop_wall: on a part that goes in before the module, refused",
          isinstance(exc, hw.HwError) and "before" in str(exc), exc)
    exc = raises(hw.stop_wall, doc, "power")
    check("stop_wall: the USB-C module is sent to usbc_opening",
          isinstance(exc, hw.HwError) and "usbc_opening" in str(exc), exc)
    with sabotage(stop_shift=0.5):
        exc = raises(hw.stop_wall, doc, "display", part="front")
    check("stop_wall sabotage: a wall into the module is refused",
          isinstance(exc, hw.HwError), exc)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- keep-outs
def t_keepout():
    doc = car_doc()
    H = 21.8
    hw.mount(doc, "lamp_l", at=(-33.0, 86.0, H + 24.0), face="+Y", cable="-Z")
    rows = dict(hw.keepout(doc))
    mot = hw.objects(doc)["motor_l"]
    s = mot.AtechSlideAxis
    travel = mot.AtechSlideOut

    def swept_inside(corr, obj, k):
        pts = [p for p in obj.Mesh.Points][::7]
        for t in [travel * i / 4.0 for i in range(5)]:
            for p in pts:
                q = V(p.x, p.y, p.z) - s * t * k
                if not corr.isInside(q, 1e-3, True):
                    return False
        return True
    check("keepout: motor_l pulled back its whole travel stays in its corridor",
          swept_inside(rows["slide motor_l"], mot, 1.0), travel)
    with sabotage(keepout_short=55.0):
        short = dict(hw.keepout(doc))["slide motor_l"]
    check("keepout sabotage: a corridor 55 mm short - the motor's way out leaves it",
          not swept_inside(short, mot, 1.0))
    corrs = hw._plug_corridors(doc, hw.objects(doc)["lamp_l"])
    tr = corrs[0][2]
    check("keepout: the plug's travel is measured (it clears the board), not typed",
          8.0 < tr < 25.0 and "plug lamp_l p1" in rows, "%.2f mm" % tr)
    check("keepout: the USB-C plug's room in front of port 8", "usbc plug" in rows)
    seq = hw.order()
    only = dict(hw.keepout(doc, "body"))
    check("keepout(part): a part after every module keeps only the USB-C plug's room",
          list(only) == ["usbc plug"] and seq.index("body") > seq.index("lamp_r"), list(only))
    blk = Part.makeBox(20, 40, 6, V(-60, 10, H + 2))
    got = hw.clear(doc, blk, "chassis")
    check("clear: a block in motor_l's way is cut, nothing of the corridor left",
          got.Volume < blk.Volume - 1.0 and got.common(rows["slide motor_l"]).Volume < 1e-3,
          (blk.Volume, got.Volume))
    far = Part.makeBox(5, 5, 5, V(200, 200, 200))
    check("clear: a block in nobody's way comes back as it was", hw.clear(doc, far) is far)
    App.closeDocument(doc.Name)


# ---------------------------------------------------------------- kit drift
def t_drift_boss():
    import atech_detail as det
    case = Part.makeBox(40, 40, 22).cut(Part.makeBox(36, 36, 22, V(2, 2, 2)))
    for size, d in (("M2", 2.0), ("M3", 3.0)):
        s = det.screw_boss(case, (20, 20, 18), "-Z", size, ribs=0)
        ring = s.common(Part.makeBox(40, 40, 1, V(0, 0, 10))).cut(
            Part.makeBox(40, 40, 1, V(0, 0, 10)).cut(Part.makeBox(30, 30, 1, V(5, 5, 10))))
        bb = ring.BoundBox
        od = bb.XLength
        check("screw_boss %s: measured OD %.2f = atech_fit.boss_od %.2f (max(2.5d, 5))"
              % (size, od, atech_fit.boss_od(d)), abs(od - atech_fit.boss_od(d)) < 0.02)
    keep = atech_fit.FIT["boss_od_rule"]
    atech_fit.FIT["boss_od_rule"] = ("max(2.2d, 4.0)", keep[1], keep[2])
    try:
        s = det.screw_boss(case, (20, 20, 18), "-Z", "M3", ribs=0)
        ring = s.common(Part.makeBox(40, 40, 1, V(0, 0, 10))).cut(
            Part.makeBox(40, 40, 1, V(0, 0, 10)).cut(Part.makeBox(30, 30, 1, V(5, 5, 10))))
        check("screw_boss sabotage: the table's rule changed - the measured OD no longer "
              "the printed rule's", abs(ring.BoundBox.XLength - 7.5) > 0.5,
              ring.BoundBox.XLength)
    finally:
        atech_fit.FIT["boss_od_rule"] = keep


def t_drift_snap():
    case = Part.makeBox(60, 40, 30).cut(Part.makeBox(56, 36, 30, V(2, 2, 2)))
    lid = Part.makeBox(60, 40, 3, V(0, 0, 30))

    def strain(**kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cad.snap_fit_pair(case, lid, count=4, **kw)
        m = re.search(r"bending strain to clear a hook ([0-9.]+) %", buf.getvalue())
        return float(m.group(1)) if m else None
    limit = 100 * atech_fit.value("snap_strain")[atech_fit.value("material")]
    got = strain()
    check("snap_fit_pair: by default within the table's %s strain (%.2f %%)"
          % (atech_fit.value("material"), limit), got is not None and got <= limit + 1e-6, got)
    got = strain(max_strain=None)
    check("snap_fit_pair sabotage: with no limit the default beam bends past the table",
          got is not None and got > limit, got)


def t_drift_split():
    outer = Part.makeBox(50, 40, 30)
    body = cad.shell(outer, 2.0, cad.faces_at(outer, "+Z"))
    body = cad.fuse_one(body, Part.makeBox(50, 40, 2, V(0, 0, 28)).cut(
        Part.makeBox(30, 20, 2, V(10, 10, 28))))
    lo, up = cad.split(body, "Z", at=15.0, lip=1.5)
    want = atech_fit.value("lip_loose")
    ok = not touches(lo, up)
    for v in ((1, 0, 0), (0, 1, 0)):
        ok = ok and free_travel(up, lo, v, want, tol=0.04)
    check("split: the groove leaves lip_loose %.2f round the lip (measured)" % want, ok)


CASES = (t_board, t_seat_all, t_mount, t_mount_routes_round, t_pocket, t_board_cradle,
         t_usbc, t_saddle, t_stop_wall, t_keepout, t_drift_boss, t_drift_snap, t_drift_split)
only = os.environ.get("HW_ONLY")
for fn in CASES:
    if only and fn.__name__ not in only.split(","):
        continue
    try:
        fn()
    except Exception:                                   # noqa: BLE001
        traceback.print_exc()
        check(fn.__name__, False, "raised")

print("ATECH_HW_R1730=%d" % len(FAIL))
if FAIL:
    print("FAILED: " + ", ".join(FAIL))
