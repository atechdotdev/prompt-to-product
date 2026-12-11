"""atech_mesh_child - the mesh boolean worker (R1530). Not for model.py.

atech_mesh runs this file in a fresh Python of the app (`python -I`), never
inside FreeCAD: if manifold3d ever crashed, only this process would die.

    <python> -I atech_mesh_child.py <dir>

<dir> holds job.json {"op", "simplify", "max_tris", "version", "names"} and,
for each name, <name>_v.npy (float32 vertices) and <name>_t.npy (uint32
triangles). The child loads manifold3d from $ATECH_P2P_EXTRAS/manifold3d,
runs the operation, simplifies the result (tolerance doubling until it has
at most max_tris triangles), writes out_v.npy / out_t.npy and prints ONE
marker line, then exits at once:

    ATECH_MESH={"ok": true, "tris": n, "volume": v, "tol": t, "seconds": s}
    ATECH_MESH={"ok": false, "why": "<plain words>"}

ATECH_MESH_TEST_KILL=1 makes it kill itself with SIGSEGV (test hook).
"""
import json
import os
import signal
import sys
import time

MARK = "ATECH_MESH="
#: How many times the tolerance may double (0.05 -> 0.1 -> 0.2).
DOUBLINGS = 2


def _say(d):
    sys.stdout.write(MARK + json.dumps(d) + "\n")
    sys.stdout.flush()
    os._exit(0)


def _ok_status(mf, m):
    try:
        return m.status() == mf.Error.NoError
    except Exception:                                  # noqa: BLE001
        return str(m.status()).endswith("NoError")


def main(folder):
    t0 = time.time()
    if os.environ.get("ATECH_MESH_TEST_KILL") == "1":
        sys.stdout.flush()
        os.kill(os.getpid(), signal.SIGSEGV)
        time.sleep(5)
    extras = os.environ.get("ATECH_P2P_EXTRAS") or ""
    sys.path.insert(0, os.path.join(extras, "manifold3d"))
    try:
        import numpy as np
        import manifold3d as mf
    except Exception as exc:                           # noqa: BLE001
        _say({"ok": False, "why": "the mesh tool is not installed (%s)"
              % type(exc).__name__})
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as fh:
        job = json.load(fh)
    op = job.get("op")
    names = list(job.get("names") or [])
    if op not in ("cut", "union", "intersect") or len(names) < 2 \
            or (op != "union" and len(names) != 2):
        _say({"ok": False, "why": "the mesh tool got a job it does not know"})
    solids = []
    for n in names:
        # Fresh, writable, C-contiguous copies: nanobind refuses (or worse,
        # misreads) anything else (MEASURED in the design step).
        v = np.array(np.load(os.path.join(folder, n + "_v.npy")),
                     dtype=np.float32, order="C", copy=True)
        t = np.array(np.load(os.path.join(folder, n + "_t.npy")),
                     dtype=np.uint32, order="C", copy=True)
        if v.ndim != 2 or v.shape[1] != 3 or t.ndim != 2 or t.shape[1] != 3 \
                or not len(t):
            _say({"ok": False, "why": "the mesh is empty"})
        mesh = mf.Mesh(vert_properties=v, tri_verts=t)
        try:
            mesh.merge()
        except Exception:                              # noqa: BLE001
            pass
        m = mf.Manifold(mesh)
        if not _ok_status(mf, m) or m.is_empty():
            _say({"ok": False, "why": "the mesh is not closed (it has holes)"})
        solids.append(m)
    if op == "cut":
        res = solids[0] - solids[1]
    elif op == "intersect":
        res = solids[0] ^ solids[1]
    else:
        res = solids[0]
        for s in solids[1:]:
            res = res + s
    if not _ok_status(mf, res):
        _say({"ok": False, "why": "the mesh tool could not combine these shapes"})
    if res.is_empty():
        _say({"ok": False, "why": {
            "cut": "nothing is left after the cut",
            "intersect": "the two shapes do not overlap",
        }.get(op, "the result is empty")})
    max_tris = int(job.get("max_tris") or 30000)
    tol = float(job.get("simplify") or 0.0)
    out = res.simplify(tol) if tol > 0 else res
    tries = 0
    while out.num_tri() > max_tris and tol > 0 and tries < DOUBLINGS:
        tol *= 2.0
        tries += 1
        out = res.simplify(tol)
    if out.num_tri() > max_tris:
        _say({"ok": False, "why": "the result has too many small details "
              "(%d triangles, at most %d)" % (out.num_tri(), max_tris)})
    mesh = out.to_mesh()
    v = np.array(mesh.vert_properties, dtype=np.float32)[:, :3]
    t = np.array(mesh.tri_verts, dtype=np.uint32)
    np.save(os.path.join(folder, "out_v.npy"), np.ascontiguousarray(v))
    np.save(os.path.join(folder, "out_t.npy"), np.ascontiguousarray(t))
    _say({"ok": True, "tris": int(len(t)), "volume": float(out.volume()),
          "tol": tol, "seconds": round(time.time() - t0, 3)})


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except SystemExit:
        raise
    except BaseException as exc:                       # noqa: BLE001
        _say({"ok": False, "why": "the mesh tool failed: %s: %s"
              % (type(exc).__name__, str(exc)[:200])})
