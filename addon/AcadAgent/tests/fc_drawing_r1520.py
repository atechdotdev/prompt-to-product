"""R1520 drawing sheets, under freecadcmd (no window). Prints FC_DRAWING_OK
when every check passed, "FC_DRAWING FAIL <what>" for each one that did
not and FC_DRAWING_FAILED <n> at the end.

    ATECH_ARTIFACTS=<repo>/models QT_QPA_PLATFORM=offscreen \\
        freecadcmd addon/AcadAgent/tests/fc_drawing_r1520.py

Checks (SPEC-gustav c.6): the shipped bracket example gives one sheet with
Front, Top and Right at scale 1, two hole rows (4 x 4.5 along z, 2 x 4.5
along x) and the overall sizes of its bounding box; sabotages: one more
3 mm hole is a new row, a plain box says "No holes", budget 0 writes
nothing; a box with 60 holes has its hidden lines left out and says so;
progress once per part; the pack writers share one deadline, a writer
out of time removes an earlier pack's sheet, and the pack numbers the
parts in the order write_pack draws them (sorted paths); above 12
parts the rest are skipped; a bought screw gets no sheet; a big example
with a short budget starts no part after it; a dimpled vase made by
atech_look.skin_pattern (97 s of projection, measured) is stopped at the
budget in write_sheets and in the pack and the small box next to it is
still drawn, and without a freecadcmd the cost limit skips it before any
projection, and no child folder is left; the Make it window's extras()
has the drawings and its note says which part is drawn; Share has a
drawings/ folder in its list and zip; p2p_make's pack has drawings that
parse. Sabotages measured once by hand: HIDDEN_CAP = 99999 fails the 60
holes check, a deadline restarted per writer fails the one-deadline check.
"""
import os
import shutil
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
sys.path.insert(0, ADDON)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FAILS = []
NS = "{http://www.w3.org/2000/svg}"


def check(ok, what):
    print("FC_DRAWING %s %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def parse(path):
    return ET.parse(path).getroot()


def texts(root, cls=None):
    return [(t.text or "") for t in root.iter(NS + "text")
            if cls is None or t.get("class") == cls]


def hole_rows_svg(root):
    return sorted((g.get("data-d"), g.get("data-axis"), g.get("data-count"),
                   g.get("data-through")) for g in root.iter(NS + "g")
                  if g.get("class") == "hole-row")


def view(root, name):
    for g in root.iter(NS + "g"):
        if g.get("class") == "view" and g.get("data-view") == name:
            return g
    return None


def dimpled_vase(App, Part, V):
    """A hollow vase with dimples cut by the look kit (atech_look)."""
    kit = os.path.join(ADDON, "acadagent", "agent_kit")
    if kit not in sys.path:
        sys.path.insert(0, kit)
    import atech_look
    prof = [(22, 0), (27, 20), (30, 45), (27, 70), (21, 90), (20, 100)]
    sp = Part.BSplineCurve()
    sp.interpolate([V(r, 0, z) for r, z in prof])
    w = Part.Wire([Part.makeLine(V(0, 0, 0), V(22, 0, 0)), sp.toShape(),
                   Part.makeLine(V(20, 0, 100), V(0, 0, 100)),
                   Part.makeLine(V(0, 0, 100), V(0, 0, 0))])
    vase = Part.Face(w).revolve(V(0, 0, 0), V(0, 0, 1), 360).cut(
        Part.makeCylinder(17, 110, V(0, 0, 2.5)))
    return atech_look.skin_pattern(vase, "dimples", zone="band", pitch=12)


def dimpled_checks(App, Part, V, drawing, tmp):
    """A dimpled part next to a small box: the sheets stop at the budget.
    The children's folders go to a private temp folder, checked empty."""
    priv = os.path.join(tmp, "own-temp")
    os.makedirs(priv)
    keep_tmp = tempfile.tempdir
    tempfile.tempdir = priv
    try:
        _dimpled_checks(App, Part, V, drawing, tmp)
    finally:
        tempfile.tempdir = keep_tmp
    check(os.listdir(priv) == [], "no child folder is left behind: %r" % os.listdir(priv))


def _dimpled_checks(App, Part, V, drawing, tmp):
    t = time.monotonic()
    shape = dimpled_vase(App, Part, V)
    n, free = drawing.cost(shape)
    # 39 faces since R1603 caps the dimples a pattern makes (it was over 40)
    check(n > 30 and free > drawing.FREEFORM_CAP and drawing.too_detailed(shape),
          "the dimpled vase is over the cost limit: %d faces, %d freeform (made in %.1f s)"
          % (n, free, time.monotonic() - t))
    ddoc = App.newDocument("Dimpled")
    a = ddoc.addObject("Part::Feature", "Dimpled")
    a.Shape = shape
    b = ddoc.addObject("Part::Feature", "Second")
    b.Shape = Part.makeBox(10, 10, 10)
    budget = 5.0
    limit = budget + drawing.DRAW_GRACE_S + 2.0
    check(drawing._freecadcmd() is not None, "a freecadcmd draws in a child")
    t = time.monotonic()
    r = drawing.write_sheets([a, b], os.path.join(tmp, "dimpled", "drawings"), "x",
                             budget_s=budget)
    wall = time.monotonic() - t
    print("FC_DRAWING info dimpled write_sheets, budget %g s: %.2f s wall, %r"
          % (budget, wall, r), flush=True)
    check(wall < limit and r["written"] == ["drawings/Second.svg"]
          and r["skipped"] == [("Dimpled", "took too long")],
          "dimpled: write_sheets stops at the budget (%.2f s < %.1f s) and draws the box"
          % (wall, limit))
    ex = drawing.pack_extra(ddoc, "x", budget_s=budget)
    pk = os.path.join(tmp, "dimpled-pack")
    os.makedirs(os.path.join(pk, "drawings"))
    t = time.monotonic()
    for k in sorted(ex):
        ex[k][1](os.path.join(pk, k))
    wall = time.monotonic() - t
    got = sorted(os.listdir(os.path.join(pk, "drawings")))
    print("FC_DRAWING info dimpled pack, budget %g s: %.2f s wall, %r" % (budget, wall, got),
          flush=True)
    check(wall < limit and got == ["Second.svg"],
          "dimpled: the pack writers stop at the budget (%.2f s < %.1f s): %r"
          % (wall, limit, got))
    # the last part alone may use the grace too, never more
    t = time.monotonic()
    r = drawing.write_sheets([a], os.path.join(tmp, "dimpled1", "drawings"), "x", budget_s=1.0)
    wall = time.monotonic() - t
    check(wall < 1.0 + drawing.DRAW_GRACE_S + 2.0 and r["skipped"] == [("Dimpled", "took too long")],
          "dimpled alone: killed at budget + grace (%.2f s)" % wall)
    # no freecadcmd: drawn here, the cost limit decides before projectEx
    keep = drawing._freecadcmd
    drawing._freecadcmd = lambda: None
    try:
        t = time.monotonic()
        r = drawing.write_sheets([a, b], os.path.join(tmp, "dimpled2", "drawings"), "x",
                                 budget_s=budget)
        wall = time.monotonic() - t
    finally:
        drawing._freecadcmd = keep
    check(wall < 2.0 and r["written"] == ["drawings/Second.svg"]
          and r["skipped"] == [("Dimpled", "too detailed to draw")],
          "dimpled, no freecadcmd: too detailed to draw, decided before projecting (%.2f s)"
          % wall)


def main():
    argv0 = sys.argv[0] if sys.argv else ""
    if sys.argv:
        sys.argv[0] = "fc_drawing_r1520.py"   # p2p_make runs its main() under "freecadcmd"
    from acadagent import p2p_make
    if sys.argv:
        sys.argv[0] = argv0
    p2p_make._paths()
    import FreeCAD as App
    import Part
    from acadagent import drawing
    V = App.Vector
    tmp = tempfile.mkdtemp(prefix="fc-drawing-r1520-")
    try:
        # ---- the bracket example
        doc = p2p_make.build_example("bracket", "Bracket demo")
        br = doc.getObject("Bracket")
        check(br is not None and br.Shape.Solids, "the bracket example built")
        out = os.path.join(tmp, "b", "drawings")
        r = drawing.write_sheets([br], out, "Bracket demo")
        check(r["written"] == ["drawings/Bracket.svg"] and not r["skipped"],
              "one sheet written: %r" % (r,))
        root = parse(os.path.join(out, "Bracket.svg"))
        check(root.get("width") == "297mm" and root.get("height") == "210mm"
              and root.get("viewBox") == "0 0 297 210", "A4 landscape")
        names = texts(root, "view-name")
        check(sorted(names) == ["Front", "Right", "Top"], "three labelled views: %r" % names)
        check(root.get("data-scale") == "1", "scale 1: %r" % root.get("data-scale"))
        check("1:1" in texts(root, "title-scale"), "title block says 1:1")
        rows = hole_rows_svg(root)
        check(rows == [("4.5", "x", "2", "yes"), ("4.5", "z", "4", "yes")],
              "two hole rows (4 x 4.5 along z, 2 x 4.5 along x): %r" % (rows,))
        bb = br.Shape.BoundBox
        dims = {t.get("data-size"): float(t.get("data-value")) for t in root.iter(NS + "text")
                if t.get("class") == "dim"}
        want = {"width": bb.XLength, "height": bb.ZLength, "depth": bb.YLength}
        check(set(dims) == set(want) and all(abs(dims[k] - want[k]) <= 0.1 for k in want),
              "overall sizes equal the bounding box within 0.1: %r vs %r" % (dims, want))
        shown = {t.get("data-size"): t.text for t in root.iter(NS + "text")
                 if t.get("class") == "dim"}
        check(shown.get("width") == "60" and shown.get("depth") == "40"
              and shown.get("height") == "35", "sizes as text: %r" % (shown,))
        marks = texts(root, "hole-mark")
        check(sorted(marks) == ["A", "A", "B", "B", "B", "B"], "hole letters on the views: %r" % marks)
        top_marks = [t.text for t in view(root, "Top").iter(NS + "text") if t.get("class") == "hole-mark"]
        right_marks = [t.text for t in view(root, "Right").iter(NS + "text")
                       if t.get("class") == "hole-mark"]
        check(top_marks == ["B"] * 4 and right_marks == ["A"] * 2,
              "z holes marked on Top, x holes on Right: %r %r" % (top_marks, right_marks))
        dashed = [p for p in root.iter(NS + "path") if p.get("stroke-dasharray")]
        check(len(dashed) == 3, "hidden lines dashed in every view: %d" % len(dashed))
        check(not texts(root, "view-note"), "no 'hidden lines left out' on the bracket")
        raw = open(os.path.join(out, "Bracket.svg"), encoding="utf-8").read()
        check("—" not in raw and os.path.expanduser("~") not in raw and tmp not in raw,
              "no em-dash, no home path, no folder path in the sheet")
        check("Bracket demo" in texts(root, "title-product"), "product name in the title block")
        hr = drawing.hole_rows(br.Shape)
        check([(x["d"], x["axis"], x["count"]) for x in hr] == [(4.5, "x", 2), (4.5, "z", 4)],
              "hole_rows: %r" % ([(x["d"], x["axis"], x["count"]) for x in hr],))
        check(sorted(tuple(p) for p in hr[1]["at"]) == [(25.0, 10.0, 2.5), (25.0, 30.0, 2.5),
                                                       (48.0, 10.0, 2.5), (48.0, 30.0, 2.5)],
              "hole centres: %r" % (hr[1]["at"],))

        # ---- sabotage: one more 3 mm hole -> a new row "3"
        sab = br.Shape.cut(Part.makeCylinder(1.5, 20, V(12, 20, -5)))
        o3 = doc.addObject("Part::Feature", "Bracket3")
        o3.Shape = sab
        r3 = drawing.write_sheets([o3], os.path.join(tmp, "c", "drawings"), "x")
        rows3 = hole_rows_svg(parse(os.path.join(tmp, "c", "drawings", "Bracket3.svg")))
        check(rows3 == [("3", "z", "1", "yes"), ("4.5", "x", "2", "yes"),
                        ("4.5", "z", "4", "yes")] and r3["written"],
              "sabotage: a 3 mm hole is a new row: %r" % (rows3,))
        # a blind hole is "no" under Through
        blind = br.Shape.cut(Part.makeCylinder(1.5, 3, V(12, 20, 2)))
        rb = drawing.hole_rows(blind)
        check([(x["d"], x["through"]) for x in rb if x["d"] == 3] == [(3, False)],
              "a blind hole is not through: %r" % ([(x["d"], x["through"]) for x in rb],))

        # ---- sabotage: a plain box
        box = doc.addObject("Part::Feature", "Plain")
        box.Shape = Part.makeBox(30, 20, 10)
        drawing.write_sheets([box], os.path.join(tmp, "d", "drawings"))
        rootb = parse(os.path.join(tmp, "d", "drawings", "Plain.svg"))
        check(texts(rootb, "no-holes") == ["No holes"] and not hole_rows_svg(rootb),
              "a plain box says No holes")
        # an inside fillet (a concave quarter cylinder) is not a hole
        ell = Part.makeBox(30, 20, 5).fuse(Part.makeBox(5, 20, 30)).removeSplitter()
        inner = [e for e in ell.Edges if abs(e.BoundBox.XMin - 5) < 1e-6
                 and abs(e.BoundBox.XMax - 5) < 1e-6 and abs(e.BoundBox.ZMin - 5) < 1e-6
                 and e.BoundBox.YLength > 19]
        ell = ell.makeFillet(3.0, inner)
        check(len(drawing._cylinder_faces(ell)) == 1 and drawing.hole_rows(ell) == [],
              "an inside fillet (one concave cylinder face) is not a hole")

        # ---- sabotage: budget 0 -> nothing written, every part named
        d0 = os.path.join(tmp, "e", "drawings")
        r0 = drawing.write_sheets([br, box], d0, "x", budget_s=0)
        check(r0["written"] == [] and sorted(n for n, _w in r0["skipped"]) == ["Bracket", "Plain"]
              and not (os.path.isdir(d0) and os.listdir(d0)),
              "budget 0 writes nothing and names every part: %r" % (r0,))

        # ---- 60 holes: hidden lines capped, the view says so
        b60 = Part.makeBox(120, 60, 10).cut(Part.makeCompound(
            [Part.makeCylinder(2, 20, V(6 + i * 12, 5 + j * 10, -5))
             for i in range(10) for j in range(6)]))
        o60 = doc.addObject("Part::Feature", "Sixty")
        o60.Shape = b60
        t = time.monotonic()
        drawing.write_sheets([o60], os.path.join(tmp, "f", "drawings"))
        root60 = parse(os.path.join(tmp, "f", "drawings", "Sixty.svg"))
        capped = [n for n in ("Front", "Top", "Right")
                  if [x for x in view(root60, n).iter(NS + "text") if x.get("class") == "view-note"]]
        check(capped and all(not [p for p in view(root60, n).iter(NS + "path")
                                  if p.get("stroke-dasharray")] for n in capped),
              "60 holes: hidden lines left out and said in %r" % (capped,))
        check(texts(root60, "view-note") == ["hidden lines left out"] * len(capped),
              "the note's words")
        rows60 = hole_rows_svg(root60)
        check(rows60 == [("4", "z", "60", "yes")], "60 holes in one row: %r" % (rows60,))
        print("FC_DRAWING info 60 holes %.2fs capped %r" % (time.monotonic() - t, capped))

        # ---- progress once per part
        said = []
        scr = doc.addObject("Part::Feature", "M3_Screw")
        scr.Shape = Part.makeCylinder(1.5, 10)
        rp = drawing.write_sheets([box, br, scr, o3], os.path.join(tmp, "g", "drawings"), "x",
                                  progress=said.append)
        check(said == ["Drawing 1 of 3: Bracket", "Drawing 2 of 3: Bracket3",
                       "Drawing 3 of 3: Plain"] and len(rp["written"]) == 3,
              "progress once per part: %r" % (said,))
        check(not rp["skipped"] and not [w for w in rp["written"] if "Screw" in w],
              "a bought screw gets no sheet: %r" % (rp,))

        # ---- pack_extra: one shared deadline
        pdoc = App.newDocument("PackTwo")
        for name, x in (("Alpha", 0), ("Beta", 50)):
            o = pdoc.addObject("Part::Feature", name)
            o.Shape = Part.makeBox(30, 20, 10).cut(Part.makeCylinder(2, 20, V(15, 10, -5)))
            o.Placement.Base = V(x, 0, 0)
        ex = drawing.pack_extra(pdoc, "Two", budget_s=0.001)
        keys = sorted(ex)
        check(keys == [os.path.join("drawings", "Alpha.svg"), os.path.join("drawings", "Beta.svg")],
              "pack_extra keys: %r" % keys)
        pdir = os.path.join(tmp, "h")
        os.makedirs(os.path.join(pdir, "drawings"))
        with open(os.path.join(pdir, "drawings", "Beta.svg"), "w") as fh:
            fh.write("<svg>an earlier pack's sheet</svg>")     # must not survive as this pack's
        said = []
        ex = drawing.pack_extra(pdoc, "Two", budget_s=0.001, progress=said.append)
        time.sleep(0.01)                     # the deadline starts at the first call, not here
        for k in sorted(ex):
            ex[k][1](os.path.join(pdir, k))
        got = sorted(os.listdir(os.path.join(pdir, "drawings")))
        check(got == ["Alpha.svg"] and said == ["Drawing 1 of 2: Alpha"],
              "one deadline: the second writer writes nothing: %r %r" % (got, said))
        ex = drawing.pack_extra(pdoc, "Two")
        q = os.path.join(tmp, "i")
        os.makedirs(os.path.join(q, "drawings"))
        for k in sorted(ex):
            ex[k][1](os.path.join(q, k))
        got = sorted(os.listdir(os.path.join(q, "drawings")))
        check(got == ["Alpha.svg", "Beta.svg"], "with time, both writers write: %r" % (got,))
        rb2 = parse(os.path.join(q, "drawings", "Beta.svg"))
        check("2 of 2" in texts(rb2, "title-sheet"), "sheet 2 of 2")
        check(drawing.pack_extra(None) == {}, "no document: no extras")
        # numbered in the order write_pack calls the writers (sorted paths:
        # "Hut-A.svg" comes before "Hut.svg" although "Hut" < "Hut-A")
        hdoc = App.newDocument("Huts")
        for name in ("Hut", "HutA"):
            o = hdoc.addObject("Part::Feature", name)
            o.Shape = Part.makeBox(10, 10, 10)
        hdoc.getObject("HutA").Label = "Hut-A"
        said = []
        ex = drawing.pack_extra(hdoc, "Huts", progress=said.append)
        hq = os.path.join(tmp, "hut")
        os.makedirs(os.path.join(hq, "drawings"))
        for k in sorted(ex):
            ex[k][1](os.path.join(hq, k))
        check(said == ["Drawing 1 of 2: Hut-A", "Drawing 2 of 2: Hut"],
              "the pack numbers the parts in the order they are drawn: %r" % (said,))

        # ---- more than 12 parts
        mdoc = App.newDocument("Many")
        objs = []
        for i in range(13):
            o = mdoc.addObject("Part::Feature", "P%02d" % i)
            o.Shape = Part.makeBox(10, 10, 10)
            objs.append(o)
        rm = drawing.write_sheets(objs, os.path.join(tmp, "j", "drawings"))
        check(len(rm["written"]) == 12 and rm["skipped"] == [("P12", "more than 12 parts")],
              "above 12 parts the rest are skipped: %r" % (rm["skipped"],))

        # ---- a big product with a short budget: no part starts after it
        wdoc = p2p_make.build_example("weather_station", "Weather station")
        starts = []
        wparts = drawing.parts(wdoc)
        t0 = drawing._now()
        rw = drawing.write_sheets(wparts, os.path.join(tmp, "k", "drawings"), "Weather station",
                                  budget_s=2.0, progress=lambda s: starts.append(drawing._now() - t0))
        n_solid = len(drawing._solids(wparts))
        late = [n for n, why in rw["skipped"] if why == "took too long"]
        check(len(rw["written"]) + len(rw["skipped"]) == n_solid and late and rw["written"],
              "weather station: every part written or skipped (%d + %d of %d)"
              % (len(rw["written"]), len(rw["skipped"]), n_solid))
        # a part started inside the budget is drawn, or stopped by budget +
        # DRAW_GRACE_S at the latest (then it is one of the "took too long")
        check(starts and max(starts) < 2.0 and len(rw["written"]) <= len(starts)
              and rw["seconds"] < 2.0 + drawing.DRAW_GRACE_S + 1.0,
              "weather station: no part started after the 2 s budget, %.2f s in all: %r"
              % (rw["seconds"], starts))
        print("FC_DRAWING info weather station %d printed parts, %d written in %.2fs, skipped %r"
              % (n_solid, len(rw["written"]), rw["seconds"], rw["skipped"]))
        t = time.monotonic()
        rfull = drawing.write_sheets(wparts, os.path.join(tmp, "l", "drawings"), "Weather station")
        print("FC_DRAWING info weather station, Share budget: %d written in %.2fs (wall %.2fs), "
              "skipped %r" % (len(rfull["written"]), rfull["seconds"], time.monotonic() - t,
                              rfull["skipped"]))

        # ---- a dimpled part never blocks past the budget (the GUI-thread
        # Make it pack). MEASURED 2026-12-02, one core, Linux: this vase
        # (atech_look.skin_pattern dimples, band, pitch 12: 51 faces, 44 of
        # them spheres) took 96.6 s for the three projections, so BEFORE the
        # child process write_sheets and the pack blocked for about 97 s
        # whatever their budget (skin_pattern dimples on a cylinder, 797
        # faces: killed after 150 s here, more than 10 minutes for the
        # reviewer). AFTER: the dimpled part is stopped 0.5 s before the
        # budget ends so the box is still drawn: this vase with a 5 s
        # budget 4.6 s; the 797-face cylinder and a box 9.9 s for the
        # pack's 10 s budget and 19.9 s for Share's 20 s (wall time).
        dimpled_checks(App, Part, V, drawing, tmp)

        # ---- p2p_make's pack (headless) has drawings that parse
        from PySide6 import QtWidgets
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

        # ---- the Make it window's pack: the drawings are in extras(), the
        # note says which part is being drawn
        from acadagent import product_view
        w = product_view.MakeIt(doc)
        if not w.f:
            w.f = product_view.gather(doc)
        ex = w.extras()
        key = os.path.join("drawings", "Bracket.svg")
        check(key in ex and os.path.join("drawings", "Plain.svg") in ex,
              "Make it extras() has the drawings: %r" % sorted(ex))
        mk = os.path.join(tmp, "mk")
        os.makedirs(os.path.join(mk, "drawings"))
        ex[key][1](os.path.join(mk, key))
        n = len([k for k in ex if k.startswith("drawings")])
        check(os.path.isfile(os.path.join(mk, key))
              and w.note.text() == "Drawing 1 of %d: Bracket" % n,
              "the window's note while drawing: %r" % w.note.text())
        w.close()

        # ---- Share: drawings/ in the folder, the list and the zip; say() per part
        import zipfile
        from acadagent import share
        sdoc = App.newDocument("Robot")
        sdoc.Label = "Little robot"
        body = sdoc.addObject("Part::Feature", "Body")
        body.Shape = Part.makeBox(30, 20, 25).cut(Part.makeCylinder(2, 40, V(15, 10, -5)))
        scr2 = sdoc.addObject("Part::Feature", "M3_Screw")
        scr2.Shape = Part.makeCylinder(1.5, 10)
        said = []
        res = share.make_share(sdoc, text="Test", root=os.path.join(tmp, "share"),
                               slice_plates=False, picture=False, progress=said.append)
        zipped = [n for n in zipfile.ZipFile(res["zip"]).namelist() if "/drawings/" in n]
        check("drawings/" in [f for f, _w in res["files"]]
              and zipped == ["Little robot/drawings/Body.svg"]
              and "Drawing 1 of 1: Body" in said,
              "Share has drawings/ (listed, zipped, said): %r %r" % (zipped, said))
        folder, files, _st = p2p_make.make(doc, out=os.path.join(tmp, "pack"))
        rels = [r for r, _w in files]
        svgs = [r for r in rels if r.startswith("drawings" + os.sep) and r.endswith(".svg")]
        ok = bool(svgs)
        for r in svgs:
            try:
                parse(os.path.join(folder, r))
            except Exception as exc:                      # noqa: BLE001
                ok = False
                print("FC_DRAWING info %s does not parse: %r" % (r, exc))
        check(ok and os.path.join("drawings", "Bracket.svg") in svgs,
              "p2p_make pack has drawings that parse: %r" % (svgs,))
    except Exception:                                     # noqa: BLE001
        traceback.print_exc()
        FAILS.append("raised")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if FAILS:
        print("FC_DRAWING_FAILED %d" % len(FAILS), flush=True)
    else:
        print("FC_DRAWING_OK", flush=True)


main()
sys.stdout.flush()
sys.stderr.flush()
os._exit(0)
