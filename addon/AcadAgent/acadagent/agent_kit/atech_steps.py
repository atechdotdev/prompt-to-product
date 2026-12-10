"""atech_steps - the assembly as steps someone can follow, and the side to
watch each one from (R1780).

./check measures that every part of the plan HAS a way in
(atech_assembly). Nobody looked at the steps: the agent never saw a
partly built product, and the assembly video chose its own order (the
electronics, then the bodies bottom-up) and one camera path for every
product, so a part that goes in from behind or below slid out of sight
and a wrong step looked like a right one (Julius, 2026-12-10).

    build(bodies, order, dirs)   the steps: what moves in each, where it
                                 comes from, what rides along with it
    views(steps, bodies)         for each step the side that shows the
                                 part going in: its place and its way
                                 there not hidden behind what is already
                                 in place, the move across the picture
                                 and not along the line of sight

Both the step pictures ./check draws for the agent (review.draw_steps)
and the assembly video (promo/timeline.py) are made from these, so what
the person is shown is what was checked.

HOW A SIDE IS CHOSEN
    Every body's surface is sampled to points (atech_assembly.samples).
    For each of the candidate directions the points of what is in place
    are splatted into a small depth image; the points of the moving part
    - at its place, half way and at its start - that lie in front of it
    are what a camera on that side would see. The side with the most seen
    wins, weighted so the move runs across the picture; among sides that
    are about as good the one nearest the last step's is taken (the
    camera does not jump about), and looking up from under the floor
    costs a little.

Plain Python and numpy; no FreeCAD, no Qt.
"""
import math
import re
import time

import atech_assembly as asm

GROUP = re.compile(r"[_\s-]*\d+$")
FASTENER = re.compile(r"(screw|bolt|nut|insert|rivet|washer)", re.I)
AXIS = {name: d for name, d in asm.AXES}
#: Candidate sides: every 30 degrees round the product at each height
#: (degrees above the floor; one row looks up from below it).
AZIMUTHS = tuple(range(0, 360, 30))
ELEVATIONS = (14.0, 32.0, 56.0, -24.0)
#: The depth images are this many pixels across the product.
RES = 112
#: A body is sampled to at most this many points.
POINTS = 9000
#: What a side scores besides what it shows (see views()).
ACROSS = 0.55          # 0: a move along the line of sight counts as much
BELOW = 0.18           # what looking up from under the floor costs
STEEP = 0.04           # ... and looking almost straight down
FRONT = 0.04           # a small pull toward the product's front-left
#: Sides that score within this of the best are as good as each other:
#: the one nearest the last step's side is taken (the camera stays put
#: unless moving it shows more).
TIE = 0.10
HERO_AZ = 32.0
#: The way in of the parts the plan does not list is measured here, for at
#: most this long; after it they come straight down.
BUDGET_S = 14.0


def _np():
    import numpy as np
    return np


def stem(label):
    """Screw_3 -> Screw (parts of one kind are one step)."""
    return GROUP.sub("", str(label or ""))


def pretty(label):
    s = re.sub(r"[_]+", " ", str(label or "")).strip()
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return (s[:1].upper() + s[1:]) if s else "Part"


def direction(az, el):
    """Unit vector from the product toward a viewer at `az` degrees round
    it (0: in front, at -Y; 90: at -X, the product's left; as
    promo/render.camera) and `el` degrees above the floor."""
    a, e = math.radians(az), math.radians(el)
    return (-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))


def angles(v):
    """(az, el) of a view direction (direction()'s inverse)."""
    x, y, z = [float(c) for c in v]
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    el = math.degrees(math.asin(max(-1.0, min(1.0, z / n))))
    az = math.degrees(math.atan2(-x, -y))
    return az, el


#: A side of the product in a person's words (its front looks along -Y,
#: as the review sheet's FRONT and RIGHT).
PLAIN = {"+Z": "from above", "-Z": "from below", "+X": "from the right",
         "-X": "from the left", "+Y": "from the back", "-Y": "from the front"}


def words(vec, plain=False):
    """"from above" for (0, 0, 1); a slanted way in is named by its
    largest part. For the agent a sideways one carries its axis ("from
    the right (+X)": it works in coordinates); `plain` leaves that out
    (the video's captions are for a person)."""
    if vec is None:
        return ""
    k = max(range(3), key=lambda i: abs(vec[i]))
    name = ("+" if vec[k] > 0 else "-") + "XYZ"[k]
    if plain or k == 2:
        return PLAIN[name]
    return "%s (%s)" % (PLAIN[name], name)


# ------------------------------------------------------------------ steps
def _unit(v):
    np = _np()
    v = np.asarray(v, dtype=float)
    n = float(np.linalg.norm(v))
    return tuple(float(x) for x in v / n) if n > 1e-9 else None


def _box(T):
    np = _np()
    P = np.asarray(T, dtype=float).reshape(-1, 3)
    return P.min(axis=0), P.max(axis=0)


def _long_axis(T):
    """The direction a long thin body (a screw) lies along."""
    np = _np()
    P = np.asarray(T, dtype=float).reshape(-1, 3)
    if len(P) < 3:
        return np.array([0.0, 0.0, 1.0])
    Q = P - P.mean(axis=0)
    _u, _s, vt = np.linalg.svd(Q[:: max(1, len(Q) // 3000)], full_matrices=False)
    return vt[0] / max(float(np.linalg.norm(vt[0])), 1e-12)


def _given(d):
    """A way in as it was handed over - an axis name ("+Z") or a vector -
    as a unit vector, or None."""
    if isinstance(d, str):
        return tuple(float(x) for x in AXIS[d]) if d in AXIS else None
    if isinstance(d, (list, tuple)) and len(d) == 3:
        try:
            return _unit([float(x) for x in d])
        except (TypeError, ValueError):
            return None
    return None


def guess_order(bodies):
    """An order of assembly for a design without a plan: the board, the
    modules that plug into it, the bodies from the floor up, the
    fasteners last. [(title, [labels])]; build() adds what rides along."""
    out = []
    labs = list(bodies)
    for lab in labs:
        if bodies[lab].get("kind") == "board":
            out.append((bodies[lab].get("name") or "Atech board", [lab]))
    mods = [x for x in labs if bodies[x].get("kind") == "module"
            and not bodies[x].get("holder")]
    mods.sort(key=lambda x: (min(bodies[x].get("ports") or [99]), x))
    for lab in mods:
        out.append((bodies[lab].get("name") or pretty(lab), [lab]))
    rest = [x for x in labs if bodies[x].get("kind") not in ("board", "module", "cable")
            and not FASTENER.search(x) and bodies[x].get("T") is not None]
    rest.sort(key=lambda x: (float(_box(bodies[x]["T"])[0][2]), x))
    for lab in rest:
        if out and stem(out[-1][1][0]) == stem(lab) and \
                bodies[out[-1][1][0]].get("kind") == "body":
            out[-1][1].append(lab)
        else:
            out.append((pretty(stem(lab)), [lab]))
    return out


def guess_holders(bodies, reach=4.0):
    """{cabled module label: the label of the body it sits in}: for a
    module that is on a cable (no "slide") and has no "holder", the body
    with the most of its surface within `reach` mm of the module's box -
    the pocket that holds it. A design without a plan has nothing else to
    say which part a cabled module goes on with."""
    np = _np()
    out = {}
    solid = [x for x in bodies if bodies[x].get("kind") == "body"
             and bodies[x].get("T") is not None and len(bodies[x]["T"])
             and not FASTENER.search(x)]
    pts = {}
    for lab, b in bodies.items():
        if b.get("kind") != "module" or b.get("slide") is not None or b.get("holder") \
                or b.get("T") is None or not len(b["T"]):
            continue
        lo, hi = _box(b["T"])
        best = (0, None)
        for x in solid:
            if x not in pts:
                # points all over its surface: a flat wall has no corner
                # near the module it carries
                pts[x] = _points(bodies[x]["T"], reach, cap=4 * POINTS)
            P = pts[x]
            n = int(((P >= lo - reach) & (P <= hi + reach)).all(axis=1).sum())
            if n > best[0]:
                best = (n, x)
        if best[1] is not None:
            out[lab] = best[1]
    return out


def build(bodies, order, dirs=None, budget_s=BUDGET_S, now=time.time):
    """The steps of the assembly, first to last.

    bodies: {label: {"T": triangles (m,3,3), "kind": "body" | "board" |
        "module" | "cable", "slide": the way a module moves INTO its port
        or None, "holder": the label of the part a cabled module sits in
        (it goes on with that part) or None, "cable_of": the module a
        cable ends at or None, "name": a title or None}}.
    order: [(title, [labels])] in the plan's order. What it leaves out
        comes after it: the parts of one name together, fasteners last.
    dirs: {label: "+Z" | ... | (x, y, z)} where ./check found the part
        comes in from (atech_assembly's rows, or a step's own "from"); a
        part without one gets its way in measured here
        (atech_assembly.way_in), within budget_s.

    Returns [{"n": 1.., "title", "kind": "base" | "place" | "slide" |
    "screw", "moves": [{"label", "from": (x, y, z) unit vector from its
    place toward where it comes from, or None (it is put down in place),
    "with": [labels that go on with it], "measured": bool, "blocked_mm2":
    what stands in the way along that direction, or None}]}]."""
    np = _np()
    dirs = dirs or {}
    t0 = now()
    have = [x for x in bodies if bodies[x].get("T") is not None and len(bodies[x]["T"])]
    riders, riding = {}, set()
    for lab in have:
        b = bodies[lab]
        h = b.get("holder")
        if b.get("kind") == "module" and h in have and h != lab:
            riders.setdefault(h, []).append(lab)
            riding.add(lab)
    cables = [x for x in have if bodies[x].get("kind") == "cable"]
    seq, listed = [], set()
    for title, labels in order:
        labs = [x for x in labels if x in have and x not in listed
                and x not in riding and x not in cables]
        if labs:
            seq.append((title, labs))
            listed.update(labs)
    left = [x for x in have if x not in listed and x not in riding and x not in cables]
    plain = [x for x in left if not FASTENER.search(x)]
    plain.sort(key=lambda x: (bodies[x].get("kind") not in ("board", "module"), stem(x), x))
    screws = sorted([x for x in left if FASTENER.search(x)])
    for group in (plain, screws):
        for lab in group:
            if seq and len(seq[-1][1]) and seq[-1][1][0] in group and \
                    stem(seq[-1][1][0]) == stem(lab):
                seq[-1][1].append(lab)
            else:
                seq.append((bodies[lab].get("name") or pretty(stem(lab)), [lab]))
    # a cable goes on with the later of the two things it joins
    step_of = {}
    for i, (_t, labs) in enumerate(seq):
        for lab in labs:
            step_of[lab] = (i, lab)
            for r in riders.get(lab, ()):
                step_of[r] = (i, lab)
    board = next((x for x in have if bodies[x].get("kind") == "board"), None)
    for c in cables:
        ends = [step_of.get(x) for x in (bodies[c].get("cable_of"), board)]
        ends = [e for e in ends if e is not None]
        if ends:
            _i, carrier = max(ends)
            riders.setdefault(carrier, []).append(c)
        elif seq:
            riders.setdefault(seq[-1][1][0], []).append(c)
    steps, placed = [], []

    def put(lab):
        pts, area, normals = asm.samples(bodies[lab]["T"])
        placed.append({"id": lab, "label": lab, "pts": pts, "area": area,
                       "normals": normals})

    for i, (title, labs) in enumerate(seq):
        moves, kind = [], "place"
        for lab in labs:
            b = bodies[lab]
            frm, measured, blocked = None, False, None
            if b.get("kind") == "module" and b.get("slide") is not None \
                    and _unit(b["slide"]) is not None:
                frm = tuple(-x for x in _unit(b["slide"]))
                kind, measured = "slide", True
            elif _given(dirs.get(lab)) is not None:
                frm, measured = _given(dirs[lab]), True
            elif not placed:
                frm = None
            elif FASTENER.search(lab):
                ax = _long_axis(b["T"])
                lo, hi = _box(b["T"])
                mid = np.mean([p["pts"].mean(axis=0) for p in placed if len(p["pts"])],
                              axis=0) if placed else (lo + hi) / 2
                # a screw's head is its wide end: it comes in head last
                P = np.asarray(b["T"], dtype=float).reshape(-1, 3)
                s = (P - (lo + hi) / 2) @ ax
                r = np.linalg.norm((P - (lo + hi) / 2) - np.outer(s, ax), axis=1)
                head = float(r[s > 0].max()) if (s > 0).any() else 0.0
                tail = float(r[s < 0].max()) if (s < 0).any() else 0.0
                if abs(head - tail) > 0.15 * max(head, tail, 1e-9):
                    sign = 1.0 if head > tail else -1.0
                else:
                    sign = 1.0 if float(ax @ ((lo + hi) / 2 - mid)) >= 0 else -1.0
                frm = tuple(float(x) for x in ax * sign)
                kind = "screw"
            elif now() - t0 <= budget_s:
                got = asm.way_in(b["T"], placed)
                if got.get("dir") in AXIS:
                    frm = tuple(float(x) for x in AXIS[got["dir"]])
                    measured, blocked = True, float(got.get("blocked_mm2") or 0.0)
            else:
                frm = (0.0, 0.0, 1.0)
            if frm is None and placed:
                frm = (0.0, 0.0, 1.0)
            moves.append({"label": lab, "from": frm, "with": list(riders.get(lab, ())),
                          "measured": measured, "blocked_mm2": blocked})
        if not placed:
            kind = "base"
        elif kind == "place" and all(FASTENER.search(x) for x in labs):
            kind = "screw"              # however its way in was found
        steps.append({"n": i + 1, "title": title, "kind": kind, "moves": moves})
        for lab in labs:
            put(lab)
            for r in riders.get(lab, ()):
                put(r)
    return steps


def labels_of(step):
    """Every label that goes on in `step` (what rides along included)."""
    out = []
    for m in step["moves"]:
        out.append(m["label"])
        out += list(m.get("with") or ())
    return out


def caption(step, total=None, plain=False, names=None):
    """"5 of 12  Shell - from above, with eyes, glow". `plain`: a person's
    words for the sides; `names`: {label: what to call a part that rides
    along} (a label left out of it is not named)."""
    moves = step["moves"]
    head = "%d%s  %s" % (step["n"], " of %d" % total if total else "", step["title"])
    if len(moves) > 1:
        head += "  x%d" % len(moves)
    froms = []
    for m in moves:
        w = words(m.get("from"), plain)
        if w and w not in froms:
            froms.append(w)
    if step["kind"] == "base":
        tail = "the part everything else goes onto"
    elif froms:
        tail = " and ".join(froms)
    else:
        tail = "put in its place"
    rides = [r for m in moves for r in (m.get("with") or ())]
    if names is not None:
        rides = [names[r] for r in rides if names.get(r)]
    if rides:
        tail += ", with %s" % ", ".join(rides[:4]) + (" ..." if len(rides) > 4 else "")
    return "%s - %s" % (head, tail)


# ------------------------------------------------------------------ views
def _points(T, cell, cap=POINTS):
    np = _np()
    pts, _a, _n = asm.samples(T, max_area=max(cell * cell, 1e-6), cap=cap, inset=0.0)
    if not len(pts):
        pts = np.asarray(T, dtype=float).reshape(-1, 3)
    return pts


def _frame(v):
    np = _np()
    v = np.asarray(v, dtype=float)
    up = np.array([0.0, 0.0, 1.0])
    r = np.cross(up, v)
    n = float(np.linalg.norm(r))
    r = r / n if n > 1e-9 else np.array([1.0, 0.0, 0.0])
    return r, np.cross(v, r), v


def travel(step, bodies, radius):
    """How far (mm) the parts of `step` start from their place: a little
    more than their own length along the way in, so each starts clear of
    where it goes and the whole move still fits one close picture."""
    np = _np()
    out = 0.0
    for m in step["moves"]:
        if m.get("from") is None:
            continue
        lo, hi = _box(bodies[m["label"]]["T"])
        along = abs(float((hi - lo) @ np.asarray(m["from"])))
        out = max(out, 1.2 * along + max(0.10 * radius, 12.0))
    return min(out, 1.5 * radius) if out else 0.0


def views(steps, bodies, hero_az=HERO_AZ, prev=None):
    """For each step where to watch it from:
    [{"v": unit vector toward the viewer, "az", "el", "seen": 0..1 how
    much of the moving parts that side shows, "travel": mm, "target": the
    middle of what the step is about, "radius": mm round it worth
    showing}]. `prev`: the direction before the first step (the video's
    opening shot)."""
    np = _np()
    labs = [x for x in bodies if bodies[x].get("T") is not None and len(bodies[x]["T"])]
    if not labs or not steps:
        return []
    los, his = zip(*[_box(bodies[x]["T"]) for x in labs])
    lo, hi = np.min(los, axis=0), np.max(his, axis=0)
    ctr, R = (lo + hi) / 2, max(float(np.linalg.norm(hi - lo)) / 2, 1.0)
    half = 1.05 * R
    cell = 2 * half / RES
    pts = {x: _points(bodies[x]["T"], cell) for x in labs}
    cands = [(az, el, np.asarray(direction(az, el))) for el in ELEVATIONS for az in AZIMUTHS]
    frames = [_frame(v) for _a, _e, v in cands]
    zb = [np.full(RES * RES, -np.inf) for _c in cands]

    def cells(P, k):
        r, u, v = frames[k]
        Q = P - ctr
        x = np.floor((Q @ r + half) / cell).astype(np.int64)
        y = np.floor((Q @ u + half) / cell).astype(np.int64)
        return x, y, Q @ v

    def add(P):
        for k in range(len(cands)):
            x, y, d = cells(P, k)
            ok = (x >= 0) & (x < RES) & (y >= 0) & (y < RES)
            np.maximum.at(zb[k], (y[ok] * RES + x[ok]), d[ok])

    def spread(z):
        """Each cell's nearest surface among itself and its neighbours:
        the points leave pin holes a part behind would show through."""
        g = z.reshape(RES, RES)
        out = g.copy()
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            out = np.maximum(out, np.roll(g, (dy, dx), (0, 1)))
        return out.ravel()

    def seen(P, k, zs):
        """How many cells of the picture the points P fill that nothing
        in place covers."""
        x, y, d = cells(P, k)
        inside = (x >= 0) & (x < RES) & (y >= 0) & (y < RES)
        idx = np.where(inside, y * RES + x, 0)
        front = ~inside | (d >= zs[idx] - 0.75 * cell)
        key = np.where(inside, idx, RES * RES + (x % 4096) * 4096 + (y % 4096))
        return len(np.unique(key[front]))

    out = []
    last = np.asarray(prev, dtype=float) if prev is not None else \
        np.asarray(direction(hero_az, ELEVATIONS[1]))
    front = np.asarray(direction(hero_az, ELEVATIONS[1]))
    for st in steps:
        tr = travel(st, bodies, R)
        move_pts = []
        for m in st["moves"]:
            P = np.concatenate([pts[x] for x in [m["label"]] + list(m.get("with") or ())
                                if x in pts] or [np.zeros((0, 3))])
            off = np.asarray(m["from"], dtype=float) * tr if m.get("from") is not None \
                else np.zeros(3)
            move_pts.append((P, off, m.get("from")))
        P_all = np.concatenate([p for p, _o, _f in move_pts]) if move_pts else np.zeros((0, 3))
        best, scores = None, []
        zs_all = [spread(z) for z in zb]
        for k, (az, el, v) in enumerate(cands):
            s_home = s_way = 0.0
            for P, off, frm in move_pts:
                if not len(P):
                    continue
                s_home += seen(P, k, zs_all[k])
                if frm is not None:
                    across = math.sqrt(max(0.0, 1.0 - float(np.dot(v, frm)) ** 2))
                    s_way += (0.5 * seen(P + off * 0.5, k, zs_all[k])
                              + 0.5 * seen(P + off, k, zs_all[k])) \
                        * ((1 - ACROSS) + ACROSS * across)
                else:
                    s_way += seen(P, k, zs_all[k])
            scores.append((s_home, s_way))
        top_home = max([s[0] for s in scores] + [1e-9])
        top_way = max([s[1] for s in scores] + [1e-9])
        base = []
        for k, (az, el, v) in enumerate(cands):
            s = 0.6 * scores[k][0] / top_home + 0.4 * scores[k][1] / top_way
            s += FRONT * 0.5 * (1.0 + float(np.dot(v, front)))
            if el < 0:
                s -= BELOW
            elif el > 45:
                s -= STEEP
            base.append(s)
        top = max(base)
        for k, (az, el, v) in enumerate(cands):
            if base[k] < top - TIE:
                continue
            near = float(np.dot(v, last))
            if best is None or near > best[0] + 1e-9:
                best = (near, k)
        k = best[1]
        if st["kind"] == "base" and prev is None:
            # nothing is in the way of the first part: the opening side
            k = min(range(len(cands)),
                    key=lambda j: -float(np.dot(cands[j][2], front)))
        az, el, v = cands[k]
        if len(P_all):
            plo, phi = P_all.min(axis=0), P_all.max(axis=0)
        else:
            plo, phi = lo, hi
        pc, pr = (plo + phi) / 2, float(np.linalg.norm(phi - plo)) / 2
        rad = min(max(2.6 * pr + 0.5 * tr, 0.5 * R), R)
        t = (rad - 0.5 * R) / (0.5 * R)
        out.append({"v": tuple(float(x) for x in v), "az": float(az), "el": float(el),
                    "seen": round(scores[k][0] / top_home, 3), "travel": float(tr),
                    "target": tuple(float(x) for x in pc + (ctr - pc) * t),
                    "radius": float(rad)})
        last = v
        for P, _off, _f in move_pts:
            if len(P):
                add(P)
    return out
