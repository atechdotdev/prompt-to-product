"""atech_mesh - cut and join meshes, fast, and get a normal solid back (R1530).

For a mesh the user brought in (an STL or 3MF of a hull, a figurine) that
you must change. Never Mesh.difference / union / intersection: they crash
FreeCAD on real meshes. atech_refs.solid() on a big mesh is slow, and a cut
on the sewn result can leave it invalid. atech_mesh runs the boolean on the
triangles in a separate process (manifold3d) and sews the result once.

    import atech_mesh
    ok, why = atech_mesh.available()            # (False, "...") outside the Linux app
    tool = Part.makeBox(20, 20, 200, FreeCAD.Vector(-10, -10, -100))
    s = atech_mesh.cut(("hull", "model"), tool)  # refs pair, Mesh.Mesh, STL path or Part.Shape
    s = atech_mesh.union(a, b, c)
    s = atech_mesh.intersect(a, b)
    doc.addObject("Part::Feature", "Hull").Shape = s
    atech_mesh.section_check(s, axis="z")        # {"verdict", "slices", "gaps", "why"}

Every result is one valid Part solid. Anything that goes wrong raises
MeshError with the reason in plain words (see reference/MESH.md). Results
are cached in .atech_mesh/ in the chat folder, so the same build is fast
the second time.
"""
import hashlib
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time

MESH_VERSION = 1
PROVEN = ("linux-x86_64",)
DEFAULT_SIMPLIFY_MM = 0.05
#: The result is simplified (tolerance 0.05 -> 0.1 -> 0.2) until it has at
#: most this many triangles; still more: MeshError.
MAX_TRIANGLES = 30000
#: A refs mesh with more triangles than this goes through atech_mesh, not
#: atech_refs.solid (the refs README says so).
DIRECT_MAX = 20000
BUDGET_S = 30

MARK = "ATECH_MESH="
CHILD = "atech_mesh_child.py"
CACHE_DIR = ".atech_mesh"
CACHE_MAX_FILES = 10
CACHE_MAX_BYTES = 200 * 1024 * 1024
#: Shapes are tessellated this fine (mm) before the boolean.
TESSELLATE_MM = 0.05
#: The sewn solid's volume must match the tool's within this fraction.
VOLUME_RTOL = 0.005

#: What the last call did: {"op", "cached", "tris", "tol", "seconds"}.
last = {}


class MeshError(Exception):
    """A mesh operation that could not give a valid solid. The message is
    plain words, fit to tell the user."""


# ------------------------------------------------------------ where things are
def platform_id():
    """"linux-x86_64", "macos-arm64", ... for this computer."""
    m = platform.machine().lower()
    m = {"amd64": "x86_64", "aarch64": "arm64"}.get(m, m)
    if sys.platform.startswith("linux"):
        return "linux-" + m
    if sys.platform == "darwin":
        return "macos-" + m
    return sys.platform + "-" + m


def _fc_home():
    try:
        import FreeCAD
        return FreeCAD.getHomePath()
    except Exception:                                  # noqa: BLE001
        return ""


def _has_tool(d):
    try:
        return any(n.startswith("manifold3d") and n.endswith(".so")
                   for n in os.listdir(os.path.join(d, "manifold3d")))
    except OSError:
        return False


def extras_dir():
    """The folder holding manifold3d/, first that exists: $ATECH_P2P_EXTRAS,
    the app's own <FreeCAD home>/lib/p2p-extras, a checkout's
    dist/extras/<platform>. "" when none has it."""
    cands = [(os.environ.get("ATECH_P2P_EXTRAS") or "").strip()]
    home = _fc_home()
    if home:
        cands.append(os.path.join(home, "lib", "p2p-extras"))
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.realpath(__file__))))))
    cands.append(os.path.join(repo, "dist", "extras", platform_id()))
    for c in cands:
        if c and _has_tool(c):
            return os.path.realpath(c)
    return ""


def _python():
    """The app's own Python (python3, then python), else this one."""
    home = _fc_home()
    if home:
        for n in ("python3", "python"):
            p = os.path.join(home, "bin", n)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    exe = sys.executable or ""
    if os.path.basename(exe).lower().startswith("python") and os.path.isfile(exe):
        return exe
    return ""


def _child():
    """atech_mesh_child.py next to this file, else on sys.path (a copy of
    this module in the chat folder has no child next to it)."""
    for d in [os.path.dirname(os.path.abspath(__file__))] + list(sys.path):
        p = os.path.join(d or os.curdir, CHILD)
        if os.path.isfile(p):
            return os.path.abspath(p)
    return ""


def available():
    """(True, "") when mesh booleans work here, else (False, why)."""
    if platform_id() not in PROVEN:
        return False, "only in the Linux app for now"
    if not extras_dir():
        return False, "the mesh tool is not installed in this app"
    if not _python():
        return False, "the app's Python was not found"
    if not _child():
        return False, "the mesh tool is not in this kit"
    return True, ""


# ------------------------------------------------------------ inputs
def _arrays(x, which):
    """(float32 vertices n x 3, uint32 triangles m x 3), merged and facing out."""
    import numpy as np
    if isinstance(x, tuple) and len(x) == 2 and all(isinstance(s, str) for s in x):
        import atech_refs
        try:
            x = atech_refs.mesh(x[0], x[1])
        except Exception as exc:                       # noqa: BLE001
            raise MeshError(str(exc))
    elif isinstance(x, str):
        if not os.path.isfile(x):
            raise MeshError("there is no mesh file %s" % x)
        import Mesh
        try:
            x = Mesh.Mesh(x)
        except Exception:                              # noqa: BLE001
            raise MeshError("%s is not a mesh file this app can read (use an "
                            "STL)" % os.path.basename(x))
    if hasattr(x, "Shape") and not hasattr(x, "tessellate"):
        x = x.Shape                                    # a document object
    import Part
    import Mesh
    if isinstance(x, Part.Shape):
        if x.isNull() or not x.Solids:
            raise MeshError("the %s shape is not a solid" % which)
        pts, tris = x.tessellate(TESSELLATE_MM)
    elif isinstance(x, Mesh.Mesh):
        pts, tris = x.Topology
    else:
        raise MeshError("the %s input is not a shape, a mesh, an STL file or a "
                        "refs (name, part) pair" % which)
    if not tris:
        raise MeshError("the %s shape is empty" % which)
    v = np.array([(p.x, p.y, p.z) for p in pts], dtype=np.float64)
    t = np.array(tris, dtype=np.int64).reshape(-1, 3)
    # A shape's faces are tessellated one by one: the same point comes back
    # once per face. One vertex per position, or the mesh is not closed.
    key = np.round(v, 5)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    t = inv.reshape(-1)[t]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    if not len(t):
        raise MeshError("the %s shape is empty" % which)
    a, b, c = uniq[t[:, 0]], uniq[t[:, 1]], uniq[t[:, 2]]
    if float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) < 0:
        t = t[:, ::-1]                                 # inside out: turn it
    return (np.ascontiguousarray(uniq, dtype=np.float32),
            np.ascontiguousarray(t, dtype=np.uint32))


# ------------------------------------------------------------ cache
def _cache_dir():
    """<chat folder>/.atech_mesh: the folder that holds model.py. ./check
    runs in it; Studio's in-process build runs elsewhere, but the code it
    runs is named after model.py, so the folder is found on the stack. ""
    when there is no model.py: no cache then, never a hidden folder in
    some other place (the home folder)."""
    cands = []
    try:
        cands.append(os.getcwd())
    except OSError:
        pass
    f = sys._getframe(1)
    while f is not None:
        fn = f.f_code.co_filename
        if fn and os.path.isabs(fn):
            cands.append(os.path.dirname(fn))
        f = f.f_back
    for d in cands:
        if os.path.isfile(os.path.join(d, "model.py")):
            return os.path.join(d, CACHE_DIR)
    return ""


def _key(op, arrays, simplify, max_tris):
    h = hashlib.sha256()
    h.update(json.dumps([MESH_VERSION, op, float(simplify), int(max_tris),
                         TESSELLATE_MM]).encode())
    for v, t in arrays:
        h.update(b"%d %d|" % (len(v), len(t)))
        h.update(v.tobytes())
        h.update(t.tobytes())
    return h.hexdigest()


def _cache_get(key):
    d = _cache_dir()
    if not d:
        return None
    p = os.path.join(d, key + ".brep")
    if not os.path.isfile(p):
        return None
    try:
        import Part
        s = Part.Shape()
        s.importBrep(p)
        if s.isNull() or not s.Solids or not s.isValid():
            return None
        os.utime(p, None)                              # recently used
        return s.Solids[0] if len(s.Solids) == 1 else s
    except Exception:                                  # noqa: BLE001
        return None


def _cache_put(key, shape):
    d = _cache_dir()
    if not d:
        return
    tmp = os.path.join(d, ".%s.%d.tmp" % (key, os.getpid()))
    try:
        os.makedirs(d, exist_ok=True)
        shape.exportBrep(tmp)
        os.replace(tmp, os.path.join(d, key + ".brep"))
        files = []
        for n in os.listdir(d):
            p = os.path.join(d, n)
            if n.endswith(".brep") and os.path.isfile(p):
                files.append((os.path.getmtime(p), os.path.getsize(p), p))
        files.sort()
        total = sum(f[1] for f in files)
        while files and (len(files) > CACHE_MAX_FILES or total > CACHE_MAX_BYTES):
            _, size, p = files.pop(0)
            if p.endswith(key + ".brep"):
                continue
            os.unlink(p)
            total -= size
    except Exception:                                  # noqa: BLE001
        # No cache (a full disk, a read-only folder: Part raises OCCError,
        # not OSError): the result is still correct.
        try:
            if os.path.lexists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


# ------------------------------------------------------------ the child
def _run_child(op, arrays, simplify, max_tris, budget_s):
    import numpy as np
    ok, why = available()
    if not ok:
        raise MeshError("mesh cutting is not available: %s" % why)
    d = tempfile.mkdtemp(prefix="atech-mesh-")
    try:
        names = [chr(ord("a") + i) for i in range(len(arrays))]
        for n, (v, t) in zip(names, arrays):
            np.save(os.path.join(d, n + "_v.npy"), v)
            np.save(os.path.join(d, n + "_t.npy"), t)
        with open(os.path.join(d, "job.json"), "w", encoding="utf-8") as fh:
            json.dump({"op": op, "simplify": float(simplify), "max_tris": int(max_tris),
                       "version": MESH_VERSION, "names": names}, fh)
        env = dict(os.environ)
        env.update({"ATECH_P2P_EXTRAS": extras_dir(), "HOME": d, "TMPDIR": d,
                    "OMP_NUM_THREADS": env.get("OMP_NUM_THREADS", "2")})
        proc = subprocess.Popen([_python(), "-I", _child(), d], cwd=d, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=budget_s)
        except subprocess.TimeoutExpired:
            if hasattr(os, "killpg"):
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
            else:
                proc.kill()
            proc.communicate()
            raise MeshError("the mesh tool took longer than %g s (the computer "
                            "may be busy)" % budget_s)
        res = None
        for line in out.decode("utf-8", "replace").splitlines():
            if line.startswith(MARK):
                try:
                    res = json.loads(line[len(MARK):])
                except ValueError:
                    res = None
        if res is None:
            raise MeshError("the mesh tool stopped without an answer (exit %s)"
                            % proc.returncode)
        if not res.get("ok"):
            raise MeshError(res.get("why") or "the mesh tool failed")
        v = np.load(os.path.join(d, "out_v.npy"))
        t = np.load(os.path.join(d, "out_t.npy"))
        return res, v, t
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _sew(v, t, volume):
    import FreeCAD
    import Part
    pts = [FreeCAD.Vector(float(a), float(b), float(c)) for a, b, c in v]
    facets = [(int(a), int(b), int(c)) for a, b, c in t]
    try:
        sh = Part.Shape()
        sh.makeShapeFromMesh((pts, facets), 0.01, True)
        s = Part.makeSolid(sh)
    except Exception:                                  # noqa: BLE001
        raise MeshError("the result could not be made a solid")
    if s.Volume < 0:
        s.reverse()
    if not s.isValid():
        try:
            s.fix(1e-4, 1e-4, 1e-4)
        except Exception:                              # noqa: BLE001
            pass
    if not s.isValid() or not s.Solids:
        raise MeshError("the result could not be made a valid solid")
    if volume and abs(s.Volume - volume) > VOLUME_RTOL * abs(volume):
        raise MeshError("the result lost its shape when it was made a solid "
                        "(volume %.0f mm3, expected %.0f)" % (s.Volume, volume))
    return s.Solids[0] if len(s.Solids) == 1 else s


def _op(op, inputs, simplify, budget_s, max_tris=None):
    t0 = time.time()
    max_tris = MAX_TRIANGLES if max_tris is None else max_tris
    ok, why = available()
    if not ok:
        raise MeshError("mesh cutting is not available: %s" % why)
    which = ("first", "second", "third", "fourth", "fifth")
    arrays = [_arrays(x, which[i] if i < len(which) else "next")
              for i, x in enumerate(inputs)]
    key = _key(op, arrays, simplify, max_tris)
    hit = _cache_get(key)
    if hit is not None:
        last.clear()
        last.update({"op": op, "cached": True, "tris": None, "tol": None,
                     "seconds": round(time.time() - t0, 3)})
        return hit
    res, v, t = _run_child(op, arrays, simplify, max_tris, budget_s)
    s = _sew(v, t, res.get("volume"))
    _cache_put(key, s)
    last.clear()
    last.update({"op": op, "cached": False, "tris": res.get("tris"),
                 "tol": res.get("tol"), "seconds": round(time.time() - t0, 3)})
    return s


# ------------------------------------------------------------ the API
def cut(base, tool, simplify=DEFAULT_SIMPLIFY_MM, budget_s=BUDGET_S):
    """base minus tool, as one valid Part solid."""
    return _op("cut", [base, tool], simplify, budget_s)


def union(*shapes, simplify=DEFAULT_SIMPLIFY_MM, budget_s=BUDGET_S):
    """All shapes joined, as one valid Part solid."""
    if len(shapes) < 2:
        raise MeshError("union needs at least two shapes")
    return _op("union", list(shapes), simplify, budget_s)


def intersect(a, b, simplify=DEFAULT_SIMPLIFY_MM, budget_s=BUDGET_S):
    """What a and b share, as one valid Part solid."""
    return _op("intersect", [a, b], simplify, budget_s)


def section_check(shape, axis="z", step=2.0):
    """Slice a solid every `step` mm along `axis` and say whether it holds
    together: {"verdict": PASS | FAIL | CANNOT DETERMINE, "slices": [{"at",
    "area_mm2", "loops"}], "gaps": [at, ...], "why"}. A gap is a slice with
    nothing in it: the part falls apart there (a cut went all the way
    through)."""
    import FreeCAD
    import Part
    if hasattr(shape, "Shape") and not hasattr(shape, "slice"):
        shape = shape.Shape
    if axis not in ("x", "y", "z"):
        raise MeshError("axis must be x, y or z")
    if not isinstance(shape, Part.Shape) or shape.isNull() or not shape.Solids:
        return {"verdict": "CANNOT DETERMINE", "slices": [], "gaps": [],
                "why": "it is not a solid, so it cannot be sliced"}
    i = "xyz".index(axis)
    bb = shape.BoundBox
    lo = (bb.XMin, bb.YMin, bb.ZMin)[i]
    hi = (bb.XMax, bb.YMax, bb.ZMax)[i]
    step = max(float(step), (hi - lo) / 400.0, 1e-3)
    n = FreeCAD.Vector(*[1.0 if k == i else 0.0 for k in range(3)])
    slices, gaps = [], []
    at = lo + step / 2.0
    while at < hi:
        try:
            wires = shape.slice(n, at)
        except Exception:                              # noqa: BLE001
            wires = []
        closed = [w for w in wires if w.isClosed()]
        area = 0.0
        if closed:
            try:
                area = Part.makeFace(closed, "Part::FaceMakerBullseye").Area
            except Exception:                          # noqa: BLE001
                try:
                    area = sum(Part.Face(w).Area for w in closed)
                except Exception:                      # noqa: BLE001
                    area = 0.0
        slices.append({"at": round(at, 3), "area_mm2": round(area, 2),
                       "loops": len(closed)})
        if area <= 1e-6:
            gaps.append(round(at, 3))
        at += step
    if not slices:
        return {"verdict": "CANNOT DETERMINE", "slices": [], "gaps": [],
                "why": "it is too thin along %s to slice" % axis}
    if gaps:
        return {"verdict": "FAIL", "slices": slices, "gaps": gaps,
                "why": "it falls apart: there is nothing at %s = %s mm"
                       % (axis, ", ".join("%g" % g for g in gaps[:5]))}
    return {"verdict": "PASS", "slices": slices, "gaps": [],
            "why": "every slice along %s has material in it" % axis}
