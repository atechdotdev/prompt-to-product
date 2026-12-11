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

WHAT A STEP IS ABOUT HAS TO BE SEEN (R1789)
    A step that plugs a cable in is about the cable's two ends: each has
    to be seen. Any other is about the part that goes on: it has to be
    seen somewhere between where it starts and its place (a ball that
    ends up in its socket is covered there, and was seen going in). When
    less than SHOWN_MIN of that can be seen from the side that was chosen
    the printed parts that cover it are named in the view ("hides") and
    the video draws them see-through for that step. MEASURED 2026-12-11
    (Julius, the assembly video of a robot): the lamp and the button sit
    under the crown of the shell; while their cables were plugged in the
    shell waited above the product, and from every side it stood in
    front of the plugs. A cable's side is therefore chosen as if the part
    that waits were not there: it is opened, and the side that then
    shows both plugs is the one to stand on.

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
FASTENER = asm.FASTENER
AXIS = {name: d for name, d in asm.AXES}
#: Candidate sides: every 30 degrees round the product at each height
#: (degrees above the floor; one row looks up from below it).
AZIMUTHS = tuple(range(0, 360, 30))
ELEVATIONS = (14.0, 32.0, 56.0, -24.0)
#: The depth images are this many pixels across the product, and never
#: more than RES_MAX across the product and where a lifted holder waits.
RES_HOME = 112
RES_MAX = 224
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
#: Less than this share of what a step is about seen from its side: the
#: parts in front of it are drawn see-through (views()'s "hides"). A part
#: counts as in front when it covers this share of it; no more than
#: HIDES_MAX parts are opened that way (a picture of glass shows nothing).
SHOWN_MIN = 0.5
HIDES_SHARE = 0.2
HIDES_MAX = 2
#: A cable's end: the points of it that take this much or more (its
#: module's end), or as little as one minus this (the board's), of what
#: stretch() gives - the plug and a finger's width of ribbon. MEASURED:
#: with the last quarter of the ribbon counted as its end, a plug inside
#: a shell passed for seen because the ribbon showed in a wheel arch.
CABLE_END = 0.9
#: What a side's score is made of: how much of the part it shows at its
#: place, and how much on its way there. A part fitted into a part that
#: waits (FIT_WAY) ends up inside it, covered from most sides; what there
#: is to see is the part going in.
HOME_WAY = (0.6, 0.4)
FIT_WAY = (0.3, 0.7)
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


def words(vec, plain=False, view=None):
    """"from above" for (0, 0, 1); a slanted way in is named by its
    largest part. For the agent a sideways one carries its axis ("from
    the right (+X)": it works in coordinates); `plain` leaves that out
    (the video's captions are for a person). view: the unit vector toward
    the viewer of the picture the words go with: a sideways way in is then
    named as that picture shows it ("from the left": from the left of the
    picture), whichever way the product was drawn (R1786: a left wheel
    that comes in along -Y read "from the front")."""
    if vec is None:
        return ""
    if view is not None and abs(vec[2]) < 0.7:
        r, _u, v = _frame(view)
        x, z = sum(a * b for a, b in zip(vec, r)), sum(a * b for a, b in zip(vec, v))
        if abs(x) >= abs(z):
            return "from the right" if x > 0 else "from the left"
        return "from the front" if z > 0 else "from behind"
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


def build(bodies, order, dirs=None, budget_s=BUDGET_S, now=time.time, blocked=None):
    """The steps of the assembly, first to last.

    bodies: {label: {"T": triangles (m,3,3), "kind": "body" | "board" |
        "module" | "cable", "slide": the way a module moves INTO its port
        or None, "holder": the label of the part it is fitted into before
        that part goes on (a module on a cable; R1789: any part that has
        no way in once that part is on - a key cap kept in by its flange)
        or None, "cable_of": the module a cable ends at or None, "name":
        a title or None, "ports": a module's ports}}. What is fitted into
        a part goes in in the order `order` lists it.
    order: [(title, [labels])] in the plan's order. What it leaves out
        comes after it: the parts of one name together, fasteners last.
    dirs: {label: "+Z" | ... | (x, y, z)} where ./check found the part
        comes in from (atech_assembly's rows, or a step's own "from"); a
        part without one gets its way in measured here
        (atech_assembly.way_in), within budget_s.
    blocked: {label: mm2} what stood in the way of a part whose way in is
        given in `dirs` (a step read back from ./check's report keeps what
        was measured).

    Returns [{"n": 1.., "title", "kind", "moves": [{"label", "from": (x,
    y, z) unit vector from its place toward where it comes from, or None
    (it is put down in place), "with": [labels that move with it],
    "measured": bool, "blocked_mm2": what stands in the way along that
    direction, or None}]}]. kind is

      "base"   the first part: everything else goes onto it
      "place"  a part brought to its place
      "slide"  a module pushed into its port on the board
      "screw"  fasteners
      "fit"    a module on a cable, or a part, put into the part that
               holds it ("into": that part's label), BEFORE that part goes
               on: the step's "stage" says where the two are while it
               happens
      "cable"  a cable plugged in ("joins": {"module": label, "ports"})

    R1786 (Julius, 2026-12-10: "the button at the back is never shown how
    it is put there ... same with the sensors up front ... the wires are
    never shown"). Until then a cabled module and its cable went on
    WITH the part that holds them, inside it, where nobody sees them. Now
    each is a step of its own. The holder is not on the product yet when
    its modules go into it: a "fit" or "cable" step carries

      "stage": {"holder": label, "dir": the holder's own way in (it waits
               that way off, lifted clear of the product, see lifts()) or
               None (the holder is in its place already), "shown":
               [labels that wait there with it: the holder and what was
               fitted into it in earlier steps]}

    and the holder's own step then brings all of it on together (its
    "with"). A cable is plugged in once both its ends are there: with
    the holder still waiting when the board is already in place (the
    cable is drawn from the waiting module to the board, see stretch()),
    else after the later of the two."""
    np = _np()
    dirs = dirs or {}
    told = blocked or {}
    t0 = now()
    have = [x for x in bodies if bodies[x].get("T") is not None and len(bodies[x]["T"])]
    listed_at = {}
    for i, (_title, labels) in enumerate(order):
        for lab in labels:
            listed_at.setdefault(lab, i)
    riders, riding = {}, set()
    for lab in have:
        b = bodies[lab]
        h = b.get("holder")
        if b.get("kind") in ("module", "body") and h in have and h != lab:
            riders.setdefault(h, []).append(lab)
            riding.add(lab)
    for h in riders:                    # in the plan's order, else by name
        riders[h].sort(key=lambda x: (listed_at.get(x, 1 << 30), x))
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
    # where each thing is first there: (index in seq, the label it is on with)
    step_of = {}
    for i, (_t, labs) in enumerate(seq):
        for lab in labs:
            step_of[lab] = (i, lab)
            for r in riders.get(lab, ()):
                step_of[r] = (i, lab)
    board = next((x for x in have if bodies[x].get("kind") == "board"), None)
    # a cable is plugged in when the later of the two things it joins is there
    cables_of = {}                      # carrier label -> [cables]
    for c in sorted(cables):
        ends = [step_of.get(x) for x in (bodies[c].get("cable_of"), board)]
        ends = [e for e in ends if e is not None]
        if ends:
            cables_of.setdefault(max(ends)[1], []).append(c)
        elif seq:
            cables_of.setdefault(seq[-1][1][0], []).append(c)
    steps, placed, cache = [], [], {}

    def sample(lab):
        if lab not in cache:
            pts, area, normals = asm.samples(bodies[lab]["T"])
            cache[lab] = {"id": lab, "label": lab, "pts": pts, "area": area,
                          "normals": normals}
        return cache[lab]

    def name_of(lab):
        return bodies[lab].get("name") or pretty(lab)

    def add(title, kind, moves, **more):
        steps.append(dict({"n": len(steps) + 1, "title": title, "kind": kind,
                           "moves": moves},
                          **{k: v for k, v in more.items() if v is not None}))

    def fit(holder, frm_h):
        """The steps that put into `holder` what is fitted into it, and
        plug in the cables that can be; returns what then moves with it.
        frm_h: the holder's own way in (it waits that way off), or None:
        it stands in its place."""
        there = [holder]
        inside = [sample(holder)]

        def stage():
            if frm_h is None:
                return None
            return {"holder": holder, "dir": frm_h, "shown": list(there)}
        for r in riders.get(holder, ()):
            frm, measured, blocked = None, False, None
            if _given(dirs.get(r)) is not None:
                frm, measured = _given(dirs[r]), True
                if told.get(r) is not None:
                    blocked = float(told[r])
            elif now() - t0 <= budget_s:
                # most pockets open toward the inside of the part: the
                # side it meets the product with
                lean = tuple(-x for x in frm_h) if frm_h is not None else None
                got = asm.way_in(bodies[r]["T"], inside, lean=lean)
                if got.get("dir") in AXIS:
                    frm = tuple(float(x) for x in AXIS[got["dir"]])
                    measured, blocked = True, float(got.get("blocked_mm2") or 0.0)
            if frm is None:
                frm = tuple(-x for x in frm_h) if frm_h is not None else (0.0, 0.0, 1.0)
            add(name_of(r), "fit",
                [{"label": r, "from": frm, "with": [], "measured": measured,
                  "blocked_mm2": blocked}], into=holder, stage=stage())
            there.append(r)
            inside.append(sample(r))
        plug(holder, stage, there)
        return [x for x in there if x != holder]

    def plug(carrier, stage=None, there=None):
        for c in cables_of.get(carrier, ()):
            m = bodies[c].get("cable_of")
            more = {"joins": {"module": m, "ports": list(bodies.get(m, {}).get("ports") or [])
                              if m in bodies else []}}
            if stage is not None:
                more["stage"] = stage()
            add("%s cable" % name_of(m) if m in bodies else pretty(c), "cable",
                [{"label": c, "from": None, "with": [], "measured": False,
                  "blocked_mm2": None}], **more)
            if there is not None:
                there.append(c)

    for i, (title, labs) in enumerate(seq):
        moves, kind = [], "place"
        along = {}                      # label -> what moves with it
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
                lean = asm.outward(b["T"], [p["pts"] for p in placed])
                got = asm.way_in(b["T"], placed, lean=lean)
                if got.get("dir") in AXIS:
                    frm = tuple(float(x) for x in AXIS[got["dir"]])
                    measured, blocked = True, float(got.get("blocked_mm2") or 0.0)
            else:
                frm = (0.0, 0.0, 1.0)
            if frm is None and placed:
                frm = (0.0, 0.0, 1.0)
            if frm is not None and riders.get(lab):
                # its modules go into it first, while it waits lifted
                along[lab] = fit(lab, frm)
            moves.append({"label": lab, "from": frm, "with": list(along.get(lab, ())),
                          "measured": measured, "blocked_mm2": blocked})
        if not placed:
            kind = "base"
        elif kind == "place" and all(FASTENER.search(x) for x in labs):
            kind = "screw"              # however its way in was found
        add(title, kind, moves)
        for lab in labs:
            placed.append(sample(lab))
            if lab not in along:
                # a holder that is put down in place (the first part): its
                # modules go into it where it stands; a board or a seated
                # module: its cables are plugged in now
                if riders.get(lab):
                    fit(lab, None)
                else:
                    plug(lab)
            for r in riders.get(lab, ()):
                placed.append(sample(r))
    return steps


def labels_of(step):
    """Every label that goes on in `step` (what rides along included)."""
    out = []
    for m in step["moves"]:
        out.append(m["label"])
        out += list(m.get("with") or ())
    return out


def caption(step, total=None, plain=False, names=None, view=None):
    """"5 of 12  Shell - from above, with eyes, glow". `plain`: a person's
    words for the sides; `names`: {label: what to call a part that rides
    along} (a label left out of it is not named); `view`: the side the
    picture is taken from (words())."""
    moves = step["moves"]
    head = "%d%s  %s" % (step["n"], " of %d" % total if total else "", step["title"])
    if len(moves) > 1:
        head += "  x%d" % len(moves)
    froms = []
    for m in moves:
        w = words(m.get("from"), plain, view)
        if w and w not in froms:
            froms.append(w)
    def called(lab):
        if names is not None and names.get(lab):
            return names[lab]
        return pretty(lab)
    if step["kind"] == "base":
        tail = "the part everything else goes onto"
    elif step["kind"] == "fit" and step.get("into"):
        tail = "into %s%s" % (called(step["into"]),
                              " " + " and ".join(froms) if froms else "")
        if (step.get("stage") or {}).get("dir") is not None:
            tail += ", before %s goes on" % called(step["into"])
    elif step["kind"] == "cable":
        j = step.get("joins") or {}
        ports = [str(x) for x in (j.get("ports") or [])]
        tail = "from %s to %s" % (
            called(j["module"]) if j.get("module") else "its module",
            "port %s on the board" % "+".join(ports) if ports else "the board")
    elif froms:
        tail = " and ".join(froms)
    else:
        tail = "put in its place"
    if not plain:
        # for the agent: a way in that is not free is said, with how much
        # stands in it (a press or snap fit passes through a little; more
        # is a part that cannot get there)
        hit = max([float(m.get("blocked_mm2") or 0.0) for m in moves] or [0.0])
        if hit > asm.CLEAR_MM2:
            tail += " (NOT a free way in: it passes through %.0f mm2 on the way)" % hit
    rides = [r for m in moves for r in (m.get("with") or ())]
    if names is not None:
        rides = [names[r] for r in rides if names.get(r)]
    if rides:
        tail += ", with %s" % ", ".join(rides[:4]) + (" ..." if len(rides) > 4 else "")
    return "%s - %s" % (head, tail)


# ------------------------------------------------------------------ views
def _points(T, cell, cap=POINTS):
    """Points all over the surface T, no two neighbours much more than
    `cell` apart, about `cap` of them at most: the middles of its
    triangles, a triangle with an edge longer than that halved across its
    longest edge until none is.

    R1789: until then a triangle was split by its AREA, all triangles at
    once or not at all once `cap` was in reach. A long thin one (the edge
    of a plate) was never split, and a body of few large triangles (a
    box: twelve) stopped two rounds short. Its points were then several
    cells apart, and what stood behind such a wall counted as seen
    through it. MEASURED on a box-shaped shell of 180 triangles: a plug
    inside it 75% "seen" from the front."""
    np = _np()
    T = np.asarray(T, dtype=float).reshape(-1, 3, 3)
    if not len(T):
        return np.zeros((0, 3))

    def edges(t):
        return np.linalg.norm(t[:, (1, 2, 0)] - t, axis=2)  # |b-a|, |c-b|, |a-c|
    # only the triangles that are too large are worked on, and only they
    # count toward `cap`: a body of 70 000 small triangles still has its
    # few large flat ones split (MEASURED: a wall of such a body got 12
    # points where the same wall alone got 1948)
    big = edges(T).max(axis=1) > 1.4 * float(cell)
    done, work = [T[~big]], T[big]
    if len(work):
        area = 0.5 * np.linalg.norm(np.cross(work[:, 1] - work[:, 0],
                                             work[:, 2] - work[:, 0]), axis=1)
        # a triangle halved down to edges of `limit` has about a quarter
        # of limit squared: no finer than `cap` of them cover that area
        limit = max(1.4 * float(cell), 2.2 * math.sqrt(float(area.sum()) / max(cap, 1)))
        for _round in range(48):
            E = edges(work)
            big = E.max(axis=1) > limit
            if not big.any() or len(work) + int(big.sum()) > 2 * max(cap, 1):
                break
            t = work[big]
            k = E[big].argmax(axis=1)
            rows = np.arange(len(t))
            p0, p1, p2 = t[rows, k], t[rows, (k + 1) % 3], t[rows, (k + 2) % 3]
            mid = (p0 + p1) / 2
            done.append(work[~big])
            work = np.concatenate([np.stack([p0, mid, p2], 1), np.stack([mid, p1, p2], 1)])
        done.append(work)
    return np.concatenate(done).mean(axis=1)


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
    into = step.get("into") if step.get("kind") == "fit" else None
    for m in step["moves"]:
        if m.get("from") is None:
            continue
        d = np.asarray(m["from"], dtype=float)
        lo, hi = _box(bodies[m["label"]]["T"])
        along = abs(float((hi - lo) @ d))
        out = max(out, 1.2 * along + max(0.10 * radius, 12.0))
        hit = m.get("blocked_mm2")
        if into in bodies and hit is not None and hit <= asm.CLEAR_MM2:
            # a module that drops into a well of the part that holds it
            # (a light down a chimney) starts OUTSIDE that part, where it
            # is seen: its own length away it is still down the well. Only
            # when the way is free: one that is not would be drawn coming
            # through a wall.
            hlo, hhi = _box(bodies[into]["T"])
            reach = float(np.where(d > 0, hhi, hlo) @ d - np.where(d > 0, lo, hi) @ d)
            out = max(out, reach + max(0.05 * radius, 6.0))
    return min(out, 1.5 * radius) if out else 0.0


#: A holder never waits farther off than this many product radii.
LIFT_MAX = 2.2


def lifts(steps, bodies, radius):
    """For each step (travel mm, lift): how far its parts start from
    their place, and - for a "fit" or "cable" step whose holder is not on
    the product yet (its "stage") - the vector by which the holder and
    what is in it are lifted off their places while the step happens:
    the holder's own way in, as far as the holder's own step then brings
    it down (so that step starts exactly where they waited). The holder
    waits far enough off that a module coming into it from the product's
    side starts clear of the product. lift is None for every other step."""
    np = _np()
    tr = [travel(st, bodies, radius) for st in steps]
    out = [(t, None) for t in tr]
    i = 0
    while i < len(steps):
        stage = steps[i].get("stage")
        if not stage or stage.get("dir") is None:
            i += 1
            continue
        h, d = stage["holder"], np.asarray(stage["dir"], dtype=float)
        j = i
        need = 0.0
        while j < len(steps) and (steps[j].get("stage") or {}).get("holder") == h:
            for m in steps[j]["moves"]:
                if m.get("from") is not None:
                    need = max(need, tr[j] * max(0.0, -float(np.dot(m["from"], d))))
            j += 1
        # the holder's own step: the next one that moves it
        k = next((x for x in range(j, len(steps))
                  if any(m["label"] == h for m in steps[x]["moves"])), None)
        if k is None:
            i = j
            continue
        dist = min(tr[k] + need, LIFT_MAX * radius)
        out[k] = (dist, None)
        for x in range(i, j):
            out[x] = (tr[x], d * dist)
        i = j
    return out


def stretch(P, module_T, board_T):
    """How much of a waiting holder's lift each point of a cable takes
    (0..1): all of it at the module's end, none at the board's, by how
    far the point is from the two (their boxes). The cable is then drawn
    from the module, lifted with its holder, down to the board."""
    np = _np()
    P = np.asarray(P, dtype=float)
    shape = P.shape[:-1]
    Q = P.reshape(-1, 3)

    def away(T):
        if T is None or not len(T):
            return None
        lo, hi = _box(T)
        return np.linalg.norm(np.maximum(np.maximum(lo - Q, Q - hi), 0.0), axis=1)
    dm, db = away(module_T), away(board_T)
    if dm is None:
        return np.ones(shape)
    if db is None:
        return np.ones(shape)
    return (db / np.maximum(db + dm, 1e-9)).reshape(shape)


def views(steps, bodies, hero_az=HERO_AZ, prev=None):
    """For each step where to watch it from:
    [{"v": unit vector toward the viewer, "az", "el", "seen": 0..1 how
    much of the moving parts that side shows against the best side,
    "shown": 0..1 how much of what the step is about is seen at all,
    "hides": [labels of the printed parts that cover it, to be drawn
    see-through] (R1789; empty when enough is seen), "travel": mm,
    "target": the middle of what the step is about, "radius": mm round
    it worth showing}]. `prev`: the direction before the first step (the
    video's opening shot)."""
    np = _np()
    labs = [x for x in bodies if bodies[x].get("T") is not None and len(bodies[x]["T"])]
    if not labs or not steps:
        return []
    los, his = zip(*[_box(bodies[x]["T"]) for x in labs])
    lo, hi = np.min(los, axis=0), np.max(his, axis=0)
    ctr, R = (lo + hi) / 2, max(float(np.linalg.norm(hi - lo)) / 2, 1.0)
    cell = 2 * 1.05 * R / RES_HOME
    # a holder that waits lifted is outside the product's own box: the
    # depth images take in where it waits, at the same cell size (MEASURED:
    # with images the size of the product a module going into a lifted
    # shell counted as seen from every side - nothing of the shell was in
    # the picture to hide it)
    plan = lifts(steps, bodies, R)
    flo, fhi = lo.copy(), hi.copy()
    for (_tr, lift) in plan:
        if lift is not None:
            flo, fhi = np.minimum(flo, lo + lift), np.maximum(fhi, hi + lift)
    ctr_f = (flo + fhi) / 2
    half = 1.05 * max(float(np.linalg.norm(fhi - flo)) / 2, 1.0)
    RES = int(min(RES_MAX, math.ceil(2 * half / cell)))
    cell = 2 * half / RES
    pts = {x: _points(bodies[x]["T"], cell) for x in labs}
    cands = [(az, el, np.asarray(direction(az, el))) for el in ELEVATIONS for az in AZIMUTHS]
    frames = [_frame(v) for _a, _e, v in cands]
    zb = [np.full(RES * RES, -np.inf) for _c in cands]

    def cells(P, k):
        r, u, v = frames[k]
        Q = P - ctr_f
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

    def closed(z):
        """`z` with its pin holes closed and nothing else changed: the
        nearest surface within two cells, then the farthest of those
        within two cells. What is in place is drawn from points about a
        cell apart, which leaves empty cells in a wall for what is behind
        it to show through. R1789: until then they were closed by
        spread() alone, the nearest surface among a cell and its
        neighbours. That also brings a surface over the cell next to it:
        seen at a low angle, a floor then covers what lies flush in it
        (MEASURED: a screw head flush with a base's underside, hidden
        from below by the underside itself as soon as that had a point
        in every cell)."""
        g = spread(spread(z)).reshape(RES, RES)
        for _round in range(2):
            out = g.copy()
            for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                out = np.minimum(out, np.roll(g, (dy, dx), (0, 1)))
            g = out
        return g.ravel()

    def seen(P, k, zs):
        """How many cells of the picture the points P fill that nothing
        in place covers (zs None: with nothing in place)."""
        x, y, d = cells(P, k)
        inside = (x >= 0) & (x < RES) & (y >= 0) & (y < RES)
        idx = np.where(inside, y * RES + x, 0)
        front = ~inside | (d >= zs[idx] - 0.75 * cell) if zs is not None else \
            np.ones(len(d), dtype=bool)
        key = np.where(inside, idx, RES * RES + (x % 4096) * 4096 + (y % 4096))
        return len(np.unique(key[front]))

    out = []
    last = np.asarray(prev, dtype=float) if prev is not None else \
        np.asarray(direction(hero_az, ELEVATIONS[1]))
    front = np.asarray(direction(hero_az, ELEVATIONS[1]))
    board = next((x for x in labs if bodies[x].get("kind") == "board"), None)

    def share(lab):
        """How much of a holder's lift each point of the cable `lab` takes."""
        m = bodies[lab].get("cable_of")
        return stretch(pts[lab], bodies[m]["T"] if m in bodies else None,
                       bodies[board]["T"] if board else None)

    def waiting(lab, lift):
        """The points of `lab` while its holder waits lifted by `lift`."""
        if bodies[lab].get("kind") == "cable":
            return pts[lab] + share(lab)[:, None] * lift
        return pts[lab] + lift

    def ends_of(st, lift):
        """The two ends of the cable a "cable" step plugs in, as points
        (each has to be seen)."""
        out = []
        for m in st["moves"]:
            lab = m["label"]
            if lab not in pts:
                continue
            P = waiting(lab, lift) if lift is not None else pts[lab]
            w = share(lab)
            for end in (w >= CABLE_END, w <= 1.0 - CABLE_END):
                if end.any():
                    out.append(P[end])
        return out

    def covered(P, k, z):
        """The cells of the picture P fills, and those of them in which
        `z` (a depth image) covers all of it: its nearest point there is
        behind what `z` holds. (A thin part seen flat on has its far side
        in the same cells as its near one.)"""
        x, y, d = cells(P, k)
        inside = (x >= 0) & (x < RES) & (y >= 0) & (y < RES)
        idx = (y * RES + x)[inside]
        front = np.full(RES * RES, -np.inf)
        np.maximum.at(front, idx, d[inside])
        every = np.unique(idx)
        hid = every[front[every] < z[every] - 0.75 * cell]
        return set(every.tolist()), set(hid.tolist())

    def hidden(st, groups, k, zs, there):
        """(how much of what the step is about side k shows, the labels
        of the printed parts to open so that it is seen). groups: [[the
        same points at each place they are in during the step]]: the
        best of those places counts, and every group has to be seen."""
        worst, lost, at_home = 1.0, set(), []
        for places in groups:
            best = None
            for P in places:
                every, hid = covered(P, k, zs)
                if every:
                    frac = 1.0 - len(hid) / float(len(every))
                    if best is None or frac > best[0]:
                        best = (frac, hid)
            if best is None:
                continue
            worst = min(worst, best[0])
            if best[0] < SHOWN_MIN:
                lost |= covered(places[0], k, zs)[1]
                at_home.append(places[0])
        if not lost:
            return worst, []
        moving = set(labels_of(st))
        found = []
        for lab, P in there:
            if lab in moving or bodies[lab].get("kind") != "body" or not len(P):
                continue
            z = np.full(RES * RES, -np.inf)
            x, y, d = cells(P, k)
            ok = (x >= 0) & (x < RES) & (y >= 0) & (y < RES)
            np.maximum.at(z, (y[ok] * RES + x[ok]), d[ok])
            z = closed(z)
            n = sum(len(covered(Q, k, z)[1] & lost) for Q in at_home)
            if n >= HIDES_SHARE * len(lost):
                found.append((n, lab))
        found.sort(key=lambda r: (-r[0], r[1]))
        return worst, [lab for _n, lab in found[:HIDES_MAX]]

    in_place = []                       # (label, its points) of what is on so far
    for st, (tr, lift) in zip(steps, plan):
        staged = lift is not None
        move_pts = []
        for m in st["moves"]:
            group = [x for x in [m["label"]] + list(m.get("with") or ()) if x in pts]
            P = np.concatenate([waiting(x, lift) if staged else pts[x] for x in group]
                               or [np.zeros((0, 3))])
            off = np.asarray(m["from"], dtype=float) * tr if m.get("from") is not None \
                else np.zeros(3)
            move_pts.append((P, off, m.get("from")))
        P_all = np.concatenate([p for p, _o, _f in move_pts]) if move_pts else np.zeros((0, 3))
        best, scores = None, []
        kept = zb
        there = list(in_place)
        ends = ends_of(st, lift if staged else None) if st["kind"] == "cable" else []
        zs_side = None
        if staged:
            # the holder and what is in it are in the way too, where they wait
            waits = [x for x in (st.get("stage") or {}).get("shown") or ()
                     if x in pts and x not in [m["label"] for m in st["moves"]]]
            there += [(x, waiting(x, lift)) for x in waits]
            if ends:
                # ... but a cable's side is chosen as if the printed parts
                # that wait were not there (they are opened when they
                # cover a plug)
                zb = [z.copy() for z in kept]
                for x in waits:
                    if bodies[x].get("kind") != "body":
                        add(waiting(x, lift))
                zs_side = [closed(z) for z in zb]
            zb = [z.copy() for z in kept]
            for x in waits:
                add(waiting(x, lift))
        zs_all = [closed(z) for z in zb]
        zb = kept
        if zs_side is None:
            zs_side = zs_all
        for k, (az, el, v) in enumerate(cands):
            s_home = s_way = 0.0
            for P, off, frm in move_pts:
                if not len(P):
                    continue
                # a cable is plugged in at its ends: the side that shows
                # the one of them it shows least of best, not the one
                # that shows most of the cable's run
                s_home += min(seen(Q, k, zs_side[k]) / float(max(seen(Q, k, None), 1))
                              for Q in ends) * len(P) if ends else seen(P, k, zs_all[k])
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
        w_home, w_way = FIT_WAY if staged and st["kind"] == "fit" else HOME_WAY
        base = []
        for k, (az, el, v) in enumerate(cands):
            s = w_home * scores[k][0] / top_home + w_way * scores[k][1] / top_way
            s += FRONT * 0.5 * (1.0 + float(np.dot(v, front)))
            if el < 0:
                # a holder that waits lifted has no floor under it: its
                # open side is where its modules go in
                s -= 0.0 if staged else BELOW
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
        if ends:
            groups = [[Q] for Q in ends]
        else:
            # every part of the step together, at its place, half way and
            # where it starts
            where = [[], [], []]
            for P, off, frm in move_pts:
                if len(P):
                    for j, f in enumerate((0.0, 0.5, 1.0)):
                        if j == 0 or frm is not None:
                            where[j].append(P + off * f)
            groups = [[np.concatenate(w) for w in where if w]] if where[0] else []
        shown, hides = hidden(st, groups, k, zs_all[k], there)
        out.append({"v": tuple(float(x) for x in v), "az": float(az), "el": float(el),
                    "seen": round(scores[k][0] / top_home, 3), "travel": float(tr),
                    "shown": round(shown, 3), "hides": hides,
                    "lift": tuple(float(x) for x in lift) if staged else None,
                    "target": tuple(float(x) for x in pc + (ctr - pc) * t),
                    "radius": float(rad)})
        last = v
        if not staged:                  # what waits lifted is not in place yet
            for P, _off, _f in move_pts:
                if len(P):
                    add(P)
            for m in st["moves"]:
                for x in [m["label"]] + list(m.get("with") or ()):
                    if x in pts:
                        in_place.append((x, pts[x]))
    return out
