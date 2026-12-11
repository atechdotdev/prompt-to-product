"""Assembly video timeline: what every frame shows.

  intro    ~2.4 s  the finished product, the camera easing round to its
                   front, its name
  clear    ~0.6 s  it fades away: the floor is empty
  steps            one step of the assembly after another, in the order
                   ./check checked (the plan's; atech_steps). For each: the
                   camera goes to the side that shows the step
                   (atech_steps.views), the part appears where it starts
                   and moves straight to its place the way ./check found
                   it goes in, and the picture holds for a moment
  finale   ~4 s    the camera pulls back and walks round the finished
                   product

A module on a cable goes into the part that holds it BEFORE that part
goes on, and its cable is plugged in: steps of their own (R1786,
atech_steps.build). While they happen the holder waits where its own
step will bring it from - lifted clear of the product - with what is
already in it, and a plugged cable is drawn from the waiting module down
to the board; the holder's step then brings all of it down together.

R1782 (Julius, 2026-12-10: "it does not show the best viewing direction
after each step, some parts look like they slide in and just disappear
... this also makes it hard to validate if the assembly instructions are
even correct"). Until then the video had an order of its own
(electronics, bodies from the floor up, screws), parts tumbled in from
above whatever the plan said, and one camera sweep served every product.
Now a frame shows a step of the checked assembly and nothing else: no
tumbling, no bounce, no confetti.

Plan(scene, spec, context).state(f) is pure and deterministic, so every
worker process computes the same frame f on its own.
"""
import math
import re

import numpy as np

import atech_steps
import render

FPS = 24
T_INTRO = 2.4
T_CLEAR = 0.6
T_FADE = 0.22          # a part appears over this long
T_MOVE = 1.05          # a part's way in
T_HOLD = 0.45          # the picture rests after it
T_FINALE = 4.2
T_CAM_MIN, T_CAM_MAX = 0.30, 1.15
#: The assembly is kept near this long: a long one goes a little faster,
#: but a step is never given less than STEP_SECONDS of it.
ASSEMBLY_SECONDS = 34.0
STEP_SECONDS = 1.5
#: A plugged cable is lit for its step (linear light, times the accent),
#: and its picture rests this much longer: nothing moves in it.
CABLE_GLOW = 0.55
#: R1789: a part that stands in front of what a step is about
#: (atech_steps.views: "hides") shows this much of itself while the step
#: runs, and goes there and back over GHOST_FADE seconds.
GHOST_ALPHA = 0.38
GHOST_FADE = 0.3
CABLE_HOLD = 0.45
FASTEST = 0.6
HERO_EL = 20.0
#: A step is never framed tighter than this share of what is built so far.
CLOSEST = 0.6
SCREW_TURNS = 2.0


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x, p=3):
    return 1 - (1 - clamp(x)) ** p


def ease_in_out(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def lerp(a, b, x):
    return a + (b - a) * x


# ---------------------------------------------------------------- names
def pretty(label):
    s = re.sub(r"[_]+", " ", str(label or "")).strip()
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return (s[:1].upper() + s[1:]) if s else "Part"


def hexrgb(text, default=None):
    try:
        t = str(text).strip().lstrip("#")
        if len(t) == 3:
            t = "".join(c * 2 for c in t)
        if len(t) != 6:
            return default
        return tuple(int(t[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except (TypeError, ValueError):
        return default


def _near(az, ref):
    """`az` turned by whole circles to the value nearest `ref`."""
    return az + 360.0 * round((ref - az) / 360.0)


# ---------------------------------------------------------------- steps
class Step(object):
    """One step of the assembly in the video."""

    def __init__(self, n, title, sub, kind, moves):
        self.n, self.title, self.sub, self.kind = n, title, sub, kind
        self.moves = moves              # [{"ks": part indices, "from": vec | None, "axis"}]
        self.t0 = self.t_cam = self.t_move = self.t_hold = 0.0
        self.travel = 0.0
        self.cam = None                 # {"az", "el", "zoom", "target"}
        self.lift = None                # where its holder waits (a vector), or None
        self.waits = []                 # the parts that wait there with it
        self.fresh = []                 # the parts that are first seen in it
        self.ghost = []                 # the parts drawn see-through while it runs

    @property
    def parts(self):
        return [k for m in self.moves for k in m["ks"]]

    @property
    def t_in(self):
        """When its parts appear."""
        return self.t0 + self.t_cam

    @property
    def t_home(self):
        return self.t_in + self.t_move

    @property
    def t_end(self):
        return self.t_home + self.t_hold


def bodies_of(scene):
    """The scene's parts as atech_steps takes them: {label: {"T", "kind",
    "slide", "holder", "cable_of", "ports", "name"}} (the first part of a
    label wins)."""
    out = {}
    for k, p in enumerate(scene.parts):
        lab = str(p.get("label"))
        if lab in out or not len(scene.T[k]):
            continue
        kind = p.get("kind") or "body"
        b = {"T": scene.T[k], "kind": kind if kind in ("board", "module", "cable") else "body",
             "name": p.get("name") if kind in ("board", "module") else None,
             "ports": p.get("ports") or []}
        if kind == "module" and float(p.get("slide_out") or 0) > 0 and p.get("slide_axis"):
            b["slide"] = tuple(float(x) for x in p["slide_axis"])
        if kind == "cable":
            b["cable_of"] = p.get("cable_of")
        out[lab] = b
    return out


def assembly(scene, context=None):
    """The steps (atech_steps.build) of this scene: in the order and from
    the directions ./check left in the workspace (context["steps"], the
    check report's own), else guessed and measured here."""
    bodies = bodies_of(scene)
    told = [s for s in ((context or {}).get("steps") or []) if isinstance(s, dict)]
    order, dirs, hit = [], {}, {}
    for s in told:
        labs = []
        kind = s.get("kind")
        if kind == "cable":
            continue                    # build() plugs the cables in itself
        for m in s.get("moves") or []:
            lab = str(m.get("label"))
            if lab not in bodies:
                continue
            frm = m.get("from")
            if isinstance(frm, (list, tuple)) and len(frm) == 3:
                dirs[lab] = tuple(float(x) for x in frm)
            if isinstance(m.get("blocked_mm2"), (int, float)):
                hit[lab] = float(m["blocked_mm2"])
            if kind == "fit":
                # a module, or a part, put into the part that holds it:
                # build() makes the step again, from where ./check
                # measured it goes in, and in the order they are listed
                if str(s.get("into")) in bodies and bodies[lab]["kind"] in ("module", "body"):
                    bodies[lab]["holder"] = str(s.get("into"))
                    if bodies[lab]["kind"] == "body":
                        bodies[lab]["name"] = str(s.get("title") or pretty(lab))
                    labs.append(lab)
                continue
            labs.append(lab)
            for r in m.get("with") or ():
                r = str(r)
                if r in bodies and bodies[r]["kind"] in ("module", "body") \
                        and not bodies[r].get("holder"):
                    bodies[r]["holder"] = lab
        if labs:
            order.append((str(s.get("title") or pretty(labs[0])), labs))
    if not order:
        for lab, h in atech_steps.guess_holders(bodies).items():
            bodies[lab]["holder"] = h
        order = atech_steps.guess_order(bodies)
    return bodies, atech_steps.build(bodies, order, dirs, blocked=hit)


class Plan(object):
    """The whole video for one scene."""

    def __init__(self, scene, spec, context=None, fps=FPS):
        self.scene, self.spec, self.fps = scene, spec or {}, fps
        context = context or {}
        self.n = len(scene.parts)
        self.R = scene.radius
        self.box = []
        for k in range(self.n):
            P = scene.T[k].reshape(-1, 3)
            self.box.append((P.min(0), P.max(0)) if len(P) else (scene.centre, scene.centre))
        self.accent = hexrgb(self.spec.get("accent")) or (0.16, 0.74, 0.62)
        try:
            self.az = float(self.spec.get("hero_az"))
        except (TypeError, ValueError):
            self.az = atech_steps.HERO_AZ
        self.hero = {"az": self.az, "el": HERO_EL, "zoom": 1.25,
                     "target": tuple(scene.centre)}
        self._steps(context)
        self._clock(float(self.spec.get("assembly_seconds") or ASSEMBLY_SECONDS))

    # ------------------------------------------------------------ steps
    def _steps(self, context):
        sc = self.scene
        by_label = {}
        for k, p in enumerate(sc.parts):
            by_label.setdefault(str(p.get("label")), []).append(k)
        bodies, raw = assembly(sc, context)
        views = atech_steps.views(raw, bodies, hero_az=self.az,
                                  prev=atech_steps.direction(self.az, HERO_EL))
        total = len(raw)
        # what rides along is named as a person knows it: a module by its
        # name, its ribbon not at all
        names = {str(p.get("label")): (p.get("name") or pretty(p.get("label")))
                 for p in sc.parts if p.get("kind") == "module"}
        # ... and a part that is fitted into another before that goes on
        names.update({lab: b["name"] for lab, b in bodies.items()
                      if b.get("kind") == "body" and b.get("holder") and b.get("name")})
        self.steps, shown = [], set()
        self.weights = {}               # a cable part -> how much of a lift each corner takes
        board = next((lab for lab, b in bodies.items() if b["kind"] == "board"), None)
        last_az = self.az
        built = []                      # the boxes of what is in place so far
        for st, vw in zip(raw, views):
            moves = []
            lift = np.asarray(vw["lift"], float) if vw.get("lift") is not None else None
            for m in st["moves"]:
                ks = [k for lab in [m["label"]] + list(m.get("with") or ())
                      for k in by_label.get(lab, ())]
                frm = np.asarray(m["from"], float) if m.get("from") is not None else None
                axis = frm if st["kind"] == "screw" else None
                moves.append({"ks": ks, "from": frm, "axis": axis})
                shown.update(ks)
            cap = atech_steps.caption(st, total, plain=True, names=names, view=vw["v"])
            sub = cap.split(" - ", 1)[1] if " - " in cap else ""
            s = Step(st["n"], st["title"] + ("  x%d" % len(moves) if len(moves) > 1 else ""),
                     sub[:1].upper() + sub[1:], st["kind"], moves)
            s.travel = float(vw["travel"])
            s.ghost = [k for lab in vw.get("hides") or () for k in by_label.get(lab, ())]
            if lift is not None:
                s.lift = lift
                s.waits = [k for lab in (st.get("stage") or {}).get("shown") or ()
                           for k in by_label.get(lab, ())]
                shown.update(s.waits)
                if st["kind"] == "cable":
                    mod = (st.get("joins") or {}).get("module")
                    for k in s.parts:
                        self.weights[k] = atech_steps.stretch(
                            sc.T[k], bodies[mod]["T"] if mod in bodies else None,
                            bodies[board]["T"] if board else None)
            az = _near(float(vw["az"]), last_az)
            last_az = az

            def box_of(ks):
                """The box of parts where this step shows them."""
                los, his = [], []
                for k in ks:
                    if lift is None:
                        los.append(self.box[k][0])
                        his.append(self.box[k][1])
                    elif k in self.weights:
                        P = (sc.T[k] + self.weights[k][..., None] * lift).reshape(-1, 3)
                        los.append(P.min(0))
                        his.append(P.max(0))
                    else:
                        los.append(self.box[k][0] + lift)
                        his.append(self.box[k][1] + lift)
                return np.min(los, 0), np.max(his, 0)
            # what the picture has to hold: the product as far as it is
            # built, and each part's whole way in. A small part is shown
            # closer, never so close that where it goes is out of sight.
            homes, paths = [], []
            for m in moves:
                if not m["ks"]:
                    continue
                lo, hi = box_of(m["ks"])
                homes.append((lo, hi))
                off = m["from"] * s.travel if m["from"] is not None else np.zeros(3)
                paths.append(((lo + hi) / 2, (lo + hi) / 2 + off,
                              float(np.linalg.norm(hi - lo)) / 2))
            there = list(built)
            if lift is None:
                built += homes
                there = built
            elif s.waits and s.kind == "fit":
                # a module goes into the part that waits lifted: the
                # picture is of that part, not of the product under it
                there = [box_of(s.waits)] + homes
            elif s.waits:
                # a cable from the part that waits to the board: both
                there = there + [box_of(s.waits)] + homes
            if there:
                blo = np.min([b[0] for b in there], 0)
                bhi = np.max([b[1] for b in there], 0)
            else:
                blo, bhi = sc.min, sc.max
            c_now, r_now = (blo + bhi) / 2, max(float(np.linalg.norm(bhi - blo)) / 2, 1.0)
            if paths:
                ends = np.array([p[0] for p in paths] + [p[1] for p in paths])
                path_c = (ends.min(0) + ends.max(0)) / 2
                path_r = max(float(np.linalg.norm(ends.max(0) - ends.min(0))) / 2
                             + max(p[2] for p in paths), 1.0)
            else:
                path_c, path_r = c_now, r_now
            focus = clamp(1.7 * path_r, CLOSEST * r_now, r_now)
            x = (focus - CLOSEST * r_now) / max((1 - CLOSEST) * r_now, 1e-6)
            tgt = lerp(path_c, c_now, x)
            if lift is not None and s.waits and s.kind == "fit":
                wlo, whi = box_of(s.waits)      # look at the part it goes into
                tgt = lerp(path_c, (wlo + whi) / 2, 0.6)
            need = focus
            for home, start, r in paths:
                need = max(need, float(np.linalg.norm(start - tgt)) + 0.6 * r,
                           float(np.linalg.norm(home - tgt)) + 0.6 * r)
            if lift is not None and s.waits and s.kind == "fit":
                # the whole part the module goes into is in the picture (as
                # large as the finished product is in the opening shot)
                wlo, whi = box_of(s.waits)
                need = float(np.linalg.norm((wlo + whi) / 2 - tgt)) \
                    + 0.36 * float(np.linalg.norm(whi - wlo))
                for home, start, r in paths:
                    need = max(need, float(np.linalg.norm(start - tgt)) + 0.6 * r)
            zoom = clamp(self.R * 1.12 / max(need * 1.18, 1e-6), 0.72, 3.4)
            s.cam = {"az": az, "el": float(vw["el"]), "zoom": zoom, "target": tuple(tgt)}
            self.steps.append(s)
        # a part no step names (a label twice in the scene) is there from the start
        self.always = [k for k in range(self.n) if k not in shown]

    # ------------------------------------------------------------ clock
    def _clock(self, budget):
        prev = self.hero
        for s in self.steps:
            turn = abs(s.cam["az"] - prev["az"]) + abs(s.cam["el"] - prev["el"]) \
                + 60.0 * abs(math.log(max(s.cam["zoom"], 1e-6) / max(prev["zoom"], 1e-6)))
            s.t_cam = 0.0 if turn < 2.0 else clamp(T_CAM_MIN + turn / 150.0, T_CAM_MIN, T_CAM_MAX)
            n = len(s.moves)
            big = max([float(np.linalg.norm(self.box[k][1] - self.box[k][0]))
                       for k in s.parts] or [0.0]) / (2 * self.R)
            s.t_move = (T_MOVE * (0.8 + 0.45 * clamp(big)) + 0.18 * (n - 1)) \
                if any(m["from"] is not None for m in s.moves) else T_FADE
            s.t_hold = T_HOLD + (CABLE_HOLD if s.kind == "cable" else 0.0)
            prev = s.cam
        total = sum(s.t_cam + s.t_move + s.t_hold for s in self.steps)
        budget = max(budget, STEP_SECONDS * len(self.steps))
        if total > budget:
            f = max(FASTEST, budget / total)
            for s in self.steps:
                s.t_cam, s.t_move, s.t_hold = s.t_cam * f, s.t_move * f, s.t_hold * f
        self.t_intro, self.t_clear = T_INTRO, T_CLEAR
        t = self.t_asm0 = self.t_intro + self.t_clear
        for s in self.steps:
            s.t0 = t
            t = s.t_end
        self.t_asm1 = t
        self.t_finale = T_FINALE
        self.t_end = self.t_asm1 + self.t_finale
        self.t_hero = self.t_intro                 # the poster frame is taken in it
        self.frames = int(math.ceil(self.t_end * self.fps))
        # when each part is first seen, and until when it waits lifted
        self.appear, self.lifted = {}, {}
        for s in self.steps:
            for k in list(s.waits) + s.parts:
                if k not in self.appear:
                    self.appear[k] = s.t_in
                    s.fresh.append(k)
                if s.lift is not None:
                    self.lifted.setdefault(k, [s.lift, self.t_asm1])
                elif k in self.lifted and self.lifted[k][1] >= self.t_asm1:
                    self.lifted[k][1] = s.t_in     # its holder's step brings it down

    # ------------------------------------------------------------ camera
    def _cam(self, c):
        return render.camera(self.scene, c["az"], c["el"], c["zoom"], c["target"])

    @staticmethod
    def _mix(a, b, x):
        return {"az": lerp(a["az"], b["az"], x), "el": lerp(a["el"], b["el"], x),
                "zoom": math.exp(lerp(math.log(a["zoom"]), math.log(b["zoom"]), x)),
                "target": tuple(lerp(np.asarray(a["target"], float),
                                     np.asarray(b["target"], float), x))}

    def view(self, t):
        """The camera {"az", "el", "zoom", "target"} at time t."""
        hero = self.hero
        if t < self.t_intro:
            x = ease_out(t / self.t_intro, 2)
            return dict(hero, az=hero["az"] + lerp(38.0, 0.0, x), zoom=lerp(1.12, 1.25, x))
        first = self.steps[0].cam if self.steps else hero
        if t < self.t_asm0:
            return self._mix(hero, dict(first, az=_near(first["az"], hero["az"])),
                             smooth((t - self.t_intro) / self.t_clear))
        prev = first
        for s in self.steps:
            if t < s.t_end:
                if s.t_cam > 0 and t < s.t_in:
                    return self._mix(prev, s.cam, ease_in_out((t - s.t0) / s.t_cam))
                return dict(s.cam)
            prev = s.cam
        u = t - self.t_asm1
        back = dict(hero, az=_near(hero["az"], prev["az"]))
        pull = 0.9
        if u < pull:
            return self._mix(prev, back, ease_in_out(u / pull))
        x = ease_in_out((u - pull) / max(self.t_finale - pull, 1e-6))
        return dict(back, az=back["az"] + 300.0 * x, el=lerp(HERO_EL, 14.0, smooth(x)))

    # ------------------------------------------------------------ frames
    def _pose(self, s, m, j, t):
        """Where move `m` (the j-th of step s) is at time t: a pose for
        every one of its parts, or None when it is at home."""
        if m["from"] is None:
            return None
        n = len(s.moves)
        stagger = min(0.18, 0.35 * s.t_move / max(n, 1)) if n > 1 else 0.0
        dur = max(s.t_move - (n - 1) * stagger, 0.2)
        x = clamp((t - s.t_in - j * stagger) / dur)
        if x >= 1:
            return None
        e = ease_in_out(x)
        pose = {"t": m["from"] * s.travel * (1 - e)}
        if m["axis"] is not None and m["ks"]:
            lo = np.min([self.box[k][0] for k in m["ks"]], 0)
            hi = np.max([self.box[k][1] for k in m["ks"]], 0)
            pose["R"] = render.rot(m["axis"], 360.0 * SCREW_TURNS * (1 - e))
            pose["pivot"] = (lo + hi) / 2
        return pose

    def _ghost(self, i, t):
        """{part: how much of it shows} at time t of step i: the parts
        that stand in front of what the step is about. A part the step
        before (after) opens too stays open between them."""
        s = self.steps[i]
        out = {}
        for k in s.ghost:
            x = 1.0
            if not (i > 0 and k in self.steps[i - 1].ghost):
                x = min(x, smooth((t - s.t0) / GHOST_FADE))
            if not (i + 1 < len(self.steps) and k in self.steps[i + 1].ghost):
                x = min(x, smooth((s.t_end - t) / GHOST_FADE))
            if x > 0:
                out[k] = lerp(1.0, GHOST_ALPHA, x)
        return out

    def state(self, f):
        """Everything frame f shows: {"t", "cam", "xf", "fade": None or
        (0..1, the poses to fade FROM), "step": (index, Step, 0..1 how
        visible its caption is) or None, "title", "end", "progress",
        "phase", "shadow_key"}."""
        t = f / float(self.fps)
        xf = {}
        info = {"t": t, "cam": self._cam(self.view(t)), "xf": xf, "fade": None, "step": None,
                "title": 0.0, "end": 0.0, "progress": None, "phase": "intro",
                "shadow_key": None}
        hidden = {k: {"hidden": True} for k in range(self.n) if k not in self.always}
        if t < self.t_intro:
            info["title"] = clamp((t - 0.2) / 0.4) * (1 - clamp((t - self.t_intro + 0.4) / 0.4))
            info["shadow_key"] = "home"
            return info
        if t < self.t_asm0:
            info["phase"] = "clear"
            xf.update(hidden)
            info["fade"] = (smooth((t - self.t_intro) / (self.t_clear * 0.8)), {})
            if info["fade"][0] >= 1:
                info["fade"] = None
            return info
        if t < self.t_asm1:
            info["phase"] = "assembly"
            for k, at in self.appear.items():       # not there yet
                if t < at:
                    xf[k] = {"hidden": True}
            for k, (lift, until) in self.lifted.items():
                if k not in xf and t < until:       # waiting in its holder, lifted
                    xf[k] = {"t": lift}
            cur = next((i for i, s in enumerate(self.steps) if t < s.t_end), None)
            if cur is not None:
                s = self.steps[cur]
                if t >= s.t_in:
                    for j, m in enumerate(s.moves):
                        pose = self._pose(s, m, j, t)
                        if pose is None:
                            continue
                        for k in m["ks"]:
                            base = (xf.get(k) or {}).get("t")
                            xf[k] = dict(pose, t=pose["t"] + base) if base is not None else pose
                    a = (t - s.t_in) / T_FADE       # the part that is appearing
                    if 0 <= a < 1 and s.fresh:
                        before = dict(xf)
                        for k in s.fresh:
                            before[k] = {"hidden": True}
                        info["fade"] = (smooth(a), before)
                    if s.kind == "cable":
                        info["glow"] = {k: tuple(CABLE_GLOW * c for c in self.accent)
                                        for k in s.parts}
                ghost = self._ghost(cur, t)
                if ghost:
                    info["ghost"] = ghost
                info["step"] = (cur, s, clamp((t - s.t0) / 0.2))
            for k, w in self.weights.items():       # a cable gives along its length
                x = xf.get(k)
                if x is not None and x.get("t") is not None:
                    xf[k] = dict(x, w=w)
            info["progress"] = clamp((t - self.t_asm0) / max(self.t_asm1 - self.t_asm0, 1e-6))
            return info
        info["phase"] = "finale"
        u = t - self.t_asm1
        info["end"] = smooth((u - 0.9) / 0.5)
        info["progress"] = 1.0
        info["shadow_key"] = "home"
        return info

    def key(self, f):
        """A value two frames share exactly when the product and the
        camera are the same in both (the picture under the captions is
        drawn once for all of them)."""
        st = self.state(f)

        def rnd(v):
            return tuple(round(float(x), 4) for x in np.asarray(v, float).ravel())

        def poses(xf):
            out = []
            for k in sorted(xf):
                x = xf[k]
                out.append((k, bool(x.get("hidden")),
                            rnd(x["t"]) if x.get("t") is not None else None,
                            rnd(x["R"]) if x.get("R") is not None else None))
            return tuple(out)
        cam = st["cam"]
        fade = st["fade"]
        glow = st.get("glow")
        ghost = st.get("ghost")
        return (poses(st["xf"]), rnd(cam["v"]), rnd(cam["ctr"]), round(cam["zoom"], 5),
                (round(fade[0], 4), poses(fade[1])) if fade else None,
                tuple(sorted((k, rnd(c)) for k, c in glow.items())) if glow else None,
                tuple(sorted((k, round(float(a), 3)) for k, a in ghost.items()))
                if ghost else None)
