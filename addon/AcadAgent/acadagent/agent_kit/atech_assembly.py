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

THE ORDER IS THE PLAN'S, WHERE IT CAN BE FOLLOWED (R1789)
    The plan is written before there is any geometry, so its order is a
    guess. Until R1789 it was taken as it stood, and only one thing was
    asked of each step: is there a way in. MEASURED 2026-12-11 on a robot
    (Julius, watching its assembly video): a key cap that slides in a
    chimney of the shell, kept in by its flange, was listed before the
    shell. It had a way in - nothing was there yet - and was set down in
    mid air; the shell then came down round it. The button that sits
    under the cap went into the shell while the cap was not in it. And a
    ring pressed in from below slid in from the side, through the base: a
    press joint may pass through a little material, sideways it passed
    through 37 mm2 (allowed), and sideways was tried first.

    settle() makes the plan's order one that can be followed, and departs
    from it only where a measurement says a step cannot work:

      held      a part is put on only when something it lies against or
                is joined to is in place (touching(), the plan's joints).
                One that nothing holds yet waits for the first part that
                does.
      fitted    a part that has no way in once the part that holds it is
      first     on is fitted INTO that part before it goes on, as a module
                on a cable is. The order inside is found by taking the
                finished group apart: what can come out goes in last.
      earlier   a part that has no way in at its turn goes on at the last
                moment it still has one.
      late      a body the plan does not place goes on last when it still
                can, else as soon as what holds it is there.

    Of several ways in, one that is free comes before one that needs a
    snap's allowance: the allowance decides whether a part can go on, not
    from where.

WHAT IT DOES NOT SEE
    Only straight moves along the axes: a part that must be tilted or
    turned in (a bayonet, a hook-and-swing lid) is reported as blocked;
    the plan's joint "thread" or "hinge" exempts it and says so. Flexible
    parts (a tyre stretched over a rim) are exempt by joint "rests" or
    "press" on the body they stretch over. "Held" is lying against
    something or being joined to it: whether it would stay there when the
    product is turned over is not asked.

Plain Python and numpy; no FreeCAD here (check.py gives it the triangles),
so it is tested on boxes made of twelve triangles.
"""
import math
import re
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
#: ray_hits() takes points and triangles a strip this wide at a time
#: (across the rays), and lists the triangles strip by strip when there
#: are more than SLAB_MIN of them.
SLAB_MM = 4.0
SLAB_MIN = 2000
#: Samples of a body drawn finer than this are made one for each cube of
#: this size and each way they face (thinned()), when there are more than
#: THIN_MIN of them: a sample then stands for about an eighth of a square
#: millimetre at least (one may stand for 6 mm2 at most). MEASURED on a
#: wheel of 290 000 triangles against the tyre stretched over it: 26 749
#: samples for 289 978, the area in the way 0.3% off in five directions
#: and 107 mm2 for 99 in the sixth (the two overlap there); with cubes
#: of 0.7 mm that one read 121 and nothing was faster.
THIN_MM = 0.35
THIN_MIN = 10000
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
#: Two bodies lie against each other when a point of one's surface is
#: within this of the other's along an axis. A printed sliding clearance
#: (0.2-0.4 mm drawn) and a loose seat are well inside it; a slanted face
#: at such a clearance is at most 1.7 times as far along an axis.
TOUCH_MM = 1.5
#: Of the ways in a snap allows, those within this of the least material
#: in the way are as good as each other (the sampling's own step).
SNAP_STEP_MM2 = 10.0
#: A body with one of these in its name is a fastener: it goes in last,
#: along its own length (atech_steps).
#: The word has to stand by itself in the label (Screw_1, M3_Nut): "nut"
#: is also in Minute_Hand.
FASTENER = re.compile(r"(?<![a-z])(screw|bolt|nut|insert|rivet|washer)s?(?![a-z])", re.I)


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


def thinned(pts, area, normals, cell=THIN_MM):
    """samples() of a surface that is tessellated far finer than this
    check measures, with those that lie in one cube of `cell` and face
    the same way made one: its place the middle of theirs by area, its
    area their sum. Nothing is lost of the area, a sample moves by less
    than `cell`. Samples that stand for more than a cube's face stay as
    they are.

    R1789. A triangle larger than SAMPLE_MM2 is split, so a sample stands
    for at most 6 mm2; nothing said how little. MEASURED: a wheel drawn
    with 290 000 triangles gave 290 000 samples of 0.07 mm2 each, a
    product with two of them a million, and one way in was asked of all
    of them."""
    np = _np()
    pts, area, normals = np.asarray(pts), np.asarray(area), np.asarray(normals)
    small = area < cell * cell
    if int(small.sum()) < 2 * THIN_MIN:
        return pts, area, normals
    P, A, N = pts[small], area[small], normals[small]
    side = np.argmax(np.abs(N), axis=1) * 2 + (np.take_along_axis(
        N, np.argmax(np.abs(N), axis=1)[:, None], axis=1)[:, 0] > 0)
    key = np.concatenate([np.floor(P / cell).astype(np.int64), side[:, None]], axis=1)
    _u, inv = np.unique(key, axis=0, return_inverse=True)
    inv = np.asarray(inv).reshape(-1)
    n = int(inv.max()) + 1
    a = np.bincount(inv, weights=A, minlength=n)
    p = np.stack([np.bincount(inv, weights=P[:, k] * A, minlength=n) for k in range(3)], 1)
    m = np.stack([np.bincount(inv, weights=N[:, k] * A, minlength=n) for k in range(3)], 1)
    p /= a[:, None]
    m /= np.maximum(np.linalg.norm(m, axis=1), 1e-12)[:, None]
    return (np.concatenate([pts[~small], p]), np.concatenate([area[~small], a]),
            np.concatenate([normals[~small], m]))


def _basis(d):
    np = _np()
    d = np.array(d, dtype=float)
    d /= np.linalg.norm(d)
    a = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(d, a)
    u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d])


def ray_hits(Q, T, d, chunk=64, near=NEAR_MM, far=None):
    """Bool (n,): the ray from each point of Q (n,3) along unit direction
    `d` meets the triangle surface T (m,3,3) farther than `near` away
    and, with `far`, no farther than that."""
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
              & (q[:, 2] < hi[:, 2].max() - near))
    if far is not None:
        inside &= q[:, 2] >= lo[:, 2].min() - far
    idx_all = np.nonzero(inside)[0]
    if not len(idx_all):
        return out
    order = idx_all[np.lexsort((q[idx_all, 1], np.floor(q[idx_all, 0] / SLAB_MM)))]
    # R1789: the points are taken a strip of SLAB_MM at a time; so are
    # the triangles. Each lot of points was held against EVERY triangle's
    # box, which for a wheel of 290 000 triangles and what stands round it
    # was most of a 25 s check (MEASURED). `strips` lists, strip by strip,
    # the triangles that reach into it; the answer is the same.
    strips = None
    if len(a) > SLAB_MIN:
        b0 = np.floor(lo[:, 0] / SLAB_MM).astype(np.int64)
        n = np.floor(hi[:, 0] / SLAB_MM).astype(np.int64) - b0 + 1
        if int(n.sum()) <= 6 * len(a):
            tri = np.repeat(np.arange(len(a)), n)
            first = np.cumsum(n) - n
            strip = np.repeat(b0, n) + (np.arange(len(tri)) - np.repeat(first, n))
            by = np.argsort(strip, kind="stable")
            strips = (tri[by], strip[by])
    for s in range(0, len(order), chunk):
        idx = order[s:s + chunk]
        c = q[idx]
        if strips is not None:
            k0 = np.searchsorted(strips[1], math.floor(float(c[:, 0].min()) / SLAB_MM), "left")
            k1 = np.searchsorted(strips[1], math.floor(float(c[:, 0].max()) / SLAB_MM), "right")
            near_by = np.unique(strips[0][k0:k1])
            if not len(near_by):
                continue
            lo_c, hi_c = lo[near_by], hi[near_by]
        else:
            near_by, lo_c, hi_c = None, lo, hi
        sel = ((hi_c[:, 0] >= c[:, 0].min()) & (lo_c[:, 0] <= c[:, 0].max())
               & (hi_c[:, 1] >= c[:, 1].min()) & (lo_c[:, 1] <= c[:, 1].max())
               & (hi_c[:, 2] > c[:, 2].min() + near))
        if far is not None:
            sel &= lo_c[:, 2] <= c[:, 2].max() + far
        if not sel.any():
            continue
        if near_by is not None:
            sel = near_by[sel]
        A, E1, E2, D = a[sel], e1[sel], e2[sel], det[sel]
        wx = c[:, 0, None] - A[None, :, 0]
        wy = c[:, 1, None] - A[None, :, 1]
        u = (wx * E2[None, :, 1] - wy * E2[None, :, 0]) / D
        v = (E1[None, :, 0] * wy - E1[None, :, 1] * wx) / D
        z = A[None, :, 2] + u * E1[None, :, 2] + v * E2[None, :, 2]
        hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (z > c[:, 2, None] + near)
        if far is not None:
            hit &= z <= c[:, 2, None] + far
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


def _boxes(x):
    """(lo, hi of the body, lo and hi of each of its triangles), kept in
    `x` once worked out."""
    if "tlo" not in x:
        np = _np()
        T = np.asarray(x["T"], dtype=float).reshape(-1, 3, 3)
        x["tlo"], x["thi"] = T.min(axis=1), T.max(axis=1)
        x["lo"] = x["tlo"].min(axis=0) if len(T) else np.zeros(3)
        x["hi"] = x["thi"].max(axis=0) if len(T) else np.zeros(3)
    return x["lo"], x["hi"], x["tlo"], x["thi"]


def touching(a, b, reach=TOUCH_MM):
    """Do two bodies lie against each other? a, b: {"T", "pts", "normals"}
    (samples(); what is worked out of them is kept in them). True when a
    point of one's surface has the other's surface within `reach` along
    an axis, either way round (a small part on a large flat face has none
    of that face's samples under it). Bodies that overlap a little (a
    press fit drawn tight) touch too: the points are taken ON the
    surface, and a point just inside the other body is that close to its
    surface."""
    np = _np()
    if not len(a["T"]) or not len(b["T"]):
        return False
    alo, ahi, _l, _h = _boxes(a)
    blo, bhi, _l, _h = _boxes(b)
    if (alo - reach > bhi).any() or (blo - reach > ahi).any():
        return False
    for one, other in ((a, b), (b, a)):
        lo, hi, tlo, thi = _boxes(other)
        if "skin" not in one:
            one["skin"] = np.asarray(one["pts"]) + np.asarray(one["normals"]) * INSET_MM
        skin = one["skin"]
        near = skin[((skin >= lo - reach) & (skin <= hi + reach)).all(axis=1)]
        if not len(near):
            continue
        # only the other's triangles round those points (a shell of 70 000
        # triangles against a cap that touches a hundred of them)
        rlo, rhi = near.min(axis=0) - reach, near.max(axis=0) + reach
        T = np.asarray(other["T"], dtype=float).reshape(-1, 3, 3)[
            (thi >= rlo).all(axis=1) & (tlo <= rhi).all(axis=1)]
        if not len(T):
            continue
        for _name, d in AXES:
            if ray_hits(near, T, d, near=-1e-6, far=reach).any():
                return True
    return False


def way_in(moving_T, placed, axes=AXES, allow=None, lean=None):
    """The best direction to bring a body in, given what is in place.

    placed: [{"id", "label", "pts", "area", "normals"}] (samples of each
    body in place). allow: {id: mm2} a body the moving one may pass through by
    that much (a snap's hook). lean: a vector the part most likely comes
    in from (outward()): the directions along it are tried first, so of
    several free ways in the one that is taken is the one a hand would
    use (R1786).

    R1789: a way in that is FREE (nothing in it, allowance or not) is
    taken before one that only a snap's allowance lets pass; among those,
    the one with the least material in it. The allowance says whether the
    part can go on at all, not from where. MEASURED: a ring pressed into
    a counterbore from below "slid in from behind", through 37 mm2 of the
    base, because behind was tried first and the press joint allowed it.

    Returns {"dir", "blocked_mm2" (after the allowance), "raw_mm2"
    (before it), "by" (the label that blocks most, or None), "at", "ok",
    "all": {dir: mm2}, "per": {dir: {id: mm2 before the allowance}}}; the
    direction is where the part LEAVES along, so it comes in from there.
    The directions after a free one are not measured."""
    np = _np()
    allow = allow or {}
    rows, every, per = [], {}, {}
    for name, d in leaning(axes, lean):
        total, raw, worst, worst_area, at = 0.0, 0.0, None, 0.0, None
        hit = {}
        # blocked() of every body in place, with one pass of rays for all
        # of them (the moving body is turned into the rays' frame once,
        # not once for each body: MEASURED, a third of the time)
        dd = np.array(d, dtype=float)
        faces = []
        for body in placed:
            pts, area = np.asarray(body["pts"]), np.asarray(body["area"])
            if body.get("normals") is not None and len(pts):
                facing = np.asarray(body["normals"]) @ dd < -FACING
                pts, area = pts[facing], area[facing]
            faces.append((pts, area))
        n = sum(len(f[0]) for f in faces)
        hits = ray_hits(np.concatenate([f[0] for f in faces]), moving_T,
                        tuple(-x for x in d)) if n else np.zeros(0, dtype=bool)
        k = 0
        for body, (pts, area) in zip(placed, faces):
            h = hits[k:k + len(pts)]
            k += len(pts)
            if h.any():
                area = float(area[h].sum())
                where = tuple(round(float(x), 1) for x in pts[h].mean(axis=0))
            else:
                area, where = 0.0, None
            if area > 0:
                hit[body["id"]] = round(area, 1)
            raw += area
            area = max(0.0, area - float(allow.get(body["id"], 0.0)))
            total += area
            if area > worst_area:
                worst, worst_area, at = body["label"], area, where
        every[name] = round(total, 1)
        per[name] = hit
        rows.append({"dir": name, "blocked_mm2": round(total, 1),
                     "raw_mm2": round(raw, 1), "by": worst, "at": at})
        if raw <= CLEAR_MM2:
            break

    def rank(k):
        r = rows[k]
        if r["raw_mm2"] <= CLEAR_MM2:
            return (0, 0.0, k)
        if r["blocked_mm2"] <= CLEAR_MM2:
            return (1, round(r["raw_mm2"] / SNAP_STEP_MM2), k)
        return (2, r["blocked_mm2"], k)
    best = dict(rows[min(range(len(rows)), key=rank)]) if rows else \
        {"dir": None, "blocked_mm2": 0.0, "raw_mm2": 0.0, "by": None, "at": None}
    best["ok"] = best["blocked_mm2"] <= CLEAR_MM2
    best["all"] = every
    best["per"] = per
    return best


# ------------------------------------------------------------------ order
class _Work(object):
    """What settle() and the rows are measured with: the bodies, their
    samples, who is joined to or lies against whom, and every way in
    measured so far (a way in is asked for once: settling the order and
    writing the rows ask the same questions)."""

    def __init__(self, bodies, joints, budget_s, now):
        self.bodies = bodies
        self.budget_s, self.now = budget_s, now
        self.t0 = now()
        self.over = False
        self.smp, self.memo, self.touch = {}, {}, {}
        self.near = {}
        for a, b, kind in joints:
            self.near.setdefault(a, []).append((b, kind))
            self.near.setdefault(b, []).append((a, kind))

    def late(self):
        """Is the time for measuring used up? (Once it is, it stays so.)"""
        if not self.over and self.now() - self.t0 > self.budget_s:
            self.over = True
        return self.over

    def has(self, bid):
        b = self.bodies.get(bid)
        return b is not None and b.get("T") is not None and len(b["T"]) > 0

    def sample(self, bid):
        if bid not in self.smp:
            b = self.bodies[bid]
            pts, area, normals = thinned(*samples(b["T"]))
            self.smp[bid] = {"id": bid, "label": b["label"], "T": b["T"], "pts": pts,
                             "area": area, "normals": normals}
        return self.smp[bid]

    def moves(self, bid):
        return bool(self.bodies[bid].get("move", True))

    def kinds(self, bid):
        return {k for _o, k in self.near.get(bid, ())}

    def exempt(self, bid):
        """The joints that make it no straight move, or ()."""
        kinds = self.kinds(bid)
        if kinds & set(EXEMPT_JOINTS) and not kinds - set(EXEMPT_JOINTS) - {"holds"}:
            return tuple(sorted(kinds & set(EXEMPT_JOINTS)))
        return ()

    def touches(self, a, b):
        key = (a, b) if a < b else (b, a)
        if key not in self.touch:
            self.touch[key] = touching(self.sample(a), self.sample(b))
        return self.touch[key]

    def mates(self, bid, among):
        """Those of `among` it is joined to or lies against."""
        joined = {o for o, _k in self.near.get(bid, ())}
        return [x for x in among if x != bid and self.has(x)
                and (x in joined or self.touches(bid, x))]

    def way(self, bid, there):
        """way_in() of `bid` with `there` (ids, in order) in place."""
        # what is in the way does not depend on the order it went on in
        key = (bid, frozenset(there))
        if key not in self.memo:
            here = set(there)
            allow = {o: SNAP_MM2 for o, k in self.near.get(bid, ())
                     if k in SNAP_JOINTS and o in here}
            joined = {o for o, _k in self.near.get(bid, ())}
            # R1786: of several free ways in, the one that leads away
            # from what the part is joined to. MEASURED on a robot: a
            # wheel on a motor shaft "came down from above", because the
            # thin shaft blocks less than the noise of the sampling and
            # "from above" was tried first.
            lean = outward(self.bodies[bid]["T"],
                           [self.sample(x)["pts"] for x in there if x in joined])
            got = way_in(self.bodies[bid]["T"], [self.sample(x) for x in there],
                         allow=allow, lean=lean)
            got["snap"] = sorted(allow) or None
            self.memo[key] = got
        return self.memo[key]

    def passes(self, got, bid, there):
        """Is there, with only `there` (ids) in place, a way in among the
        directions `got` measured for `bid`? (What stood in each was
        measured body by body: taking bodies away needs no new rays.)"""
        here = set(there)
        allow = {o for o, k in self.near.get(bid, ()) if k in SNAP_JOINTS and o in here}
        for hit in got["per"].values():
            total = sum(max(0.0, a - (SNAP_MM2 if x in allow else 0.0))
                        for x, a in hit.items() if x in here)
            if total <= CLEAR_MM2:
                return True
        return False


def settle(bodies, order, joints=(), budget_s=BUDGET_S, now=time.time, work=None):
    """The plan's order made into one the product can be put together in
    (see the head of this file: held, fitted first, earlier, late).

    bodies, order, joints: as check_order(). A body with "late" True is
    one the plan does not place (it is not in `order`); a module with
    "slide" (the way it moves INTO its port) can be asked whether it
    still gets in.

    Returns {"seq": [ids, as they go on], "into": {id: the id of the part
    it is fitted into}, "unit": {that part: [what is fitted into it, in
    that order]}, "why": {id: why it is not where the plan had it}}. A
    part fitted into another comes before it in "seq" - after it when
    that other is the first part, which stands in its place already."""
    W = work or _Work(bodies, joints, budget_s, now)
    listed = [x for x in order if W.has(x)]
    extra = [x for x in bodies if bodies[x].get("late") and x not in listed and W.has(x)]
    everything = listed + extra
    pos = {x: i for i, x in enumerate(everything)}
    # a module on a cable sits in the part that holds it: {that part: [modules]}
    cabled, rides = {}, {}
    for x in everything:
        b = bodies[x]
        if b.get("kind") == "module" and b.get("with"):
            h = next((y for y in everything if y != x and bodies[y].get("kind") != "module"
                      and bodies[y].get("plan_id", y) == b["with"]), None)
            if h is not None:
                cabled.setdefault(h, []).append(x)
                rides[x] = h
    blocks = []                         # what goes on, each a run that is not split
    there = []                          # ids in place, in order
    into, unit, why, chosen = {}, {}, {}, {}
    waiting = list(extra)               # nothing holds them yet (the late: not asked yet)
    at_end = []                         # late bodies that can still go on last
    free_last = {}

    def held(bid, among):
        known = W.mates(bid, everything)
        return not known or any(x in among for x in known)

    def gets_in(bid, here):
        if W.exempt(bid) or W.late():
            return True
        return W.way(bid, here)["ok"]

    def leaves(h):
        """(known, the direction `h` leaves along - the way it comes in,
        backwards - or None). A part with a joint that is no straight move
        is not measured at all, nor is anything once the time is used up:
        (True, None). A module comes in along its slide; one that says
        none is not known: (False, None)."""
        if chosen.get(h) is not None:
            return True, dict(AXES)[chosen[h]]
        if not W.moves(h):
            slide = bodies[h].get("slide")
            if slide is None:
                return False, None
            return True, tuple(-float(v) for v in slide)
        return True, None

    def rides_free(bid, h, before):
        """Does `bid`, sitting in `h`, pass what is in place when `h`
        comes in the way `h` does? Not when nobody knows which way that
        is."""
        known, vec = leaves(h)
        if not known:
            return False
        if vec is None:
            return True
        total = 0.0
        for x in before:
            s = W.sample(x)
            total += blocked(bodies[bid]["T"], s["pts"], s["area"], vec, s["normals"])[0]
        return total <= CLEAR_MM2

    def fit_order(h, members):
        """The order `members` go into `h` in, found by taking the group
        apart: what can come out with the others still in goes in last
        (the plan's last first, where there is a choice).
        (in order, what has no way in)."""
        left = sorted(members, key=lambda x: pos[x])
        out = []
        while left:
            pick = None
            for m in reversed(left):
                rest = [h] + [x for x in left if x != m]
                if W.late() or (W.moves(m) and W.exempt(m)):
                    pick = m
                    break
                got = W.way(m, rest)
                if W.moves(m):
                    ok = got["ok"]
                else:
                    # a module is not held to a free way into its pocket
                    # (a clip is pushed past); what counts is that no
                    # other thing in the group stands in it
                    hit = got["per"].get(got["dir"]) or {}
                    ok = sum(a for x, a in hit.items() if x != h) <= CLEAR_MM2
                if ok:
                    pick = m
                    break
            if pick is None:
                break
            out.append(pick)
            left.remove(pick)
        stuck = [x for x in left if W.moves(x)]
        out += [x for x in reversed(left) if not W.moves(x)]
        return list(reversed(out)), stuck

    def put(h, at=None):
        """`h` goes on, with what has to be in it; then what only it holds."""
        before = list(there) if at is None else [x for blk in blocks[:at] for x in blk]
        first = not blocks
        if not first and W.moves(h) and not W.exempt(h) and not W.late():
            chosen[h] = W.way(h, before)["dir"]
        members = [m for m in cabled.get(h, ()) if m not in there]
        group = [h] + members
        cands = []
        grew = True
        while grew:                     # what this part (or what comes with it) holds
            grew = False
            for w in waiting:
                if w not in cands and any(x in group or x in cands
                                          for x in W.mates(w, everything)):
                    cands.append(w)
                    grew = True
        cands.sort(key=lambda x: pos[x])
        after, inside = [], []
        for c in cands:
            if bodies[c].get("late"):
                if c not in free_last:
                    free_last[c] = gets_in(c, [x for x in everything if x != c])
                if free_last[c]:
                    waiting.remove(c)
                    at_end.append(c)
                    continue
            if first or bodies[c].get("kind") == "board" \
                    or gets_in(c, before + group + [x for x in cands if x != c]):
                after.append(c)         # (the board is never fitted into a part)
            else:
                inside.append(c)
        inside = [c for c in inside if rides_free(c, h, before)]
        # a module on a cable in a part that is fitted in goes in with it
        nested = [m for c in inside for m in cabled.get(c, ()) if m not in there]
        fitted, stuck = fit_order(h, members + inside + nested) \
            if (members or inside) else ([], [])
        fitted = [m for m in fitted if m not in nested or rides[m] in fitted]
        for m in fitted:
            into[m] = h
            if m in waiting:
                waiting.remove(m)
                why[m] = ("nothing holds it before %s, and once %s is on it has no way in"
                          % (bodies[h]["label"], bodies[h]["label"]))
        if fitted:
            unit[h] = fitted
        blk = [h] + fitted if first else fitted + [h]
        if at is None:
            blocks.append(blk)
            there.extend(blk)
        else:
            blocks.insert(at, blk)
            there[:] = [x for b in blocks for x in b]
        for c in after:
            if c in waiting:
                waiting.remove(c)
                if not bodies[c].get("late"):
                    why[c] = "nothing holds it until %s is on" % bodies[h]["label"]
                else:
                    why[c] = "it has no way in later"
                turn(c)

    def still_in(x, bid):
        """Does `x`, which goes on after the new place of `bid`, still
        get in with `bid` there?"""
        s = W.sample(bid)
        if x in into and into[x] != there[0]:
            known, vec = leaves(into[x])    # it moves with the part it is in
        elif not W.moves(x):
            known, vec = leaves(x)
        elif W.exempt(x) or chosen.get(x) is None:
            return True
        else:
            known, vec = True, dict(AXES)[chosen[x]]
        if not known:
            return False                # nobody can say
        if vec is None:
            return True
        return blocked(bodies[x]["T"], s["pts"], s["area"], vec, s["normals"])[0] <= CLEAR_MM2

    def earlier(bid, got):
        """The last moment before now at which `bid` has a way in, is
        held, and leaves a way in for all that then comes after it: an
        index into `blocks`, or None."""
        for k in range(len(blocks) - 1, 0, -1):
            before = [x for blk in blocks[:k] for x in blk]
            if not held(bid, before) or not W.passes(got, bid, before):
                continue
            if all(still_in(x, bid) for blk in blocks[k:] for x in blk):
                return k
        return None

    def host(bid):
        """A part that is on already and that `bid` could have been
        fitted into before it went on: (that part, the order inside)."""
        seen = []
        for m in W.mates(bid, there):
            h = into.get(m, m)
            if h not in seen and h != there[0] and bodies[h].get("kind") != "module" \
                    and bodies[bid].get("kind") != "board":
                seen.append(h)
        for h in sorted(seen, key=lambda x: -there.index(x)):
            k = next(i for i, blk in enumerate(blocks) if h in blk)
            before = [x for blk in blocks[:k] for x in blk]
            nested = [m for m in cabled.get(bid, ()) if m not in there]
            fitted, stuck = fit_order(h, list(unit.get(h, ())) + [bid] + nested)
            if bid in stuck or bid not in fitted or not rides_free(bid, h, before) \
                    or not all(m in fitted for m in nested):
                continue
            if not all(still_in(x, bid) for blk in blocks[k + 1:] for x in blk):
                continue
            return h, fitted, k
        return None

    def release(bid):
        """What waited for `bid` alone gets its turn."""
        for w in [x for x in waiting if not bodies[x].get("late")]:
            if w in waiting and bid in W.mates(w, everything):
                waiting.remove(w)
                why[w] = "nothing holds it until %s is on" % bodies[bid]["label"]
                turn(w)

    def turn(bid):
        """`bid` is held: it goes on now if it can, else where it can."""
        if W.exempt(bid) or W.late():
            return put(bid)
        got = W.way(bid, there)
        if got["ok"]:
            return put(bid)
        k = earlier(bid, got)
        if k is not None:
            nxt = blocks[k][-1]
            why[bid] = "once %s is on it has no way in" % bodies[nxt]["label"]
            return put(bid, at=k)
        found = host(bid)
        if found is not None:
            h, fitted, k = found
            unit[h] = fitted
            for m in fitted:
                into[m] = h
            blocks[k] = fitted + [h]
            there[:] = [x for b in blocks for x in b]
            why[bid] = "once %s is on it has no way in" % bodies[h]["label"]
            return release(bid)
        return put(bid)                 # as the plan has it: its row says what is in the way

    for bid in listed:
        if bid in there or bid in waiting:
            continue
        if rides.get(bid) is not None and rides[bid] not in there:
            continue                    # it comes with the part that holds it
        if not blocks or not W.moves(bid) or W.late():
            put(bid)
        elif not held(bid, there):
            waiting.append(bid)
        else:
            turn(bid)
    for late_ones in (False, True):
        # nothing ever held these: the listed as the plan has them, then
        # the others. (Putting one on takes with it what waited for it.)
        for bid in [x for x in waiting if bool(bodies[x].get("late")) == late_ones]:
            if bid in waiting:
                waiting.remove(bid)
                if bid not in there:
                    put(bid)
    for bid in at_end:
        if bid not in there:
            put(bid)
    for bid in everything:              # whatever happens, nothing is left out
        if bid not in there:
            blocks.append([bid])
            there.append(bid)
    return {"seq": list(there), "into": into, "unit": unit, "why": why}


def resolve(bodies, order, joints=(), budget_s=BUDGET_S, now=time.time):
    """The order the product is put together in (settle()) and, for every
    body of it that has to be brought in, its way in with what is then in
    place.

    bodies: {id: {"label", "T": triangles (m,3,3) or None, "kind": "part" |
    "board" | "module", "move": bool, "plan_id", "with", "late", "slide"}};
    a body with "move" False (a module: its own slide path is the port
    library's) is an obstacle only - except for the part that holds it
    ("with": that part's plan id), which it comes in with. "late": the
    plan does not place it (it is not in `order`): its row never fails
    the check.
    order: ids, first to last (the plan's). joints: [(a, b, type)].

    Returns {"rows", "seq": [{"id", "label", "into": label or None}]}.
    rows: [{"id", "label", "ok" (True / False / None = not checked),
    "dir", "blocked_mm2", "by", "at", "why", "into" (the label of the
    part it is fitted into before that part goes on), "moved" (why it is
    not where the plan had it), "late"}] in the order of "seq"; the first
    body needs no way in and gets no row."""
    W = _Work(bodies, joints, budget_s, now)
    got = settle(bodies, order, joints, budget_s, now, work=W)
    seq, into, unit = got["seq"], got["into"], got["unit"]
    first = seq[0] if seq else None
    rows, placed = [], []
    lifted = {m: h for m, h in into.items() if h != first}
    for bid in seq:
        body = bodies[bid]
        h = lifted.get(bid)
        if h is not None:
            # fitted into a part that is not on yet: what is in its way is
            # that part and what went into it before
            there = [h] + unit[h][:unit[h].index(bid)]
        else:
            there = list(placed)
        if bid != first and body.get("move", True):
            row = {"id": bid, "label": body["label"]}
            exempt = W.exempt(bid)
            if exempt:
                row.update(ok=None, why="not a straight move (%s)" % ", ".join(exempt))
            elif W.late():
                row.update(ok=None, why="not checked: the assembly check ran "
                                        "out of its %g s" % budget_s)
            else:
                way = W.way(bid, there)
                row.update(ok=way["ok"], dir=way["dir"],
                           blocked_mm2=way["blocked_mm2"], by=way["by"],
                           at=way["at"], all=way["all"], snap=way.get("snap"),
                           carries=[bodies[m]["label"] for m in unit.get(bid, ())] or None)
            if bid in into:
                row["into"] = bodies[into[bid]]["label"]
                row["waits"] = h is not None
            if got["why"].get(bid):
                row["moved"] = got["why"][bid]
            if body.get("late"):
                row["late"] = True
            rows.append(row)
        if h is None:
            placed.append(bid)
            if bid != first:
                placed.extend(m for m in unit.get(bid, ()) if m not in placed)
    return {"rows": rows,
            "seq": [{"id": x, "label": bodies[x]["label"],
                     "into": bodies[into[x]]["label"] if x in into else None}
                    for x in seq]}


def check_order(bodies, order, joints=(), budget_s=BUDGET_S, now=time.time):
    """resolve()'s rows: every body that has to be brought in, with what
    is in place before it, in the order the product is put together in."""
    return resolve(bodies, order, joints, budget_s, now)["rows"]


def sentence(row):
    """A row of check_order as ./check says it."""
    moved = " (%s)" % row["moved"] if row.get("moved") else ""
    if row.get("ok") is None:
        return "ASSEMBLY %s: %s%s" % (row["label"], row.get("why") or "not checked", moved)
    if row["ok"]:
        if row.get("into"):
            return "ASSEMBLY %s goes into %s %s%s%s" % (
                row["label"], row["into"], FROM.get(row["dir"], row["dir"]),
                ", before %s goes on" % row["into"] if row.get("waits") else "", moved)
        return "ASSEMBLY %s goes in %s%s%s%s" % (
            row["label"], FROM.get(row["dir"], row["dir"]),
            " (snapped: %s)" % ", ".join(row["snap"]) if row.get("snap") else "",
            ", with %s in it" % ", ".join(row["carries"]) if row.get("carries") else "",
            moved)
    at = row.get("at")
    return ("ASSEMBLY: %s cannot be put in its place by a straight move%s: from "
            "every side it would pass through material, least %s (%.0f mm2 of %s%s). "
            "No other moment in the assembly lets it in either. Open the way "
            "(a split line, a larger opening, a slot), or join it by a snap or "
            "clip if it is meant to flex in."
            % (row["label"],
               " into %s" % row["into"] if row.get("into") else
               " once what goes on before it is there",
               FROM.get(row["dir"], row["dir"]), row["blocked_mm2"],
               row.get("by") or "another part",
               ", around (%s)" % ", ".join("%g" % v for v in at) if at else ""))
