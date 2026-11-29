"""atech_fea - how strong a part is, by the computer (FEA), R1500.

model.py DECLARES a load case; ./check measures it as its last stage, after
the picture, and prints one NOTE line per case. Declaring is cheap: it only
records. Nothing here ever fails the check: a weak part is a NOTE, never a
PROBLEM.

    import atech_fea as fea
    import atech_mech as mech

    fea.case("hook load", part=obj,                     # the doc object or its Label
             fixed=fea.holes(obj, d=4.5, axis="z"),      # what holds it
             load=fea.holes(obj, d=4.5, axis="x"),       # where the load goes in
             force_N=50, direction=(0, 0, -1),
             material="PLA", sf="static",
             hand=mech.cantilever("base", F=50, L=22.5, b=40, h=5, material="PLA"))

./check then prints, for example

    NOTE STRENGTH Bracket (hook load): 50 N on the 2 holes of 4.5 mm along x.
    Stress 8.2 MPa near the hold (limit 44, and 26 across the layers). Safety
    factor 5.4, needs 2. Bends 0.21 mm. PASS. Hand formula: 6.8 MPa.

Face selections (resolved on the shape ./check sees, not at declare time):
    faces_at(part, "zmin")      the flat faces on that side of the part's box
    holes(part, d=, axis=, near=, n=)   round holes (concave cylinders)
    faces_near(part, point, r)  faces within r mm of a point
    faces(part, ["Face3"])      by name: the last resort, fragile

Verdicts: PASS / FAIL / CANNOT DETERMINE. The stress is read 2 mm away from
every hold and load (a linear model spikes right at them); lettering and
surface patterns (their boxes come from atech_detail / atech_look) are
measured on their own, so a debossed name does not decide the verdict
unless the plastic's limit is passed there.

How it runs: the part goes to a fresh freecadcmd (atech_fea_child.py) that
meshes it with gmsh and solves it with CalculiX; this module never imports
Fem. The material numbers come from atech_mech (data-sheet values, NOT
measured on a printer): a computer estimate, not a proof.

Reference: reference/STRENGTH.md (when to declare a case, worked examples,
how to read the line, what to tell the person).
"""
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

FEA_VERSION = 2               # curvature sizing off changes results -> new cache keys
MAX_CASES = 3                 # per check; extra cases -> CANNOT DETERMINE
BAND_MM = 2.0                 # stress is read this far from every hold and load
DECOR_GAP_MM = 1.0            # points this close to lettering / pattern faces: the "decor" measure
MAX_NODES = 60000
H_MIN, H_MAX, H_DIV = 1.0, 4.0, 25.0   # h0 = clamp(diag / 25, 1, 4)
CURVATURE = 0                 # gmsh MeshSizeFromCurvature: 0 = off (MEASURED: 6x-33x fewer points)
COARSEN = 1.4                 # h *= 1.4 while nodes > MAX_NODES, at most 3 tries
RETRY_FINE = 0.9              # one retry at h * 0.9 on an empty ccx result
CASE_BUDGET_S = 40            # wall time of one child
FEA_BUDGET_S = 60             # all cases of one ./check
RESERVE_S = 30                # left free before the agent's patience runs out
MIN_CASE_S = 5                # less than this left -> the case is not started
THREADS = 2
HAND_FLAG = (0.5, 2.0)        # FEA body stress / hand outside this range -> FLAG text

MARK = "ATECH_FEA="
CHILD = "atech_fea_child.py"
CD = "CANNOT DETERMINE"
STRENGTH_DIR = ".atech_strength"
CACHE_MAX = 50
COARSEN_TRIES = 3
LOAD_NEAR_MM = 5.0            # "near the hold" / "near the load"
CRACKS = "it may crack at the lettering"
ADVICE = ("The lettering sits where the part bends most: make it shallower or move it "
          "to a part of the face that bends less.")

_CASES = []
_CCX_VERSION = []
SIDES = ("zmin", "zmax", "xmin", "xmax", "ymin", "ymax")
_SIDE_WORDS = {"zmin": "bottom face", "zmax": "top face",
               "xmin": "end face at the lowest x", "xmax": "end face at the highest x",
               "ymin": "side face at the lowest y", "ymax": "side face at the highest y"}


# ----------------------------------------------------------------- selections
class Sel(object):
    """A face selection, resolved on the final shape (resolve())."""

    def __init__(self, kind, args, part=None):
        self.kind = kind                    # "faces_at" | "holes" | "faces_near" | "faces"
        self.args = dict(args)
        self.part = part
        self.count = None                   # set by resolve(): faces, or holes for "holes"

    def __repr__(self):
        return "Sel(%r, %r)" % (self.kind, self.args)

    def describe(self):
        """Plain words: "the 4 holes of 4.5 mm along z"."""
        a, n = self.args, self.count
        if self.kind == "faces_at":
            w = _SIDE_WORDS.get(a.get("side"), "face")
            return "the %s" % w if not n or n == 1 else "the %d %ss" % (n, w)
        if self.kind == "holes":
            what = "hole" if n == 1 else "holes"
            s = "the %s" % what if n in (None, 1) else "the %d %s" % (n, what)
            if a.get("d") is not None:
                s += " of %g mm" % float(a["d"])
            ax = a.get("axis")
            if isinstance(ax, str) and ax.strip("+-").lower() in ("x", "y", "z"):
                s += " along %s" % ax.strip("+-").lower()
            elif ax is not None:
                s += " along (%s)" % ", ".join("%g" % float(q) for q in ax)
            return s
        if self.kind == "faces_near":
            p = a.get("point") or (0, 0, 0)
            return "the faces within %g mm of (%s)" % (
                float(a.get("r") or 0), ", ".join("%g" % float(q) for q in p))
        if self.kind == "faces":
            return "faces %s" % ", ".join(str(x) for x in a.get("names") or [])
        return "the selected faces"


def _label(part):
    if part is None:
        return None
    if isinstance(part, str):
        return part
    return getattr(part, "Label", None) or getattr(part, "Name", None) or str(part)


def faces_at(part, side, tol=0.3):
    """The planar faces whose normal is along the axis of `side` ("zmin",
    "zmax", "xmin", "xmax", "ymin", "ymax") and that lie within `tol` mm of
    the part's box on that side."""
    side = str(side).lower()
    if side not in SIDES:
        raise ValueError("atech_fea.faces_at: side must be one of %s, not %r"
                         % (", ".join(SIDES), side))
    return Sel("faces_at", {"side": side, "tol": float(tol)}, _label(part))


def holes(part, d=None, tol=0.3, axis=None, near=None, n=None):
    """Round holes: concave cylinder faces, diameter `d` within `tol`, axis
    parallel to `axis` ("x", "y", "z" or a vector) within 2 degrees, the
    `n` nearest to the point `near`. A hole made of two half cylinders
    counts once and gives both faces."""
    return Sel("holes", {"d": None if d is None else float(d), "tol": float(tol),
                         "axis": axis if axis is None or isinstance(axis, str)
                         else [float(q) for q in axis],
                         "near": None if near is None else [float(q) for q in near],
                         "n": None if n is None else int(n)}, _label(part))


def faces_near(part, point, r):
    """The faces within r mm of a point."""
    return Sel("faces_near", {"point": [float(q) for q in point], "r": float(r)},
               _label(part))


def faces(part, names):
    """Faces by name (["Face3", ...]). Fragile: a change upstream renumbers
    them. Use the other selections when you can."""
    if isinstance(names, str):
        names = [names]
    return Sel("faces", {"names": [str(x) for x in names]}, _label(part))


def _axis_vec(axis):
    if axis is None:
        return None
    if isinstance(axis, str):
        k = axis.strip("+-").lower()
        return {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}.get(k)
    v = [float(q) for q in axis]
    n = math.sqrt(sum(q * q for q in v))
    return tuple(q / n for q in v) if n else None


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _norm(v):
    n = math.sqrt(_dot(v, v))
    return [x / n for x in v] if n else [0.0, 0.0, 0.0]


def _concave_cylinders(shape):
    """[(1-based index, r, axis, centre)] of the concave cylinder faces.
    The concave test is atech_fitcheck.cylinders' (atech_fitcheck.py, its
    `hole` flag), copied here on purpose with no radius window: a strength
    hold may be bigger than a fit-check hole."""
    out = []
    for i, f in enumerate(shape.Faces):
        s = f.Surface
        if type(s).__name__ != "Cylinder" or f.Area < 1e-3:
            continue
        a = _norm(tuple(s.Axis))
        c = tuple(s.Center)
        try:
            u0, u1, v0, v1 = f.ParameterRange
            p = f.valueAt((u0 + u1) / 2, (v0 + v1) / 2)
            nrm = f.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        except Exception:                               # noqa: BLE001
            continue
        pv = [p[k] - c[k] for k in range(3)]
        t = _dot(pv, a)
        radial = [pv[k] - t * a[k] for k in range(3)]
        if _dot(tuple(nrm), radial) < 0:
            out.append((i + 1, float(s.Radius), a, c))
    return out


def _line_dist(c1, a1, c2):
    """Distance of point c2 from the line through c1 along unit a1."""
    d = [c2[k] - c1[k] for k in range(3)]
    t = _dot(d, a1)
    return math.sqrt(max(0.0, _dot(d, d) - t * t))


def _resolve(shape, sel):
    """(1-based face indices, plain description, words for the person)."""
    nf = len(shape.Faces)
    if isinstance(sel, (list, tuple)):
        idx = []
        for x in sel:
            k = int(str(x)[4:]) if str(x).startswith("Face") else int(x)
            if 1 <= k <= nf and k not in idx:
                idx.append(k)
        n = len(idx)
        return idx, "faces %s" % ", ".join(str(k) for k in idx), \
            ("the %d chosen faces" % n if n != 1 else "the chosen face")
    if not isinstance(sel, Sel):
        raise TypeError("atech_fea: a selection is fea.faces_at / holes / faces_near / "
                        "faces, or a list of 1-based face numbers")
    a = sel.args
    idx, plain = [], "the chosen place"
    if sel.kind == "faces_at":
        bb = shape.BoundBox
        side = a["side"]
        k = "xyz".index(side[0])
        ext = (bb.XMin, bb.YMin, bb.ZMin)[k] if side.endswith("min") else \
            (bb.XMax, bb.YMax, bb.ZMax)[k]
        tol = a.get("tol", 0.3)
        for i, f in enumerate(shape.Faces):
            if type(f.Surface).__name__ != "Plane":
                continue
            try:
                u0, u1, v0, v1 = f.ParameterRange
                nrm = _norm(tuple(f.normalAt((u0 + u1) / 2, (v0 + v1) / 2)))
            except Exception:                           # noqa: BLE001
                continue
            if abs(abs(nrm[k]) - 1.0) > 1e-3:
                continue
            fb = f.BoundBox
            lo = (fb.XMin, fb.YMin, fb.ZMin)[k]
            hi = (fb.XMax, fb.YMax, fb.ZMax)[k]
            if abs(lo - ext) <= tol and abs(hi - ext) <= tol:
                idx.append(i + 1)
        sel.count = len(idx)
        plain = {"zmax": "its top", "zmin": "its bottom"}.get(side, "one end")
    elif sel.kind == "holes":
        want_a = _axis_vec(a.get("axis"))
        cyl = _concave_cylinders(shape)
        keep = []
        for i, r, ax, c in cyl:
            if a.get("d") is not None and abs(2 * r - a["d"]) > a.get("tol", 0.3):
                continue
            if want_a is not None and abs(_dot(ax, want_a)) < math.cos(math.radians(2.0)):
                continue
            keep.append((i, r, ax, c))
        groups = []                                     # one per hole
        for i, r, ax, c in keep:
            for g in groups:
                gi, gr, ga, gc = g[0]
                if abs(gr - r) < 1e-3 and abs(abs(_dot(ga, ax)) - 1) < 1e-6 \
                        and _line_dist(gc, ga, c) < 1e-2:
                    g.append((i, r, ax, c))
                    break
            else:
                groups.append([(i, r, ax, c)])

        def where(g):
            pts = [shape.Faces[i - 1].CenterOfMass for i, _r, _a, _c in g]
            return [sum(p[k] for p in pts) / len(pts) for k in range(3)]
        if a.get("near") is not None:
            pn = a["near"]
            groups.sort(key=lambda g: _dot([w - q for w, q in zip(where(g), pn)],
                                           [w - q for w, q in zip(where(g), pn)]))
        if a.get("n") is not None:
            groups = groups[:max(0, a["n"])]
        idx = sorted(i for g in groups for i, _r, _a, _c in g)
        sel.count = len(groups)
        if groups:
            top_all = max(shape.Faces[i - 1].BoundBox.ZMax for i, _r, _a, _c in cyl)
            top_sel = min(max(shape.Faces[i - 1].BoundBox.ZMax for i, _r, _a, _c in g)
                          for g in groups)
            others = [shape.Faces[i - 1].BoundBox.ZMax for i, _r, _a, _c in cyl
                      if i not in idx]
            highest = top_sel >= top_all - 1e-6 and \
                (not others or top_sel > max(others) + 1e-6)
            many = len(groups) != 1
            if highest:
                plain = "its top holes" if many else "its top hole"
            else:
                plain = "the %d holes" % len(groups) if many else "the hole"
    elif sel.kind == "faces_near":
        import Part
        import FreeCAD
        v = Part.Vertex(FreeCAD.Vector(*a["point"]))
        for i, f in enumerate(shape.Faces):
            try:
                if f.distToShape(v)[0] <= a["r"] + 1e-9:
                    idx.append(i + 1)
            except Exception:                           # noqa: BLE001
                continue
        sel.count = len(idx)
    elif sel.kind == "faces":
        for nm in a.get("names") or []:
            m = re.match(r"^Face(\d+)$", nm)
            if m and 1 <= int(m.group(1)) <= nf and int(m.group(1)) not in idx:
                idx.append(int(m.group(1)))
        sel.count = len(idx)
    return idx, sel.describe(), plain


def resolve(shape, sel):
    """The 1-based face indices a selection picks on `shape`."""
    return _resolve(shape, sel)[0]


# ----------------------------------------------------------------- cases
def case(name, part, fixed, load, force_N, direction=None, material="PLA",
         sf="static", hand=None):
    """Declare a load case: `part` (the doc object or its Label) is held by
    `fixed` and loaded by `force_N` newtons on `load`, along `direction`
    (default: pushing into the load faces). sf: "static" (2), "impact" (3),
    "drop" (1.5). hand: an atech_mech result for the same place (its
    stress is printed next to the computer's). Only records: ./check
    measures it. The part is kept by its Label, never the object."""
    if hand is not None and not isinstance(hand, (dict, int, float)):
        raise TypeError("atech_fea.case: hand= is an atech_mech result (a dict)")
    _CASES.append({"name": str(name), "part": _label(part), "fixed": fixed, "load": load,
                   "force_N": force_N,
                   "direction": None if direction is None else [float(q) for q in direction],
                   "material": material, "sf": sf,
                   "hand": dict(hand) if isinstance(hand, dict) else hand})


def cases():
    """The cases model.py declared (copies)."""
    return [dict(c) for c in _CASES]


def reset():
    """Forget every declared case (check.py calls it before each run of
    model.py: the headless re-run must not count a case twice)."""
    del _CASES[:]


def decor_boxes():
    """World boxes [xmin, ymin, zmin, xmax, ymax, zmax] of the lettering and
    surface patterns model.py made (atech_detail._TEXTS, atech_look._PATTERNS
    entries with a "box"). [] when none are recorded: then lettering counts
    as part of the body (the safe side)."""
    out = []
    for mod, attr in (("atech_detail", "_TEXTS"), ("atech_look", "_PATTERNS")):
        rows = getattr(sys.modules.get(mod), attr, None) or []
        try:
            rows = list(rows)
        except TypeError:
            continue
        for e in rows:
            if isinstance(e, dict) and "box" in e:
                try:
                    b = [float(q) for q in e["box"]]
                except (TypeError, ValueError):
                    continue
                if len(b) == 6:
                    out.append(b)
    return out


# ----------------------------------------------------------------- running
def _freecadcmd():
    exe = sys.executable or ""
    if os.path.basename(exe).lower().startswith("freecadcmd") and os.path.isfile(exe):
        return exe
    env = os.environ.get("ATECH_FREECADCMD")
    if env and os.path.isfile(env):
        return env
    try:
        import FreeCAD
        home = FreeCAD.getHomePath()
    except Exception:                                   # noqa: BLE001
        return None
    for n in ("freecadcmd", "FreeCADCmd"):
        p = os.path.join(home, "bin", n)
        if os.path.isfile(p):
            return p
    return None


def _child():
    """atech_fea_child.py: next to this file, else on sys.path (the
    workspace's readable copy of this module has no child next to it)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for d in [here] + [p for p in sys.path if p]:
        p = os.path.join(d, CHILD)
        if os.path.isfile(p) and not os.path.islink(p):
            return p
    return None


def _ccx_version():
    """"2.23", or "none": part of the cache key."""
    if _CCX_VERSION:
        return _CCX_VERSION[0]
    v = "none"
    ccx = os.environ.get("ATECH_FEA_CCX") or shutil.which("ccx")
    if ccx and os.path.isfile(ccx):
        try:
            p = subprocess.run([ccx, "-v"], capture_output=True, text=True, timeout=10)
            m = re.search(r"Version\s+([0-9.]+)", p.stdout + p.stderr)
            v = m.group(1) if m else "unknown"
        except Exception:                               # noqa: BLE001
            v = "unknown"
    _CCX_VERSION.append(v)
    return v


def _base(name, label, force_N, direction, material):
    try:
        f = float(force_N)
    except (TypeError, ValueError):
        f = None
    return {"version": FEA_VERSION, "case": str(name), "part": str(label),
            "verdict": CD, "why": "", "timed_out": False,
            "force_N": f, "direction": direction, "material": str(material),
            "fixed": "", "load": "", "load_plain": "the chosen place",
            "stress_MPa": None, "stress_at": None, "place": "",
            "decor_MPa": None, "decor_sf": None, "peak_hold_MPa": None, "across_MPa": None,
            "allowable_xy": None, "allowable_z": None, "sf": None, "sf_required": None,
            "deflection_mm": None, "nodes": None, "h_mm": None, "seconds": 0.0,
            "hand_MPa": None, "flag": "", "picture": None, "cached": False,
            "brep_sha": None, "down_known": True, "skipped": ""}


def _cd(r, why, **extra):
    r = dict(r)
    r["verdict"], r["why"] = CD, why
    r.update(extra)
    return r


def _prepare(shape, fixed, load, force_N, direction, material, sf, hand, down,
             name, label, decor):
    """(result skeleton, job) or (CANNOT DETERMINE result, None) - no child."""
    r = _base(name, label, force_N, direction, material)
    import atech_mech as mech
    if hand is not None:
        hv = hand.get("stress_MPa") if isinstance(hand, dict) else hand
        try:
            r["hand_MPa"] = float(hv) if hv is not None else None
        except (TypeError, ValueError):
            r["hand_MPa"] = None
    try:
        f = float(force_N)
        ok_f = f > 0 and math.isfinite(f) and not isinstance(force_N, bool)
    except (TypeError, ValueError):
        ok_f = False
    if not ok_f:
        return _cd(r, "the force must be a number of newtons above 0 (got %r)" % (force_N,)), None
    if str(material).upper() not in mech.ALLOWABLES:
        return _cd(r, "no data for the material %r (known: %s)" % (
            material, ", ".join(sorted(mech.ALLOWABLES)))), None
    if sf not in mech.SAFETY_FACTORS:
        return _cd(r, "the safety factor kind %r is not known (known: %s)" % (
            sf, ", ".join(sorted(mech.SAFETY_FACTORS)))), None
    mat = mech.ALLOWABLES[str(material).upper()]
    r["material"] = str(material).upper()
    r["allowable_xy"] = round(mech.allowable_stress(material, "xy"), 3)
    r["allowable_z"] = round(mech.allowable_stress(material, "z"), 3)
    r["sf_required"] = mech.SAFETY_FACTORS[sf]
    try:
        solids = shape.Solids
        solid = solids[0] if len(solids) == 1 else None
        if solid is None or not solid.isValid():
            return _cd(r, "the part is not one solid"), None
    except Exception:                                   # noqa: BLE001
        return _cd(r, "the part is not one solid"), None
    fi, fdesc, _fp = _resolve(solid, fixed)
    li, ldesc, lplain = _resolve(solid, load)
    r["fixed"], r["load"], r["load_plain"] = fdesc, ldesc, lplain
    if not fi:
        return _cd(r, "nothing holds the part: the hold selection found no faces"), None
    if not li:
        return _cd(r, "the load selection found no faces"), None
    if set(fi) & set(li):
        return _cd(r, "the load and the hold are the same faces"), None
    if direction is None:
        acc = [0.0, 0.0, 0.0]
        for i in li:
            fc = solid.Faces[i - 1]
            try:
                u0, u1, v0, v1 = fc.ParameterRange
                nrm = tuple(fc.normalAt((u0 + u1) / 2, (v0 + v1) / 2))
            except Exception:                           # noqa: BLE001
                continue
            for k in range(3):
                acc[k] -= nrm[k] * fc.Area
        tot = sum(solid.Faces[i - 1].Area for i in li) or 1.0
        if math.sqrt(_dot(acc, acc)) < 1e-3 * tot:
            return _cd(r, "the load has no clear direction on these faces: give "
                       "direction=(x, y, z)"), None
        dvec = _norm(acc)
    else:
        try:
            dvec = [float(q) for q in direction]
        except (TypeError, ValueError):
            dvec = []
        if len(dvec) != 3 or math.sqrt(_dot(dvec, dvec)) < 1e-12:
            return _cd(r, "the load direction must be a vector that is not zero"), None
        dvec = _norm(dvec)
    r["direction"] = [round(q, 4) for q in dvec]
    if down is None:
        r["down_known"] = False
        down = (0.0, 0.0, -1.0)
    diag = solid.BoundBox.DiagonalLength
    h0 = min(H_MAX, max(H_MIN, diag / H_DIV))
    brep = solid.exportBrepToString()
    r["brep_sha"] = hashlib.sha256(brep.encode("utf-8")).hexdigest()
    job = {"fixed": fi, "load": li, "force_N": float(force_N), "dir": dvec,
           "E_MPa": float(mat["E"]), "nu": 0.35, "material": r["material"],
           "h": round(h0, 4), "curvature": int(CURVATURE), "threads": int(THREADS),
           "band_mm": float(BAND_MM), "decor": [list(b) for b in (decor or [])],
           "decor_gap_mm": float(DECOR_GAP_MM), "down": [float(q) for q in down],
           "max_nodes": int(MAX_NODES), "coarsen": float(COARSEN),
           "coarsen_tries": COARSEN_TRIES, "retry_fine": float(RETRY_FINE),
           "limit_MPa": r["allowable_xy"], "version": FEA_VERSION}
    return r, (job, brep)


def _key(job, brep):
    """The cache key: the part's BREP, the job (no paths), the module's
    version and the solver's."""
    j = json.dumps({k: v for k, v in job.items() if k not in ("brep", "picture")},
                   sort_keys=True)
    h = hashlib.sha256()
    for part in (brep, j, str(FEA_VERSION), _ccx_version()):
        h.update(part.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _kill_group(p):
    try:
        if hasattr(os, "killpg"):
            os.killpg(p.pid, signal.SIGKILL)
        else:                                           # Windows
            p.kill()
    except (ProcessLookupError, PermissionError, OSError):
        try:
            p.kill()
        except OSError:
            pass


def _execute(job, brep, budget_s, picture=None):
    """Run the child; its marker dict, or a CANNOT DETERMINE dict."""
    fc = _freecadcmd()
    if fc is None:
        return {"verdict": CD, "why": "the strength tools are not in this FreeCAD"}
    child = _child()
    if child is None:
        return {"verdict": CD, "why": "the strength tools are not in this kit"}
    d = tempfile.mkdtemp(prefix="atech-fea-")
    t0 = time.time()
    try:
        bp = os.path.join(d, "part.brep")
        with open(bp, "w", encoding="utf-8") as fh:
            fh.write(brep)
        jp = os.path.join(d, "job.json")
        with open(jp, "w", encoding="utf-8") as fh:
            json.dump(dict(job, brep=bp, picture=picture), fh)
        env = dict(os.environ, FEA_JOB=jp, HOME=d, TMPDIR=d, QT_QPA_PLATFORM="offscreen",
                   OMP_NUM_THREADS=str(THREADS))
        if sys.platform == "darwin":
            env["FREECAD_USER_HOME"] = d
        p = subprocess.Popen([fc, child], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=env, cwd=d,
                             start_new_session=True)
        try:
            out, _e = p.communicate(timeout=max(0.01, float(budget_s)))
        except subprocess.TimeoutExpired:
            _kill_group(p)
            try:
                p.communicate(timeout=10)
            except Exception:                           # noqa: BLE001
                pass
            return {"verdict": CD, "timed_out": True, "seconds": round(time.time() - t0, 2),
                    "why": "it took longer than %s s (the computer may be busy)"
                    % _num(budget_s)}
        text = out.decode("utf-8", "replace")
        got = None
        for ln in text.splitlines():
            if ln.startswith(MARK):
                try:
                    got = json.loads(ln[len(MARK):])
                except ValueError:
                    got = None
        if not isinstance(got, dict):
            return {"verdict": CD, "seconds": round(time.time() - t0, 2),
                    "why": "the strength check stopped without an answer",
                    "rc": p.returncode}
        got.setdefault("seconds", round(time.time() - t0, 2))
        got["wall_seconds"] = round(time.time() - t0, 2)
        return got
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _compose(r, raw):
    """The result dict from the skeleton and the child's answer: the
    safety factor and the verdict."""
    r = dict(r)
    for k in ("nodes", "h_mm", "seconds"):
        if raw.get(k) is not None:
            r[k] = raw[k]
    if raw.get("timed_out"):
        r["timed_out"] = True
    if not raw.get("ok"):
        r["verdict"] = CD
        r["why"] = raw.get("why") or "the strength check stopped without an answer"
        if r["timed_out"]:
            r["skipped"] = "time"
        return r
    s = float(raw["stress_MPa"])
    a = raw.get("across_MPa")
    for k in ("stress_MPa", "stress_at", "place", "decor_MPa", "peak_hold_MPa",
              "across_MPa", "deflection_mm"):
        r[k] = raw.get(k)
    axy, az, req = r["allowable_xy"], r["allowable_z"], r["sf_required"]
    sf_v = min(axy / s if s > 0 else float("inf"),
               az / a if a else float("inf"))
    r["sf"] = round(min(sf_v, 999.0), 2)
    if r["decor_MPa"]:
        r["decor_sf"] = round(min(axy / r["decor_MPa"], 999.0), 2)
    why = []
    if raw.get("band_fallback"):
        why.append("the part is too small to read the stress away from the hold and "
                   "the load: every point counts")
    # the plastic's limit passed at the lettering: it may crack there
    cracks = r["decor_sf"] is not None and r["decor_sf"] < 1.0
    r["verdict"] = "FAIL" if r["sf"] < req or cracks else "PASS"
    if cracks:
        why.insert(0, CRACKS)
    r["why"] = "; ".join(why)
    h = r.get("hand_MPa")
    if h:
        ratio = s / h if h > 0 else float("inf")
        if not HAND_FLAG[0] <= ratio <= HAND_FLAG[1]:
            r["flag"] = ("the computer finds %s MPa %s, the hand formula %s MPa: check that "
                         "the hand case describes that place, and that the load and the "
                         "hold are right" % (_sig2(s), r["place"] or "in the part", _sig2(h)))
    return r


def check(shape, fixed, load, force_N, direction=None, material="PLA",
          sf="static", hand=None, down=(0, 0, -1), budget_s=CASE_BUDGET_S,
          name="case", label="part", picture=None, decor=None):
    """Measure one case on `shape` now (no cache). fixed / load: a
    selection or a list of 1-based face numbers. down: the normal of the
    side that goes down (None: unknown, the layers are assumed flat).
    picture: a .png path for the stress picture. decor: lettering boxes.
    Returns the result dict (see reference/STRENGTH.md)."""
    t0 = time.time()
    r, prep = _prepare(shape, fixed, load, force_N, direction, material, sf, hand, down,
                       name, label, decor)
    if prep is None:
        r["seconds"] = round(time.time() - t0, 2)
        return r
    job, brep = prep
    raw = _execute(job, brep, budget_s, picture=os.path.abspath(picture) if picture else None)
    out = _compose(r, raw)
    if picture and raw.get("picture") and os.path.isfile(picture):
        out["picture"] = picture
    out["coarsened"] = raw.get("coarsened")
    out["seconds"] = round(time.time() - t0, 2)
    return out


# ----------------------------------------------------------------- words
def _num(x):
    return "%g" % float(x)


def _sig2(x):
    """Two significant figures: 8.2, 44, 0.21, 120."""
    if x is None:
        return "?"
    x = float(x)
    if not math.isfinite(x):
        return "many"
    if x == 0:
        return "0"
    mag = int(math.floor(math.log10(abs(x))))
    v = round(x, 1 - mag)
    if v == int(v):
        return "%d" % int(v)
    return ("%.*f" % (max(0, 1 - mag), v)).rstrip("0").rstrip(".")


def _sf_text(sf):
    return "over 100" if sf is not None and sf >= 100 else _sig2(sf)


def _end(s):
    s = s.strip()
    return s if s.endswith((".", "!", "?")) else s + "."


def line(result):
    """The agent's line (check.py prints it after "NOTE ")."""
    r = result
    head = "STRENGTH %s (%s): " % (r.get("part"), r.get("case"))
    sk = r.get("skipped") or ""
    if sk == "problems":
        return head + "not measured: fix the problems first."
    if r.get("verdict") not in ("PASS", "FAIL"):
        why = (r.get("why") or "no answer").strip().rstrip(".")
        if sk in ("time", "version") or r.get("timed_out"):
            again = " (not tried again for this same part)" if r.get("cached") else ""
            return head + "not measured this time: %s%s." % (why, again)
        return head + "%s. %s" % (CD, _end(why[:1].upper() + why[1:]))
    s = r["stress_MPa"]
    lim = "limit %s" % _sig2(r["allowable_xy"])
    if r.get("across_MPa") is None:
        lim += "; the stress across the layers was not measured"
    else:
        lim += ", and %s across the layers" % _sig2(r["allowable_z"])
        if not r.get("down_known", True):
            lim += ", layers assumed flat"
    out = ("%s%s N on %s. Stress %s MPa %s (%s). Safety factor %s, needs %s. "
           "Bends %.2f mm. %s." % (head, _num(r["force_N"]), r.get("load") or "the load faces",
                                   _sig2(s), r.get("place") or "in the part", lim,
                                   _sf_text(r["sf"]), _sig2(r["sf_required"]),
                                   r.get("deflection_mm") or 0.0, r["verdict"]))
    if r.get("decor_MPa") is not None:
        out += " At the lettering: %s MPa, safety factor %s." % (
            _sig2(r["decor_MPa"]), _sf_text(r.get("decor_sf")))
        if r.get("decor_sf") is not None and r["decor_sf"] < r["sf_required"]:
            out += " " + ADVICE
    rest = [w for w in (r.get("why") or "").split("; ") if w and w != CRACKS]
    if rest:
        out += " " + _end("; ".join(rest)[:1].upper() + "; ".join(rest)[1:])
    if r.get("hand_MPa"):
        out += " Hand formula: %s MPa." % _sig2(r["hand_MPa"])
    if r.get("flag"):
        out += " " + _end(r["flag"][:1].upper() + r["flag"][1:])
    return out


def _sf_words(sf):
    if sf is None:
        return "?"
    if sf >= 100:
        return "over 100"
    if sf >= 3:
        return "%d" % int(round(sf))
    if sf < 0.1:
        return _sig2(sf)                # 0.04, never "0"
    return "%g" % round(sf, 1)


def sentence(result):
    """The one plain sentence for the product pack (no units but N)."""
    r = result
    part = str(r.get("part") or "part").replace("_", " ")
    f = _num(r["force_N"]) if r.get("force_N") is not None else "its"
    where = r.get("load_plain") or "the chosen place"
    if r.get("verdict") == "PASS":
        out = "The %s holds %s N on %s with a safety factor of %s." % (
            part, f, where, _sf_words(r.get("sf")))
        if r.get("decor_sf") is not None and r["decor_sf"] < (r.get("sf_required") or 0):
            out += " The lettering sits where it bends most, so it is the weakest place."
        return out
    if r.get("verdict") == "FAIL":
        if (r.get("sf") or 0) >= (r.get("sf_required") or 0) and \
                r.get("decor_sf") is not None and r["decor_sf"] < 1.0:
            return "The %s may crack at its lettering under %s N." % (part, f)
        return ("The %s may break under %s N on %s: the safety factor is %s and should "
                "be %s." % (part, f, where, _sf_words(r.get("sf")),
                            _sf_words(r.get("sf_required"))))
    if r.get("force_N") is None:        # the force was not a number
        return "The strength of the %s was not measured for this version." % part
    return "The strength of the %s under %s N was not measured for this version." % (part, f)


# ----------------------------------------------------------------- check.py
def _not_measured(c, skipped, why=""):
    """A result for a declared case that was not measured (no child)."""
    r = _base(c.get("name"), c.get("part"), c.get("force_N"), c.get("direction"),
              c.get("material") or "PLA")
    r["skipped"], r["why"] = skipped, why
    return r


def _slug(name, taken):
    s = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-") or "case"
    s = s[:48].strip("-") or "case"
    out, k = s, 2
    while out in taken:
        out, k = "%s-%d" % (s, k), k + 1
    taken.add(out)
    return out


def _cache_get(cdir, key):
    p = os.path.join(cdir, key + ".json")
    try:
        if os.path.isfile(p) and not os.path.islink(p):
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
            if isinstance(d, dict) and d.get("version") == FEA_VERSION:
                os.utime(p)
                return d.get("raw")
    except (OSError, ValueError):
        pass
    return None


def _cache_put(cdir, key, raw):
    try:
        os.makedirs(cdir, exist_ok=True)
        tmp = os.path.join(cdir, ".%s.tmp" % key)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": FEA_VERSION, "raw": raw}, fh)
        os.replace(tmp, os.path.join(cdir, key + ".json"))
        rows = sorted((os.path.getmtime(os.path.join(cdir, n)), n)
                      for n in os.listdir(cdir) if n.endswith(".json"))
        for _t, n in rows[:max(0, len(rows) - CACHE_MAX)]:
            for ext in (".json", ".png"):
                try:
                    os.unlink(os.path.join(cdir, n[:-5] + ext))
                except OSError:
                    pass
    except OSError:
        pass


def _write_json(sdir, results):
    try:
        os.makedirs(sdir, exist_ok=True)
        tmp = os.path.join(sdir, ".strength.json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": FEA_VERSION, "cases": results}, fh, indent=1)
        os.replace(tmp, os.path.join(sdir, "strength.json"))
        keep = {os.path.basename(r["picture"]) for r in results if r.get("picture")}
        for n in os.listdir(sdir):
            if n.endswith(".png") and n not in keep:
                try:
                    os.unlink(os.path.join(sdir, n))
                except OSError:
                    pass
    except OSError:
        pass


def _find(doc, label):
    try:
        objs = doc.getObjectsByLabel(label)
    except Exception:                                   # noqa: BLE001
        objs = [o for o in getattr(doc, "Objects", []) if getattr(o, "Label", None) == label]
    for o in objs:
        if getattr(o, "Shape", None) is not None and not o.Shape.isNull():
            return o
    return None


def run_cases(doc, ws, studio=False, deadline=None, downs=None):
    """Measure the declared cases on `doc` (check.py's last stage). Cached
    per part shape in <ws>/.atech_strength/cache/. studio=True: the cache
    only, never a child. deadline: epoch seconds the cases must end by.
    downs: {label: normal of the side that goes down} (atech_print).
    Writes <ws>/.atech_strength/strength.json. Returns the result dicts."""
    sdir = os.path.join(ws, STRENGTH_DIR)
    cdir = os.path.join(sdir, "cache")
    boxes = decor_boxes()
    downs = downs or {}
    out, spent, taken = [], 0.0, set()
    for i, c in enumerate(cases()):
        if i >= MAX_CASES:
            out.append(_cd(_not_measured(c, ""), "only %d cases are measured" % MAX_CASES))
            continue
        try:
            one = _run_one(c, doc, sdir, cdir, studio, deadline, downs, boxes, spent, taken)
        except Exception as exc:                        # noqa: BLE001
            # one case the agent wrote wrong (a selection that is not one,
            # face names that are not numbers) must not lose the others, nor
            # leave strength.json holding an older shape's numbers
            one = (_cd(_not_measured(c, ""), "the case could not be read: %s"
                       % (str(exc).strip()[:160] or type(exc).__name__)), 0.0)
        out.append(one[0])
        spent += one[1]
    _write_json(sdir, out)
    return out


def _run_one(c, doc, sdir, cdir, studio, deadline, downs, boxes, spent, taken):
    """(result, seconds a child ran) for one declared case (run_cases)."""
    obj = _find(doc, c["part"]) if c.get("part") else None
    if obj is None:
        return _cd(_not_measured(c, ""), "no part is called %s" % c.get("part")), 0.0
    down = downs.get(c["part"])
    r, prep = _prepare(obj.Shape, c["fixed"], c["load"], c["force_N"], c.get("direction"),
                       c.get("material") or "PLA", c.get("sf") or "static", c.get("hand"),
                       down, c["name"], c["part"], boxes)
    if prep is None:
        return r, 0.0
    job, brep = prep
    key = _key(job, brep)
    slug = _slug(c["name"], taken)
    raw = _cache_get(cdir, key)
    cached = raw is not None
    ran = 0.0
    if raw is None and studio:
        return _cd(r, "not measured for this version", skipped="version"), 0.0
    if raw is None:
        budget = min(CASE_BUDGET_S, FEA_BUDGET_S - spent)
        if deadline is not None:
            budget = min(budget, deadline - time.time())
        if budget < MIN_CASE_S:
            return _cd(r, "the check had too little time left", skipped="time"), 0.0
        t0 = time.time()
        try:
            os.makedirs(cdir, exist_ok=True)
        except OSError:
            pass
        raw = _execute(job, brep, budget, picture=os.path.join(cdir, key + ".png"))
        ran = time.time() - t0
        _cache_put(cdir, key, raw)
    res = _compose(r, raw)
    res["cached"] = cached
    if cached and raw.get("timed_out"):
        res["skipped"] = "time"
    src = os.path.join(cdir, key + ".png")
    if raw.get("picture") and os.path.isfile(src):
        try:
            os.makedirs(sdir, exist_ok=True)
            shutil.copyfile(src, os.path.join(sdir, slug + ".png"))
            res["picture"] = "%s/%s.png" % (STRENGTH_DIR, slug)
        except OSError:
            pass
    return res, ran
