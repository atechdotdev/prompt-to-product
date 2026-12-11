"""atech_fea_child - one strength case, inside its own freecadcmd (R1500).

atech_fea.check() starts this file as `freecadcmd atech_fea_child.py` with
FEA_JOB=<folder>/job.json in the environment (freecadcmd opens its
arguments as files, so every path goes by the environment). It meshes the
part with gmsh, solves it with CalculiX (FreeCAD's Fem tools), reads the
stresses once and prints ONE line

    ATECH_FEA=<json>

then flushes and leaves with os._exit(0) (freecadcmd can crash on the way
out after Fem; the buffer is lost without the flush). The parent trusts
only that line: no line means "stopped without an answer".

Never imported by check.py or model.py. Every file it writes is in the
job's folder (the parent's temporary folder, removed afterwards).
"""
import json
import math
import os
import sys
import time

MARK = "ATECH_FEA="
CD = "CANNOT DETERMINE"


def say(d):
    sys.stdout.write("\n" + MARK + json.dumps(d) + "\n")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


def _cd(why, **extra):
    d = {"verdict": CD, "why": why}
    d.update(extra)
    say(d)


def _tool(env_name, name):
    """The tool's path: the job's variable, else PATH (freecadcmd puts its
    own bin folder first). None when missing or not executable."""
    import shutil
    p = os.environ.get(env_name) or shutil.which(name)
    if not p or not os.path.isfile(p) or not os.access(p, os.X_OK):
        return None
    return p


def _first_line(text, want=("error",)):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    for ln in lines:
        if any(w in ln.lower() for w in want):
            return ln[:200]
    return lines[0][:200] if lines else "no message"


def _last_line(text):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    for ln in reversed(lines):
        if "error" in ln.lower() or "jacobian" in ln.lower():
            return ln[:200]
    return lines[-1][:200] if lines else "no result"


def _mesh(doc, mesh, h, d, n):
    """Mesh at h mm in d/mesh<n>. Returns (nodes, error text or "")."""
    from femmesh.gmshtools import GmshTools
    mesh.CharacteristicLengthMax = "%g mm" % h
    doc.recompute()
    wd = os.path.join(d, "mesh%d" % n)
    os.makedirs(wd, exist_ok=True)
    gm = GmshTools(mesh)
    if hasattr(gm, "load_properties"):
        gm.load_properties()
    gm.update_mesh_data()
    gm.get_tmp_file_paths(wd, True)
    gm.get_gmsh_command()
    gm.write_gmsh_input_files()
    err = gm.run_gmsh_with_geo() or ""
    try:
        gm.read_and_set_new_mesh()
    except Exception as exc:                            # noqa: BLE001
        return 0, err or str(exc)
    try:
        nodes = int(mesh.FemMesh.NodeCount)
    except Exception:                                   # noqa: BLE001
        nodes = 0
    return nodes, err


def _solve(an, solver, d):
    """Run CalculiX. Returns (result object or None, prerequisite message,
    ccx error text)."""
    from femtools import ccxtools
    for o in list(an.Group):
        if o.isDerivedFrom("Fem::FemResultObject"):
            an.Document.removeObject(o.Name)
    fea = ccxtools.FemToolsCcx(an, solver)
    fea.update_objects()
    fea.setup_working_dir(d)
    fea.setup_ccx()
    pre = fea.check_prerequisites()
    if pre:
        return None, str(pre), ""
    fea.write_inp_file()
    fea.ccx_run()
    fea.load_results()
    res = [x for x in an.Group if x.isDerivedFrom("Fem::FemResultObject")]
    if not res or not list(res[0].vonMises):
        return None, "", (fea.ccx_stderr or "") + "\n" + (fea.ccx_stdout or "")
    return res[0], "", ""


def _picture(job, sh, allp, vm, top, limit, path):
    """The part coloured blue (low) to red (high) by the stress of the
    nearest mesh point, one 3/4 view, a scale with "low", "high" and
    "limit". No units: this picture is for the person."""
    import numpy as np
    from scipy.spatial import cKDTree
    from PIL import Image, ImageDraw
    import review
    W, H = 800, 600
    pts, tris = sh.tessellate(0.1)
    if not tris:
        return False
    P = np.array([(p.x, p.y, p.z) for p in pts], float)
    F = np.array(tris, int)
    vals = np.clip(np.asarray(vm, float) / max(top, 1e-9), 0.0, 1.0)
    lo, hi = P.min(0), P.max(0)
    ctr, diag = (lo + hi) / 2, float(np.linalg.norm(hi - lo)) or 1.0
    cam = review.camera((-0.62, -1.0, 0.62), (0, 0, 1), ctr, diag, persp=False)
    x, y, dep = review.project(cam, P)
    plot_w = W - 170
    s = 0.86 * min(plot_w / max(x.max() - x.min(), 1e-6), H / max(y.max() - y.min(), 1e-6))
    cx, cy = (x.max() + x.min()) / 2, (y.max() + y.min()) / 2
    sx = (x - cx) * s + plot_w / 2
    sy = H / 2 - (y - cy) * s
    xy = np.stack([sx, sy], 1)[F]
    tid, bc, _zb = review.rasterize(xy, dep[F], W, H)
    T = P[F]
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    ln[ln == 0] = 1
    nrm /= ln[:, None]
    nrm[(nrm @ cam["v"]) < 0] *= -1
    light = np.array([-0.45, -0.65, 0.85])
    light /= np.linalg.norm(light)
    shade = 0.55 + 0.45 * np.clip(np.abs(nrm @ light), 0, 1)

    def ramp(t):
        """blue (0) - cyan - green - yellow - red (1)"""
        t = np.clip(t, 0, 1)
        stops = np.array([[0.15, 0.30, 0.85], [0.10, 0.75, 0.90], [0.25, 0.80, 0.30],
                          [0.98, 0.85, 0.15], [0.90, 0.15, 0.10]])
        k = t * (len(stops) - 1)
        i = np.minimum(k.astype(int), len(stops) - 2)
        f = (k - i)[..., None]
        return stops[i] * (1 - f) + stops[i + 1] * f
    img = np.ones((H, W, 3))
    hit = tid >= 0
    t_ = tid[hit]
    # each pixel's own point on the part, coloured from its 4 nearest mesh
    # points (weighted by 1 / distance: no blotches of one point's colour)
    Pw = (bc[hit][:, :, None] * T[t_]).sum(1)
    dd, ii = cKDTree(allp).query(Pw, k=min(4, len(allp)))
    dd, ii = dd.reshape(len(Pw), -1), ii.reshape(len(Pw), -1)
    w = 1.0 / np.maximum(dd, 1e-6)
    v = (vals[ii] * w).sum(1) / w.sum(1)
    img[hit] = ramp(v) * shade[t_][:, None]
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    dr = ImageDraw.Draw(im)
    try:
        font = review._font(16)
    except Exception:                                   # noqa: BLE001
        font = None
    bx, by0, by1 = W - 110, 90, H - 90
    for yy in range(by0, by1 + 1):
        c = ramp(np.array([(by1 - yy) / float(by1 - by0)]))[0]
        dr.line([(bx, yy), (bx + 26, yy)], fill=tuple(int(255 * q) for q in c))
    dr.rectangle([bx, by0, bx + 26, by1], outline=(60, 60, 60))
    dr.text((bx - 4, by0 - 28), "high", fill=(30, 30, 30), font=font)
    dr.text((bx - 4, by1 + 8), "low", fill=(30, 30, 30), font=font)
    if limit and top:
        f = limit / top
        yy = by1 - f * (by1 - by0) if f <= 1.0 else by0 - 50
        dr.line([(bx - 8, yy), (bx + 34, yy)], fill=(0, 0, 0), width=3)
        dr.text((bx + 38, yy - 9), "limit" if f <= 1.0 else "limit is", fill=(0, 0, 0),
                font=font)
        if f > 1.0:
            dr.text((bx + 38, yy + 9), "far above", fill=(0, 0, 0), font=font)
    im.save(path)
    return True


def main():
    t0 = time.time()
    job = json.load(open(os.environ["FEA_JOB"], encoding="utf-8"))
    d = os.path.dirname(os.path.abspath(os.environ["FEA_JOB"]))
    ccx = _tool("ATECH_FEA_CCX", "ccx")
    if ccx is None:
        _cd("the strength tools are missing (ccx)")
    gmsh = _tool("ATECH_FEA_GMSH", "gmsh")
    if gmsh is None:
        _cd("the strength tools are missing (gmsh)")
    import FreeCAD
    p = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fem/Ccx")
    p.SetBool("UseStandardCcxLocation", False)
    p.SetString("ccxBinaryPath", ccx)
    p.SetInt("AnalysisNumCPUs", int(job.get("threads", 2)))
    g = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fem/Gmsh")
    g.SetBool("UseStandardGmshLocation", False)
    g.SetString("gmshBinaryPath", gmsh)
    # MEASURED (R1500): gmsh on every core gave a different mesh on each run
    # of the same part (2537-2627 points, the stress +-2 %); one thread is
    # the same mesh every time, and these parts mesh in about a second
    g.SetInt("NumOfThreads", 1)
    if os.environ.get("ATECH_FEA_TEST_RAISE") == "1":
        raise RuntimeError("ATECH_FEA_TEST_RAISE (a test): the child stops here")
    try:
        import Part
        import ObjectsFem
    except Exception as exc:                            # noqa: BLE001
        _cd("the strength tools are not in this FreeCAD (%s)" % type(exc).__name__)

    sh = Part.Shape()
    sh.importBrep(job["brep"])
    if len(sh.Solids) == 1 and sh.ShapeType != "Solid":
        sh = sh.Solids[0]
    nf = len(sh.Faces)
    fixed = [int(i) for i in job["fixed"] if 1 <= int(i) <= nf]
    load = [int(i) for i in job["load"] if 1 <= int(i) <= nf]
    if len(fixed) != len(job["fixed"]) or len(load) != len(job["load"]):
        _cd("the selected faces are not on this part")
    doc = FreeCAD.newDocument("AtechFea")
    part = doc.addObject("Part::Feature", "Part")
    part.Shape = sh
    dv = FreeCAD.Vector(*job["dir"])
    o = sh.Faces[load[0] - 1].CenterOfMass
    ln = doc.addObject("Part::Feature", "Direction")
    ln.Shape = Part.makeLine(o, o + dv)
    doc.recompute()
    an = ObjectsFem.makeAnalysis(doc, "Analysis")
    solver = ObjectsFem.makeSolverCalculiXCcxTools(doc, "Solver")
    solver.AnalysisType = "static"
    solver.WorkingDir = d
    an.addObject(solver)
    mat = ObjectsFem.makeMaterialSolid(doc, "Material")
    m = dict(mat.Material)
    m["Name"] = str(job.get("material", "plastic"))
    m["YoungsModulus"] = "%g MPa" % float(job["E_MPa"])
    m["PoissonRatio"] = str(float(job["nu"]))
    m["Density"] = "1240 kg/m^3"
    mat.Material = m
    an.addObject(mat)
    fx = ObjectsFem.makeConstraintFixed(doc, "Hold")
    fx.References = [(part, ["Face%d" % i for i in fixed])]
    an.addObject(fx)
    fo = ObjectsFem.makeConstraintForce(doc, "Load")
    fo.References = [(part, ["Face%d" % i for i in load])]
    fo.Force = "%g N" % float(job["force_N"])
    fo.Direction = (ln, ["Edge1"])
    fo.Reversed = False
    an.addObject(fo)
    mesh = ObjectsFem.makeMeshGmsh(doc, "Mesh")
    mesh.Shape = part
    mesh.ElementOrder = "2nd"
    if hasattr(mesh, "MeshSizeFromCurvature"):
        mesh.MeshSizeFromCurvature = int(job.get("curvature", 0))
    an.addObject(mesh)
    doc.recompute()

    # mesh: coarser while there are too many points, at most 3 tries
    h = float(job["h"])
    max_nodes = int(job.get("max_nodes", 60000))
    coarsen = float(job.get("coarsen", 1.4))
    tries = int(job.get("coarsen_tries", 3))
    coarsened = 0
    n_mesh = 0
    while True:
        nodes, err = _mesh(doc, mesh, h, d, n_mesh)
        n_mesh += 1
        if not nodes:
            _cd("the part could not be divided for the strength check: %s"
                % _first_line(err), h_mm=round(h, 3), coarsened=coarsened)
        if nodes <= max_nodes:
            break
        if coarsened >= tries:
            _cd("the part has too many small details to measure in time "
                "(%d points at %.2g mm)" % (nodes, h), nodes=nodes, h_mm=round(h, 3),
                coarsened=coarsened)
        h *= coarsen
        coarsened += 1

    r, pre, ccx_err = _solve(an, solver, d)
    if pre:
        _cd("the strength check could not start: %s" % _first_line(pre, ("",)),
            nodes=nodes, h_mm=round(h, 3))
    retried = False
    if r is None:
        # MEASURED (design step): one run in five failed in ccx with a
        # "nonpositive jacobian"; a slightly finer mesh fixed it
        retried = True
        h *= float(job.get("retry_fine", 0.9))
        # MEASURED (R1500, a 1.6 mm clip arm with 0.5 mm rounds): the second
        # order points bent onto small rounds make "nonpositive jacobian" at
        # h and at h * 0.9; straight-sided elements solve it (stress within
        # 1 % of the optimised mesh's)
        if hasattr(mesh, "SecondOrderLinear"):
            mesh.SecondOrderLinear = True
        nodes, err = _mesh(doc, mesh, h, d, n_mesh)
        if nodes:
            r, pre, ccx_err = _solve(an, solver, d)
        if r is None:
            _cd("the strength solver failed: %s" % _last_line(ccx_err or err),
                nodes=nodes, h_mm=round(h, 3))

    import numpy as np
    from scipy.spatial import cKDTree
    # every result list ONCE: each property read builds a new list (MEASURED:
    # 14 s lost at 42k nodes reading r.vonMises[i] in a loop)
    vm = np.asarray(list(r.vonMises), float)
    nn = list(r.NodeNumbers)
    disp = np.asarray([(v.x, v.y, v.z) for v in list(r.DisplacementVectors)], float)
    S = {k: np.asarray(list(getattr(r, "NodeStress" + k, []) or []), float)
         for k in ("XX", "YY", "ZZ", "XY", "XZ", "YZ")}
    fm = mesh.FemMesh
    allnodes = fm.Nodes
    allp = np.array([tuple(allnodes[k]) for k in nn], float)

    def node_pts(faces):
        ids = set()
        for fi in faces:
            ids.update(fm.getNodesByFace(sh.Faces[fi - 1]))
        return np.array([tuple(allnodes[k]) for k in ids], float).reshape(-1, 3)

    def dist_to(pts):
        if not len(pts):
            return np.full(len(allp), np.inf)
        return cKDTree(pts).query(allp)[0]
    d_fixed = dist_to(node_pts(fixed))
    d_load = dist_to(node_pts(load))
    d_held = np.minimum(d_fixed, d_load)
    decor_faces = []
    for b in job.get("decor") or []:
        try:
            x0, y0, z0, x1, y1, z1 = [float(q) for q in b]
        except (TypeError, ValueError):
            continue
        g_ = 0.3
        for i, f in enumerate(sh.Faces):
            fb = f.BoundBox
            if (fb.XMin >= x0 - g_ and fb.XMax <= x1 + g_ and fb.YMin >= y0 - g_
                    and fb.YMax <= y1 + g_ and fb.ZMin >= z0 - g_ and fb.ZMax <= z1 + g_):
                if i + 1 not in decor_faces:
                    decor_faces.append(i + 1)
    d_decor = dist_to(node_pts(decor_faces)) if decor_faces else np.full(len(allp), np.inf)
    band = float(job.get("band_mm", 2.0))
    gap = float(job.get("decor_gap_mm", 1.0))
    body = (d_held > band) & (d_decor > gap)
    fallback = not body.any()
    if fallback:
        body = np.ones(len(allp), bool)
    dec = (d_held > band) & (d_decor <= gap)
    i_b = int(np.argmax(np.where(body, vm, -1.0)))
    stress = float(vm[i_b])
    at = allp[i_b]
    if d_fixed[i_b] <= 5.0:
        place = "near the hold"
    elif d_load[i_b] <= 5.0:
        place = "near the load"
    else:
        place = "at %d, %d, %d mm" % tuple(int(round(q)) for q in at)
    decor_mpa = float(vm[dec].max()) if dec.any() else None
    across = 0.0
    if all(len(S[k]) == len(vm) for k in S):
        n = np.asarray(job.get("down") or (0, 0, -1), float)
        n = n / (np.linalg.norm(n) or 1.0)
        sn = (S["XX"] * n[0] ** 2 + S["YY"] * n[1] ** 2 + S["ZZ"] * n[2] ** 2
              + 2 * (S["XY"] * n[0] * n[1] + S["XZ"] * n[0] * n[2] + S["YZ"] * n[1] * n[2]))
        across = max(0.0, float(sn[body].max()))
        across_ok = True
    else:
        across_ok = False
    u = np.asarray(job["dir"], float)
    u = u / (np.linalg.norm(u) or 1.0)
    bend = float(np.abs(disp @ u).max()) if len(disp) else 0.0
    out = {"ok": True, "nodes": int(nodes), "h_mm": round(h, 3), "coarsened": coarsened,
           "retried": retried, "stress_MPa": round(stress, 3),
           "stress_at": [round(float(q), 1) for q in at], "place": place,
           "decor_MPa": round(decor_mpa, 3) if decor_mpa is not None else None,
           "decor_faces": len(decor_faces),
           "peak_hold_MPa": round(float(vm.max()), 3),
           "across_MPa": round(across, 3) if across_ok else None,
           "deflection_mm": round(bend, 4), "band_fallback": fallback,
           "solve_seconds": round(time.time() - t0, 2), "picture": False}
    pic = job.get("picture")
    if pic:
        try:
            top = max(stress, decor_mpa or 0.0)
            limit = float(job.get("limit_MPa") or 0) or None
            if limit and limit <= 1.5 * top:
                top = max(top, 1.1 * limit)
            # the points at the hold and the load carry the linear model's
            # spikes (not read, see the band): drawn no hotter than the body
            vis = np.where(d_held > band, vm, np.minimum(vm, stress))
            out["picture"] = bool(_picture(job, sh, allp, vis, top, limit, pic))
        except Exception as exc:                        # noqa: BLE001
            out["picture_error"] = "%s: %s" % (type(exc).__name__, str(exc)[:200])
    out["seconds"] = round(time.time() - t0, 2)
    say(out)


if __name__ in ("__main__", "atech_fea_child") and os.environ.get("FEA_JOB"):
    # freecadcmd IMPORTS its .py argument (module name = the file's stem)
    try:
        main()
    except SystemExit:
        raise
    except BaseException as _exc:                       # noqa: BLE001
        if os.environ.get("ATECH_FEA_TEST_RAISE") == "1":
            raise                                       # the test hook: no marker
        import traceback
        sys.stderr.write(traceback.format_exc()[-3000:])
        say({"verdict": CD, "why": "the strength check stopped without an answer (%s: %s)"
             % (type(_exc).__name__, str(_exc).strip().splitlines()[0][:160]
                if str(_exc).strip() else "")})
