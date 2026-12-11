"""R1530 under freecadcmd: is manifold3d safe to run in this app?

Run by test_extras_r1530.py (MeshUnderFreeCAD). The isolation protocol of
the design step, as a test. Every stage runs in its own process, so a
crash is a failed stage here, never a dead test:

  A  the app's Python, isolated (-I): import, a cube minus a cylinder at
     the exact polygon volume, arrays in and out, an open mesh reported
     NotManifold with an empty result
  B  the same probe under freecadcmd
  C  under freecadcmd, manifold3d imported before and after FreeCAD, Mesh
     and Part: a generated 60,000 triangle hull stand-in cut by a box and a
     cylinder; the volume removed equals the intersection; back in FreeCAD
     the result is a closed mesh with no non-manifold edges
  D  200 seeded random booleans (boxes, cylinders, spheres, random
     placement; cut, union and intersect each): no crash, every status
     NoError, |A| - |A - B| = |A n B| and |A u B| = |A| + |B| - |A n B|
     within 1e-6 relative. The seed is printed.

Without the unpacked manifold3d it prints FC_MESH_SKIP <why>. Otherwise one
PASS / FAIL line per stage and FC_MESH_OK, or FC_MESH_FAIL <n>. STAGE_D_SEED
and STAGE_D_N change stage D; FC_MESH_STAGES (default ABCD) picks stages.
Sabotage hooks of stage D (test_extras_r1530 runs both and wants a FAIL):
STAGE_D_SABOTAGE=kill (the stress process kills itself half way) and
STAGE_D_SABOTAGE=volume (one volume is off by 1 %).
"""
import json
import os
import subprocess
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)

import FreeCAD  # noqa: E402,F401

import atech_mesh as am  # noqa: E402

FAIL = []


def check(name, ok, detail=""):
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail), flush=True)
    if not ok:
        FAIL.append(name)


PROBE = r'''
import os, sys, math
sys.path.insert(0, os.path.join(os.environ["ATECH_P2P_EXTRAS"], "manifold3d"))
import json
import numpy as np
import manifold3d as mf
out = {}
cube = mf.Manifold.cube([20.0, 20.0, 20.0], True)
cyl = mf.Manifold.cylinder(30.0, 5.0, 5.0, 256, True)
r = cube - cyl
exp = 20 ** 3 - 25 * 20 * 256 * math.sin(2 * math.pi / 256) / 2
out["volume"] = r.volume()
out["expected"] = exp
out["status"] = str(r.status())
m = r.to_mesh()
P = np.array(m.vert_properties, dtype=np.float32, order="C", copy=True)
F = np.array(m.tri_verts, dtype=np.uint32, order="C", copy=True)
back = mf.Manifold(mf.Mesh(vert_properties=P, tri_verts=F))
out["roundtrip"] = back.volume()
a = mf.Manifold.cube([10, 10, 10]).to_mesh()
Pa = np.array(a.vert_properties, np.float32, copy=True)
Fa = np.array(a.tri_verts, np.uint32, copy=True)
soup = mf.Manifold(mf.Mesh(vert_properties=Pa, tri_verts=np.array(Fa[1:], copy=True)))
out["open_status"] = str(soup.status())
out["open_empty"] = soup.is_empty()
print("\nMF_PROBE=" + json.dumps(out), flush=True)
os._exit(0)
'''

STAGE_C = r'''
import os, sys, math, json
order = os.environ.get("MF_ORDER", "late")
sys.path.insert(0, os.path.join(os.environ["ATECH_P2P_EXTRAS"], "manifold3d"))
import numpy as np
if order == "early":
    import manifold3d as mf
import FreeCAD, Mesh, Part
if order == "late":
    import manifold3d as mf
exec(open(os.environ["MF_STAND_IN"]).read())
hull_m = stand_in()
P = np.array([[p.x, p.y, p.z] for p in hull_m.Points], dtype=np.float32)
F = np.array(hull_m.Topology[1], dtype=np.uint32)
hull = mf.Manifold(mf.Mesh(vert_properties=P, tri_verts=F))
cutter = Part.makeBox(60, 40, 40, FreeCAD.Vector(-30, -20, 10)).fuse(
    Part.makeCylinder(15, 140, FreeCAD.Vector(40, -70, 0), FreeCAD.Vector(0, 1, 0)))
pts, tris = cutter.tessellate(0.05)
cv = np.array([[v.x, v.y, v.z] for v in pts], np.float64)
key, inv = np.unique(np.round(cv, 5), axis=0, return_inverse=True)
ct = inv.reshape(-1)[np.array(tris, np.int64)]
cm = mf.Manifold(mf.Mesh(vert_properties=np.array(key, np.float32), tri_verts=np.array(ct, np.uint32)))
res = hull - cm
inter = hull ^ cm
out = res.to_mesh()
mm = Mesh.Mesh([[tuple(map(float, out.vert_properties[i][:3])) for i in tri] for tri in out.tri_verts])
# A new line first: Mesh prints its progress without one.
print("\nMF_C=" + json.dumps({
    "order": order, "facets": hull_m.CountFacets, "hull_status": str(hull.status()),
    "cutter_status": str(cm.status()), "status": str(res.status()),
    "hull_volume": hull.volume(), "volume": res.volume(), "inter": inter.volume(),
    "tris": len(out.tri_verts), "solid": mm.isSolid(), "nonmanifold": mm.hasNonManifolds()}),
    flush=True)
os._exit(0)
'''


def marker(text, name):
    for line in reversed(text.splitlines()):
        if line.startswith(name + "="):
            try:
                return json.loads(line[len(name) + 1:])
            except ValueError:
                return None
    return None


def run(argv, env, timeout=300):
    try:
        p = subprocess.run(argv, env=env, capture_output=True, encoding="utf-8",
                           errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return None, "timed out"


def probe_ok(d):
    return (d is not None and d["status"].endswith("NoError")
            and abs(d["volume"] - d["expected"]) < 1e-6 * d["expected"]
            and abs(d["roundtrip"] - d["volume"]) < 1e-3 * d["volume"]
            and d["open_status"].endswith("NotManifold") and d["open_empty"])


def main():
    extras = am.extras_dir()
    if not extras or am.platform_id() not in am.PROVEN:
        print("FC_MESH_SKIP %s" % (am.available()[1] or "no extras"), flush=True)
        return
    py = am._python()
    fc = os.path.join(FreeCAD.getHomePath(), "bin", "freecadcmd")
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="atech-mesh-iso-"))
    try:
        env = {"PATH": "/usr/bin:/bin", "HOME": tmp, "TMPDIR": tmp, "LANG": "C.UTF-8",
               "QT_QPA_PLATFORM": "offscreen", "ATECH_P2P_EXTRAS": extras}
        files = {}
        for name, text in (("mf_probe.py", PROBE), ("mf_stage_c.py", STAGE_C)):
            files[name] = os.path.join(tmp, name)
            with open(files[name], "w", encoding="utf-8") as fh:
                fh.write(text)
        stand_in = os.path.join(tmp, "stand_in.py")
        with open(os.path.join(HERE, "fc_mesh_r1530.py"), encoding="utf-8") as fh:
            src = fh.read()
        start = src.index("STAND_IN = r'''") + len("STAND_IN = r'''")
        with open(stand_in, "w", encoding="utf-8") as fh:
            fh.write(src[start:src.index("'''", start)])

        stages = os.environ.get("FC_MESH_STAGES", "ABCD").upper()
        if "A" in stages:
            rc, out = run([py, "-I", files["mf_probe.py"]], env)
            d = marker(out, "MF_PROBE")
            check("stage A (python -I)", rc == 0 and probe_ok(d),
                  json.dumps(d) if d else out[-800:])
        if "B" in stages:
            rc, out = run([fc, files["mf_probe.py"]], dict(env))
            d = marker(out, "MF_PROBE")
            check("stage B (freecadcmd)", probe_ok(d), json.dumps(d) if d else out[-800:])

        for order in (("early", "late") if "C" in stages else ()):
            rc, out = run([fc, files["mf_stage_c.py"]],
                          dict(env, MF_ORDER=order, MF_STAND_IN=stand_in), timeout=600)
            d = marker(out, "MF_C")
            ok = (d is not None and d["facets"] > 59000 and d["status"].endswith("NoError")
                  and d["hull_status"].endswith("NoError") and d["inter"] > 1000
                  and abs(d["hull_volume"] - d["volume"] - d["inter"]) < 1e-6 * d["hull_volume"]
                  and d["solid"] and not d["nonmanifold"])
            check("stage C (%s import, 60k stand-in)" % order, ok,
                  json.dumps(d) if d else out[-800:])

        if "D" not in stages:
            return
        stress = os.path.join(tmp, "mf_stress.py")
        with open(stress, "w", encoding="utf-8") as fh:
            fh.write(STRESS)
        seed = int(os.environ.get("STAGE_D_SEED", "1530"))
        n = int(os.environ.get("STAGE_D_N", "200"))
        rc, out = run([py, "-I", stress], dict(env, STRESS_SEED=str(seed), STRESS_N=str(n),
                      STRESS_SABOTAGE=os.environ.get("STAGE_D_SABOTAGE", "")))
        d = marker(out, "MF_STRESS")
        check("stage D (%d random booleans, seed %d)" % (n, seed),
              rc == 0 and d is not None and d["cases"] == n and d["nbad"] == 0,
              json.dumps(d) if d else "rc %s %s" % (rc, out[-800:]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


STRESS = r'''
import os, sys, json, random, time
sys.path.insert(0, os.path.join(os.environ["ATECH_P2P_EXTRAS"], "manifold3d"))
import manifold3d as mf
seed = int(os.environ["STRESS_SEED"]); n = int(os.environ["STRESS_N"])
sabotage = os.environ.get("STRESS_SABOTAGE", "")
rnd = random.Random(seed)


def shape():
    k = rnd.choice(("box", "cyl", "sphere"))
    if k == "box":
        m = mf.Manifold.cube([rnd.uniform(1, 30), rnd.uniform(1, 30), rnd.uniform(1, 30)],
                             rnd.random() < .5)
    elif k == "cyl":
        r = rnd.uniform(.5, 12)
        m = mf.Manifold.cylinder(rnd.uniform(1, 40), r, r * rnd.choice((1, 1, .5, 0)),
                                 rnd.choice((0, 16, 64, 256)), True)
    else:
        m = mf.Manifold.sphere(rnd.uniform(1, 15), rnd.choice((0, 24, 96)))
    m = m.rotate([rnd.uniform(0, 360) for _ in range(3)])
    return k, m.translate([rnd.uniform(-10, 10) for _ in range(3)])


worst, bad, t0 = 0.0, [], time.time()
for i in range(n):
    ka, a = shape()
    kb, b = shape()
    d, x, u = a - b, a ^ b, a + b
    for nm, r in (("cut", d), ("intersect", x), ("union", u)):
        if r.status() != mf.Error.NoError:
            bad.append([i, nm, str(r.status())])
    va = a.volume() * (1.01 if sabotage == "volume" and i == n // 2 else 1.0)
    if sabotage == "kill" and i == n // 2:
        import signal
        os.kill(os.getpid(), signal.SIGSEGV)
    e1 = abs(va - d.volume() - x.volume()) / max(va, 1e-9)
    e2 = abs(u.volume() - (va + b.volume() - x.volume())) / max(u.volume(), 1e-9)
    worst = max(worst, e1, e2)
    if e1 > 1e-6 or e2 > 1e-6:
        bad.append([i, ka, kb, e1, e2])
print("MF_STRESS=" + json.dumps({"seed": seed, "cases": n, "ops": 3 * n, "nbad": len(bad),
                                 "bad": bad[:5], "worst_rel": worst,
                                 "seconds": round(time.time() - t0, 2)}), flush=True)
os._exit(0)
'''

main()
print("FC_MESH_FAIL %d" % len(FAIL) if FAIL else "FC_MESH_OK", flush=True)
sys.stdout.flush()
os._exit(0)
