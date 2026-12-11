"""The assembly video of a design (R730; R1782-R1784).

Made when the person presses Assembly video on the view bar (or the Atech
menu's entry), and only then: it takes ten to fifteen minutes of every core, and a
design that is still changing does not need a new one after every build
(Julius, 2026-12-10). It shows the finished product, then the product
going together step by step in the order ./check checked - each part from
the direction it really goes in, watched from the side that shows it -
and ends on the finished product again. The Atech board and modules are
drawn from their own models, on the floor of the studio editor.

The work runs outside Studio: collect() writes the job folder (each
visible part's triangles, materials, Atech metadata) on the GUI thread,
then promo/job.py runs in the bundled Python with numpy + PIL - a master
and one worker process per spare core - and writes the movie to
~/Videos/Prompt2Product/ (~/Movies on a Mac). Nothing here changes the
document, and nothing is sent anywhere.
"""
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
JOB_SCRIPT = os.path.join(HERE, "promo", "job.py")
VIDEO_FOLDER_MAC = "~/Movies/Prompt2Product"
VIDEO_FOLDER = "~/Videos/Prompt2Product"
VIDEO_DIR_ENV = "ATECH_VIDEO_DIR"
SIZE = (1280, 720)


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("AcadAgent video: %s\n" % msg)
    except Exception:                                     # noqa: BLE001
        pass


def video_dir():
    d = os.environ.get(VIDEO_DIR_ENV) or os.path.expanduser(
        VIDEO_FOLDER_MAC if sys.platform == "darwin" else VIDEO_FOLDER)
    os.makedirs(d, exist_ok=True)
    return d


def out_base(label):
    safe = "".join(c if (c.isalnum() or c in " ._-") else "_" for c in (label or "")).strip(" .")
    stamp = time.strftime("%Y-%m-%d at %H.%M.%S")
    base = os.path.join(video_dir(), "%s assembly %s" % (safe or "Design", stamp))
    k = 2
    out = base
    while any(os.path.exists(out + ext) for ext in (".mp4", ".mov")):
        out, k = "%s (%d)" % (base, k), k + 1
    return out


def interpreter():
    """[python] with numpy and PIL for the job: the bundle's own Python
    (next to freecadcmd), else None."""
    cands = []
    try:
        import FreeCAD
        home = FreeCAD.getHomePath()
        cands += [os.path.join(home, "bin", n) for n in ("python", "python3")]
    except Exception:                                     # noqa: BLE001
        pass
    try:
        from . import sandbox
        fc = sandbox.find_freecadcmd()
        if fc:
            cands += [os.path.join(os.path.dirname(fc), n) for n in ("python", "python3")]
    except Exception:                                     # noqa: BLE001
        pass
    exe = os.path.basename(sys.executable or "")
    if exe.startswith("python"):
        cands.append(sys.executable)
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return [c]
    return None


# ---------------------------------------------------------------- collect
def _kit():
    kit = os.path.join(HERE, "agent_kit")
    if kit not in sys.path:
        sys.path.append(kit)


def _kind(o):
    if getattr(o, "AtechCableModule", None):
        return "cable"
    role = getattr(o, "AtechRole", None)
    if role:
        return "board" if role == "board" else "module"
    return "body"


def scene_objects(doc):
    """The visible, top-level parts a video shows (as the share image)."""
    from . import export_tools as et
    out = []
    for o in doc.Objects:
        if not et._visible(o) or not et._top_level(o):
            continue
        if et.PREVIOUS in (getattr(o, "Label", "") or ""):
            continue
        if et._is_mesh(o) or et._has_solid(o):
            out.append(o)
    return out


def part_record(o, doc=None):
    """parts.json entry of one object (no triangles)."""
    from . import export_tools as et
    _kit()
    import review
    kind = _kind(o)
    c, tr = et.object_colour(o)
    if c is None:
        c = {"board": review.BOARD, "module": review.MODULE,
             "cable": review.CABLE}.get(kind, review.DEFAULT)
    rec = {"label": o.Label, "kind": kind, "color": [float(x) for x in c[:3]],
           "transparency": int(tr or 0)}
    if kind == "module":
        key = getattr(o, "AtechModule", "") or ""
        rec["module"] = key
        rec["name"] = et.module_name(key) if key else et.display_name(o.Label)
        try:
            rec["ports"] = [int(p) for p in (getattr(o, "AtechPorts", None) or [])]
        except Exception:                                 # noqa: BLE001
            rec["ports"] = []
        ax = getattr(o, "AtechSlideAxis", None)
        if ax is not None:
            rec["slide_axis"] = [float(ax.x), float(ax.y), float(ax.z)]
        rec["slide_out"] = float(getattr(o, "AtechSlideOut", 0.0) or 0.0)
    elif kind == "board":
        rec["name"] = "Atech board"
    elif kind == "cable":
        doc = doc or getattr(o, "Document", None)
        mod = doc.getObject(o.AtechCableModule) if doc is not None else None
        if mod is not None:
            rec["cable_of"] = mod.Label
            key = getattr(mod, "AtechModule", "") or ""
            rec["cable_to"] = et.module_name(key) if key else mod.Label
    return rec


#: A printed part's finish, and the same for what has no model of its own.
ROUGH, METAL = 0.52, 0.0
#: How clear a see-through part is drawn at most (it still has to be seen).
CLEAREST = 0.85


def _linear(c):
    """A display (sRGB) channel 0..1 -> linear."""
    c = max(0.0, min(1.0, float(c)))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def plain_material(color, transparency=0):
    """The material of a part drawn in one colour: satin plastic, clear by
    its Transparency. `color`: display rgb."""
    return {"color": [_linear(x) for x in tuple(color)[:3]], "rough": ROUGH, "metal": METAL,
            "alpha": 1.0 - min(CLEAREST, max(0.0, float(transparency or 0)) / 100.0),
            "emissive": [0.0, 0.0, 0.0]}


def gltf_material(m):
    """A glTF material dict as the video draws it (its colours are linear
    already)."""
    pb = m.get("pbrMetallicRoughness") or {}
    base = list(pb.get("baseColorFactor") or [1.0, 1.0, 1.0, 1.0])
    alpha = float(base[3]) if len(base) > 3 and m.get("alphaMode") == "BLEND" else 1.0
    if "KHR_materials_transmission" in (m.get("extensions") or {}):
        alpha = min(alpha, 0.42)
    emis = [float(x) for x in (m.get("emissiveFactor") or [0.0, 0.0, 0.0])][:3]
    return {"color": [float(x) for x in base[:3]],
            "rough": float(pb.get("roughnessFactor", 1.0)),
            "metal": float(pb.get("metallicFactor", 1.0)),
            "alpha": max(1.0 - CLEAREST, alpha), "emissive": emis}


#: Faces that meet at less than this are one smooth surface in the video.
CREASE_DEG = 28.0


def soften(T, N, crease_deg=CREASE_DEG):
    """Normals (n, 3, 3) of the triangles T in which faces that meet
    almost tangent shade as ONE surface: every corner takes the mean
    normal of all corners at its point, unless that mean lies more than
    `crease_deg` from its own (a real edge stays an edge). A shell lofted
    from many patches is drawn faceted otherwise (MEASURED on a rounded
    body of 40 patches: each showed as a flat tile)."""
    import numpy as np
    T = np.asarray(T, np.float64)
    N = np.asarray(N, np.float64)
    if not len(T):
        return N
    P = T.reshape(-1, 3)
    n = N.reshape(-1, 3)
    span = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    q = np.round(P / (span * 2e-6)).astype(np.int64)
    _u, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel()
    mean = np.zeros((int(inv.max()) + 1, 3))
    np.add.at(mean, inv, n)
    ln = np.linalg.norm(mean, axis=1)
    mean[ln > 1e-9] /= ln[ln > 1e-9][:, None]
    m = mean[inv]
    same = np.einsum("ij,ij->i", m, n) >= math.cos(math.radians(crease_deg))
    out = np.where(same[:, None], m, n)
    return out.reshape(-1, 3, 3)


def shape_triangles(shape):
    """(T (n, 3, 3), N (n, 3, 3)) of a shape for the video: review.py's
    tessellation (smooth inside each B-rep face), with each vertex's
    normal weighted the way that suits a CAD mesh.

    review._shape_tris weights a vertex's triangles by their AREA. A
    trimmed CAD face is meshed with long thin triangles (from a letter's
    outline to the far rim), and those then outweigh the small ones next
    to the vertex: the normal leans toward the middle of the long ones.
    MEASURED on a lettered shell under a side light: streaks fanning out
    from every letter and dimple. Max's weights (sin of the corner's angle
    over the product of its two edges' lengths; exact on a sphere) let
    the SHORT edges at a vertex decide, which are the ones that lie in
    the surface there."""
    import numpy as np
    _kit()
    import review
    diag = max(shape.BoundBox.DiagonalLength, 1.0)
    tol = diag * review.LINEAR
    try:
        import MeshPart
        MeshPart.meshFromShape(Shape=shape, LinearDeflection=tol,
                               AngularDeflection=review.ANGULAR, Relative=False)
    except Exception:                                     # noqa: BLE001
        pass
    Ts, Ns = [], []
    for f in shape.Faces:
        try:
            pts, faces = f.tessellate(tol)
        except Exception:                                 # noqa: BLE001
            continue
        if not pts or not faces:
            continue
        P = np.array([(p.x, p.y, p.z) for p in pts], float)
        F = np.array(faces, int)
        T = P[F]
        vn = np.zeros_like(P)
        for j in range(3):
            e1 = T[:, (j + 1) % 3] - T[:, j]
            e2 = T[:, (j + 2) % 3] - T[:, j]
            w = np.maximum((e1 * e1).sum(1) * (e2 * e2).sum(1), 1e-18)
            np.add.at(vn, F[:, j], np.cross(e1, e2) / w[:, None])
        ln = np.linalg.norm(vn, axis=1)
        ln[ln == 0] = 1
        vn /= ln[:, None]
        Ts.append(T)
        Ns.append(vn[F])
    if not Ts:
        return None, None
    return np.concatenate(Ts), np.concatenate(Ns)


def _smooth_normals(pos, tri):
    """Per-corner normals (m, 3, 3) of an indexed mesh: each vertex's is
    the area-weighted mean of its triangles'."""
    import numpy as np
    a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
    fn = np.cross(b - a, c - a)
    vn = np.zeros_like(pos)
    for i in range(3):
        np.add.at(vn, tri[:, i], fn)
    ln = np.linalg.norm(vn, axis=1)
    flat = ln < 1e-12
    vn[~flat] /= ln[~flat][:, None]
    N = vn[tri]
    if flat.any():
        f = fn / np.maximum(np.linalg.norm(fn, axis=1), 1e-12)[:, None]
        bad = flat[tri]
        N[bad] = np.repeat(f[:, None, :], 3, axis=1)[bad]
    return N


def model_triangles(o):
    """The Atech board or module `o` from its own model, as the 3D view
    shows it (board_look: the GLB of the release studio serves, at rest):
    (T (n, 3, 3) world mm, N (n, 3, 3), M (n,) index into `materials`,
    materials), or None when it has no model here - the caller then draws
    its mesh in one colour."""
    import numpy as np
    try:
        from . import board_look
        if not board_look.enabled():
            return None
        module = board_look.module_of(o)
        path = board_look.glb_path(module) if module else None
        if not path:
            return None
        data = board_look.read_glb(path)
        if module == "motherboard_14_port":
            offset, hidden = board_look.board_offset(), board_look.BOARD_HIDDEN
        elif module in board_look.OFFSETS_MM:
            offset, hidden = board_look.OFFSETS_MM[module], ()
        else:
            return None
        offset = np.asarray(offset, float)
        A = np.array(o.Placement.Matrix.A, float).reshape(4, 4)
        R, t = A[:3, :3], A[:3, 3]
        mats, index = [], {}
        Ts, Ns, Ms = [], [], []
        src = data["materials"]
        paths = data.get("paths") or [()] * len(data["prims"])
        for (mi, pos, tri, _uv), path_ in zip(data["prims"], paths):
            m = src[mi] if 0 <= mi < len(src) else {}
            if m.get("name") in hidden or board_look.rest_hidden(path_):
                continue
            tri = board_look._clean(pos, tri)
            if not len(tri):
                continue
            if mi not in index:
                index[mi] = len(mats)
                mats.append(gltf_material(board_look.rest_material(m)))
            world = (pos + offset) @ R.T + t
            Ts.append(world[tri])
            Ns.append(_smooth_normals(world, tri))
            Ms.append(np.full(len(tri), index[mi], np.int32))
        if not Ts:
            return None
        return np.concatenate(Ts), np.concatenate(Ns), np.concatenate(Ms), mats
    except Exception as exc:                              # noqa: BLE001
        _log("model of %s: %r" % (getattr(o, "Label", "?"), exc))
        return None


def write_job(job, records, tris):
    """job/scene.npz + parts.json + materials.json from records and, for
    each, (T, N) - drawn in the record's one colour - or (T, N, M,
    materials) with a material per triangle (model_triangles)."""
    import numpy as np
    keep = [(r, t) for r, t in zip(records, tris) if t[0] is not None and len(t[0])]
    if not keep:
        raise ValueError("nothing to draw")
    starts = np.cumsum([0] + [len(t[0]) for _r, t in keep])
    materials, Ms = [], []
    for r, t in keep:
        if len(t) >= 4 and t[3]:
            Ms.append(np.asarray(t[2], np.int32) + len(materials))
            materials += list(t[3])
        else:
            Ms.append(np.full(len(t[0]), len(materials), np.int32))
            materials.append(plain_material(r.get("color") or (0.8, 0.8, 0.8),
                                            r.get("transparency")))
    np.savez(os.path.join(job, "scene.npz"),
             T=np.concatenate([np.asarray(t[0], np.float32) for _r, t in keep]),
             N=np.concatenate([np.asarray(t[1], np.float32) for _r, t in keep]),
             M=np.concatenate(Ms), starts=starts)
    with open(os.path.join(job, "parts.json"), "w", encoding="utf-8") as fh:
        json.dump([r for r, _t in keep], fh)
    with open(os.path.join(job, "materials.json"), "w", encoding="utf-8") as fh:
        json.dump(materials, fh)
    return len(keep)


def collect(doc, job):
    """Write the job's scene from the document as it stands (assembled:
    an exploded view is put back first). Returns the number of parts."""
    from . import export_tools as et
    _kit()
    import review
    try:
        et.restore_exploded(doc)
    except Exception:                                     # noqa: BLE001
        pass
    records, tris = [], []
    for o in scene_objects(doc):
        got = model_triangles(o) if getattr(o, "AtechRole", None) else None
        if got is None:
            try:
                if et._is_mesh(o):
                    got = review._mesh_tris(o.Mesh)
                else:
                    got = shape_triangles(o.Shape)
                if got[0] is not None and len(got[0]):
                    got = (got[0], soften(got[0], got[1]))
            except Exception as exc:                      # noqa: BLE001
                _log("%s: %r" % (o.Label, exc))
                continue
        records.append(part_record(o, doc))
        tris.append(got)
    return write_job(job, records, tris)


#: The report ./check leaves in the chat folder (the agent's last check of
#: the design): its "steps" are the assembly the video shows.
CHECK_REPORT = "check_report.json"


def checked_steps(ws, labels=()):
    """The steps of the assembly as ./check last wrote them in `ws`
    (check._look_pictures: the plan's order, each part's measured way in),
    or [] when there is no such report or it is of another design: fewer
    than half of its parts are among `labels`. The video job then works
    the order out itself (atech_steps)."""
    try:
        with open(os.path.join(ws, CHECK_REPORT), encoding="utf-8") as fh:
            steps = json.load(fh).get("steps") or []
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    if not isinstance(steps, list):
        return []
    out, named = [], []
    for s in steps:
        if not isinstance(s, dict) or not isinstance(s.get("moves"), list):
            continue
        moves = [{"label": str(m.get("label")), "from": m.get("from"),
                  "with": [str(x) for x in (m.get("with") or [])],
                  "blocked_mm2": m.get("blocked_mm2")}
                 for m in s["moves"] if isinstance(m, dict)]
        named += [m["label"] for m in moves]
        step = {"title": str(s.get("title") or ""), "moves": moves}
        if s.get("kind") in ("fit", "cable"):       # R1786 (atech_steps.build)
            step["kind"] = s["kind"]
            if s.get("into"):
                step["into"] = str(s["into"])
        out.append(step)
    have = set(labels)
    if have and named and sum(1 for x in named if x in have) * 2 < len(named):
        return []
    return out


def theme():
    """The 3D view's ground and text colours as the app shows them now
    (style.py), for the video's stage: {"top", "bot", "text", "panel"}
    display rgb, or None (the stage's own light ground)."""
    try:
        from . import style
        t = style.tokens()

        def rgb(h):
            h = str(h).lstrip("#")
            return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        return {"top": rgb(t["view_top"]), "bot": rgb(t["view_bot"]), "text": rgb(t["text"]),
                "panel": rgb(t.get("surface") or t["view_top"])}
    except Exception as exc:                              # noqa: BLE001
        _log("theme: %r" % (exc,))
        return None


def context(doc, ws=None, request=None, cfg=None):
    labels = [o.Label for o in scene_objects(doc)]
    return {"title": getattr(doc, "Label", "") or "", "request": request or "",
            "steps": checked_steps(ws, labels) if ws else [],
            "theme": theme(), "size": list(SIZE), "supersample": 2, "fps": 24,
            "interpreter": interpreter(), "out_base": out_base(getattr(doc, "Label", ""))}


# ---------------------------------------------------------------- job
class VideoJob(object):
    """One running video: its folder and master process. poll() reads its
    progress; cancel() stops it and its workers."""

    def __init__(self, doc, ws=None, request=None, job_root=None):
        py = interpreter()
        if not py:
            raise RuntimeError("no Python with numpy for the video job")
        self.label = getattr(doc, "Label", "") or "Design"
        self.job = tempfile.mkdtemp(prefix="atech-video-", dir=job_root)
        n = collect(doc, self.job)
        ctx = context(doc, ws, request)
        ctx["interpreter"] = py
        with open(os.path.join(self.job, "context.json"), "w", encoding="utf-8") as fh:
            json.dump(ctx, fh)
        env = _job_env()
        self.proc = subprocess.Popen(py + [JOB_SCRIPT, self.job], env=env, cwd=self.job,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
        self.t0 = time.time()
        _log("job %s: %d parts, pid %d" % (self.job, n, self.proc.pid))

    def _read(self, name):
        try:
            with open(os.path.join(self.job, name), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def poll(self):
        """(state, info): ("running", progress dict) / ("done", result) /
        ("failed", result or {})."""
        res = self._read("result.json")
        if res is not None:
            return ("done" if res.get("ok") else "failed"), res
        if self.proc.poll() is not None:
            return "failed", {"error": "the video job stopped (exit %s)" % self.proc.returncode}
        return "running", self._read("progress.json") or {"stage": "starting"}

    def cancel(self):
        from .proc_util import signal_group     # R1467: no os.killpg on Windows
        signal_group(self.proc, signal.SIGTERM)

    def cleanup(self):
        shutil.rmtree(self.job, ignore_errors=True)


def _job_env():
    env = dict(os.environ)
    for k in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    return env


def progress_text(info):
    st = (info or {}).get("stage")
    if st == "planning":
        return "working out the steps"
    if st == "drawing":
        total = info.get("total") or 0
        done = info.get("done") or 0
        return "drawing %d%%" % (100 * done // total) if total else "drawing"
    if st == "encoding":
        return "saving the movie"
    return "starting"


def reveal(path):
    """Show the file in Finder / the file manager."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except OSError as exc:
        _log("reveal: %r" % (exc,))


def open_file(path):
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError as exc:
        _log("open: %r" % (exc,))


# ---------------------------------------------------------------- chat
class Runner(object):
    """The chat panel's videos: one job per document (asking again
    replaces one still running), its progress on a card in the
    transcript, and a notice with Play / Show in Finder when it is ready.

    panel: needs _add(widget), show_notice(title, body, actions) and a
    ToolCard class passed as `card_cls`."""

    POLL_MS = 1000

    def __init__(self, panel, card_cls):
        from PySide6 import QtCore
        self.panel, self.card_cls = panel, card_cls
        self.jobs = {}                     # doc key -> (VideoJob, card)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(self.POLL_MS)
        self.timer.timeout.connect(self.poll)
        try:
            app = QtCore.QCoreApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(self.cancel_all)
        except Exception:                                 # noqa: BLE001
            pass

    def start(self, doc, ws=None, request=None, key=None):
        """Start a video of `doc`. Returns the VideoJob, or None (with a
        notice) when it cannot start."""
        key = key or getattr(doc, "Name", "") or id(doc)
        old = self.jobs.pop(key, None)
        if old is not None:
            old[0].cancel()
            old[0].cleanup()
            old[1].set_status("replaced by a newer one", "idle")
        try:
            job = VideoJob(doc, ws=ws, request=request)
        except Exception as exc:                          # noqa: BLE001
            _log("cannot start: %r" % (exc,))
            self.panel.show_notice(
                "No assembly video this time",
                "The video of %s could not be started: %s." % (
                    getattr(doc, "Label", "the design"),
                    "there is nothing to show yet" if "nothing to draw" in str(exc)
                    else "this installation has no Python with numpy for it"),
                detail=str(exc))
            return None
        card = self.card_cls("Assembly video", getattr(doc, "Label", ""), mono=False)
        card.set_status("starting", "run")
        self.panel._add(card)
        self.jobs[key] = (job, card)
        if not self.timer.isActive():
            self.timer.start()
        return job

    def poll(self):
        for key, (job, card) in list(self.jobs.items()):
            state, info = job.poll()
            if state == "running":
                txt = progress_text(info)
                try:
                    card.set_status(txt, "run")
                    n = (info or {}).get("steps")
                    title = (info or {}).get("title")
                    if title and not card.body.text():
                        card.append("%s%s" % (title, (", %d steps" % n) if n else ""))
                except RuntimeError:                      # card deleted (chat cleared)
                    pass
                continue
            self.jobs.pop(key, None)
            if state == "done":
                self._done(job, card, info)
            else:
                self._failed(job, card, info)
            job.cleanup()
        if not self.jobs:
            self.timer.stop()

    def _done(self, job, card, res):
        from .panel import FileAction         # kept with the chat (R190)
        path = res.get("path")
        try:
            card.set_status("ready", "ok")
            card.append("%s s, saved to %s" % (res.get("duration"), path))
        except RuntimeError:
            pass
        self.panel.show_notice(
            "Assembly video ready: %s" % (res.get("title") or job.label),
            "%s s: the finished product, then how it goes together, step by step. "
            "Saved in %s. Press Assembly video again after a change for a new one."
            % (res.get("duration"), os.path.dirname(path or "")),
            actions=[("Play", FileAction("open", path)),
                     ("Show in Finder" if sys.platform == "darwin" else "Show in folder",
                      FileAction("reveal", path))])

    def _failed(self, job, card, res):
        try:
            card.set_status("failed", "fail")
        except RuntimeError:
            pass
        _log("job failed: %s" % (res or {}).get("error"))
        self.panel.show_notice(
            "The assembly video could not be made",
            "Your design is fine; only the video of %s failed." % job.label,
            detail=str((res or {}).get("error") or "")[-1500:])

    def cancel_all(self):
        for job, _card in self.jobs.values():
            job.cancel()
            job.cleanup()
        self.jobs = {}
