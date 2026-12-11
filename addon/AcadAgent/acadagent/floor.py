"""floor - the studio editor's floor under the design in the 3D view (R1784).

Julius, 2026-12-10: "the floor should look like the floor in the studio
editor (appropriately sized for the product at hand, show this both in
the assembly video and in the editor here if possible)". A design in the
3D view floated in an empty gradient: nothing said which way is down or
how large it is. atech.dev's editor stands a board on a round mat of
dots; this draws the same mat under the design, from the same numbers as
the assembly video's stage (promo/stage.py: grid(), the dots' size,
colour and fade), so the two pictures agree.

DISPLAY ONLY, as board_look: one scene-graph node per 3D view, added to
the view's own scene graph and found again by its name. Nothing is
written to the document, nothing can be picked or selected, and the mat
is left out of every bounding box (FreeCAD's own SoSkipBoundingGroup
where this build has it), so Fit all, the navigation cube and the turn
centre still see the design alone.

    mat(doc)        the mat for a document: its middle, its height (the
                    lowest point of what is shown), cell, radius, dot size
    spots(m)        the dots: (x, y, radius, strength 0..1)
    refresh(doc)    draw or redraw it in every 3D view of the document
    install()       keep it up to date as the design changes

Setting: BaseApp/Preferences/Mod/AcadAgent/Floor (default on).
"""
import math

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/AcadAgent"
SETTING = "Floor"
TAG = "atech_floor"
#: Corners of a dot (a flat disc).
SEGMENTS = 12
#: The mat lies this far under the lowest point, so a part that stands on
#: the floor covers the dots under it instead of flickering with them.
BELOW_MM = 0.05
#: How long after the last change the mat is drawn again.
SETTLE_MS = 350
#: How often a document without a 3D view yet is looked at again.
RETRIES = 6


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[floor] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def enabled():
    try:
        import FreeCAD
        return FreeCAD.ParamGet(PARAM_PATH).GetBool(SETTING, True)
    except Exception:                                  # noqa: BLE001
        return True


def _stage():
    from .promo import stage
    return stage


def bounds(doc):
    """(lo, hi) - two (x, y, z) - of what the document shows: its visible
    top-level solids and meshes (what the share image and the assembly
    video show), or None for an empty design."""
    try:
        from . import promo_video
        objs = promo_video.scene_objects(doc)
    except Exception as exc:                           # noqa: BLE001
        _log("bounds: %r" % (exc,))
        return None
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for o in objs:
        try:
            bb = o.Mesh.BoundBox if o.TypeId == "Mesh::Feature" else o.Shape.BoundBox
            if not bb.isValid():
                continue
            lo = [min(a, b) for a, b in zip(lo, (bb.XMin, bb.YMin, bb.ZMin))]
            hi = [max(a, b) for a, b in zip(hi, (bb.XMax, bb.YMax, bb.ZMax))]
        except Exception:                              # noqa: BLE001
            continue
    return (tuple(lo), tuple(hi)) if lo[0] <= hi[0] else None


def mat(doc):
    """The mat under a document's design: {"cx", "cy" (its middle), "z"
    (the floor), "cell", "half", "dot" (promo/stage.grid: the studio
    editor's sizes for a product this large)}, or None when there is
    nothing to stand on it."""
    b = bounds(doc)
    if b is None:
        return None
    lo, hi = b
    g = dict(_stage().grid([hi[i] - lo[i] for i in range(3)]))
    g.update(cx=(lo[0] + hi[0]) / 2.0, cy=(lo[1] + hi[1]) / 2.0, z=lo[2])
    return g


def spots(m):
    """The dots of mat `m`: [(x, y, radius, strength)] in the document's
    millimetres - one on every grid point inside the mat's circle, smaller
    and fainter toward the rim and gone before it (viewer.js _sizeGrid)."""
    st = _stage()
    cell, half, dot = m["cell"], m["half"], m["dot"]
    n = int(round(half / cell))
    out = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            t = math.hypot(i, j) * cell / half
            fade = max(0.0, 1.0 - t) ** st.DOT_FADE
            if fade <= 0.02:
                continue
            out.append((m["cx"] + i * cell, m["cy"] + j * cell,
                        dot * (1.0 - 0.5 * t), fade * st.DOT_OPACITY))
    return out


def signature(m):
    """What a drawn mat was drawn from (redrawn only when this changes)."""
    return None if m is None else tuple(round(float(m[k]), 2) for k in
                                        ("cx", "cy", "z", "cell", "half", "dot"))


# ------------------------------------------------------------------ scene
def _group(coin):
    """A group whose children no bounding box counts: FreeCAD's own
    SoSkipBoundingGroup, else a plain separator (the mat then widens Fit
    all on a FreeCAD without that node; viewport.fit_view leaves it out
    itself, see hidden())."""
    try:
        t = coin.SoType.fromName("SoSkipBoundingGroup")
        if not t.isBad() and t.canCreateInstance():
            node = coin.cast(t.createInstance(), "SoGroup")
            # its "mode" is INCLUDE_BBOX until told otherwise (MEASURED:
            # without this the scene's box was the mat's, 446 mm wide)
            if node is not None and node.getField("mode").set("EXCLUDE_BBOX"):
                return node, True
    except Exception as exc:                           # noqa: BLE001
        _log("no SoSkipBoundingGroup: %r" % (exc,))
    return coin.SoSeparator(), False


def build(m):
    """A new scene node drawing mat `m` (never shared between views)."""
    from pivy import coin
    st = _stage()
    root = coin.SoSeparator()
    root.setName(TAG)
    grp, _skips = _group(coin)
    root.addChild(grp)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    grp.addChild(pick)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR          # a flat colour, never shaded
    grp.addChild(light)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE   # seen from under too
    grp.addChild(hints)
    dots = spots(m)
    z = m["z"] - BELOW_MM
    ring = [(math.cos(2 * math.pi * k / SEGMENTS), math.sin(2 * math.pi * k / SEGMENTS))
            for k in range(SEGMENTS)]
    pts, idx, cols, clear = [], [], [], []
    for x, y, r, a in dots:
        base = len(pts)
        pts += [(x + r * c, y + r * s, z) for c, s in ring]
        idx += list(range(base, base + SEGMENTS)) + [-1]
        cols.append(st.DOT_COLOR)
        clear.append(1.0 - a)
    material = coin.SoMaterial()
    material.diffuseColor.setValues(0, len(cols), cols)
    material.transparency.setValues(0, len(clear), clear)
    grp.addChild(material)
    bind = coin.SoMaterialBinding()
    bind.value = coin.SoMaterialBinding.PER_FACE
    grp.addChild(bind)
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(pts), pts)
    grp.addChild(coords)
    faces = coin.SoIndexedFaceSet()
    faces.coordIndex.setValues(0, len(idx), idx)
    grp.addChild(faces)
    return root


def _views(doc):
    import FreeCADGui
    gd = FreeCADGui.getDocument(doc.Name)
    if gd is None:
        return []
    return list(gd.mdiViewsOfType("Gui::View3DInventor"))


def _ours(root):
    for i in range(root.getNumChildren()):
        if str(root.getChild(i).getName()) == TAG:
            return i
    return -1


_DRAWN = {}          # document name -> signature of the mat its views show


def clear(doc):
    """Take the mat out of every 3D view of `doc`."""
    _DRAWN.pop(getattr(doc, "Name", None), None)
    try:
        for v in _views(doc):
            root = v.getSceneGraph()
            i = _ours(root)
            while i >= 0:
                root.removeChild(i)
                i = _ours(root)
    except Exception as exc:                           # noqa: BLE001
        _log("clear: %r" % (exc,))


def refresh(doc=None, force=False):
    """Draw the mat under `doc` (default: the active document) in each of
    its 3D views, or take it away when the setting is off or the design
    is empty. Redraws only when the mat changed. Returns the mat or None."""
    try:
        import FreeCAD
        doc = doc or FreeCAD.ActiveDocument
        if doc is None:
            return None
        m = mat(doc) if enabled() else None
        sig = signature(m)
        views = _views(doc)
        have = all(_ours(v.getSceneGraph()) >= 0 for v in views) if views else False
        if m is None:
            clear(doc)
            return None
        if not force and have and _DRAWN.get(doc.Name) == sig:
            return m
        for v in views:
            root = v.getSceneGraph()
            i = _ours(root)
            while i >= 0:
                root.removeChild(i)
                i = _ours(root)
            root.addChild(build(m))
        _DRAWN[doc.Name] = sig
        return m
    except Exception as exc:                           # noqa: BLE001
        _log("refresh: %r" % (exc,))
        return None


class hidden(object):
    """`with floor.hidden(view):` - the mat is out of `view`'s scene graph
    for the block (a bounding box of the scene measured by hand must not
    count it on a FreeCAD without SoSkipBoundingGroup)."""

    def __init__(self, view):
        self.view, self.node = view, None

    def __enter__(self):
        try:
            root = self.view.getSceneGraph()
            i = _ours(root)
            if i >= 0:
                self.node = root.getChild(i)
                self.node.ref()
                root.removeChild(i)
        except Exception:                              # noqa: BLE001
            self.node = None
        return self

    def __exit__(self, *_exc):
        if self.node is not None:
            try:
                self.view.getSceneGraph().addChild(self.node)
                self.node.unref()
            except Exception:                          # noqa: BLE001
                pass
        return False


# ------------------------------------------------------------------ observer
class _Observer(object):
    """Redraw the mat when the design changes size or place. The work is
    queued to the event loop and waits until the changes have settled:
    never inside FreeCAD's own calls, once for a whole build."""

    WATCH = ("Shape", "Mesh", "Placement", "Visibility")

    def __init__(self):
        self._pending = set()

    def _queue(self, doc):
        try:
            from PySide6 import QtCore
        except ImportError:
            return
        name = getattr(doc, "Name", None)
        if not name or name in self._pending:
            return
        self._pending.add(name)

        def run():
            try:
                from PySide6 import QtWidgets
                if QtWidgets.QApplication.activeModalWidget() is not None:
                    QtCore.QTimer.singleShot(SETTLE_MS, run)   # as board_look
                    return
            except Exception:                          # noqa: BLE001
                pass
            self._pending.discard(name)
            try:
                import FreeCAD
                d = FreeCAD.listDocuments().get(name)
                if d is None:
                    return
                m = refresh(d)
                # a document that is just opening has no 3D view yet: come
                # back for it a few times (MEASURED: the view of a restored
                # document appears after its objects are in)
                if m is not None and not _views(d) and tries[0] < RETRIES:
                    tries[0] += 1
                    self._pending.add(name)
                    QtCore.QTimer.singleShot(3 * SETTLE_MS, run)
            except Exception as exc:                   # noqa: BLE001
                _log("queued refresh: %r" % (exc,))
        tries = [0]
        QtCore.QTimer.singleShot(SETTLE_MS, run)

    def slotCreatedObject(self, obj):                  # noqa: N802
        self._queue(obj.Document)

    def slotDeletedObject(self, obj):                  # noqa: N802
        self._queue(obj.Document)

    def slotChangedObject(self, obj, prop):            # noqa: N802
        if prop in self.WATCH:
            self._queue(obj.Document)

    def slotFinishRestoreDocument(self, doc):          # noqa: N802
        self._queue(doc)

    def slotActivateDocument(self, doc):               # noqa: N802
        self._queue(doc)

    def slotDeletedDocument(self, doc):                # noqa: N802
        _DRAWN.pop(getattr(doc, "Name", None), None)


_OBS = []


def install():
    """Start drawing the floor under every design (idempotent)."""
    if _OBS:
        return
    import FreeCAD
    obs = _Observer()
    FreeCAD.addDocumentObserver(obs)
    _OBS.append(obs)
    for d in FreeCAD.listDocuments().values():
        obs._queue(d)


def uninstall():
    import FreeCAD
    while _OBS:
        try:
            FreeCAD.removeDocumentObserver(_OBS.pop())
        except Exception:                              # noqa: BLE001
            pass
    for d in FreeCAD.listDocuments().values():
        clear(d)
