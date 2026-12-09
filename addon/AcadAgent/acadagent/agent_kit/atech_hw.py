"""atech_hw - the Atech hardware, placed from the product plan (R1730).

    import atech_hw as hw

model.py used to place the hardware by hand: ap.seat on port numbers it
typed, ap.cable with waypoints it typed, pockets drawn as raw boxes at
clearances it remembered. Here the PLAN (plan.json beside model.py,
p2p_plan) fixes the modules, their ports, which are plugged into the board
and which sit on a cable, and the parts; this file turns it into hardware
that is right by construction. model.py only says WHERE things go and what
the product looks like:

    board = hw.board(doc, lie="flat", at=(0, 0, 12))    # where the board is
    hw.seat_all(doc)                                    # every "board" module
    r = hw.reach(doc, "eye")                            # before choosing `at`
    eye, ribbons = hw.mount(doc, "eye", at=(30, -95, 20), face="-Y")
    cradle = hw.board_cradle(doc)["tray"]               # holds the board
    hold = hw.pocket(doc, "eye", enters="+Z")           # holds the eye
    body = hw.usbc_opening(doc, body)["wall"]           # the plug gets in
    chassis = hw.clear(doc, chassis, "chassis")         # the ways in stay free

Every call checks what it made and says so in one printed line (hw.report()
gives them all); a call that cannot do its job raises HwError with the
numbers and what to change. No number here is typed in: fit values come
from atech_fit (cad.fit, tags P / A / CAD with their sources), hardware
from atech_ports' measurements, the cable's reach from p2p_plan.

THE CALLS
    use_plan(src=None)        read plan.json (or a dict); refuse an unsettled one
    plan(), module(id)        the plan in force, one of its modules
    board(doc, lie, at, face, usb)  the board placed; idempotent
    seat(doc, id), seat_all(doc)    plan modules on their planned ports
    reach(doc, id)            where a cabled module's ribbon leaves the board
    mount(doc, id, at, face, cable, via, keep_in, avoid)
                              a cabled module placed, cabled from the free
                              port its ribbon reaches best, the ribbon routed
                              and measured against the stock cable's reach
    port_choices(doc, id)     the ports a cabled module may be cabled from
    keepout(doc, part), clear(doc, shape, part)
                              the volumes that must stay empty for assembly
    fitted_after()            the plan's parts that go on after a module
    pocket(doc, id, enters)   holds a cabled module (printed clearance)
    board_cradle(doc)         holds the board (printed recess clearance)
    usbc_opening(doc, wall)   the USB-C plug's way in through a wall
    motor_saddle(doc, id)     under a dc_motor's gearbox, its shaft free
    stop_wall(doc, id, part)  keeps a seated module from sliding off
    report()                  every measured line so far

A cable channel or clip is NOT here (R1730 left it out): route ribbons with
mount(), keep them clear with clear(), and hold a long one with a rib.

Plain Python at import time: FreeCAD, atech_ports and atech_cad are loaded
when a call needs them, so the plan and routing parts can be tested
without FreeCAD.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

#: where hw.report() keeps its lines (cleared by use_plan)
_REPORT = []
#: R1730 sabotage switches for the tests: each breaks one construction so
#: its own check is seen to fail. Never set outside tests.
_SABOTAGE = {}
#: routing grid (mm), the largest grid looked at, and the free room a
#: ribbon's centre line keeps from things (its half width + a gap)
ROUTE_VOXEL = 2.5
ROUTE_MAX_CELLS = 260000
ROUTE_MARGIN = 26.0
ROUTE_CARVE = 10.0
#: corridors grow this little below a module: a cradle or saddle under it
#: (its stop gap) does not block it sliding in on its own underside
CORRIDOR_UNDER = 0.1


class HwError(ValueError):
    """A hardware call could not do its job; the message says what and how
    to fix it."""


class PlanError(HwError):
    """plan.json is missing, unsettled or wrong."""


class ReachError(HwError):
    """A cabled module stands further from its port than the cable reaches."""


# ------------------------------------------------------------------ kit
def _kit(name):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return __import__(name)


def _np():
    import numpy as np
    return np


def _fit(key):
    return _kit("atech_fit").value(key)


def _say(line):
    _REPORT.append(line)
    print("hw: " + line)


def report():
    """Every line the hw calls printed so far (what they measured)."""
    return list(_REPORT)


# ------------------------------------------------------------------ plan
_STATE = {"plan": None, "key": None, "where": ""}


def _folder():
    s = os.environ.get("ATECH_CHECK_SCRIPT")
    if s:
        return os.path.dirname(os.path.abspath(s))
    return os.getcwd()


def _settle(raw, where):
    """The plan as the build must follow it, or PlanError: the ports and
    the power module as plan.json gives them (assign_ports must change
    nothing), and no error in p2p_plan.problems."""
    P = _kit("p2p_plan")
    if not raw:
        raise PlanError("there is no plan.json in %s: the hardware is placed from "
                        "the product plan. Write plan.json first (p2p_plan)." % where)
    settled, changes = P.assign_ports(raw)
    have = {m["id"] for m in raw["modules"]}
    added = [m for m in settled["modules"] if m["id"] not in have]
    if added and raw["mode"] == P.PRODUCT:
        changes = list(changes) + [
            "the plan has no USB-C module: add {\"id\": \"%s\", \"module\": \"usbc\", "
            "\"link\": \"board\", \"ports\": [%d], \"part\": ...}" % (
                added[0]["id"], P.USBC_PORT)]
    if changes:
        raise PlanError("plan.json in %s is not settled: %s. Save the plan with its "
                        "ports decided (p2p_plan.assign_ports) and build from that."
                        % (where, "; ".join(changes)))
    errs = P.errors(settled)
    if errs:
        raise PlanError("plan.json in %s has %d error%s: %s" % (
            where, len(errs), "" if len(errs) == 1 else "s", "; ".join(
                "%s %s" % (e["text"], e["fix"]) for e in errs[:4])))
    return settled


def use_plan(src=None):
    """Read the plan the hardware follows: a folder holding plan.json
    (default: model.py's folder - ATECH_CHECK_SCRIPT - else the current
    one) or a plan dict. Returns the settled plan; PlanError when it is
    missing, its ports are not decided, or it has errors."""
    P = _kit("p2p_plan")
    del _REPORT[:]
    if isinstance(src, dict):
        plan = _settle(P.clean(src), "the plan given to hw.use_plan")
        _STATE.update(plan=plan, key=("dict", id(src)), where="hw.use_plan")
        return plan
    folder = src or _folder()
    path = os.path.join(folder, P.PLAN_FILE)
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        key = (path, None)
    plan = _settle(P.load(folder), folder)
    _STATE.update(plan=plan, key=key, where=folder)
    return plan


def plan():
    """The plan in force (read again when plan.json changed)."""
    key = _STATE["key"]
    if _STATE["plan"] is not None and key and key[0] != "dict":
        try:
            if os.path.getmtime(key[0]) != key[1]:
                return use_plan(os.path.dirname(key[0]))
        except OSError:
            pass
    if _STATE["plan"] is None:
        return use_plan()
    return _STATE["plan"]


def module(mid):
    """The plan's module record for id `mid`."""
    p = plan()
    for m in p["modules"]:
        if m["id"] == mid:
            return m
    raise PlanError("the plan has no module \"%s\" (it has: %s)" % (
        mid, ", ".join(m["id"] for m in p["modules"]) or "none"))


def part_id(name, p=None):
    """The plan id a part is meant by: `name` itself when it is an id of
    the plan (a part, a module or "board"), else the id of the part whose
    name or label it is ("Chassis", "Body shell", "Body_Shell" for the
    part "body"; a numbered label such as "Wheel_2" for "wheel"). None
    stays None; a name that is nothing of the plan comes back as it is
    (the caller says what the plan has). R1757, MEASURED: the builder
    wrote hw.clear(doc, chassis, "Chassis") for the part "chassis" and
    lost two checks to it."""
    if name is None:
        return None
    P = _kit("p2p_plan")
    p = p or plan()
    ids = [q["id"] for q in p["parts"]] + [m["id"] for m in p["modules"]] + [P.BOARD_ID]
    text = str(name)
    if text in ids:
        return text
    low = {i.lower(): i for i in ids}
    if text.lower() in low:
        return low[text.lower()]
    want = P.norm_label(text)
    for q in p["parts"]:
        lab = P.norm_label(q["name"])
        if want == lab or want == P.norm_label(q["id"]) or (
                want.startswith(lab) and want[len(lab):].isdigit()):
            return q["id"]
    return text


def order(p=None):
    """The plan's whole assembly order (p2p_plan.full_order)."""
    return _kit("p2p_plan").full_order(p or plan())


def part_labels(pid, p=None):
    """The labels model.py gives the plan part `pid`: Body, or Screw_1 ..
    Screw_4 for a part with a count."""
    P = _kit("p2p_plan")
    p = p or plan()
    pid = part_id(pid, p)
    for q in p["parts"]:
        if q["id"] == pid:
            base = P.label_for(q["name"])
            if q["count"] > 1:
                return ["%s_%d" % (base, i) for i in range(1, q["count"] + 1)]
            return [base]
    raise PlanError("the plan has no part \"%s\" (it has: %s)" % (
        pid, ", ".join(q["id"] for q in p["parts"])))


def fitted_after(p=None):
    """Labels of the plan's parts that go on after at least one module
    plugged into the board (in full_order): intent.json "fitted_after".
    Each comes after some module, so the module's slide path is not its
    business - and hw.clear(doc, shape, part) keeps the ways in of the
    modules that come after IT free, so it blocks none of them."""
    p = p or plan()
    seq = order(p)
    mods = {m["id"] for m in p["modules"] if m["link"] == "board"}
    out, seen_mod = [], False
    kinds = {q["id"]: q["kind"] for q in p["parts"]}
    for x in seq:
        if x in mods:
            seen_mod = True
        elif seen_mod and kinds.get(x) in ("printed", "bought"):
            out += part_labels(x, p)
    return out


def _before(a, b, p=None):
    """True when `a` goes in before `b` in the plan's order."""
    seq = order(p)
    if a not in seq or b not in seq:
        raise PlanError("the assembly order has no \"%s\"" % (a if a not in seq else b))
    return seq.index(a) < seq.index(b)


# ---------------------------------------------------------- the board
#: lie -> (face, usb): where the modules face and where port 8's edge faces
LIES = {"flat": ("+Z", "-Y"), "upright": ("-Y", "+Z"), "landscape": ("-Y", "+X")}


def _axis(word, what="axis"):
    np = _np()
    if not isinstance(word, str):
        v = np.array(word, float)
        n = np.linalg.norm(v)
        if n < 1e-9:
            raise HwError("%s is a zero vector" % what)
        return v / n
    w = word.strip().upper()
    if len(w) != 2 or w[0] not in "+-" or w[1] not in "XYZ":
        raise HwError("%s is '+X', '-X', '+Y', '-Y', '+Z' or '-Z', not %r" % (what, word))
    v = np.zeros(3)
    v["XYZ".index(w[1])] = 1.0 if w[0] == "+" else -1.0
    return v


def _word(v):
    np = _np()
    k = int(np.argmax(np.abs(v)))
    return ("+" if v[k] > 0 else "-") + "XYZ"[k]


def _ap():
    return _kit("atech_ports")


def _placement(R, t):
    import FreeCAD as App
    m = App.Matrix(float(R[0][0]), float(R[0][1]), float(R[0][2]), float(t[0]),
                   float(R[1][0]), float(R[1][1]), float(R[1][2]), float(t[1]),
                   float(R[2][0]), float(R[2][1]), float(R[2][2]), float(t[2]),
                   0, 0, 0, 1)
    return App.Placement(m)


def _rot(pl):
    np = _np()
    m = pl.toMatrix()
    return np.array([[m.A11, m.A12, m.A13], [m.A21, m.A22, m.A23], [m.A31, m.A32, m.A33]])


def _vec(v):
    np = _np()
    return np.array([v.x, v.y, v.z], float)


def board_point():
    """The board frame point hw.board's `at` names: the board's middle on
    its PCB top (board frame, mm)."""
    bx, bz = _fit("board_x"), _fit("board_z")
    return (0.5 * (bx[0] + bx[1]), 0.0, 0.5 * (bz[0] + bz[1]))


def board(doc, lie="flat", at=(0, 0, 0), face=None, usb=None):
    """The board, placed: its modules facing `face` and its port-8 edge
    (USB-C) facing `usb`, its middle on the PCB top at `at` (world, mm).
    lie gives both at once: "flat" (+Z, -Y: atech_fit's FLAT preset),
    "upright" (-Y, +Z: UPRIGHT_FRONT), "landscape" (-Y, +X). Idempotent;
    moving a board that already carries modules raises (place it first)."""
    np = _np()
    ap = _ap()
    if lie not in LIES:
        raise HwError("hw.board: lie is one of %s, not %r" % (", ".join(LIES), lie))
    f_w = _axis(face or LIES[lie][0], "face")
    u_w = _axis(usb or LIES[lie][1], "usb")
    if abs(float(f_w @ u_w)) > 1e-6:
        raise HwError("hw.board: face %s and usb %s must be at right angles (the USB-C "
                      "edge is an edge of the board, the modules face away from it)"
                      % (_word(f_w), _word(u_w)))
    p = plan()
    if p["mode"] != _kit("p2p_plan").PRODUCT:
        raise PlanError("hw.board: the plan is a shape only (mode \"cad\"): it has no "
                        "board")
    R = np.column_stack([np.cross(f_w, u_w), f_w, u_w])     # board X, Y, Z in world
    t = np.array(at, float) - R @ np.array(board_point())
    pl = _placement(R, t)
    b = ap.board_object(doc)
    if not b.Placement.isSame(pl, 1e-7):
        if ap.occupied(doc):
            raise HwError("hw.board: the board already carries modules (%s): call "
                          "hw.board before hw.seat_all and hw.mount" % ", ".join(
                              sorted({o.Label for o in ap.occupied(doc).values()})))
        b.Placement = pl
        doc.recompute()
        _say("board: modules face %s, the USB-C edge (port 8) faces %s, its middle "
             "(PCB top) at (%s)" % (_word(f_w), _word(u_w), _pt(at)))
    return b


def _pt(p):
    return ", ".join("%.1f" % (float(c) + 0.0) for c in p)


def _board_frame(doc):
    """(board object, R (columns: board X, Y up, Z along in world), t)."""
    np = _np()
    b = _ap().board_object(doc, create=False)
    if b is None:
        raise HwError("there is no board in the document: call hw.board(doc, ...) first")
    return b, _rot(b.Placement), _vec(b.Placement.Base)


# ---------------------------------------------------------- seating
def _port_arg(m):
    return m["ports"][0] if len(m["ports"]) == 1 else tuple(m["ports"])


def seat(doc, mid):
    """Seat the plan's module `mid` (link "board") on its planned port(s):
    ap.seat, the object named and labelled `mid`. Idempotent."""
    m = module(mid)
    if m["link"] != "board":
        raise HwError("hw.seat: %s is planned on a cable from port %s - place it with "
                      "hw.mount(doc, \"%s\", at=(x, y, z), face=...)" % (
                          mid, "+".join(map(str, m["ports"])), mid))
    if not m["ports"]:
        raise PlanError("hw.seat: the plan gives %s no port" % mid)
    _board_frame(doc)
    o = _ap().seat(doc, m["module"], _port_arg(m), label=mid)
    if o.Label != mid:
        o.Label = mid
    return o


def seat_all(doc):
    """Every module the plan plugs into the board, seated: {id: object}."""
    out = {}
    for m in plan()["modules"]:
        if m["link"] == "board":
            out[m["id"]] = seat(doc, m["id"])
    if out:
        _say("seated %s" % ", ".join("%s (%s) on %s" % (
            k, o.AtechModule, "+".join(str(int(n)) for n in o.AtechPorts))
            for k, o in out.items()))
    return out


def objects(doc):
    """{plan id: object} of the plan's modules already in the document."""
    out = {}
    mods = plan()["modules"]
    for o in doc.Objects:
        if getattr(o, "AtechRole", None) != "module":
            continue
        ports = sorted(int(n) for n in o.AtechPorts)
        for m in mods:
            if m["module"] == o.AtechModule and sorted(m["ports"]) == ports:
                out[m["id"]] = o
    return out


def _obj(doc, mid_or_obj, what):
    if not isinstance(mid_or_obj, str):
        return mid_or_obj, next((k for k, v in objects(doc).items()
                                 if v.Name == mid_or_obj.Name), None)
    got = objects(doc).get(mid_or_obj)
    if got is None:
        m = module(mid_or_obj)
        raise HwError("%s: %s is not in the document yet - %s it first" % (
            what, mid_or_obj, "hw.seat" if m["link"] == "board" else "hw.mount"))
    return got, mid_or_obj


# ---------------------------------------------------------- reach
def reach_mm():
    """The longest route a ribbon may take (p2p_plan: stock length x the
    usable share)."""
    return _kit("p2p_plan").cable_reach_mm()


def _ends(doc, m, placement):
    return _ap().cable_ends(doc, m["module"], _port_arg(m), placement)


def reach(doc, mid):
    """Where the plan's cabled module `mid` gets its cable: {"port",
    "plug": (x, y, z) where the ribbon's free run starts, just out of the
    plug, "out": the way it leaves the board, "reach_mm": the route a
    stock cable allows, "lead_mm": the straight runs out of the plug and
    the module's socket, "free_mm": the most the straight line from "plug"
    to the module's cable side (its pin edge + lead) may be, "free_ports":
    the other ports hw.mount may cable it from ([{"ports", "plug",
    "out"}]), and "text"}.
    Choose `at` for hw.mount within free_mm of "plug" (less round
    obstacles)."""
    import FreeCAD as App
    np = _np()
    m = module(mid)
    if m["link"] != "cable":
        raise HwError("hw.reach: %s is plugged into the board, not on a cable" % mid)
    _board_frame(doc)
    e = _ends(doc, m, App.Placement())
    R = reach_mm()
    rows = []
    for x in e:
        lead = x["lead0"] + x["lead1"]
        rows.append({"port": x["port"], "plug": tuple(round(float(c), 2) for c in x["start"]),
                     "out": _word(x["out0"]), "reach_mm": R, "lead_mm": round(lead, 2),
                     "free_mm": round(R - lead, 1)})
    r = dict(rows[0])
    if len(rows) > 1:
        r["connectors"] = rows
    r["text"] = ("%s (%s) is cabled from port %s: its ribbon leaves the board at (%s), "
                 "running %s; the stock cable allows %.0f mm of route, %.0f of it the "
                 "straight runs out of the plug and the socket, so the module's cable "
                 "side must stand within %.0f mm of that point (straight line; a way "
                 "round things costs more)" % (
                     mid, m["module"], "+".join(map(str, m["ports"])), _pt(r["plug"]),
                     r["out"], R, r["lead_mm"], r["free_mm"]))
    # R1749: hw.mount takes another free port when it is nearer
    free = []
    try:
        for c in port_choices(doc, mid):
            if list(c) == list(m["ports"]):
                continue
            x = _ends(doc, dict(m, ports=list(c)), App.Placement())[0]
            free.append({"ports": list(c), "out": _word(x["out0"]),
                         "plug": tuple(round(float(v), 2) for v in x["start"])})
    except Exception:                                   # noqa: BLE001
        free = []
    r["free_ports"] = free
    if free:
        r["text"] += (". hw.mount cables it from another free port when that one is "
                      "nearer: %s" % "; ".join("port %s at (%s) running %s" % (
                          "+".join(map(str, f["ports"])), _pt(f["plug"]), f["out"])
                          for f in free[:8]))
    return r


# ---------------------------------------------------------- routing
def _shift(A, o, fill):
    """A[i + o] for every i, `fill` past the edge."""
    np = _np()
    out = np.full(A.shape, fill, dtype=A.dtype)
    src = tuple(slice(max(0, k), A.shape[i] + min(0, k)) for i, k in enumerate(o))
    dst = tuple(slice(max(0, -k), A.shape[i] + min(0, -k)) for i, k in enumerate(o))
    out[dst] = A[src]
    return out


_OFFS = None


def _offsets():
    global _OFFS
    if _OFFS is None:
        import itertools
        _OFFS = [(o, math.sqrt(sum(k * k for k in o)))
                 for o in itertools.product((-1, 0, 1), repeat=3) if any(o)]
    return _OFFS


def _surface_points(T, step):
    """Points over triangles T at most `step` apart."""
    np = _np()
    if not len(T):
        return np.zeros((0, 3))
    try:
        return _kit("atech_geom")._dense_points(T, step, cap=600000)
    except Exception:                                   # noqa: BLE001
        return T.reshape(-1, 3)


#: a routed centre line never bends tighter than the ribbon's own least
#: bend (FIT ribbon_bend_r); under BEND_SOFT x that it pays, so a gentler
#: curve wins (the twist that turns a bend onto the flat side needs room)
BEND_SOFT = 3.0


def _hermite(start, end, out0, out1, dist_at, blocked, cell, hard, soft, carve):
    """The shortest smooth curve from `start` (leaving along out0) to
    `end` (arriving along -out1) in a family of cubic Hermite curves -
    the two tangents' lengths and a bulge across the middle - that keeps
    `hard` off everything (the grid's distances), bends no tighter than
    BEND_FACTOR x ribbon_bend_r, and pays for every mm under `soft`.
    (waypoints, info) or None when none of them is clear."""
    np = _np()
    ch = end - start
    L = float(np.linalg.norm(ch))
    if L < 1e-6:
        return None
    t0 = out0 / (np.linalg.norm(out0) or 1.0)
    t1 = -out1 / (np.linalg.norm(out1) or 1.0)
    c = ch / L
    side = []
    for a in np.eye(3):
        v = a - (a @ c) * c
        if np.linalg.norm(v) > 0.3:
            side.append(v / np.linalg.norm(v))
    bumps = [np.zeros(3)] + [s * v * m for v in side[:2] for s in (1, -1) for m in (6.0, 12.0)]
    t = np.linspace(0.0, 1.0, 49)[:, None]
    h00, h10 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t
    h01, h11 = -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    bell = 16 * t ** 2 * (1 - t) ** 2
    r_min = _fit_or("ribbon_bend_r", 3.0)
    r_soft = BEND_SOFT * r_min
    inner = ((t[:, 0] * L) >= carve) & (((1 - t[:, 0]) * L) >= carve)
    best = None
    why = {"bend": 0, "near": 0, "blocked": 0}
    for k0 in (0.4, 0.7, 1.0, 1.4):
        for k1 in (0.4, 0.7, 1.0, 1.4):
            for b in bumps:
                P = h00 * start + h10 * (k0 * L) * t0 + h01 * end + h11 * (k1 * L) * t1 + bell * b
                seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
                length = float(seg.sum())
                a, bb, cc = P[:-2], P[1:-1], P[2:]
                ab, bc, ca = (np.linalg.norm(bb - a, axis=1), np.linalg.norm(cc - bb, axis=1),
                              np.linalg.norm(a - cc, axis=1))
                area2 = np.linalg.norm(np.cross(bb - a, cc - a), axis=1)
                with np.errstate(divide="ignore", invalid="ignore"):
                    rad = np.where(area2 > 1e-12, ab * bc * ca / (2 * area2), np.inf)
                if float(rad.min()) < r_min:
                    why["bend"] += 1
                    continue
                d = np.asarray(dist_at(P), float)
                if (d[inner] < hard).any():
                    why["near"] += 1
                    continue
                if any(blocked[cell(q)] for q in P[inner]):
                    why["blocked"] += 1
                    continue
                pen = float((np.clip(soft - d[inner], 0, None) * np.r_[seg, 0][inner]).sum())
                score = length + 4.0 * pen + 20.0 * max(0.0, r_soft - float(rad.min()))
                if best is None or score < best[0]:
                    best = (score, P, length, float(rad.min()), float(d[inner].min())
                            if inner.any() else soft)
    if best is None:
        return None
    _score, P, length, rmin, dmin = best
    off = np.linalg.norm(np.cross(P - start, c), axis=1)
    if float(off.max()) < 0.5:
        # the straight line itself: no waypoint is needed
        return [], {"how": "smooth", "waypoints": 0, "path_mm": round(length, 1),
                    "least_room_mm": round(dmin, 1)}
    pick = [P[i] for i in (12, 24, 36)]
    pick = [q for q in pick if np.linalg.norm(q - start) > 4.0 and np.linalg.norm(q - end) > 4.0]
    return ([tuple(round(float(v), 2) for v in q) for q in pick],
            {"how": "smooth", "waypoints": len(pick), "path_mm": round(length, 1),
             "least_radius_mm": round(rmin, 1), "least_room_mm": round(dmin, 1)})


def _fit_or(key, default):
    try:
        return _fit(key)
    except Exception:                                   # noqa: BLE001
        return default


def route(start, end, out0, out1, tris=(), inside=None, voxel=ROUTE_VOXEL, hard=1.5,
          soft=8.0, weight=4.0, margin=ROUTE_MARGIN, carve=ROUTE_CARVE, step=12.0,
          smooth_first=True):
    """Waypoints for a ribbon from `start` (leaving along out0) to `end`
    (whose straight lead goes on along -out1 into the module; the curve
    comes from the out1 side): a least-cost path on a grid round the
    obstacle triangles `tris` ((n,3,3) arrays), keeping its centre line
    `hard` mm off everything and paying `weight` x for every mm under
    `soft`, inside `inside` (a function of (n,3) points -> bools) when
    given. The path is handed on as points `step` mm apart along it (a
    spline through evenly spaced points bends gently; None: only its
    corners). Returns (waypoints, info) - waypoints [] when a straight
    run is free - or (None, info) when no way exists. Pure numpy."""
    np = _np()
    import time as _t
    t_0 = _t.time()
    start, end = np.asarray(start, float), np.asarray(end, float)
    out0, out1 = np.asarray(out0, float), np.asarray(out1, float)
    lo = np.minimum(start, end) - margin
    hi = np.maximum(start, end) + margin
    h = float(voxel)
    n = np.ceil((hi - lo) / h).astype(int) + 1
    while int(np.prod(n)) > ROUTE_MAX_CELLS:
        h *= 1.2
        n = np.ceil((hi - lo) / h).astype(int) + 1
    hard = max(float(hard), 1.05 * h)
    occ = np.zeros(tuple(n), bool)
    T = [t for t in tris if t is not None and len(t)]
    if T:
        T = np.concatenate([np.asarray(t, float).reshape(-1, 3, 3) for t in T])
        keep = np.all((T.max(axis=1) >= lo - soft) & (T.min(axis=1) <= hi + soft), axis=1)
        P = _surface_points(T[keep], 0.5 * h)
        idx = np.floor((P - lo) / h + 0.5).astype(int)
        ok = np.all((idx >= 0) & (idx < n), axis=1)
        idx = idx[ok]
        occ[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    INF = 1e9
    dist = np.where(occ, 0.0, INF)
    for _ in range(int(math.ceil(soft / h)) + 2):
        new = dist
        for o, w in _offsets():
            new = np.minimum(new, _shift(dist, o, INF) + w * h)
        if np.array_equal(new, dist):
            break
        dist = new
    blocked = dist < hard
    if inside is not None:
        grid = np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing="ij"), -1)
        ins = np.asarray(inside(lo + grid.reshape(-1, 3) * h), bool).reshape(tuple(n))
        blocked |= ~ins
    cost = 1.0 + weight * np.clip(soft - dist, 0.0, None) / soft

    def cell(p):
        return tuple(int(v) for v in np.clip(np.floor((p - lo) / h + 0.5), 0, n - 1))

    for p0, d0 in ((start, out0), (end, out1)):
        d0 = d0 / (np.linalg.norm(d0) or 1.0)
        for s in np.arange(0.0, carve + 1e-9, 0.5 * h):
            c = cell(p0 + d0 * s)
            blocked[c] = False
            cost[c] = 1.0
    s_c, e_c = cell(start), cell(end)
    info = {"voxel": round(h, 2), "cells": int(np.prod(n)), "hard": round(hard, 2),
            "soft": soft}
    if smooth_first:
        got = _hermite(start, end, out0, out1, lambda P: dist[tuple(np.clip(np.floor(
            (P - lo) / h + 0.5), 0, n - 1).astype(int).T)], blocked, cell, hard, soft,
            float(carve))
        if got is not None:
            info.update(got[1])
            info["seconds"] = round(_t.time() - t_0, 2)
            return got[0], info
    D = np.full(tuple(n), INF)
    D[s_c] = 0.0
    BIG = 1e12
    costb = np.where(blocked, BIG, cost)
    edge = [(o, w * h * 0.5 * (costb + _shift(costb, o, BIG))) for o, w in _offsets()]
    for it in range(4 * int(n.sum()) + 10):
        new = D
        for o, ec in edge:
            new = np.minimum(new, _shift(D, o, INF) + ec)
        new[blocked] = INF
        new[s_c] = 0.0
        if np.allclose(new, D, rtol=0, atol=1e-9):
            break
        D = new
    info.update({"iterations": it, "seconds": round(_t.time() - t_0, 2), "how": "grid"})
    if D[e_c] >= INF / 2:
        info["why"] = "no free way between the plug and the module on a %.1f mm grid" % h
        return None, info
    path = [e_c]
    cur = e_c
    for _ in range(int(n.sum()) * 8):
        if cur == s_c:
            break
        best, bc = None, None
        for o, w in _offsets():
            nb = tuple(cur[i] + o[i] for i in range(3))
            if any(k < 0 or k >= n[i] for i, k in enumerate(nb)):
                continue
            v = D[nb] + w * h * 0.5 * (costb[nb] + costb[cur])
            if best is None or v < best:
                best, bc = v, nb
        if bc is None or D[bc] >= D[cur]:
            break
        cur = bc
        path.append(cur)
    path.reverse()
    pts = [lo + np.array(c) * h for c in path]
    pts[0], pts[-1] = start, end
    info["path_mm"] = round(float(sum(np.linalg.norm(pts[i + 1] - pts[i])
                                      for i in range(len(pts) - 1))), 1)
    # string pulling: the farthest point a straight run reaches, no worse
    # than the path it replaces
    def run_cost(a, b):
        L = float(np.linalg.norm(b - a))
        k = max(2, int(math.ceil(L / (0.5 * h))))
        worst = 1.0
        for t in np.linspace(0.0, 1.0, k):
            c = cell(a + (b - a) * t)
            if blocked[c]:
                return None
            worst = max(worst, cost[c])
        return worst
    if step:
        worst = max(cost[cell(p)] for p in pts)
        direct = run_cost(start, end)
        if direct is not None and direct <= worst + 1e-9:
            info["waypoints"] = 0
            return [], info
        seg = [float(np.linalg.norm(pts[i + 1] - pts[i])) for i in range(len(pts) - 1)]
        tot = float(sum(seg))
        k = max(1, int(round(tot / float(step))))
        inner, acc, i = [], 0.0, 0
        for mk in [tot * j / k for j in range(1, k)]:
            while i < len(seg) - 1 and acc + seg[i] < mk:
                acc += seg[i]
                i += 1
            f = (mk - acc) / (seg[i] or 1.0)
            inner.append(pts[i] + (pts[i + 1] - pts[i]) * f)
        # smoothed: each point drawn toward its neighbours' middle (the ends
        # as the leads leave them), never into a blocked cell
        a0 = start + out0 / (np.linalg.norm(out0) or 1.0) * float(step)
        a1 = end + out1 / (np.linalg.norm(out1) or 1.0) * float(step)
        for _ in range(30):
            ring = [a0] + inner + [a1]
            moved = False
            for j in range(1, len(ring) - 1):
                q = 0.5 * ring[j] + 0.25 * (ring[j - 1] + ring[j + 1])
                if not blocked[cell(q)] and cost[cell(q)] <= cost[cell(ring[j])] + 0.25:
                    if np.linalg.norm(q - ring[j]) > 1e-3:
                        moved = True
                    ring[j] = q
            inner = ring[1:-1]
            if not moved:
                break
        inner = [q for q in inner if np.linalg.norm(q - start) > 4.0
                 and np.linalg.norm(q - end) > 4.0]
        info["waypoints"] = len(inner)
        return [tuple(round(float(c), 2) for c in q) for q in inner], info
    cells_cost = [cost[cell(p)] for p in pts]
    way = [0]
    i = 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1:
            rc = run_cost(pts[i], pts[j])
            if rc is not None and rc <= max(cells_cost[i:j + 1]) + 1e-9:
                break
            j -= 1
        way.append(j)
        i = j
    inner = [pts[k] for k in way[1:-1]]
    # a waypoint too near an end gives the ribbon a kink it cannot make
    inner = [q for q in inner if np.linalg.norm(q - start) > 4.0
             and np.linalg.norm(q - end) > 4.0]
    info["waypoints"] = len(inner)
    return [tuple(round(float(c), 2) for c in q) for q in inner], info


def _tris_of_shape(sh):
    np = _np()
    try:
        return _kit("atech_geom")._tris(sh)
    except Exception:                                   # noqa: BLE001
        return np.zeros((0, 3, 3))


def _tris_of_mesh(mesh):
    return _kit("atech_geom")._mesh_tris(mesh)


def _obstacles(doc, skip=()):
    """[(label, kind, triangles)] of what a ribbon must keep clear of: the
    board, the modules, the ribbons already made. `skip`: Names left out."""
    out = []
    for o in doc.Objects:
        if o.Name in skip:
            continue
        role = getattr(o, "AtechRole", None)
        if role in ("board", "module") and o.TypeId == "Mesh::Feature":
            out.append((o.Label, role, _tris_of_mesh(o.Mesh)))
        elif getattr(o, "AtechCableModule", None):
            out.append((o.Label, "cable", _tris_of_shape(o.Shape)))
    return out


def _box_tris(lo, hi, axes):
    """Triangles of a box lo..hi along the orthonormal `axes` (rows)."""
    np = _np()
    A = np.asarray(axes, float)
    cs = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                   for z in (lo[2], hi[2])]) @ A
    F = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
         (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return cs[np.array(F)]


def _frame_of(obj):
    """A module object's measured frame in the world: r, u, d (unit,
    numpy) and the extents of its mesh along each: lo / hi dicts, and the
    world points P."""
    np = _np()
    f = _ap().measure_module(obj.AtechModule)
    R = _rot(obj.Placement)
    P = np.array([(p.x, p.y, p.z) for p in obj.Mesh.Points], float)
    ax = {"r": R @ f["r"], "u": R @ f["u"], "d": R @ f["d"]}
    lo = {k: float((P @ v).min()) for k, v in ax.items()}
    hi = {k: float((P @ v).max()) for k, v in ax.items()}
    return {"r": ax["r"], "u": ax["u"], "d": ax["d"], "lo": lo, "hi": hi, "P": P,
            "S": _surface_points(_tris_of_mesh(obj.Mesh), 0.6),
            "faces": [q["word"] for q in f["faces"]]}


def _near_mask(Q, T, reach):
    """Which points of Q may be within `reach` of triangles T (a coarse
    grid of cells `reach` wide round T's surface; never misses one)."""
    np = _np()
    if not len(Q) or not len(T):
        return np.zeros(len(Q), bool)
    cs = float(reach)
    P = _surface_points(T, 0.5 * cs)
    keys = np.unique(np.floor(P / cs).astype(np.int64), axis=0)
    off = np.array([(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)])
    near = np.unique((keys[:, None, :] + off[None]).reshape(-1, 3), axis=0)
    q = np.floor(Q / cs).astype(np.int64)
    base = np.array([1 << 42, 1 << 21, 1], np.int64)
    shift = np.int64(1 << 20)
    kn = ((near + shift) * base).sum(1)
    kq = ((q + shift) * base).sum(1)
    return np.isin(kq, kn)


def _in_box(Q, sh, pad):
    np = _np()
    bb = sh.BoundBox
    lo = np.array([bb.XMin, bb.YMin, bb.ZMin]) - pad
    hi = np.array([bb.XMax, bb.YMax, bb.ZMax]) + pad
    return np.all((Q >= lo) & (Q <= hi), axis=1)


def _ribbon_clearance(c, e, obstacles, keep_in=None, gap=None):
    """The least distance (mm) from cable c's ribbon to each obstacle:
    {label: mm}, and the worst (label, mm, point). The plug and the
    socket (made to sit in their port / on their pins) are left out, the
    lead out of the plug is not judged against the board it leaves, nor
    the lead into the socket against its own module."""
    np = _np()
    G = _kit("atech_geom")
    gap = _fit("ribbon_gap") if gap is None else gap
    T = _tris_of_shape(c.Shape)
    Q = _surface_points(T, 1.0)
    for part in (e["plug"], e["socket"]):
        Q = Q[~_in_box(Q, part, 0.6)]
    a0 = (Q - e["S0"]) @ e["out0"]
    a1 = (Q - e["E0"]) @ e["out1"]
    in_lead0 = (a0 > -1.0) & (a0 < e["lead0"] + 0.5)
    in_lead1 = (a1 > -1.0) & (a1 < e["lead1"] + 0.5)
    ex = e.get("exit", e["end"])
    a_ex = float((ex - e["E0"]) @ e["out1"])
    side = np.linalg.norm((Q - e["E0"]) - a1[:, None] * e["out1"][None, :], axis=1)
    in_exit = (a1 > -1.0) & (a1 < a_ex + 0.5) & (side < 0.5 * _ap().CABLE_W + 1.0)
    rows, worst = {}, None
    reach = 4.0 * gap + 2.0
    for label, kind, tris in obstacles:
        if not len(tris) or not len(Q):
            continue
        sel = np.ones(len(Q), bool)
        if kind == "board":
            sel &= ~in_lead0
        if kind == "self":
            sel &= ~in_lead1
        if kind == "room":
            sel &= ~in_exit
        if kind == "under" and e.get("notches"):
            sel &= ~_in_notch(Q, e["notches"])
        q = Q[sel]
        if not len(q):
            continue
        lo, hi = q.min(0) - reach, q.max(0) + reach
        Tb = tris[np.all((tris.max(axis=1) >= lo) & (tris.min(axis=1) <= hi), axis=1)]
        if not len(Tb):
            continue
        q = q[_near_mask(q, Tb, reach)]
        if not len(q):
            continue
        d = G._pt_tri_dist(q, Tb, limit=reach)
        if not np.isfinite(d).any():
            continue
        i = int(np.argmin(d))
        rows[label] = round(float(d[i]), 2)
        if worst is None or d[i] < worst[1]:
            worst = (label, float(d[i]), q[i])
    if keep_in is not None and len(Q):
        import FreeCAD as App
        sub = Q[:: max(1, len(Q) // 400)]
        out = [q for q in sub if not keep_in.isInside(App.Vector(*q), 1e-6, True)]
        Tk = _tris_of_shape(keep_in)
        d = G._pt_tri_dist(Q, Tk, limit=reach)
        dk = float(d.min()) if np.isfinite(d).any() else None
        if out:
            worst = ("the keep-in volume", -1.0, out[0])
            rows["keep_in"] = -1.0
        elif dk is not None:
            rows["keep_in"] = round(dk, 2)
            if worst is None or dk < worst[1]:
                i = int(np.argmin(d))
                worst = ("the keep-in volume", dk, Q[i])
    return rows, worst


def _cable_words(m):
    return "%s (%s, port %s)" % (m["id"], m["module"], "+".join(map(str, m["ports"])))


def _notch(x, rim=2.0):
    """(axes, lo, hi): the channel the board's cradle leaves open where
    a ribbon leaves its plug (x: one of cable_ends()'s rows): ribbon_channel
    wide on the plug's row, from just inside the board's edge out past the
    cradle's rim, through the whole cradle."""
    np = _np()
    ax = _right(x["row0"], x["out0"])
    a, o, n = ax
    half = 0.5 * _fit("ribbon_channel")
    S = x["S0"]
    reach = _fit("board_recess_clear") + rim + 4.0
    lo = (float(a @ S) - half, float(o @ S) - 1.0, float(n @ S) - 40.0)
    hi = (float(a @ S) + half, float(o @ S) + x["lead0"] + reach, float(n @ S) + 40.0)
    return ax, lo, hi


def _in_notch(Q, notches):
    np = _np()
    m = np.zeros(len(Q), bool)
    for ax, lo, hi in notches:
        c = np.stack([Q @ v for v in ax], 1)
        m |= np.all((c >= np.array(lo)) & (c <= np.array(hi)), axis=1)
    return m


#: mm the ribbon runs on straight out of its pocket's room before it bends
EXIT_RUN = 6.0
#: the router's tries after the straight run: (soft mm, weight, hard mm, step mm)
ROUTE_TRIES = ((8.0, 4.0, 1.5, 14.0, True, 0), (11.0, 8.0, 3.5, 12.0, True, 0),
               (8.0, 4.0, 1.5, 14.0, False, 0), (8.0, 4.0, 1.5, 9.0, False, 0),
               (11.0, 8.0, 3.5, 12.0, False, 0),
               (8.0, 4.0, 1.5, 14.0, True, 1), (8.0, 4.0, 1.5, 12.0, False, 1),
               (11.0, 8.0, 3.5, 12.0, False, 1))
#: mm the ribbon runs on straight out of its plug in the tries marked 1
#: above, before it may turn (a spline through a waypoint beside the plug
#: turns at once)
LAUNCH = 6.0


# ------------------------------------------------- R1764: mounts kept
#: MEASURED 2026-12-09 on a car's Build step: 29 checks, 70 % of the step
#: spent waiting on them, and in each check model.py ran 71 of its 94 s -
#: 25 s of that in three hw.mount calls that found the same three routes
#: again. A mount whose every input is as it was (the plan's module, the
#: place, the board, what was already seated and cabled, keep_in, avoid)
#: is laid again from the route found then, without the search and without
#: measuring it again. Nothing is taken on trust that ./check does not
#: test itself: a ribbon through a part is an OVERLAP there, a ribbon too
#: long a CABLE problem.
CACHE_FILE = ".atech_hw_cache.json"
CACHE_MAX = 120
CACHE_V = 1
CACHE_OFF_ENV = "ATECH_HW_CACHE_OFF"
_LAST = {}              # what the last successful _mount_at laid: via, length


def _cache_path():
    key = _STATE.get("key")
    if not key or key[0] == "dict" or os.environ.get(CACHE_OFF_ENV) or _SABOTAGE:
        return None
    return os.path.join(os.path.dirname(key[0]), CACHE_FILE)


def _cache_load():
    path = _cache_path()
    if not path or os.path.islink(path) or not os.path.isfile(path):
        return {}
    try:
        import json
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) and data.get("v") == CACHE_V else {}
    except (OSError, ValueError):
        return {}


def _cache_put(key, rec):
    path = _cache_path()
    if not path or key is None:
        return
    try:
        import json
        data = _cache_load()
        rows = dict(data.get("mounts") or {})
        rows.pop(key, None)
        rows[key] = rec
        while len(rows) > CACHE_MAX:
            rows.pop(next(iter(rows)))
        tmp = path + ".tmp"
        if os.path.islink(path):
            os.unlink(path)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"v": CACHE_V, "mounts": rows}, fh)
        os.replace(tmp, path)
    except Exception:                                   # noqa: BLE001
        pass


def _fp_shape(sh):
    """A cheap fingerprint of a shape: enough to know it is the same one."""
    if sh is None:
        return None
    try:
        bb = sh.BoundBox
        return [round(float(sh.Volume), 1), round(float(sh.Area), 1),
                round(bb.XMin, 2), round(bb.YMin, 2), round(bb.ZMin, 2),
                round(bb.XMax, 2), round(bb.YMax, 2), round(bb.ZMax, 2), len(sh.Faces)]
    except Exception:                                   # noqa: BLE001
        return ["?", id(sh)]


def _fp_place_full(pl):
    q = pl.Rotation.Q
    return [float(v) for v in (pl.Base.x, pl.Base.y, pl.Base.z) + tuple(q)]


def _fp_place(pl):
    q = pl.Rotation.Q
    return [round(float(v), 4) for v in (pl.Base.x, pl.Base.y, pl.Base.z) + tuple(q)]


def _mount_key(doc, m, mid, at, face, cable, via, keep_in, avoid, room, up, under_board):
    """The fingerprint of everything a mount depends on, or None when it
    cannot be taken (the mount is then done afresh)."""
    try:
        import hashlib
        import json
        ap = _ap()
        bo = ap.board_object(doc, create=False)
        there = []
        for port, o in sorted(ap.occupied(doc).items()):
            if getattr(o, "Label", None) == mid:
                continue
            there.append([int(port), str(getattr(o, "AtechModule", "")),
                          str(getattr(o, "AtechJoint", "")), _fp_place(o.Placement)])
        ribbons = sorted(
            [str(getattr(o, "AtechCableModule", "")), int(getattr(o, "AtechCablePort", 0)),
             round(float(getattr(o, "AtechCableLength", 0.0)), 2)]
            for o in doc.Objects if "AtechCableModule" in getattr(o, "PropertiesList", ())
            and getattr(doc.getObject(str(o.AtechCableModule)), "Label", None) != mid)
        rec = {"v": CACHE_V, "code": int(os.path.getmtime(os.path.abspath(__file__))),
               "module": m["module"], "ports": list(m["ports"]), "id": mid,
               "choices": [list(c) for c in port_choices(doc, mid)],
               "at": [round(float(v), 3) for v in at], "face": str(face),
               "cable": cable, "up": up, "room": bool(room), "under": bool(under_board),
               "via": [[round(float(c), 3) for c in pnt] for pnt in via] if via else None,
               "keep_in": _fp_shape(keep_in), "avoid": [_fp_shape(a) for a in avoid or ()],
               "board": _fp_place(bo.Placement) if bo is not None else None,
               "there": there, "ribbons": ribbons, "reach": reach_mm()}
        return hashlib.sha1(json.dumps(rec, sort_keys=True).encode("utf-8")).hexdigest()
    except Exception:                                   # noqa: BLE001
        return None


def _mount_again(doc, m, mid, name, hit):
    """Lay a mount again as `hit` (a cache record) says, or None when that
    does not work any more (the caller then does it afresh)."""
    import FreeCAD as App
    ap = _ap()
    try:
        b, q = hit["pl"][:3], hit["pl"][3:]
        pl = App.Placement(App.Vector(*b), App.Rotation(*q))
        ports = [int(x) for x in hit["ports"]]
        via = [tuple(pnt) for pnt in hit.get("via") or []]
        mc = dict(m, ports=ports)
        _unmount(doc, mid, name, [pl])
        mod, cables = ap.cable(doc, name, _port_arg(mc), pl, via=via or None, label=mid,
                               smooth=bool(via))
        length = max(float(c.AtechCableLength) for c in cables)
        if abs(length - float(hit["length"])) > 0.05 or length > reach_mm() + 1e-6:
            ap.remove(doc, ports[0])
            return None
        if mod.Label != mid:
            mod.Label = mid
        m["ports"] = ports
        _say("mount %s: as found before, nothing it depends on has changed (%.1f mm of "
             "the %.0f mm reach)" % (_cable_words(m), length, reach_mm()))
        return mod, cables
    except Exception:                                   # noqa: BLE001
        return None


def mount(doc, mid, at, face="+Z", cable=None, via=None, keep_in=None, avoid=(),
          room=True, up=None, under_board=True):
    """Place the plan's cabled module `mid` with its middle at `at` (world,
    mm) and its working face toward `face`, and cable it to the board:
    from its planned port, or from another free port when that one is
    clearly nearer or the planned one cannot be reached (R1749; the plan
    then follows what was built). The ribbon is ROUTED: straight when nothing is in the way, else
    round the board, the modules, the ribbons made so far, the shapes in
    `avoid` and inside the solid `keep_in` (the product's inner volume),
    with the waypoints ap.cable needs. via=[(x, y, z), ...] overrides the
    route. cable: the way the module's pins (its cable side) point; by
    default the side facing the port. room: keep the space its
    hw.pocket() will take (clearance + a wall) out of the route.
    under_board: keep the ribbon out of the space under the board (where
    its cradle and the part carrying it are).

    Then the ribbon is MEASURED: every bit of it at least ribbon_gap off
    everything it was routed round, and its length within the stock
    cable's reach (p2p_plan). Raises ReachError with the length, the
    reach, where the port's plug is and how far to move, or HwError when
    no clean route was found. Returns (module, [ribbon, ...])."""
    import FreeCAD as App
    np = _np()
    ap = _ap()
    m = module(mid)
    if m["link"] != "cable":
        raise HwError("hw.mount: %s is planned plugged into the board - hw.seat(doc, "
                      "\"%s\")" % (mid, mid))
    _board_frame(doc)
    name = m["module"]
    words = [q["word"] for q in ap.measure_module(name)["faces"]]
    f_w = _axis(face, "face")
    if "up" in words:
        if cable is None:
            cands = [w for w in ("+X", "-X", "+Y", "-Y", "+Z", "-Z")
                     if abs(float(_axis(w) @ f_w)) < 1e-6]
            order_ = sorted(cands, key=lambda w: _turning(doc, m, ap.module_placement(
                name, at, face=_word(f_w), cable=w)))[:2]
        else:
            order_ = [cable]
        places = [(w, ap.module_placement(name, at, face=_word(f_w), cable=w))
                  for w in order_]
    else:
        # its working face is its outboard side (a motor's shaft): that
        # side looks along `face`, the pins point the other way
        cable = _word(-f_w)
        if up is None:
            up = "+Z" if abs(f_w[2]) < 0.5 else "+Y"
        places = [(cable, ap.module_placement(name, at, face=up, cable=cable))]
    # R1749: the port. The plan gave one without knowing where anything
    # stands; a cabled module takes the free port its ribbon reaches best
    # (the planned one when it is about as near), and the plan follows.
    _unmount(doc, mid, name, [pl for _cw, pl in places])
    key = _mount_key(doc, m, mid, at, face, cable, via, keep_in, avoid, room, up,
                     under_board)
    hit = (_cache_load().get("mounts") or {}).get(key) if key else None
    if hit:
        got = _mount_again(doc, m, mid, name, hit)
        if got is not None:
            return got
    seats = _port_order(doc, m, mid, places)
    fails, far, first = [], None, None
    for mc in seats:
        here = []
        for cw, pl in places:
            try:
                _LAST.clear()
                res = _mount_at(doc, mc, mid, name, pl, at, via, keep_in, avoid, room,
                                under_board, cw)
                if key and "length" in _LAST:
                    _cache_put(key, {"ports": list(mc["ports"]), "pl": _fp_place_full(pl),
                                     "via": _LAST.get("via"), "length": _LAST["length"]})
            except ReachError as exc:
                far = far or exc
                here.append((cw, str(exc), "too far"))
                continue
            except HwError as exc:
                here.append((cw, str(exc), "no clean route"))
                continue
            if list(mc["ports"]) != list(m["ports"]):
                _say("mount %s: cabled from port %s, the free port its ribbon reaches "
                     "best (the plan said %s; the plan follows)" % (
                         mid, "+".join(map(str, mc["ports"])),
                         "+".join(map(str, m["ports"])) or "none"))
                m["ports"] = list(mc["ports"])
            return res
        if first is None:
            first = here
        else:
            fails.append("port %s: %s" % ("+".join(map(str, mc["ports"])),
                                          ", ".join(sorted({w for _c, _t, w in here}))))
    first = first or [("?", "hw.mount(%s): no free port to cable it from" % mid, "")]
    text = first[0][1] if len(first) == 1 else " | ".join(
        "pins toward %s: %s" % (cw, t) for cw, t, _w in first)
    if fails:
        text += " The other free ports were tried too (%s)." % "; ".join(fails)
    raise (ReachError if far is not None else HwError)(text)


#: R1749: how many free ports hw.mount tries for one module, and how much
#: nearer (mm of straight line) another port must be to be tried before the
#: planned one, or before one planned for another module still to come
PORT_TRIES = 4
PLANNED_BONUS = 12.0


def _unmount(doc, mid, name, places):
    """Take away what an earlier hw.mount of `mid` made, unless it stands
    exactly at one of `places` (then mount returns it as it is)."""
    ap = _ap()
    for port, o in list(ap.occupied(doc).items()):
        if getattr(o, "Label", None) != mid or getattr(o, "AtechJoint", None) != "cable":
            continue
        if any(o.Placement.isSame(pl, 1e-7) for pl in places) and o.AtechModule == name:
            continue
        try:
            ap.remove(doc, int(port))
        except Exception:                               # noqa: BLE001
            pass


def port_choices(doc, mid):
    """The port sets the plan's cabled module `mid` may be cabled from:
    its planned one first (when nothing else holds it), then every other
    seat the port rules allow that no plugged-in module of the plan and
    no module already in the document holds. ATECH_HW_PORTS=plan keeps
    the planned port only."""
    m = module(mid)
    planned = tuple(int(p) for p in m["ports"])
    if (os.environ.get("ATECH_HW_PORTS") or "").strip().lower() == "plan":
        return [planned]
    P = _kit("p2p_plan")
    try:
        cat = P._catalog()
        every = P._choices(m["module"], P._board(cat), cat)
    except Exception:                                   # noqa: BLE001
        return [planned]
    taken = {P.USBC_PORT, P.RESET_PORT}
    for o in plan()["modules"]:
        if o["id"] != mid and o["link"] == "board":
            taken |= {int(p) for p in o["ports"]}
    for port, o in _ap().occupied(doc).items():
        if getattr(o, "Label", None) != mid:
            taken.add(int(port))
    out = [planned] if planned and not set(planned) & taken else []
    out += [tuple(c) for c in every if tuple(c) != planned and not set(c) & taken]
    return out or [planned]


def _port_order(doc, m, mid, places):
    """The seats hw.mount tries for `mid`, nearest first: [module record
    with that seat's ports]. The straight line from the plug to the
    module's cable side decides; the planned port is kept unless another
    is PLANNED_BONUS nearer, and a port planned for a cabled module still
    to come is left to it unless it is that much nearer."""
    np = _np()
    later = set()
    have = {getattr(o, "Label", None) for o in _ap().occupied(doc).values()}
    for o in plan()["modules"]:
        if o["id"] != mid and o["link"] == "cable" and o["id"] not in have:
            later |= {int(p) for p in o["ports"]}
    rows = []
    for k, c in enumerate(port_choices(doc, mid)):
        mc = dict(m, ports=list(c))
        try:
            span = min(max(x["lead0"] + x["lead1"] + float(np.linalg.norm(
                x["end"] - x["start"])) for x in _ends(doc, mc, pl)) for _cw, pl in places)
        except Exception:                               # noqa: BLE001
            continue
        if list(c) == list(m["ports"]):
            span -= PLANNED_BONUS
        elif set(c) & later:
            span += PLANNED_BONUS
        rows.append((span, k, mc))
    rows.sort(key=lambda r: (r[0], r[1]))
    return [mc for _s, _k, mc in rows[:PORT_TRIES]] or [m]


def _turning(doc, m, pl):
    """How much a ribbon must turn between its plug and a module at
    placement pl (degrees: the two ends' angles off the straight line, and
    half the twist between the plug's row and the socket's - a half twist
    needs length a short ribbon does not have)."""
    np = _np()
    out = 0.0
    for x in _ends(doc, m, pl):
        ch = x["end"] - x["start"]
        n = np.linalg.norm(ch) or 1.0
        out += math.degrees(math.acos(max(-1.0, min(1.0, float(x["out0"] @ ch) / n))))
        out += math.degrees(math.acos(max(-1.0, min(1.0, float(-x["out1"] @ ch) / n))))
        out += 0.5 * math.degrees(math.acos(max(-1.0, min(1.0, float(x["row0"] @ x["row1"])))))
    return out


def _mount_at(doc, m, mid, name, pl, at, via, keep_in, avoid, room, under_board, cable_word):
    import FreeCAD as App
    np = _np()
    ap = _ap()
    occ = ap.occupied(doc)
    held = [occ[p] for p in m["ports"] if p in occ]
    if held:
        o = held[0]
        if getattr(o, "AtechJoint", None) == "cable" and o.AtechModule == name \
                and o.Placement.isSame(pl, 1e-7):
            return o, ap.cables_of(doc, o)
        if getattr(o, "AtechJoint", None) == "cable" and o.AtechModule == name:
            ap.remove(doc, m["ports"][0])           # moved: made again
    ends = _ends(doc, m, pl)
    R = reach_mm()
    span = max(x["lead0"] + x["lead1"] + float(np.linalg.norm(x["end"] - x["start"]))
               for x in ends)
    if span > R:
        _too_far(mid, m, ends, span, R, at, "at least")
    obst = _obstacles(doc)
    for k, sh in enumerate(avoid or ()):
        obst.append(("avoid[%d]" % k, "part", _tris_of_shape(sh)))
    if room:
        f = ap.measure_module(name)
        Rm = _rot(pl)
        Pm = np.concatenate([f["body_tris"], f["pin_tris"]]).reshape(-1, 3) @ Rm.T \
            + _vec(pl.Base)
        A = np.array([Rm @ f["r"], Rm @ f["u"], Rm @ f["d"]])
        grow = _fit("pocket_clear") + _fit("wall") + _fit("ribbon_gap")
        lo = (Pm @ A.T).min(0) - grow
        hi = (Pm @ A.T).max(0) + grow
        room_tris = _box_tris(lo, hi, A)
        # the ribbon goes on straight out of its pocket's notch before it
        # turns: one waypoint past the room on the module's pin side
        for x in ends:
            past_room = float(hi[2] - (A[2] @ x["end"])) if float(A[2] @ x["out1"]) > 0 \
                else float((A[2] @ x["end"]) - lo[2])
            x["exit"] = x["end"] + x["out1"] * max(0.0, past_room + 2.0)
            # and a second one further on, so the bend toward the plug
            # happens before the straight run, not in it
            x["exit2"] = x["exit"] + x["out1"] * EXIT_RUN
    else:
        room_tris = None
    exit_ = []
    for key in ("exit2", "exit"):
        pts_ = [x[key] for x in ends if key in x]
        if pts_:
            exit_.append(tuple(float(c) for c in np.mean(pts_, 0)))
    if keep_in is not None:
        obst.append(("the keep-in volume", "keep_in", _tris_of_shape(keep_in)))
    if under_board:
        bo, Rb, tb = _board_frame(doc)
        bx, bz = _fit("board_x"), _fit("board_z")
        Ab = np.array([Rb[:, 0], Rb[:, 1], Rb[:, 2]])
        o0 = Ab @ tb
        grow = _fit("board_recess_clear") + 2.0      # board_cradle's default rim
        lo_u = np.array([bx[0] - grow, -_fit("module_floor_gap") - 40.0, bz[0] - grow]) + o0
        hi_u = np.array([bx[1] + grow, -_fit("module_floor_gap"), bz[1] + grow]) + o0
        obst.append(("the space under the board", "under", _box_tris(lo_u, hi_u, Ab)))
        notches = [_notch(x) for x in ends]
        for o in ap.occupied(doc).values():
            if getattr(o, "AtechJoint", None) == "cable":
                ns = [int(n) for n in o.AtechPorts]
                notches += [_notch(x) for x in ap.cable_ends(
                    doc, o.AtechModule, ns[0] if len(ns) == 1 else tuple(ns), o.Placement)]
        for e in ends:
            e["notches"] = notches
    if room_tris is not None:
        obst.append(("the room for its pocket", "room", room_tris))
    launch = [tuple(float(c) for c in np.mean([x["start"] + x["out0"] * LAUNCH
                                                for x in ends], 0))]
    attempts = []
    if via is not None:
        attempts.append(("given", list(via)))
    else:
        attempts.append(("straight", list(exit_)))
        attempts.append(("straight on out of the plug", launch + list(exit_)))
    tried = []
    t0 = __import__("time").time()
    k = 0
    while k < len(attempts) + len(ROUTE_TRIES):
        if k < len(attempts):
            how, way = attempts[k]
        elif via is not None:
            break
        else:
            soft, weight, hard, step, smooth_, out_ = ROUTE_TRIES[k - len(attempts)]
            x0 = ends[0]
            tris = [t for _l, _k2, t in obst]
            if _SABOTAGE.get("no_route"):
                tris = []
            goal = np.array(exit_[0]) if exit_ else np.mean([x["end"] for x in ends], 0)
            first = np.array(launch[0]) if out_ else np.mean([x["start"] for x in ends], 0)
            way, info = route(first, goal, x0["out0"], x0["out1"], tris, soft=soft,
                              weight=weight, hard=hard, step=step, smooth_first=smooth_)
            if way is not None:
                way = (list(launch) if out_ else []) + list(way) + list(exit_)
            how = "routed (%s, grid %.1f mm, %s, %.1f s)" % (
                info.get("how", "grid"), info["voxel"], "%d waypoint%s" % (
                info.get("waypoints", 0), "" if info.get("waypoints") == 1 else "s")
                if way is not None else info.get("why"), info.get("seconds", 0))
            if way is None:
                tried.append((how, None, info.get("why")))
                k += 1
                continue
        k += 1
        try:
            mod, cables = ap.cable(doc, name, _port_arg(m), pl, via=way, label=mid,
                                   smooth=bool(way))
        except Exception as exc:                        # noqa: BLE001
            tried.append((how, None, str(exc)[:200]))
            continue
        if mod.Label != mid:
            mod.Label = mid
        obs = [x for x in obst if x[1] != "keep_in"] + [(mid, "self", _tris_of_mesh(mod.Mesh))]
        for e in ends:
            e.setdefault("exit", e["end"])
        rows, worst = {}, None
        for c, e in zip(sorted(cables, key=lambda c: c.AtechCablePort),
                        sorted(ends, key=lambda e: e["port"])):
            r1, w1 = _ribbon_clearance(c, e, obs, keep_in)
            for kk, v in r1.items():
                rows[kk] = min(v, rows.get(kk, v))
            if w1 is not None and (worst is None or w1[1] < worst[1]):
                worst = w1
        gap = _fit("ribbon_gap")
        length = max(float(c.AtechCableLength) for c in cables)
        if worst is not None and worst[1] < gap - 1e-6:
            tried.append((how, length, "the ribbon comes %.2f mm from %s near (%s)" % (
                max(worst[1], 0.0), worst[0], _pt(worst[2]))))
            ap.remove(doc, m["ports"][0])
            continue
        if length > R + 1e-6:
            ap.remove(doc, m["ports"][0])
            _too_far(mid, m, ends, length, R, at, "", how)
        least = min(rows.values()) if rows else None
        _LAST.update(length=round(length, 3),
                     via=[[float(c) for c in pnt] for pnt in way] if way else None)
        _say("mount %s: pins toward %s, ribbon %s, %.1f mm of the %.0f mm reach (%s); %s; "
             "%.1f s" % (_cable_words(m), cable_word, how, length, R, "/".join(str(x) for x in
                                                     _kit("p2p_plan").CABLE_STOCK_MM)
            + " mm stock", "least gap %.2f mm (to %s)" % (least, worst[0])
            if least is not None else "nothing near it",
            __import__("time").time() - t0))
        return mod, cables
    raise HwError("hw.mount(%s): no clean route for the ribbon from port %s to the "
                  "module at (%s), pins toward %s. %s Move the module so a free way leads "
                  "to it (keep %.1f mm round the ribbon, which is %.0f mm wide), turn "
                  "it with cable=..., or give via=[(x, y, z), ...]." % (
                      mid, "+".join(map(str, m["ports"])), _pt(at), cable_word,
                      _tried_words(tried), _fit("ribbon_gap"), _ap().CABLE_W))


def _tried_words(tried):
    """What the ways hw.mount tried ran into, said once each (R1760).
    tried: [(how, length, why)]. Ten ways that all touch the same thing
    were listed one by one, 3 000 characters of it; now: what was in the
    way, how often, and where (the places of up to three of them)."""
    import re
    seen, order = {}, []            # what was in the way -> [count, places]
    for _how, _length, why in tried:
        why = str(why or "no way found")
        m = re.match(r"the ribbon comes [0-9.]+ mm from (.+?) near \((.*?)\)", why)
        if m:
            key, where = "it meets %s" % m.group(1), "(%s)" % m.group(2)
        else:
            key = why.split(" near (")[0].split(":")[0].split(",")[0]
            m2 = re.search(r" near \((.*?)\)", why)
            where = "(%s)" % m2.group(1) if m2 else None
        if key not in seen:
            seen[key] = [0, []]
            order.append(key)
        seen[key][0] += 1
        if where and where not in seen[key][1]:
            seen[key][1].append(where)
    parts = []
    for key in order:
        n, at = seen[key][0], seen[key][1][:3]
        parts.append("%s%s%s" % (
            key, " in %d of the ways tried" % n if n > 1 else "",
            ", near %s" % " and ".join(at) if at else ""))
    text = "%d way%s tried (straight, and routed round what is there): %s." % (
        len(tried), "" if len(tried) == 1 else "s", "; ".join(parts))
    if any(k.startswith("it meets the keep-in volume") for k in order):
        text += (" The inner volume is too tight there for a ribbon: give it room "
                 "(a higher roof or a wider nose at that place), or move the module.")
    return text


def _too_far(mid, m, ends, length, R, at, word, how=""):
    np = _np()
    x = ends[0]
    dist = float(np.linalg.norm(x["end"] - x["start"]))
    over = length - R
    toward = (x["start"] - x["end"]) / (dist or 1.0)
    new_at = np.asarray(at, float) + toward * (over + 2.0)
    raise ReachError(
        "hw.mount(%s): its ribbon would be %s%.0f mm%s, and the Atech cable (%s mm "
        "stock) reaches %.0f mm of route. Port %s's plug is at (%s), the ribbon "
        "leaving it toward %s; the module's cable side is at (%s), %.0f mm from it in "
        "a straight line. Move the module at least %.0f mm nearer that point (e.g. "
        "at=(%s)), or move or turn the board so a free port is near it." % (
            mid, word + " " if word else "", length,
            " (%s)" % how if how else "",
            "/".join(str(s) for s in _kit("p2p_plan").CABLE_STOCK_MM), R,
            "+".join(map(str, m["ports"])), _pt(x["start"]), _word(x["out0"]),
            _pt(x["end"]), dist, over + 2.0, _pt(new_at)))


# ---------------------------------------------------------- shapes
def _box(axes, lo, hi):
    """A Part box spanning lo..hi along the orthonormal right-handed world
    axes (a, b, c) (numpy unit vectors)."""
    import FreeCAD as App
    import Part
    np = _np()
    a, b, c = (np.asarray(v, float) for v in axes)
    size = [max(1e-3, float(hi[i] - lo[i])) for i in range(3)]
    box = Part.makeBox(*size)
    M = App.Matrix(a[0], b[0], c[0], 0, a[1], b[1], c[1], 0, a[2], b[2], c[2], 0, 0, 0, 0, 1)
    box.transformShape(M)
    box.translate(App.Vector(*(a * lo[0] + b * lo[1] + c * lo[2]).tolist()))
    return box


def _rprism(axes, lo, hi, r):
    """A box lo..hi along (a, b, c) whose four edges along c are rounded
    r: a rounded rectangle in (a, b) run along c."""
    import FreeCAD as App
    np = _np()
    cad = _kit("atech_cad")
    a, b, c = (np.asarray(v, float) for v in axes)
    sx, sy, sz = (float(hi[i] - lo[i]) for i in range(3))
    r = min(float(r), 0.5 * min(sx, sy) - 0.01)
    if r > 0.05:
        sh = cad.rounded_box(sx, sy, sz, r)
    else:
        import Part
        sh = Part.makeBox(sx, sy, sz)
    M = App.Matrix(a[0], b[0], c[0], 0, a[1], b[1], c[1], 0, a[2], b[2], c[2], 0, 0, 0, 0, 1)
    sh = sh.copy()
    sh.transformShape(M)
    sh.translate(App.Vector(*(a * lo[0] + b * lo[1] + c * lo[2]).tolist()))
    return sh


def _right(a, b):
    """(a, b, a x b) as unit numpy vectors."""
    np = _np()
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float)
    b = b - (b @ a) * a
    b = b / np.linalg.norm(b)
    return a, b, np.cross(a, b)


#: at most this many points are measured exactly per call (evenly picked
#: among those the grid finds near the shape)
DIST_CAP = 6000


def _dist(P, T, limit=None):
    """Distance from each point of P to triangles T (inf past `limit`):
    points the grid shows far from T are not measured (inf), and of the
    rest at most DIST_CAP, evenly spread (the others inf)."""
    np = _np()
    G = _kit("atech_geom")
    out = np.full(len(P), np.inf)
    if not len(P) or not len(T):
        return out
    idx = np.arange(len(P))
    if limit is not None:
        idx = idx[_near_mask(P, T, max(float(limit), 0.5))]
    if len(idx) > DIST_CAP:
        idx = idx[:: int(math.ceil(len(idx) / float(DIST_CAP)))]
    if len(idx):
        out[idx] = G._pt_tri_dist(P[idx], T, limit=limit)
    return out


def _least(P, shape, limit=5.0):
    """Least distance (mm) from points P to `shape`'s surface, within
    `limit` (None past it)."""
    np = _np()
    if not len(P):
        return None
    d = _dist(P, _tris_of_shape(shape), limit=limit)
    return float(d.min()) if np.isfinite(d).any() else None


def _match(e, fr):
    """The module axis (key, sign) a world direction e runs along."""
    np = _np()
    best = max(((k, s) for k in "rud" for s in (1, -1)),
               key=lambda ks: float(ks[1] * fr[ks[0]] @ e))
    if float(best[1] * fr[best[0]] @ e) < math.cos(math.radians(10)):
        raise HwError("the direction %s does not run along an axis of the module "
                      "(within 10 degrees)" % _pt(e))
    return best


def _span(fr, key, sign):
    lo, hi = fr["lo"][key], fr["hi"][key]
    return (lo, hi) if sign > 0 else (-hi, -lo)


def _band(P, axes, k, sg, edges):
    """The points of P on the side of their box facing sg * axes[k],
    away from the box's other faces by edges[j] (so a side's gap is not
    read off the floor or a corner)."""
    np = _np()
    A = [np.asarray(a, float) for a in axes]
    pr = P @ (A[k] * sg)
    sel = pr >= pr.max() - 0.3
    for j in range(3):
        if j == k or not edges[j]:
            continue
        cj = P @ A[j]
        sel &= (cj > cj.min() + edges[j]) & (cj < cj.max() - edges[j])
    return P[sel]


# ---------------------------------------------------------- the pocket
# ----------------------------------------------- R1766: fixtures kept
#: What a fixture call drew (a pocket, the cradle, the USB-C opening, a
#: saddle, a stop wall) is kept beside plan.json and given back when
#: everything it depends on is as it was: the call's own arguments (a
#: shape by its volume, area, box and face count), the board's placement,
#: every module and ribbon in the document, the plan, the fit table and
#: this file. MEASURED on the car of run six: these calls were 17 s of
#: each 94 s check, and the builder ran 29 checks in one step, changing
#: the fixtures in few of them. Off with ATECH_HW_CACHE_OFF, with a plan
#: given as a dict (tests), and while a test's sabotage switch is on.
FIXTURE_DIR = ".atech_hw_cache"
FIXTURE_MAX = 40


def _fixture_dir():
    path = _cache_path()
    return os.path.join(os.path.dirname(path), FIXTURE_DIR) if path else None


def _fp_arg(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, (list, tuple)):
        return [_fp_arg(x) for x in v]
    if hasattr(v, "BoundBox") and hasattr(v, "Faces"):
        return ["shape"] + _fp_shape(v)
    if hasattr(v, "Name") and hasattr(v, "Placement"):
        return ["object", str(v.Name), _fp_place(v.Placement)]
    return ["?", repr(v)[:80]]


def _fp_doc(doc):
    """Everything in the document a fixture can depend on."""
    ap = _ap()
    bo = ap.board_object(doc, create=False)
    mods = [[int(port), str(getattr(o, "AtechModule", "")), str(getattr(o, "Label", "")),
             str(getattr(o, "AtechJoint", "")), _fp_place(o.Placement)]
            for port, o in sorted(ap.occupied(doc).items())]
    ribbons = sorted(
        [str(o.AtechCableModule), int(getattr(o, "AtechCablePort", 0)),
         round(float(getattr(o, "AtechCableLength", 0.0)), 3)] + _fp_shape(o.Shape)
        for o in doc.Objects if "AtechCableModule" in getattr(o, "PropertiesList", ()))
    return {"board": _fp_place(bo.Placement) if bo is not None else None,
            "modules": mods, "ribbons": ribbons}


def _fixture_key(name, doc, args, kwargs):
    if _SABOTAGE or _fixture_dir() is None:
        return None
    try:
        import hashlib
        import json
        P = _kit("p2p_plan")
        p = plan()
        files = [os.path.abspath(__file__)]
        try:
            files.append(os.path.abspath(_kit("atech_fit").__file__))
        except Exception:                               # noqa: BLE001
            pass
        user_fit = os.path.join(os.path.dirname(_cache_path()), "fit_user.json")
        if os.path.isfile(user_fit):
            files.append(user_fit)
        rec = {"v": CACHE_V, "name": name,
               "files": [[os.path.basename(f), int(os.path.getmtime(f)),
                          os.path.getsize(f)] for f in files],
               "plan": [p.get("modules"), p.get("parts"), p.get("joints"),
                        P.full_order(p)],
               "args": [_fp_arg(a) for a in args],
               "kwargs": {k: _fp_arg(v) for k, v in sorted(kwargs.items())},
               "doc": _fp_doc(doc)}
        return hashlib.sha1(json.dumps(rec, sort_keys=True, default=str).encode(
            "utf-8")).hexdigest()
    except Exception:                                   # noqa: BLE001
        return None


class _NotKept(Exception):
    """A fixture's result holds something that cannot be kept as it is."""


def _enc(v, key, d, n):
    """`v` as JSON, its shapes written as <key>_<i>.brep in folder d
    (n: a one-item list, the next i). Lists, tuples, dicts with text
    keys, numbers, text, None and vectors are kept; anything else raises
    _NotKept, and the call is then simply not kept."""
    if v is None or isinstance(v, (bool, int, str)):
        return ["v", v]
    if isinstance(v, float):
        return ["v", v]
    if hasattr(v, "exportBrep"):
        i = n[0]
        n[0] += 1
        v.exportBrep(os.path.join(d, "%s_%d.brep" % (key, i)))
        return ["brep", i]
    if isinstance(v, (list, tuple)):
        return ["tuple" if isinstance(v, tuple) else "list",
                [_enc(x, key, d, n) for x in v]]
    if isinstance(v, dict):
        if not all(isinstance(k, str) for k in v):
            raise _NotKept("a dict with keys that are not text")
        return ["dict", {k: _enc(x, key, d, n) for k, x in v.items()}]
    if all(hasattr(v, a) for a in ("x", "y", "z")) and not hasattr(v, "Faces"):
        return ["vec", [float(v.x), float(v.y), float(v.z)]]
    try:
        f = float(v)                    # a numpy number
        return ["v", int(f) if isinstance(v, int) else f]
    except (TypeError, ValueError):
        raise _NotKept(type(v).__name__)


def _dec(e, key, d):
    kind, val = e[0], e[1]
    if kind == "v":
        return val
    if kind == "brep":
        import Part
        sh = Part.Shape()
        sh.read(os.path.join(d, "%s_%d.brep" % (key, int(val))))
        if sh.isNull():
            raise _NotKept("an empty shape came back")
        return sh
    if kind in ("list", "tuple"):
        got = [_dec(x, key, d) for x in val]
        return tuple(got) if kind == "tuple" else got
    if kind == "dict":
        return {k: _dec(x, key, d) for k, x in val.items()}
    if kind == "vec":
        import FreeCAD as App
        return App.Vector(*val)
    raise _NotKept(kind)


def _fixture_drop(d, key):
    for g in os.listdir(d):
        if g.startswith(key):
            try:
                os.unlink(os.path.join(d, g))
            except OSError:
                pass


def _fixture_save(key, out):
    d = _fixture_dir()
    if not d or not isinstance(out, dict):
        return
    try:
        import json
        os.makedirs(d, exist_ok=True)
        try:
            rec = _enc(out, key, d, [0])
        except _NotKept:
            _fixture_drop(d, key)
            return
        tmp = os.path.join(d, key + ".json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"v": CACHE_V, "out": rec}, fh)
        os.replace(tmp, os.path.join(d, key + ".json"))
        # keep the folder small: the oldest records go
        recs = sorted((f for f in os.listdir(d) if f.endswith(".json")),
                      key=lambda f: os.path.getmtime(os.path.join(d, f)))
        for f in recs[:-FIXTURE_MAX]:
            _fixture_drop(d, f[:-5])
    except Exception:                                   # noqa: BLE001
        pass


def _fixture_load(key):
    d = _fixture_dir()
    if not d or not key:
        return None
    path = os.path.join(d, key + ".json")
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    try:
        import json
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or data.get("v") != CACHE_V:
            return None
        out = _dec(data["out"], key, d)
        os.utime(path, None)
        return out if isinstance(out, dict) else None
    except Exception:                                   # noqa: BLE001
        return None


def _kept(name):
    """A fixture call whose result is kept between runs (see FIXTURE_DIR)."""
    def deco(fn):
        import functools

        @functools.wraps(fn)
        def run(doc, *args, **kwargs):
            key = _fixture_key(name, doc, args, kwargs)
            got = _fixture_load(key) if key else None
            if got is not None:
                who = next((a for a in args if isinstance(a, str)), "")
                _say("%s%s: as drawn before, nothing it depends on has changed" % (
                    name, " " + who if who else ""))
                return got
            out = fn(doc, *args, **kwargs)
            if key:
                _fixture_save(key, out)
            return out
        return run
    return deco



@_kept("pocket")
def pocket(doc, mid, enters="+Z", wall=None, floor=None, rim=0.0):
    """What holds a cabled module (hw.mount) in a printed part: a frame of
    walls round its case at the clearance that printed (pocket_clear, P:
    0.9 a side for the 1x1 modules), its inner corners rounded no more
    than pocket_corner_r (P: 2.2, so the case's r1.5 corners do not
    bind), a floor `stop` under it, a notch where its ribbon leaves, and
    open toward `enters` - the side it is put in through. A wall in front
    of its working face is opened (cad.opening_for); its face may also
    look out through the open side.

    Returns {"frame": fuse it into the part that carries the module,
    "way_in": the module's clearance and its way in (cut it from parts
    in place before the module), "cap": a plate `stop` over the open side
    for the part that closes it (None when the face looks out that way:
    then that part's own wall, at stop, holds it), "report": what was
    measured}. Raises HwError when what it built does not keep the
    clearance (measured from the module's mesh), or meets the ribbon."""
    import FreeCAD as App
    import Part
    np = _np()
    cad = _kit("atech_cad")
    obj, mid = _obj(doc, mid, "hw.pocket")
    if getattr(obj, "AtechJoint", None) != "cable":
        raise HwError("hw.pocket: %s is plugged into the board: the board holds it "
                      "(hw.stop_wall keeps it from sliding off)" % obj.Label)
    fr = _frame_of(obj)
    e = _axis(enters, "enters")
    ek, es = _match(e, fr)
    e = es * fr[ek]
    others = [k for k in "rud" if k != ek]
    pk = others[0]
    p_ax, q_ax, e_ax = _right(fr[pk], np.cross(e, fr[pk]))
    if float(np.cross(p_ax, q_ax) @ e) < 0:
        q_ax = -q_ax
        e_ax = np.cross(p_ax, q_ax)
    ax = (p_ax, q_ax, e_ax)
    P = fr["P"]
    lo = (P @ np.array(ax).T).min(0)
    hi = (P @ np.array(ax).T).max(0)
    c = _fit("pocket_clear") - float(_SABOTAGE.get("pocket_shrink", 0.0))
    # the corners: Gustav's r2.2 is for the case's r1.5 corners, the edges
    # along the module's thickness (u: a module dropped in flat). Along its
    # other edges the case is square: a corner rounded more than the
    # clearance comes nearer the module than the sides do
    edge_r = _fit("module_corner_r") if ek == "u" else 0.0
    rc = min(_fit("pocket_corner_r"), c + edge_r) + float(_SABOTAGE.get("corner_grow", 0.0))
    stop = _fit("stop")
    w = _fit("wall") if wall is None else float(wall)
    fl = w if floor is None else float(floor)
    cav = _rprism(ax, (lo[0] - c, lo[1] - c, lo[2] - stop),
                  (hi[0] + c, hi[1] + c, hi[2] + 40.0), rc)
    outer = _rprism(ax, (lo[0] - c - w, lo[1] - c - w, lo[2] - stop - fl),
                    (hi[0] + c + w, hi[1] + c + w, hi[2] + float(rim)), rc + w)
    frame = cad.cut(outer, cav)
    # the ribbon's notch: where its socket and ribbon leave the module
    m = module(mid) if mid else None
    cut_more = []
    d_w = fr["d"]
    dk_e = float(d_w @ e_ax)
    if m is not None:
        ends = _ends(doc, m, obj.Placement)
        for x in ends:
            sb = x["socket"].BoundBox
            S = np.array([[sx, sy, sz] for sx in (sb.XMin, sb.XMax)
                          for sy in (sb.YMin, sb.YMax) for sz in (sb.ZMin, sb.ZMax)])
            s_lo = (S @ np.array(ax).T).min(0)
            s_hi = (S @ np.array(ax).T).max(0)
            if dk_e > 0.9:
                continue                      # it leaves through the open side
            if dk_e < -0.9:                   # through the floor
                cut_more.append(_box(ax, (s_lo[0] - c, s_lo[1] - c, lo[2] - stop - fl - 1),
                                     (s_hi[0] + c, s_hi[1] + c, lo[2] + 0.5)))
                continue
            # through a side wall: across the wall, up through the open side
            kd = 0 if abs(float(d_w @ p_ax)) > 0.9 else 1
            ks = 1 - kd
            sgn = float(np.sign(d_w @ ax[kd]))
            mid_s = 0.5 * (s_lo[ks] + s_hi[ks])
            half = 0.5 * max(s_hi[ks] - s_lo[ks], _ap().CABLE_W) + c
            nlo, nhi = [0.0] * 3, [0.0] * 3
            nlo[ks], nhi[ks] = mid_s - half, mid_s + half
            if sgn > 0:
                nlo[kd], nhi[kd] = hi[kd] - 1.0, hi[kd] + c + w + 1.0
            else:
                nlo[kd], nhi[kd] = lo[kd] - c - w - 1.0, lo[kd] + 1.0
            nlo[2], nhi[2] = min(s_lo[2], lo[2]) - c, hi[2] + 40.0
            cut_more.append(_box(ax, nlo, nhi))
    if cut_more:
        frame = cad.cut(frame, cut_more, optional=True)
    # the working face: open the frame in front of it
    faces = _ap().working_faces(obj.AtechModule, obj.Placement)
    face_w = np.array(faces[0]["world"], float)
    face_open = float(face_w @ e_ax) > 0.9
    before = frame.Volume
    if not face_open and not _SABOTAGE.get("skip_face"):
        # opening_for casts from 1 mm behind the part it is given: behind the
        # whole module that is inside the frame's back wall (0.9 off), and it
        # opened that wall instead. A 2 mm slice at the face is given instead
        import FreeCAD as App
        bb = App.BoundBox(obj.Mesh.BoundBox)
        k = int(np.argmax(np.abs(face_w)))
        lo_b = [bb.XMin, bb.YMin, bb.ZMin]
        hi_b = [bb.XMax, bb.YMax, bb.ZMax]
        if face_w[k] > 0:
            lo_b[k] = hi_b[k] - 2.0
        else:
            hi_b[k] = lo_b[k] + 2.0
        try:
            frame = cad.opening_for(frame, App.BoundBox(*(lo_b + hi_b)), clearance=0.5 * stop,
                                    axis=tuple(float(x) for x in face_w))
        except Exception as exc:                        # noqa: BLE001
            raise HwError("hw.pocket(%s): the frame's wall in front of its working face "
                          "(%s) could not be opened: %s" % (obj.Label, _word(face_w), exc))
    if not face_open:
        # MEASURE: rays from the face out through the window
        F = fr["S"]
        Fp = F[(F @ face_w) >= (F @ face_w).max() - 0.05]
        Fp = Fp[:: max(1, len(Fp) // 25)]
        blocked_rays = 0
        for q in Fp:
            p0 = App.Vector(*(q + face_w * 0.05))
            hit = frame.common(Part.makeLine(p0, p0 + App.Vector(*(face_w * (c + w + 2.0)))))
            blocked_rays += 1 if hit.Edges else 0
        if blocked_rays:
            raise HwError("hw.pocket(%s): %d of %d rays from its working face still meet the "
                          "frame (it removed %.1f mm3 in front of the face)" % (
                              obj.Label, blocked_rays, len(Fp), before - frame.Volume))
    # the cap for the closing part (only when the face does not look out there)
    cap = None
    if not face_open:
        cap = _rprism(ax, (lo[0] - c - w, lo[1] - c - w, hi[2] + stop),
                      (hi[0] + c + w, hi[1] + c + w, hi[2] + stop + _fit("rib")), rc + w)
        if cut_more:
            cap = cad.cut(cap, cut_more, optional=True)
    way_in = [_rprism(ax, (lo[0] - c, lo[1] - c, lo[2] - stop),
                      (hi[0] + c, hi[1] + c, hi[2] + 60.0), rc)] + list(cut_more)
    # MEASURE: the clearance on each side, the corners, the floor, the ribbon
    T = _tris_of_shape(frame)
    rep = {"enters": _word(e), "drawn_clear_mm": round(c, 3), "corner_r_mm": rc,
           "wall_mm": w, "floor_mm": fl, "stop_mm": stop}
    sides = {}
    P = fr["S"]
    for k in (0, 1):
        for sg in (1, -1):
            v = ax[k] * sg
            if float(v @ face_w) > 0.9:
                continue                      # the face side: its window, below
            S = _band(P, ax, k, sg, (rc + 0.5, rc + 0.5, 1.0))
            d = _dist(S, T, limit=c + w + 2.0)
            if np.isfinite(d).any():
                sides[_word(v)] = round(float(d.min()), 3)
    up_band = P[(P @ e_ax) > lo[2] + 1.0]
    dall = _dist(up_band, T, limit=c + w + 2.0)
    least = float(dall.min()) if np.isfinite(dall).any() else None
    Sf = _band(P, ax, 2, -1, (rc, rc, 0.0))
    df = _dist(Sf, T, limit=stop + fl + 2.0)
    rep["side_clear_mm"] = sides
    rep["corner_clear_mm"] = None if least is None else round(least, 3)
    rep["floor_gap_mm"] = round(float(df.min()), 3) if np.isfinite(df).any() else None
    fk = next((k for k in range(3) if abs(float(face_w @ ax[k])) > 0.9), None)
    if not face_open and fk is not None:
        Sw = _band(P, ax, fk, 1 if float(face_w @ ax[fk]) > 0 else -1, (0.0, 0.0, 0.0))
        dw = _dist(Sw, T, limit=c + w + 2.0)
        rep["face_rim_mm"] = round(float(dw.min()), 3) if np.isfinite(dw).any() else None
    got = [x for x in (least, rep["floor_gap_mm"]) if x is not None]
    least = min(got) if got else None
    rep["least_mm"] = None if least is None else round(least, 3)
    cl, sock_in = [], 0.0
    ends_by = {x["port"]: x for x in (_ends(doc, m, obj.Placement) if m else [])}
    G = _kit("atech_geom")
    for cb in _ap().cables_of(doc, obj):
        Q = _surface_points(_tris_of_shape(cb.Shape), 0.8)
        x = ends_by.get(int(cb.AtechCablePort))
        if x is not None:
            # the socket (on the module's pins) is judged by volume; the
            # ribbon by its distance
            sock_in += frame.common(x["socket"]).Volume
            for part_ in (x["socket"], x["plug"]):
                dd = G._pt_tri_dist(Q, _tris_of_shape(part_), limit=0.6)
                Q = Q[~np.isfinite(dd)]
        dq = _dist(Q, T, limit=3.0)
        if np.isfinite(dq).any():
            i = int(np.argmin(dq))
            cl.append(float(dq[i]))
            rep.setdefault("ribbon_near", []).append(_pt(Q[i]))
    rep["ribbon_gap_mm"] = round(min(cl), 3) if cl else None
    rep["socket_in_frame_mm3"] = round(sock_in, 3)
    if sock_in > 1e-3:
        raise HwError("hw.pocket(%s): the frame cuts into the ribbon's socket on the "
                      "module's pins (%.2f mm3)" % (obj.Label, sock_in))
    want = _fit("pocket_clear")
    bad = [s for s, v in sides.items() if v < want - 0.05]
    if bad:
        raise HwError("hw.pocket(%s): the frame stands %s mm off the module on %s, under "
                      "the %.2f mm a side that printed (pocket_clear, P): it would bind "
                      "as Gustav's 0.4 mm tray did" % (
                          obj.Label, ", ".join("%.2f" % sides[s] for s in bad),
                          ", ".join(bad), want))
    if rep["corner_clear_mm"] is not None and rep["corner_clear_mm"] < want - 0.05:
        raise HwError("hw.pocket(%s): at its corners the frame comes %.2f mm from the module, "
                      "under the %.2f a side that printed: the corners (r%.2f) are rounder "
                      "than the module's own" % (obj.Label, rep["corner_clear_mm"], want, rc))
    if least is not None and least < stop - 0.05:
        raise HwError("hw.pocket(%s): the frame comes %.2f mm from the module somewhere "
                      "(a corner or the floor), under the %.2f stop" % (obj.Label, least, stop))
    if cl and min(cl) < _fit("ribbon_gap") - 1e-6:
        raise HwError("hw.pocket(%s): its ribbon passes %.2f mm from the frame near (%s) "
                      "(ribbon_gap %.1f): mount it with the cable side toward the notch, or "
                      "route the ribbon away from the frame first" % (
                          obj.Label, min(cl), "; ".join(rep.get("ribbon_near", [])),
                          _fit("ribbon_gap")))
    _say("pocket %s: open %s, %.2f a side drawn (P), measured %s; corners r%.1f (P), %.2f "
         "there; floor %.2f under it; ribbon %s off the frame%s" % (
             obj.Label, _word(e), c, ", ".join("%s %.2f" % kv for kv in sorted(sides.items())),
             rc, rep["corner_clear_mm"] or 0.0, rep["floor_gap_mm"] or 0.0,
             "%.2f" % rep["ribbon_gap_mm"] if rep["ribbon_gap_mm"] is not None else "far",
             "" if cap is not None else "; its face looks out the open side: the part "
             "that closes it holds it there (its wall %.1f mm over the module)" % stop))
    return {"frame": frame, "way_in": way_in, "cap": cap, "report": rep}


# ---------------------------------------------------------- the board cradle
@_kept("board_cradle")
def board_cradle(doc, floor=2.0, rim=2.0):
    """What holds the board in the part that carries it: a tray with a
    recess of the board's outline at the clearance that printed
    (board_recess_clear, P: 0.6 a side; corners the board's own radius +
    it), the board resting on its floor and its walls a stop all round;
    the tray's top stays module_floor_gap (P/A: 0.3) under every seated
    module and plug, so every slide-in path over it stays free.

    Returns {"tray": fuse it into (or use as) the carrying part,
    "recess": the recess alone, to cut into a part you already have,
    "report": what was measured}. Raises HwError when the walls would be
    lower than 0.5 mm (nothing to hold the board), when what it built
    does not keep the clearance, or meets a module or a way in."""
    np = _np()
    cad = _kit("atech_cad")
    b, R, t = _board_frame(doc)
    X, Y, Z = R[:, 0], R[:, 1], R[:, 2]
    bx, bz = _fit("board_x"), _fit("board_z")
    y_u = _fit("board_underside_y")
    r0 = _fit("board_corner_r")
    c = _fit("board_recess_clear") - float(_SABOTAGE.get("recess_shrink", 0.0))
    gap = _fit("module_floor_gap")
    ax = (X, -Z, Y)                       # right-handed: X x (-Z) = Y
    # the lowest module, plug or ribbon over the board's outline zone
    lows = []
    occ = list({o.Name: o for o in _ap().occupied(doc).values()}.values())

    def over(P):
        q = P - t
        return P[(q @ X > bx[0] - c - rim - 1) & (q @ X < bx[1] + c + rim + 1)
                 & (q @ Z > bz[0] - c - rim - 1) & (q @ Z < bz[1] + c + rim + 1)]
    for o in occ:
        P = over(np.array([(p.x, p.y, p.z) for p in o.Mesh.Points], float))
        if len(P):
            lows.append((float(((P - t) @ Y).min()), o.Label))
    notches = []
    for o in occ:
        if getattr(o, "AtechJoint", None) == "cable":
            ns = [int(n) for n in o.AtechPorts]
            notches += [_notch(x, rim) for x in _ap().cable_ends(
                doc, o.AtechModule, ns[0] if len(ns) == 1 else tuple(ns), o.Placement)]
    for o in doc.Objects:
        if getattr(o, "AtechCableModule", None):
            P = over(_surface_points(_tris_of_shape(o.Shape), 2.0))
            P = P[~_in_notch(P, notches)] if len(P) and notches else P
            if len(P):
                lows.append((float(((P - t) @ Y).min()), o.Label))
    low = min(lows + [(0.0, "")])
    y_top = low[0] - gap + float(_SABOTAGE.get("cradle_raise", 0.0))
    if y_top - y_u < 0.5:
        raise HwError("hw.board_cradle: %s reaches %.2f mm under the board's PCB top "
                      "within the cradle's outline, so the recess walls would be %.2f mm "
                      "high: route it clear of the space under the board" % (
                          low[1], -low[0], y_top - y_u))

    def span(lo_x, hi_x, lo_z, hi_z, y0, y1):
        # (X, -Z, Y) coordinates: -Z flips the z range; t is added after
        return (lo_x, -hi_z, y0), (hi_x, -lo_z, y1)

    def at(sh):
        sh.translate(__import__("FreeCAD").Vector(*t.tolist()))
        return sh
    lo_, hi_ = span(bx[0] - c, bx[1] + c, bz[0] - c, bz[1] + c, y_u, y_top + 30.0)
    recess = at(_rprism(ax, lo_, hi_, r0 + c))
    lo_, hi_ = span(bx[0] - c - rim, bx[1] + c + rim, bz[0] - c - rim, bz[1] + c + rim,
                    y_u - floor, y_top)
    tray = cad.cut(at(_rprism(ax, lo_, hi_, r0 + c + rim)), recess)
    # a channel where each ribbon leaves the board: a ribbon twisting out of
    # its plug swings its edge down past the cradle's rim
    notch = [_box(*nt) for nt in notches]
    if notch:
        tray = cad.cut(tray, notch, optional=True)
    # MEASURE
    T = _tris_of_shape(tray)
    BT = _tris_of_mesh(b.Mesh)
    q = (BT.reshape(-1, 3) - t)
    qx, qy, qz = (q @ X).reshape(-1, 3), (q @ Y).reshape(-1, 3), (q @ Z).reshape(-1, 3)
    edge = ((qx.min(1) < bx[0] + 1.5) | (qx.max(1) > bx[1] - 1.5) | (qz.min(1) < bz[0] + 1.5)
            | (qz.max(1) > bz[1] - 1.5)) & (qy.min(1) < y_top)
    B = _surface_points(BT[edge], 0.5)
    yb = (B - t) @ Y
    side = B[(yb > y_u + 0.7) & (yb < y_top - 0.1)]
    sides = {}
    for k, v in ((0, X), (0, -X), (1, Z), (1, -Z)):
        S = _band(side, (X, Z, Y), k, 1 if float(v @ (X, Z)[k]) > 0 else -1,
                  (r0 + 1.0, r0 + 1.0, 0.0))
        d = _dist(S, T, limit=c + 2.0)
        if np.isfinite(d).any():
            sides[_word(v)] = round(float(d.min()), 3)
    d_all = _dist(side, T, limit=c + 2.0)
    least = float(d_all.min()) if np.isfinite(d_all).any() else None
    under = B[yb < y_u + 0.05]
    du = _dist(under, T, limit=1.0)
    rest = round(float(du.min()), 3) if np.isfinite(du).any() else None
    mods = {}
    for o in occ:
        P = np.array([(p.x, p.y, p.z) for p in o.Mesh.Points], float)
        d = _dist(P, T, limit=gap + 1.0)
        mods[o.Label] = round(float(d.min()), 3) if np.isfinite(d).any() else None
    blocked = []
    for what, sh in keepout(doc):
        if what.startswith("slide") or what.startswith("plug"):
            v = tray.common(sh).Volume
            if v > 1e-3:
                blocked.append("%s (%.2f mm3)" % (what, v))
    rep = {"drawn_clear_mm": round(c, 3), "side_clear_mm": sides, "lowest_over": low[1],
           "least_mm": None if least is None else round(least, 3), "rests_gap_mm": rest,
           "wall_mm": round(y_top - y_u, 2), "module_gap_mm": mods,
           "corner_r_mm": round(r0 + c, 2)}
    want = _fit("board_recess_clear")
    bad = [s for s, v in sides.items() if v < want - 0.05]
    if bad or (least is not None and least < want - 0.15):
        raise HwError("hw.board_cradle: the recess wall stands %s mm off the board (%s), "
                      "under the %.2f a side that printed (board_recess_clear, P): 0.3 was "
                      "too tight on Gustav's scale" % (
                          ", ".join("%.2f" % sides[s] for s in bad) or "%.2f" % least,
                          ", ".join(bad) or "a corner", want))
    close = {k: v for k, v in mods.items() if v is not None and v < gap - 0.02}
    if close or blocked:
        raise HwError("hw.board_cradle: the tray comes %s under %s, or crosses a way in "
                      "(%s): a module must slide in over it" % (
                          ", ".join("%.2f mm" % v for v in close.values()) or "-",
                          ", ".join(close) or "-", ", ".join(blocked) or "-"))
    _say("board_cradle: recess %.2f a side drawn (P), measured %s, least %.2f; walls %.2f "
         "high, the board resting on the floor (gap %s); %.2f under the lowest module "
         "(module_floor_gap %.1f)" % (
             c, ", ".join("%s %.2f" % kv for kv in sorted(sides.items())), least or 0.0,
             y_top - y_u, rest, min([v for v in mods.values() if v is not None] or [gap]),
             gap))
    return {"tray": tray, "recess": recess, "report": rep}


# ---------------------------------------------------------- USB-C
def _usbc(doc):
    for o in doc.Objects:
        if getattr(o, "AtechModule", None) == "usbc" and getattr(o, "AtechRole", None) == "module":
            return o
    raise HwError("there is no USB-C module in the document: hw.seat_all(doc) seats the "
                  "plan's (port 8)")


def _usbc_mouth(doc, usb):
    """(d, u, w, mouth, centre, size, P): the receptacle's mouth measured
    from the module's mesh (atech_geom.socket_face)."""
    np = _np()
    G = _kit("atech_geom")
    b = _ap().board_object(doc, create=False)
    _tilt, bn = G.board_tilt(b.Mesh)
    r = usb.Placement.Rotation
    axes = [[float(c) for c in r.multVec(__import__("FreeCAD").Vector(*e))]
            for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    dv, P = G.socket_face(usb.Mesh, bn, axes)
    if dv is None:
        raise HwError("the USB-C module's socket mouth could not be measured")
    d = np.array(dv, float)
    d /= np.linalg.norm(d)
    bn = np.array(bn, float)
    u = np.cross(d, bn)
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    mouth = float((P @ d).max())
    cu = 0.5 * float((P @ u).min() + (P @ u).max())
    cw = 0.5 * float((P @ w).min() + (P @ w).max())
    size = (float(np.ptp(P @ u)), float(np.ptp(P @ w)))
    return d, u, w, mouth, cu, cw, size


@_kept("usbc_opening")
def usbc_opening(doc, wall, lands=True):
    """The USB-C plug's way in through `wall` (the part in front of the
    USB-C module on port 8): an opening of usbc_open (13.5 x 7.5, r 3.25:
    room for a USB-IF plug's overmold, usbc_plug_body, not only its metal
    tip) from the receptacle's mouth through the first wall it meets, and
    with lands=True two ribs above and below it that stop `stop` off the
    module's face, so pulling the plug does not pull the module off port 8.

    Returns {"wall": the cut wall, "keepout": the plug's room, usbc_keepout
    deep from the mouth (keep every part out of it), "report"}. Raises
    HwError when no wall stands in front of the mouth, or when the plug's
    body would still touch the wall."""
    import FreeCAD as App
    np = _np()
    cad = _kit("atech_cad")
    usb = _usbc(doc)
    d, u, w, mouth, cu, cw, msize = _usbc_mouth(doc, usb)
    W, H = _fit("usbc_open")
    W -= float(_SABOTAGE.get("usbc_shrink", 0.0))
    H -= float(_SABOTAGE.get("usbc_shrink", 0.0))
    r = _fit("usbc_r")
    depth = _fit("usbc_keepout")[2]
    lift = 0.05
    base = u * cu + w * cw
    far = 200.0
    ends, centre = [], None
    for fu, fw in ((0, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        q = base + u * (fu * 0.45 * W) + w * (fw * 0.45 * H) + d * (mouth + lift)
        rr = cad._runs_on_line(wall, App.Vector(*q), App.Vector(*(q + d * far)))
        if rr:
            ends.append(rr[0])
            if (fu, fw) == (0, 0):
                centre = rr[0]
    if not ends:
        raise HwError("hw.usbc_opening: nothing of the wall stands in front of the USB-C "
                      "mouth (facing %s) within %g mm - pass the part the plug comes in "
                      "through" % (_word(d), far))
    first = min(x[0] for x in ends)
    exit_ = max(x[1] for x in ends if x[0] < min(y[1] for y in ends))
    ax = (u, w, d)
    s0 = mouth + lift
    tool = _rprism(ax, (cu - W / 2, cw - H / 2, s0), (cu + W / 2, cw + H / 2, s0 + exit_ + 0.5),
                   r)
    out = _cut_or_say(cad, wall, tool, "hw.usbc_opening", (
        "the opening %.1f x %.1f in front of the USB-C mouth, facing %s, through the "
        "wall %.1f to %.1f mm ahead of it" % (W, H, _word(d), first + lift, exit_ + lift)))
    rep = {"open_mm": (round(W, 2), round(H, 2)), "r_mm": r, "mouth_mm": tuple(
        round(x, 2) for x in msize), "faces": _word(d),
        "wall_in_front_mm": round(first + lift, 2),
        "wall_mm": round((centre or ends[0])[1] - (centre or ends[0])[0], 2)}
    # lands: stop the module's face, above and below the opening
    U = np.array([(p.x, p.y, p.z) for p in usb.Mesh.Points], float)
    foot = (np.abs(U @ u - cu) <= 0.5 * msize[0] + 0.3) & (np.abs(U @ w - cw) <= 0.5 * msize[1] + 0.3)
    case = U[~foot]                         # the receptacle stands proud of the case
    case_face = float((case @ d).max())
    stop = _fit("stop")
    land_w = _fit("usbc_land")[0]
    gap_now = mouth + lift + first - case_face
    made = []
    if lands and gap_now > stop + 0.05:
        b = _ap().board_object(doc, create=False)
        Bt = _tris_of_mesh(b.Mesh)
        u0, u1 = float((case @ u).min()) + 1.0, float((case @ u).max()) - 1.0
        for sg in (1, -1):
            w_in = cw + sg * H / 2
            w_out = w_in + sg * land_w
            wl, wh = min(w_in, w_out), max(w_in, w_out)
            cw_lo, cw_hi = float((case @ w).min()), float((case @ w).max())
            if wh < cw_lo + 0.3 or wl > cw_hi - 0.3:
                continue                      # off the module's face
            land = _box(ax, (u0, wl, case_face + stop), (u1, wh, mouth + lift + first + 0.5))
            pts = _surface_points(_tris_of_shape(land), 0.5)
            db = _dist(pts, Bt, limit=stop)
            if np.isfinite(db).any():
                continue                      # it would meet the board
            made.append(land)
        if made:
            out = cad.fuse_one(out, *made)
    rep["lands"] = len(made)
    dl = _dist(case[(case @ d) > case_face - 0.3], _tris_of_shape(out), limit=gap_now + 1.0)
    rep["module_face_gap_mm"] = round(float(dl.min()), 3) if np.isfinite(dl).any() \
        else round(gap_now, 3)
    # MEASURE: the plug body's room through the cut wall
    pw, ph = _fit("usbc_plug_body")
    # its corners: no radius is on record; taken as the opening's own less
    # the margin round it (assumed), so the margin is the same all round
    rb = max(0.0, _fit("usbc_r") - 0.5 * (_fit("usbc_open")[1] - ph))
    body = _rprism(ax, (cu - pw / 2, cw - ph / 2, mouth + lift), (cu + pw / 2, cw + ph / 2,
                                                                 mouth + depth), rb)
    shared = out.common(body).Volume
    PB = _surface_points(_tris_of_shape(body), 0.5)
    dpb = _dist(PB, _tris_of_shape(out), limit=3.0)
    room = float(dpb.min()) if np.isfinite(dpb).any() else None
    rep["plug_body_mm"] = (pw, ph, round(rb, 2))
    rep["plug_room_mm"] = None if room is None else round(room, 3)
    if shared > 1e-3 or (room is not None and room < 0.5 * min(W - pw, H - ph) - 0.05):
        raise HwError("hw.usbc_opening: a USB-IF plug body (%.2f x %.2f) still meets the "
                      "wall (%.2f mm3 shared, %.2f mm room): the opening is not where the "
                      "plug comes in" % (pw, ph, shared, room or 0.0))
    if rep["module_face_gap_mm"] > _fit("backlash_max") + stop:
        print("hw: WARNING usbc_opening: the wall stands %.2f mm off the USB-C module's "
              "face, and no land could be added: pulling the plug pulls the module off "
              "port 8 - bring the wall nearer, or add a stop" % rep["module_face_gap_mm"])
    keep = _rprism(ax, (cu - W / 2, cw - H / 2, mouth + lift),
                   (cu + W / 2, cw + H / 2, mouth + depth), r)
    _say("usbc_opening: %.1f x %.1f r%.2f (STD/A) facing %s through a %.2f mm wall %.2f mm in "
         "front of the mouth; a %.2f x %.2f plug body has %.2f mm round it; %d land%s, the "
         "module's face %.2f off the stop" % (
             W, H, r, _word(d), rep["wall_mm"], rep["wall_in_front_mm"], pw, ph, room or 0.0,
             len(made), "" if len(made) == 1 else "s", rep["module_face_gap_mm"]))
    return {"wall": out, "keepout": keep, "report": rep}


# ---------------------------------------------------------- motor saddle
def _cut_or_say(cad, shape, tool, who, what):
    """cad.cut(shape, tool), tried again on a cleaned copy when the kernel
    says it removed nothing, and an HwError that says what to do when it
    still does (R1763). MEASURED on a car: the USB-C opening "removed
    nothing" from a shell that six fixtures had just been fused into,
    three checks in a row, with cad.cut's own message (positions are
    wrong) - they were not: the fused shell had lost its clean faces."""
    errs = []
    tries = (lambda sh: sh,
             lambda sh: sh.removeSplitter(),
             lambda sh: _healed(sh))
    for prep in tries:
        try:
            return cad.cut(prep(shape), tool)
        except Exception as exc:                        # noqa: BLE001
            errs.append(str(exc).split(" - ")[0][:120])
    raise HwError("%s: %s could not be cut from the part given (%s). The part's "
                  "shape is the trouble, not the place: make this call on the part "
                  "BEFORE other fixtures are fused into it, or fuse them with one "
                  "cad.fuse_one(part, a, b, ...) and pass its result here."
                  % (who, what, errs[-1] if errs else "no reason given"))


def _healed(shape):
    """A copy of `shape` with its tolerances put right (ShapeFix)."""
    sh = shape.copy()
    try:
        sh.fix(0.01, 0.005, 0.05)
    except Exception:                                   # noqa: BLE001
        pass
    return sh


@_kept("motor_saddle")
def motor_saddle(doc, mid, depth=3.0, cheek=None):
    """What carries a seated dc_motor's gearbox where it hangs past the
    board's edge (20 mm): a saddle `stop` under it, with cheeks up its
    sides at the slide clearance (it still slides in along its shaft),
    ending at the gearbox's face so its shaft and what goes on it are
    free; and a strap `stop` over it for a part that goes on after it.

    Returns {"saddle", "strap", "report"}. Raises HwError when the saddle
    would touch the shaft, reach past the gearbox's face, or block the
    motor's way in."""
    np = _np()
    cad = _kit("atech_cad")
    obj, mid = _obj(doc, mid, "hw.motor_saddle")
    if obj.AtechModule != "dc_motor" or getattr(obj, "AtechJoint", None) == "cable":
        raise HwError("hw.motor_saddle: %s is not a dc_motor plugged into the board"
                      % obj.Label)
    fr = _frame_of(obj)
    s = cad.motor_shaft(obj)
    o_ax = _vec(s["axis"])                        # out of the gearbox
    tip = _vec(s["tip"])
    o_face = float(tip @ o_ax) - float(s["length"])
    b, R, t = _board_frame(doc)
    Bp = np.array([(p.x, p.y, p.z) for p in b.Mesh.Points], float)
    o_edge = float((Bp @ o_ax).max())
    up = fr["u"]
    ax = _right(np.cross(o_ax, up), o_ax)         # (r, out, up)
    P = fr["S"]
    gear = P[((P @ o_ax) > o_edge + 0.5) & ((P @ o_ax) < o_face - 0.05)]
    if not len(gear):
        raise HwError("hw.motor_saddle: %s does not hang past the board's edge" % obj.Label)
    G = gear @ np.array(ax).T
    glo, ghi = G.min(0), G.max(0)
    stop = _fit("stop") - float(_SABOTAGE.get("saddle_lift", 0.0))
    sl = _fit("slide")
    w = _fit("wall")
    ch = min(6.0, 0.5 * (ghi[2] - glo[2])) if cheek is None else float(cheek)
    o0, o1 = o_edge + 0.5, o_face
    base = _box(ax, (glo[0] - sl - w, o0, glo[2] - stop - depth), (ghi[0] + sl + w, o1,
                                                                    glo[2] - stop))
    cheeks = [_box(ax, (glo[0] - sl - w, o0, glo[2] - stop - 0.5), (glo[0] - sl, o1,
                                                                   glo[2] + ch)),
              _box(ax, (ghi[0] + sl, o0, glo[2] - stop - 0.5), (ghi[0] + sl + w, o1,
                                                                glo[2] + ch))]
    saddle = cad.fuse_one(base, *cheeks)
    mid_o = 0.5 * (o0 + o1)
    rib = _fit("rib") + 4.0
    strap = cad.fuse_one(
        _box(ax, (glo[0] - sl - w, mid_o - rib / 2, ghi[2] + stop),
             (ghi[0] + sl + w, mid_o + rib / 2, ghi[2] + stop + w)),
        _box(ax, (glo[0] - sl - w, mid_o - rib / 2, ghi[2] - ch),
             (glo[0] - sl, mid_o + rib / 2, ghi[2] + stop + 0.5)),
        _box(ax, (ghi[0] + sl, mid_o - rib / 2, ghi[2] - ch),
             (ghi[0] + sl + w, mid_o + rib / 2, ghi[2] + stop + 0.5)))
    # MEASURE
    Ts = _tris_of_shape(saddle)
    under = gear[(gear @ -up) >= (gear @ -up).max() - 0.3]
    du = _dist(under, Ts, limit=3.0)
    gap_under = float(du.min()) if np.isfinite(du).any() else None
    dall = _dist(gear, Ts, limit=3.0)
    least = float(dall.min()) if np.isfinite(dall).any() else None
    shaft = P[(P @ o_ax) > o_face + 0.2]
    dsh = [x for x in (_least(shaft, saddle, 6.0), _least(shaft, strap, 6.0)) if x is not None]
    reach_o = float((_surface_points(Ts, 1.0) @ o_ax).max())
    corr = [sh for what, sh in keepout(doc) if what.startswith("slide %s" % obj.Label)]
    blocked = sum(saddle.common(sh).Volume for sh in corr)
    rep = {"gap_under_mm": None if gap_under is None else round(gap_under, 3),
           "least_mm": None if least is None else round(least, 3),
           "shaft_clear_mm": round(min(dsh), 2) if dsh else None,
           "past_face_mm": round(reach_o - o_face, 3), "cheek_mm": round(ch, 2),
           "way_in_blocked_mm3": round(blocked, 3)}
    if least is not None and least < min(stop, sl) - 0.05 - 1e-9 or \
            (gap_under is not None and gap_under < _fit("stop") - 0.05):
        raise HwError("hw.motor_saddle(%s): the saddle comes %.2f mm from the gearbox, under "
                      "the %.2f stop" % (obj.Label, min(x for x in (least, gap_under)
                                                       if x is not None), _fit("stop")))
    if reach_o > o_face + 1e-3 or (dsh and min(dsh) < 0.5):
        raise HwError("hw.motor_saddle(%s): the saddle reaches %.2f mm past the gearbox's "
                      "face or %.2f mm from the shaft: the shaft and its wheel must turn free"
                      % (obj.Label, reach_o - o_face, min(dsh) if dsh else -1))
    if blocked > 1e-3:
        raise HwError("hw.motor_saddle(%s): the saddle blocks the motor's way in (%.2f mm3)"
                      % (obj.Label, blocked))
    _say("motor_saddle %s: %.2f under the gearbox (stop), cheeks %.2f off its sides "
         "(slide), ends at the gearbox's face, %s from the shaft; its way in is free"
         % (obj.Label, gap_under or 0.0, sl, "%.1f mm" % min(dsh) if dsh else "over 6 mm"))
    return {"saddle": saddle, "strap": strap, "report": rep}


# ---------------------------------------------------------- stop walls
@_kept("stop_wall")
def stop_wall(doc, mid, part=None, rib=None):
    """A wall `stop` off a seated module's outboard face, so it cannot
    slide back off its port: it stands in the module's way in, so it
    belongs to a part that goes on AFTER the module (`part`, a plan part
    id, is checked against the plan's order). Not for usbc (its face is
    the socket: hw.usbc_opening's lands stop it) or a dc_motor (its shaft:
    hw.motor_saddle's strap). Returns {"wall", "report"}."""
    np = _np()
    obj, mid = _obj(doc, mid, "hw.stop_wall")
    if getattr(obj, "AtechJoint", None) == "cable":
        raise HwError("hw.stop_wall: %s is on a cable: hw.pocket holds it" % obj.Label)
    if obj.AtechModule == "usbc":
        raise HwError("hw.stop_wall: the USB-C module's outboard face is its socket: "
                      "hw.usbc_opening(doc, wall) adds the lands that stop it")
    if obj.AtechModule == "dc_motor":
        raise HwError("hw.stop_wall: a dc_motor's outboard face carries its shaft: "
                      "hw.motor_saddle(doc, ...)'s strap holds it")
    part = part_id(part)
    if part is not None and mid is not None:
        if _before(part, mid):
            raise HwError("hw.stop_wall: %s goes in before %s in the plan's order, so a "
                          "wall on it would block %s's way in: put the wall on a part "
                          "fitted after it (%s)" % (part, mid, mid, ", ".join(
                              x for x in order() if x not in {m["id"] for m in
                                                             plan()["modules"]}
                              and not _before(x, mid)) or "none"))
    fr = _frame_of(obj)
    s = _vec(obj.AtechSlideAxis)
    o_ax = -s
    up = fr["u"]
    ax = _right(np.cross(o_ax, up), o_ax)        # (r, out, up)
    P = fr["P"]
    Q = P @ np.array(ax).T
    lo, hi = Q.min(0), Q.max(0)
    stop = _fit("stop") - float(_SABOTAGE.get("stop_shift", 0.0))
    t = _fit("rib") if rib is None else float(rib)
    wall = _box(ax, (lo[0] + 0.5, hi[1] + stop, lo[2] + 0.5), (hi[0] - 0.5, hi[1] + stop + t,
                                                                hi[2]))
    T = _tris_of_shape(wall)
    S = fr["S"]
    face = S[(S @ o_ax) >= (S @ o_ax).max() - 0.3]
    d = _dist(face, T, limit=3.0)
    gap = float(d.min()) if np.isfinite(d).any() else None
    others = []
    for o in doc.Objects:
        if o.Name == obj.Name or getattr(o, "AtechRole", None) not in ("board", "module"):
            continue
        Po = np.array([(p.x, p.y, p.z) for p in o.Mesh.Points], float)
        dd = _dist(Po, T, limit=0.3)
        if np.isfinite(dd).any():
            others.append("%s %.2f" % (o.Label, float(dd.min())))
    rep = {"gap_mm": None if gap is None else round(gap, 3), "rib_mm": t,
           "near": others}
    if gap is None or gap < _fit("stop") - 0.05 or gap > _fit("backlash_max"):
        raise HwError("hw.stop_wall(%s): the wall stands %s mm off the module's face; the "
                      "stop is %.2f (within backlash_max %.2f)" % (
                          obj.Label, "far" if gap is None else "%.2f" % gap, _fit("stop"),
                          _fit("backlash_max")))
    if others:
        raise HwError("hw.stop_wall(%s): the wall comes within 0.3 mm of %s" % (
            obj.Label, ", ".join(others)))
    _say("stop_wall %s: %.2f off its outboard face (stop, A), %.1f thick%s" % (
        obj.Label, gap, t, " on %s, which goes on after it" % part if part else ""))
    return {"wall": wall, "report": rep}


# ---------------------------------------------------------- keep-outs
def _corridor(o, length=None):
    """A seated module's way in: its box (r, u along its slide), grown by
    the slide clearance (CORRIDOR_UNDER under it), from where it sits out
    along its slide axis by its travel plus its own length."""
    np = _np()
    fr = _frame_of(o)
    s = _vec(o.AtechSlideAxis)
    ax = _right(fr["r"], fr["u"])
    if float(ax[2] @ s) < 0:
        ax = (-ax[0], ax[1], -ax[2])
    P = fr["P"]
    Q = P @ np.array(ax).T
    lo, hi = Q.min(0), Q.max(0)
    sl = _fit("slide")
    travel = float(o.AtechSlideOut)
    ext = (travel + (hi[2] - lo[2]) + 2.0) if length is None else float(length)
    ext -= float(_SABOTAGE.get("keepout_short", 0.0))
    return _box(ax, (lo[0] - sl, lo[1] - CORRIDOR_UNDER, lo[2] - ext),
                (hi[0] + sl, hi[1] + sl, hi[2])), travel


def _plug_corridors(doc, o, length=None):
    """A cabled module's plugs' ways into their ports: each plug's box
    grown by the slide clearance, from the port out by the plug's travel
    (measured: until it is clear of the board) and its own length."""
    np = _np()
    ap = _ap()
    b = ap.board_object(doc, create=False)
    B = np.array([(p.x, p.y, p.z) for p in b.Mesh.Points], float)
    out = []
    ports = [int(n) for n in o.AtechPorts]
    ends = ap.cable_ends(doc, o.AtechModule, ports[0] if len(ports) == 1 else tuple(ports),
                         o.Placement)
    sl = _fit("slide")
    for x in ends:
        ins = -x["out0"]
        ax = _right(x["row0"], np.cross(ins, x["row0"]))
        if float(ax[2] @ ins) < 0:
            ax = (ax[0], -ax[1], -ax[2])
        S = _surface_points(_tris_of_shape(x["plug"]), 0.5)
        Q = S @ np.array(ax).T
        lo, hi = Q.min(0), Q.max(0)
        travel = float((S @ ins).max() - (B @ ins).min())
        ext = (travel + _ap().PLUG_BACK + 6.0) if length is None else float(length)
        ext -= float(_SABOTAGE.get("keepout_short", 0.0))
        out.append((x["port"], _box(ax, (lo[0] - sl, lo[1] - sl, lo[2] - ext),
                                    (hi[0] + sl, hi[1] + sl, hi[2])), travel))
    return out


def keepout(doc, part=None, length=None):
    """The volumes that must stay empty so the product can be put
    together: [(what, shape)] -
      "slide <module>"  a seated module's way in along its slide axis (its
                        travel off the board, AtechSlideOut, + its length)
      "plug <module> p<n>"  a cable's plug's way into its port (its travel,
                        measured from the plug and the board, + its length)
      "usbc plug"       the USB-C plug in front of port 8 (usbc_keepout)
    With `part` (a plan part id) only what goes in AFTER that part (the
    plan's order) - a part in place before a module must not block it -
    and the USB-C plug, which comes last of all."""
    ap = _ap()
    p = plan()
    seq = order(p)
    ids = objects(doc)
    by_name = {o.Name: k for k, o in ids.items()}
    part = part_id(part, p)
    if part is not None and part not in seq:
        raise PlanError("hw.keepout: \"%s\" is not in the plan's order (%s)" % (
            part, ", ".join(seq)))
    out = []
    seen = set()
    for o in ap.occupied(doc).values():
        if o.Name in seen:
            continue
        seen.add(o.Name)
        mid = by_name.get(o.Name)
        if part is not None and mid is not None and seq.index(mid) < seq.index(part):
            continue
        if getattr(o, "AtechJoint", None) == "cable":
            for port, sh, _tr in _plug_corridors(doc, o, length):
                out.append(("plug %s p%d" % (o.Label, port), sh))
        else:
            sh, _tr = _corridor(o, length)
            out.append(("slide %s" % o.Label, sh))
    try:
        usb = _usbc(doc)
        d, u, w, mouth, cu, cw, _s = _usbc_mouth(doc, usb)
        W, H = _fit("usbc_keepout")[:2]
        out.append(("usbc plug", _rprism((u, w, d), (cu - W / 2, cw - H / 2, mouth + 0.05),
                                         (cu + W / 2, cw + H / 2, mouth + _fit(
                                             "usbc_keepout")[2]), _fit("usbc_r"))))
    except HwError:
        pass
    return out


def clear(doc, shape, part=None, length=None):
    """`shape` with the keep-outs it meets cut away (hw.keepout(doc,
    part)), checked: nothing of any keep-out is left in it. Prints what
    was cut; returns the shape unchanged when nothing was in the way."""
    cad = _kit("atech_cad")
    rows = keepout(doc, part, length)
    hit = [(w, sh) for w, sh in rows if shape.common(sh).Volume > 1e-3]
    if not hit:
        return shape
    out = cad.cut(shape, [sh for _w, sh in hit])
    left = [(w, out.common(sh).Volume) for w, sh in hit]
    bad = [(w, v) for w, v in left if v > 1e-3]
    if bad:
        raise HwError("hw.clear: %s still in the part after the cut" % ", ".join(
            "%s %.3f mm3" % b for b in bad))
    _say("clear%s: cut %s" % (" " + part if part else "", ", ".join(w for w, _s in hit)))
    return out
