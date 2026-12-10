"""atech_assembly - can the product be put together? (R1740)

./check measured that parts do not overlap where they END UP. It never
asked how a part gets there. MEASURED on 2026-12-09: a closed one-piece
box round the board passed, once the box was listed in intent.json as
"fitted_after" - a list the agent writes itself. A product that passes
and cannot be assembled is the failure this program must not have.

The question here: taken in the plan's order of assembly, is there for
each part a straight direction it can come in from, without passing
through anything that is already in place?

    blocked(moving, fixed, d)   the area of `fixed`'s surface the moving
                                body would pass THROUGH on its way out
                                along `d` (the same path, backwards, that
                                brings it in)
    way_in(moving, placed)      the best of the six axis directions
    check_order(bodies, order)  every part of the order, with what is in
                                place before it

HOW IT IS MEASURED
    Bodies are triangle surfaces (FreeCAD tessellations, the library's
    meshes). `fixed`'s surface is sampled (a point per triangle, large
    triangles split), each sample moved INSET_MM into its body, so two
    faces that slide along each other with a printed clearance - or lie
    against each other - do not count. A sample is passed through when a
    ray from it, against the direction of travel, enters the moving body.
    Only samples that FACE the moving body count (the near side of a
    wall, not its far side too), so the blocked area is the area standing
    in the way: a number with a unit, and a place (the middle of the
    blocked samples), so a failure says where.

    A snap, clip or press joint works BY passing through a little material
    (the hook). A part with such a joint to something in place may block
    up to SNAP_MM2 of that one body.

WHAT IT DOES NOT SEE
    Only straight moves along the axes: a part that must be tilted or
    turned in (a bayonet, a hook-and-swing lid) is reported as blocked;
    the plan's joint "thread" or "hinge" exempts it and says so. Flexible
    parts (a tyre stretched over a rim) are exempt by joint "rests" or
    "press" on the body they stretch over.

Plain Python and numpy; no FreeCAD here (check.py gives it the triangles),
so it is tested on boxes made of twelve triangles.
"""
import time

AXES = (("+Z", (0, 0, 1)), ("-Z", (0, 0, -1)), ("+X", (1, 0, 0)),
        ("-X", (-1, 0, 0)), ("+Y", (0, 1, 0)), ("-Y", (0, -1, 0)))
#: Words for where a part comes from.
FROM = {"+Z": "from above", "-Z": "from below", "+X": "from the +X side",
        "-X": "from the -X side", "+Y": "from the +Y side",
        "-Y": "from the -Y side"}
#: A sample sits this far inside its body: more than a printed sliding
#: clearance (0.2-0.3 mm drawn) is not needed, less would count faces that
#: lie against each other.
INSET_MM = 0.15
#: A hit nearer than this along the ray is the sample's own neighbourhood.
NEAR_MM = 0.05
#: Blocked area under this is noise of the sampling.
CLEAR_MM2 = 3.0
#: What a snap, clip or press joint may pass through on its mate.
SNAP_MM2 = 60.0
#: Triangles larger than this are split before sampling (mm2).
SAMPLE_MM2 = 6.0
SAMPLES_MAX = 60000
BUDGET_S = 25.0
#: Joints that work by interference, and joints whose part does not come
#: in by a straight move at all.
SNAP_JOINTS = ("snap", "clip", "press")
#: A part lies "outward" of what it is joined to when their middles are
#: at least this share of the part's own diagonal apart.
LEAN_MIN = 0.2
EXEMPT_JOINTS = ("thread", "hinge", "rests")


def _np():
    import numpy as np
    return np


def samples(T, max_area=SAMPLE_MM2, cap=SAMPLES_MAX, inset=INSET_MM):
    """(points (n,3) moved `inset` into the body, areas (n,), unit normals
    (n,3)) of the triangle surface T (m,3,3), outward normals assumed."""
    np = _np()
    T = np.asarray(T, dtype=float).reshape(-1, 3, 3)
    if not len(T):
        return np.zeros((0, 3)), np.zeros(0), np.zeros((0, 3))
    for _round in range(8):
        e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        area = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
        big = area > max_area
        if not big.any() or len(T) + 3 * int(big.sum()) > cap:
            break
        t = T[big]
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        T = np.concatenate([T[~big],
                            np.stack([a, ab, ca], 1), np.stack([ab, b, bc], 1),
                            np.stack([ca, bc, c], 1), np.stack([ab, bc, ca], 1)])
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    n = np.cross(e1, e2)
    norm = np.linalg.norm(n, axis=1)
    area = 0.5 * norm
    ok = norm > 1e-12
    T, n, area, norm = T[ok], n[ok], area[ok], norm[ok]
    unit = n / norm[:, None]
    pts = T.mean(axis=1) - unit * inset
    return pts, area, unit


def _basis(d):
    np = _np()
    d = np.array(d, dtype=float)
    d /= np.linalg.norm(d)
    a = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(d, a)
    u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d])


def ray_hits(Q, T, d, chunk=64):
    """Bool (n,): the ray from each point of Q (n,3) along unit direction
    `d` meets the triangle surface T (m,3,3) farther than NEAR_MM away."""
    np = _np()
    Q = np.asarray(Q, dtype=float).reshape(-1, 3)
    T = np.asarray(T, dtype=float).reshape(-1, 3, 3)
    out = np.zeros(len(Q), dtype=bool)
    if not len(Q) or not len(T):
        return out
    B = _basis(d)
    q = Q @ B.T
    t = T @ B.T
    a = t[:, 0]
    e1, e2 = t[:, 1] - a, t[:, 2] - a
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    ok = np.abs(det) > 1e-12
    a, e1, e2, det, t = a[ok], e1[ok], e2[ok], det[ok], t[ok]
    if not len(a):
        return out
    lo, hi = t.min(axis=1), t.max(axis=1)
    # only points under the surface's own outline, and behind its far side
    inside = ((q[:, 0] >= lo[:, 0].min()) & (q[:, 0] <= hi[:, 0].max())
              & (q[:, 1] >= lo[:, 1].min()) & (q[:, 1] <= hi[:, 1].max())
              & (q[:, 2] < hi[:, 2].max()))
    idx_all = np.nonzero(inside)[0]
    if not len(idx_all):
        return out
    order = idx_all[np.lexsort((q[idx_all, 1], np.floor(q[idx_all, 0] / 4.0)))]
    for s in range(0, len(order), chunk):
        idx = order[s:s + chunk]
        c = q[idx]
        sel = ((hi[:, 0] >= c[:, 0].min()) & (lo[:, 0] <= c[:, 0].max())
               & (hi[:, 1] >= c[:, 1].min()) & (lo[:, 1] <= c[:, 1].max())
               & (hi[:, 2] > c[:, 2].min() + NEAR_MM))
        if not sel.any():
            continue
        A, E1, E2, D = a[sel], e1[sel], e2[sel], det[sel]
        wx = c[:, 0, None] - A[None, :, 0]
        wy = c[:, 1, None] - A[None, :, 1]
        u = (wx * E2[None, :, 1] - wy * E2[None, :, 0]) / D
        v = (E1[None, :, 0] * wy - E1[None, :, 1] * wx) / D
        z = A[None, :, 2] + u * E1[None, :, 2] + v * E2[None, :, 2]
        hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (z > c[:, 2, None] + NEAR_MM)
        out[idx] = hit.any(axis=1)
    return out


#: A fixed face stands in the way when it faces the moving body: its normal
#: against the direction of travel by more than this (a face along the
#: travel is slid past, the far side of a wall is counted with its near one).
FACING = 0.1


def blocked(moving_T, fixed_pts, fixed_area, d, fixed_normals=None):
    """(area mm2, where (x, y, z) or None): how much of the fixed surface
    stands in the way of the moving body when it leaves along `d`: the
    samples that FACE it (their normals against `d`) and that it passes
    through - the ray from the sample AGAINST `d` enters the moving body.
    Without normals every sample counts (both sides of a wall)."""
    np = _np()
    if not len(fixed_pts):
        return 0.0, None
    pts, area = np.asarray(fixed_pts), np.asarray(fixed_area)
    if fixed_normals is not None:
        dd = np.array(d, dtype=float)
        facing = np.asarray(fixed_normals) @ dd < -FACING
        pts, area = pts[facing], area[facing]
        if not len(pts):
            return 0.0, None
    hits = ray_hits(pts, moving_T, tuple(-x for x in d))
    if not hits.any():
        return 0.0, None
    where = tuple(round(float(x), 1) for x in pts[hits].mean(axis=0))
    return float(area[hits].sum()), where


def leaning(axes, lean):
    """`axes` with the ones that point most along `lean` first (a vector,
    or None: as they are). Directions about as much along it keep their
    order, so "from above" still comes before the sides."""
    if lean is None:
        return tuple(axes)
    np = _np()
    v = np.asarray(lean, dtype=float)
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        return tuple(axes)
    v = v / n
    return tuple(sorted(axes, key=lambda a: -round(4.0 * float(np.dot(a[1], v))) / 4.0))


def outward(moving_T, mates):
    """Where a part lies from what it is joined to: the vector from the
    middle of `mates` (their sample points) to the middle of the part, or
    None when the two middles are closer than LEAN_MIN of the part's own
    size (a part inside its mate lies nowhere from it)."""
    np = _np()
    P = np.asarray(moving_T, dtype=float).reshape(-1, 3)
    Q = [np.asarray(m, dtype=float).reshape(-1, 3) for m in mates]
    Q = [q for q in Q if len(q)]
    if not len(P) or not Q:
        return None
    lo, hi = P.min(axis=0), P.max(axis=0)
    mid = np.concatenate(Q)
    mlo, mhi = mid.min(axis=0), mid.max(axis=0)
    v = (lo + hi) / 2 - (mlo + mhi) / 2
    if float(np.linalg.norm(v)) < LEAN_MIN * float(np.linalg.norm(hi - lo)):
        return None
    return tuple(float(x) for x in v)


def way_in(moving_T, placed, axes=AXES, allow=None, lean=None):
    """The best direction to bring a body in, given what is in place.

    placed: [{"id", "label", "pts", "area", "normals"}] (samples of each
    body in place). allow: {id: mm2} a body the moving one may pass through by
    that much (a snap's hook). lean: a vector the part most likely comes
    in from (outward()): the directions along it are tried first, so of
    several free ways in the one that is taken is the one a hand would
    use (R1786). Returns {"dir", "blocked_mm2", "by" (the
    label that blocks most, or None), "at", "ok", "all": {dir: mm2}}; the
    direction is where the part LEAVES along, so it comes in from there."""
    allow = allow or {}
    best, every = None, {}
    for name, d in leaning(axes, lean):
        total, worst, worst_area, at = 0.0, None, 0.0, None
        for body in placed:
            area, where = blocked(moving_T, body["pts"], body["area"], d,
                                  body.get("normals"))
            area = max(0.0, area - float(allow.get(body["id"], 0.0)))
            total += area
            if area > worst_area:
                worst, worst_area, at = body["label"], area, where
        every[name] = round(total, 1)
        row = {"dir": name, "blocked_mm2": round(total, 1), "by": worst, "at": at}
        if best is None or total < best["blocked_mm2"]:
            best = row
        if total <= CLEAR_MM2:
            break
    best = dict(best or {"dir": None, "blocked_mm2": 0.0, "by": None, "at": None})
    best["ok"] = best["blocked_mm2"] <= CLEAR_MM2
    best["all"] = every
    return best


def check_order(bodies, order, joints=(), budget_s=BUDGET_S, now=time.time):
    """Every body of `order` that has to be brought in, with what is in
    place before it.

    bodies: {id: {"label", "T": triangles (m,3,3) or None, "kind": "part" |
    "board" | "module", "move": bool, "plan_id", "with"}}; a body with
    "move" False (a module: its own slide path is the port library's) is
    an obstacle only - except for the part that holds it ("with": that
    part's plan id), which it comes in with.
    order: ids, first to last. joints: [(a, b, type)].
    Returns rows [{"id", "label", "ok" (True / False / None = not
    checked), "dir", "blocked_mm2", "by", "at", "why"}]; the first body of
    the order needs no way in and gets no row."""
    t0 = now()
    rows, placed = [], []
    near = {}
    for a, b, kind in joints:
        near.setdefault(a, []).append((b, kind))
        near.setdefault(b, []).append((a, kind))
    for n, bid in enumerate(order):
        body = bodies.get(bid)
        if body is None or body.get("T") is None or not len(body["T"]):
            continue
        if n and body.get("move", True) and placed:
            row = {"id": bid, "label": body["label"]}
            kinds = {k for _o, k in near.get(bid, ())}
            if kinds & set(EXEMPT_JOINTS) and not kinds - set(EXEMPT_JOINTS) - {"holds"}:
                row.update(ok=None, why="not a straight move (%s)" % ", ".join(
                    sorted(kinds & set(EXEMPT_JOINTS))))
            elif now() - t0 > budget_s:
                row.update(ok=None, why="not checked: the assembly check ran "
                                        "out of its %g s" % budget_s)
            else:
                # R1762: what this part HOLDS comes in with it. A module
                # on a cable sits in a pocket of the part that holds it
                # (the plan's "part"): it is put into that part first, and
                # the two go on together. MEASURED on a car: the body could
                # not "come down over" the start button in its own roof.
                mine = body.get("plan_id", bid)
                carried = [p for p in placed if p.get("with") == mine]
                there = [p for p in placed if p.get("with") != mine]
                here = {p["id"] for p in there}
                allow = {o: SNAP_MM2 for o, k in near.get(bid, ())
                         if k in SNAP_JOINTS and o in here}
                # R1786: of several free ways in, the one that leads away
                # from what the part is joined to. MEASURED on a robot: a
                # wheel on a motor shaft "came down from above", because
                # the thin shaft blocks less than the noise of the
                # sampling and "from above" was tried first.
                mates = {o for o, _k in near.get(bid, ())}
                lean = outward(body["T"], [p["pts"] for p in there
                                           if p["id"] in mates])
                got = way_in(body["T"], there, allow=allow, lean=lean)
                row.update(ok=got["ok"], dir=got["dir"],
                           blocked_mm2=got["blocked_mm2"], by=got["by"],
                           at=got["at"], all=got["all"],
                           snap=sorted(allow) or None,
                           carries=sorted(p["label"] for p in carried) or None)
            rows.append(row)
        pts, area, normals = samples(body["T"])
        placed.append({"id": bid, "label": body["label"], "pts": pts,
                       "area": area, "normals": normals, "with": body.get("with")})
    return rows


def sentence(row):
    """A row of check_order as ./check says it."""
    if row.get("ok") is None:
        return "ASSEMBLY %s: %s" % (row["label"], row.get("why") or "not checked")
    if row["ok"]:
        return "ASSEMBLY %s goes in %s%s%s" % (
            row["label"], FROM.get(row["dir"], row["dir"]),
            " (snapped: %s)" % ", ".join(row["snap"]) if row.get("snap") else "",
            ", with %s in it" % ", ".join(row["carries"]) if row.get("carries") else "")
    at = row.get("at")
    return ("ASSEMBLY: %s cannot be put in its place by a straight move once "
            "what the plan fits before it is there: from every side it would "
            "pass through material, least %s (%.0f mm2 of %s%s). Open the way "
            "(a split line, a larger opening, a slot), change the order in "
            "plan.json, or join it by a snap or clip if it is meant to flex in."
            % (row["label"], FROM.get(row["dir"], row["dir"]), row["blocked_mm2"],
               row.get("by") or "another part",
               ", around (%s)" % ", ".join("%g" % v for v in at) if at else ""))
