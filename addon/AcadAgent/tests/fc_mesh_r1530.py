"""R1530 under freecadcmd: atech_mesh cuts and joins and gives valid solids.

Run by test_extras_r1530.py (MeshUnderFreeCAD). Needs the unpacked
manifold3d (branding/fetch_extras.py) found through $ATECH_P2P_EXTRAS, the
app's usr/lib/p2p-extras or dist/extras/<platform>; without it the script
prints FC_MESH_SKIP <why>. Otherwise one line per check (PASS / FAIL) and
then FC_MESH_OK, or FC_MESH_FAIL <n>.

  cut       box minus cylinder: one valid solid, volume within 0.5 % of
            Part's own cut; the same cut again is a cache hit
  cache     only beside model.py (none in a folder without it); a
            read-only cache folder still gives the result
  union     two overlapping boxes; intersect of the same two
  section   a dumbbell has no gap; two boxes apart have one (sabotage)
  errors    an open mesh: MeshError "not closed"; a budget too small:
            MeshError "took longer"; a sewn volume off by 10 %: MeshError
  missing   no extras and no bundle: available() False, cut MeshError
  killed    ATECH_MESH_TEST_KILL=1: MeshError "the mesh tool stopped", and
            this process goes on working
  copy      a copy of atech_mesh.py in a temp folder still finds its child
  sandbox   (bwrap only) ./check of a workspace whose model.py cuts a slot
            through a 60,000 triangle mesh: OBJECT ... valid=True solids=1,
            wall time recorded (< 120 s), the second ./check a cache hit
"""
import glob
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
sys.path.insert(0, KIT)
sys.path.insert(0, ADDON)

import FreeCAD as App  # noqa: E402
import Mesh  # noqa: E402
import Part  # noqa: E402

import atech_mesh as am  # noqa: E402

V = App.Vector
FAIL = []


def check(name, ok, detail=""):
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail), flush=True)
    if not ok:
        FAIL.append(name)


def raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except am.MeshError as exc:
        return str(exc)
    return None


#: model.py of the sandbox check: the generator is inline (the sandbox
#: hides the checkout under the home folder).
STAND_IN = r'''
import math
import FreeCAD
import Mesh


def stand_in(nlat=123, nlon=246, a=100.0, b=45.0, c=35.0):
    """A closed hull-like mesh: an ellipsoid with bumps, 60,024 triangles."""
    P = []
    for i in range(1, nlat):
        th = math.pi * i / nlat
        for j in range(nlon):
            ph = 2 * math.pi * j / nlon
            r = 1 + 0.04 * math.sin(7 * th) * math.sin(9 * ph)
            P.append(FreeCAD.Vector(a * r * math.sin(th) * math.cos(ph),
                                    b * r * math.sin(th) * math.sin(ph),
                                    c * r * math.cos(th)))
    top, bot = len(P), len(P) + 1
    P += [FreeCAD.Vector(0, 0, c), FreeCAD.Vector(0, 0, -c)]
    F = []
    for i in range(nlat - 2):
        for j in range(nlon):
            p, q = i * nlon + j, i * nlon + (j + 1) % nlon
            F += [(p, p + nlon, q), (q, p + nlon, q + nlon)]
    last = (nlat - 2) * nlon
    for j in range(nlon):
        F.append((top, j, (j + 1) % nlon))
        F.append((bot, last + (j + 1) % nlon, last + j))
    m = Mesh.Mesh()
    m.addFacets([[P[t[0]], P[t[1]], P[t[2]]] for t in F])
    return m
'''

MODEL = STAND_IN + r'''
import json
import time
import Part
import atech_mesh

t0 = time.time()
hull = stand_in()
slot = Part.makeBox(20, 20, 200, FreeCAD.Vector(-10, -10, -100))
s = atech_mesh.cut(hull, slot, budget_s=110)
doc.addObject("Part::Feature", "Hull").Shape = s
with open("mesh_log.jsonl", "a") as fh:
    fh.write(json.dumps(dict(atech_mesh.last, facets=hull.CountFacets,
                             closed=hull.isSolid(), total=round(time.time() - t0, 2))) + "\n")
'''


def cache_places(work, box, cyl):
    """The cache lives only beside model.py, and a cache that cannot be
    written never fails the build (review of R1530: Part raised OCCError
    "Writing of BREP failed" out of cut on a read-only .atech_mesh)."""
    here = os.getcwd()
    away = os.path.join(work, "no-model")          # like Studio's own folder
    os.makedirs(away)
    os.chdir(away)
    try:
        am.cut(box, Part.makeCylinder(4, 40, V(0, 0, -20)))
        am.cut(box, Part.makeCylinder(4, 40, V(0, 0, -20)))
        check("no model.py: no cache", am.last.get("cached") is False
              and not os.path.exists(os.path.join(away, ".atech_mesh")), str(am.last))
    finally:
        os.chdir(here)
    ro = os.path.join(work, "read-only")
    os.makedirs(os.path.join(ro, ".atech_mesh"))
    open(os.path.join(ro, "model.py"), "w").close()
    os.chmod(os.path.join(ro, ".atech_mesh"), 0o555)
    os.chdir(ro)
    try:
        why, s = None, None
        try:
            s = am.cut(box, Part.makeCylinder(3, 40, V(0, 0, -20)))
        except Exception as exc:                   # noqa: BLE001
            why = "%s: %s" % (type(exc).__name__, exc)
        check("read-only cache: still a result", why is None and s is not None and s.isValid()
              and os.listdir(os.path.join(ro, ".atech_mesh")) == [], repr(why))
    finally:
        os.chmod(os.path.join(ro, ".atech_mesh"), 0o755)
        os.chdir(here)


def api_checks(work):
    box = Part.makeBox(20, 20, 20, V(-10, -10, -10))
    cyl = Part.makeCylinder(5, 40, V(0, 0, -20))
    t = time.time()
    s = am.cut(box, cyl)
    exact = box.cut(cyl).Volume
    rel = abs(s.Volume - exact) / exact
    check("cut", s.isValid() and len(s.Solids) == 1 and rel < 0.005 and not am.last["cached"],
          "valid=%s solids=%d volume %.2f vs %.2f (%.3f %%) %.2f s" % (
              s.isValid(), len(s.Solids), s.Volume, exact, 100 * rel, time.time() - t))
    am.cut(box, cyl)
    check("cut cache hit", am.last.get("cached") is True and glob.glob(
        os.path.join(work, ".atech_mesh", "*.brep")), str(am.last))
    cache_places(work, box, cyl)
    b2 =Part.makeBox(20, 20, 20, V(0, 0, 0))
    u = am.union(box, b2)
    ue = box.fuse(b2).Volume
    check("union", u.isValid() and len(u.Solids) == 1 and abs(u.Volume - ue) / ue < 0.005,
          "volume %.2f vs %.2f" % (u.Volume, ue))
    x = am.intersect(box, b2)
    check("intersect", x.isValid() and abs(x.Volume - 1000.0) / 1000.0 < 0.005,
          "volume %.2f vs 1000" % x.Volume)
    m = Mesh.createBox(10, 10, 10)
    mb = m.BoundBox
    small = Part.makeBox(5, 5, 5, V(mb.XMax - 1, mb.YMax - 1, mb.ZMax - 1))
    me = Part.makeBox(10, 10, 10, V(mb.XMin, mb.YMin, mb.ZMin)).fuse(small).Volume
    mu = am.union(m, small)
    check("mesh input", mu.isValid() and abs(mu.Volume - me) / me < 0.005,
          "volume %.2f vs %.2f" % (mu.Volume, me))

    # section_check: a dumbbell holds together, two boxes apart do not.
    bell = Part.makeSphere(10, V(0, 0, 0)).fuse(Part.makeCylinder(3, 40, V(0, 0, 0))) \
        .fuse(Part.makeSphere(10, V(0, 0, 40))).removeSplitter()
    r = am.section_check(bell, axis="z", step=2.0)
    check("section dumbbell", r["verdict"] == "PASS" and not r["gaps"] and len(r["slices"]) > 20,
          "%s %d slices" % (r["verdict"], len(r["slices"])))
    apart = Part.makeCompound([Part.makeBox(10, 10, 10), Part.makeBox(10, 10, 10, V(0, 0, 20))])
    r = am.section_check(apart, axis="z", step=2.0)
    check("section gap (sabotage)", r["verdict"] == "FAIL" and r["gaps"]
          and all(10 < g < 20 for g in r["gaps"]), "%s gaps %s" % (r["verdict"], r["gaps"]))
    r = am.section_check(Part.makeBox(10, 10, 10).Faces[0])
    check("section not a solid", r["verdict"] == "CANNOT DETERMINE", r["why"])

    # Errors in plain words.
    om = Mesh.createBox(10, 10, 10)
    om.removeFacets([0])
    why = raises(am.cut, om, Part.makeBox(2, 2, 2))
    check("open mesh", why is not None and "not closed" in why, repr(why))
    why = raises(am.cut, box, Part.makeSphere(4), budget_s=0.001)
    check("budget", why is not None and "took longer" in why, repr(why))
    pts, tris = Part.makeBox(10, 10, 10).tessellate(0.1)
    import numpy as np
    vv = np.array([(p.x, p.y, p.z) for p in pts])
    why = None
    try:
        am._sew(vv, np.array(tris), 1100.0)
    except am.MeshError as exc:
        why = str(exc)
    check("sewn volume off (sabotage)", why is not None and "lost its shape" in why, repr(why))
    why = raises(am.cut, "/nonexistent/x.stl", box)
    check("missing file", why is not None and "no mesh file" in why, repr(why))
    with open(os.path.join(work, "notes.txt"), "w") as fh:
        fh.write("not a mesh\n")
    why = raises(am.cut, os.path.join(work, "notes.txt"), box)
    check("not a mesh file", why is not None and "not a mesh file" in why, repr(why))
    why = raises(am.union, box)
    check("union of one", why is not None, repr(why))

    # The child dies: MeshError, and this process lives on.
    os.environ["ATECH_MESH_TEST_KILL"] = "1"
    try:
        why = raises(am.cut, box, Part.makeSphere(6))
    finally:
        del os.environ["ATECH_MESH_TEST_KILL"]
    check("killed child", why is not None and "the mesh tool stopped" in why, repr(why))
    s = am.cut(box, Part.makeSphere(6))
    check("alive after", s.isValid(), "volume %.1f" % s.Volume)


def load_copy(folder):
    shutil.copy(os.path.join(KIT, "atech_mesh.py"), folder)
    spec = importlib.util.spec_from_file_location("atech_mesh_copy",
                                                  os.path.join(folder, "atech_mesh.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def missing_and_copy(work):
    # A copy outside the kit: its child is found through sys.path (KIT is
    # on it, as in the sandbox where check.py runs from the kit folder).
    d = tempfile.mkdtemp(prefix="atech-mesh-copy-", dir=work)
    cp = load_copy(d)
    check("copy finds its child", cp._child() == os.path.join(KIT, "atech_mesh_child.py")
          and not os.path.exists(os.path.join(d, "atech_mesh_child.py")), cp._child())
    s = cp.cut(Part.makeBox(10, 10, 10), Part.makeBox(4, 4, 20, V(3, 3, -5)))
    check("copy cuts", s.isValid() and abs(s.Volume - 840) < 1, "volume %.1f" % s.Volume)
    # No extras anywhere: env to nowhere, no bundle (the FreeCAD home is a
    # temp folder), and the copy's checkout path is the temp folder.
    old = os.environ.get("ATECH_P2P_EXTRAS")
    os.environ["ATECH_P2P_EXTRAS"] = "/nonexistent"
    cp._fc_home = lambda: d
    try:
        ok, why = cp.available()
        check("missing: available() False", ok is False and why, repr(why))
        why = None
        try:
            cp.cut(Part.makeBox(10, 10, 10), Part.makeBox(4, 4, 20))
        except cp.MeshError as exc:
            why = str(exc)
        check("missing: cut raises MeshError", why is not None and "not available" in why,
              repr(why))
    finally:
        if old is None:
            del os.environ["ATECH_P2P_EXTRAS"]
        else:
            os.environ["ATECH_P2P_EXTRAS"] = old
    # A platform not proven: available() False with the plain reason.
    cp.platform_id = lambda: "macos-arm64"
    ok, why = cp.available()
    check("macOS: not available", ok is False and why == "only in the Linux app for now", why)


def sandbox_check(work):
    from acadagent import sandbox
    mode = sandbox.isolation()
    if mode != "bwrap":
        print("SKIP sandbox (isolation is %s, not bwrap)" % mode, flush=True)
        return
    # The extras reach the child inside the FreeCAD tree (the app: the tree
    # is bound read-only) or through sandbox._extras_dir (a dev folder).
    print("SANDBOX extras %s" % (sandbox._extras_dir() or "inside the FreeCAD tree"),
          flush=True)
    ws = os.path.realpath(tempfile.mkdtemp(prefix="atech-mesh-ws-", dir=work))
    with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
        fh.write(MODEL)
    chk = os.path.join(ws, "check")
    with open(chk, "w", encoding="utf-8") as fh:
        fh.write(sandbox.wrapper_script(ws, timeout=300))
    os.chmod(chk, 0o755)
    walls = []
    for run in (1, 2):
        open(os.path.join(ws, "mesh_log.jsonl"), "w").close()
        t = time.time()
        p = subprocess.run([chk], cwd=ws, capture_output=True, encoding="utf-8",
                           errors="replace", timeout=900)
        walls.append(time.time() - t)
        out = p.stdout + p.stderr
        # R1705: ./check prints a digest; every line is in check_report.txt
        try:
            with open(os.path.join(ws, "check_report.txt"), encoding="utf-8") as fh:
                out += "\n" + fh.read()
        except OSError:
            pass
        obj = [ln for ln in out.splitlines() if ln.startswith("OBJECT Hull:")]
        try:
            with open(os.path.join(ws, "mesh_log.jsonl"), encoding="utf-8") as fh:
                log = [json.loads(ln) for ln in fh if ln.strip()]
        except (OSError, ValueError):
            log = []
        print("SANDBOX run %d wall_s=%.1f load=%s log=%s" % (
            run, walls[-1], "%.1f" % os.getloadavg()[0], log), flush=True)
        check("sandbox run %d object" % run,
              len(obj) == 1 and "valid=True solids=1" in obj[0], obj[0] if obj else out[-2000:])
        if run == 1:
            check("sandbox run 1 used the mesh tool",
                  bool(log) and log[0].get("cached") is False and log[0].get("facets", 0) > 59000
                  and log[0].get("closed") is True, str(log[:1]))
            check("sandbox run 1 wall time < 120 s", walls[-1] < 120, "%.1f s" % walls[-1])
        else:
            check("sandbox run 2 cache hit", bool(log) and all(e.get("cached") for e in log),
                  str(log))
    print("FC_MESH_SANDBOX_WALL first=%.1f second=%.1f" % tuple(walls), flush=True)


def main():
    ok, why = am.available()
    if not ok:
        print("FC_MESH_SKIP %s" % why, flush=True)
        return
    print("EXTRAS %s PYTHON %s" % (am.extras_dir(), am._python()), flush=True)
    work = os.path.realpath(tempfile.mkdtemp(prefix="atech-mesh-test-"))
    old = os.getcwd()
    os.chdir(work)
    open(os.path.join(work, "model.py"), "w").close()   # a chat folder: the cache goes here
    try:
        for step in (api_checks, missing_and_copy):
            try:
                step(work)
            except Exception:                          # noqa: BLE001
                traceback.print_exc()
                check(step.__name__, False, "raised")
        if os.environ.get("FC_MESH_SANDBOX", "1") == "1":
            try:
                sandbox_check(work)
            except Exception:                          # noqa: BLE001
                traceback.print_exc()
                check("sandbox", False, "raised")
    finally:
        os.chdir(old)
        shutil.rmtree(work, ignore_errors=True)
    print("FC_MESH_FAIL %d" % len(FAIL) if FAIL else "FC_MESH_OK", flush=True)


main()
sys.stdout.flush()
os._exit(0)
