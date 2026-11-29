"""R1500: atech_fea against hand values, real parts and its own failure
modes, in the bundled freecadcmd (gmsh + CalculiX).

    <tree>/usr/bin/freecadcmd addon/AcadAgent/tests/fc_fea_r1500.py

freecadcmd exits 0 even when this script raised: the verdict is the last
line, FC_FEA_OK or FC_FEA_FAIL <n>. Each item prints PASS/FAIL <name>.

 1 cantilever 50 x 10 x 2 PLA, 2 N: tip deflection within 5 % of
   F L^3 / (3 E I), band stress within 8 % of F (L - 2) / (b h^2 / 6);
   4 N gives 2.0 x the stress within 2 % (linearity)
 2 the shipped examples/bracket.py at 50 N: PASS, 6-10 MPa, no flag;
   2000 N: FAIL with a safety factor under 2
 3 a plate with 0.8 mm fillets: < 10k points and < 5 s with CURVATURE 0;
   with CURVATURE patched to 12 it has > 60k points (the constant matters)
 4 the same plate with debossed lettering: with its box the body stress is
   the plain plate's (12 %) and the lettering's is > 1.5 x; without the box
   the body stress is > 1.5 x the plain plate's
 5 MAX_NODES = 500: CANNOT DETERMINE "too many small details", 3 tries
 6 load = hold, and a hole selection that finds nothing: CANNOT
   DETERMINE without a child (< 1 s)
 7 ATECH_FEA_CCX=/nonexistent: CANNOT DETERMINE naming ccx
 8 ATECH_FEA_TEST_RAISE=1: no marker -> "stopped without an answer", rc 0
 9 budget 0.5 s: timed out, no "./check" in the line, no child left
10 every python block of reference/STRENGTH.md runs, declares a case that
   measures (PASS or FAIL, no flag); cases() holds the last block's only
11 a copy of atech_fea.py elsewhere (the workspace's readable copy) finds
   atech_fea_child.py through sys.path and measures
12 run_cases: Studio mode with an empty cache says "not measured for this
   version"; the agent's run measures and draws; the next run is cached
13 the REAL cad.text on the filleted plate (GUSTAV contract 9): the box it
   records in atech_detail._TEXTS, read by decor_boxes(), leaves the
   lettering out: body within 12 % of the plain plate, lettering > 1.5 x;
   sabotage: the records cleared by reset_details -> no box, the lettering
   counts as body (> 1.5 x the plain plate)
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)
sys.dont_write_bytecode = True

import FreeCAD  # noqa: E402
import Part  # noqa: E402

import atech_fea as fea  # noqa: E402

V = FreeCAD.Vector
FAILS = []
OUT = tempfile.mkdtemp(prefix="fc-fea-r1500-")


def item(name, ok, detail=""):
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail), flush=True)
    if not ok:
        FAILS.append(name)


def run(name, fn):
    try:
        fn()
    except Exception:                                   # noqa: BLE001
        item(name, False, "raised:\n" + traceback.format_exc())


def bracket_shape():
    doc = FreeCAD.newDocument("Bracket")
    with open(os.path.join(KIT, "examples", "bracket.py"), encoding="utf-8") as fh:
        src = fh.read()
    exec(compile(src, "bracket.py", "exec"),               # noqa: S102
         {"doc": doc, "App": FreeCAD, "FreeCAD": FreeCAD, "__name__": "__agent__"})
    doc.recompute()
    return doc.getObject("Bracket").Shape


def plate(mode):
    s = Part.makeBox(80, 20, 4)
    s = s.makeFillet(0.8, [e for e in s.Edges if abs(e.BoundBox.ZMin - 4) < 1e-6
                           and abs(e.BoundBox.ZMax - 4) < 1e-6])
    box = None
    if mode == "text":
        font = os.path.join(FreeCAD.getHomePath(), "fonts", "DejaVuSans.ttf")
        solids = []
        for ch in Part.makeWireString("HELLO MIA", font, 7.0, 0):
            if not ch:
                continue
            wires = [w if isinstance(w, Part.Wire) else Part.Wire(w) for w in ch]
            try:
                f = Part.Face(wires, "Part::FaceMakerBullseye")
            except Exception:                           # noqa: BLE001
                f = Part.Face(wires[0])
            solids.append(f.extrude(V(0, 0, 1.2)))
        tool = Part.makeCompound(solids)
        tool.translate(V(12, 6.5, 2.8))
        b = tool.BoundBox
        box = [b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax]
        s = s.cut(tool)
    if len(s.Solids) == 1:
        s = s.Solids[0]
    return s, box


def plate_case(s, **kw):
    return fea.check(s, fea.faces_at("Plate", "xmin"), fea.faces_at("Plate", "xmax"), 5.0,
                     direction=(0, 0, -1), name="tip", label="Plate", **kw)


def t1():
    beam = Part.makeBox(50, 10, 2)
    r = fea.check(beam, fea.faces_at("Beam", "xmin"), fea.faces_at("Beam", "xmax"), 2.0,
                  direction=(0, 0, -1), name="tip", label="Beam")
    E, I = 2400.0, 10 * 2 ** 3 / 12.0
    defl = 2.0 * 50 ** 3 / (3 * E * I)
    band = 2.0 * (50 - 2) / (10 * 2 ** 2 / 6.0)
    item("1 cantilever deflection within 5 %", abs(r["deflection_mm"] / defl - 1) <= 0.05,
         "%s vs %.3f mm (%s nodes, %s s)" % (r["deflection_mm"], defl, r["nodes"], r["seconds"]))
    item("1 cantilever band stress within 8 %", abs(r["stress_MPa"] / band - 1) <= 0.08,
         "%s vs %.2f MPa" % (r["stress_MPa"], band))
    r4 = fea.check(beam, fea.faces_at("Beam", "xmin"), fea.faces_at("Beam", "xmax"), 4.0,
                   direction=(0, 0, -1), name="tip", label="Beam")
    item("1 linearity: 4 N gives 2.0 x within 2 %",
         abs(r4["stress_MPa"] / r["stress_MPa"] / 2.0 - 1) <= 0.02,
         "%s / %s" % (r4["stress_MPa"], r["stress_MPa"]))


def t2():
    import atech_mech as mech
    s = bracket_shape()
    hand = mech.cantilever("base", F=50, L=22.5, b=40, h=5, material="PLA")
    pic = os.path.join(OUT, "bracket.png")
    r = fea.check(s, fea.holes("Bracket", d=4.5, axis="z"), fea.holes("Bracket", d=4.5, axis="x"),
                  50, direction=(0, 0, -1), hand=hand, name="hook load", label="Bracket",
                  picture=pic)
    print("  LINE", fea.line(r))
    print("  SENTENCE", fea.sentence(r))
    item("2 bracket 50 N PASS 6-10 MPa no flag",
         r["verdict"] == "PASS" and 6 <= r["stress_MPa"] <= 10 and not r["flag"],
         "%s %s MPa sf %s flag %r nodes %s %s s" % (r["verdict"], r["stress_MPa"], r["sf"],
                                                   r["flag"], r["nodes"], r["seconds"]))
    item("2 bracket selections", r["fixed"] == "the 4 holes of 4.5 mm along z"
         and r["load"] == "the 2 holes of 4.5 mm along x" and r["load_plain"] == "its top holes",
         "%r / %r / %r" % (r["fixed"], r["load"], r["load_plain"]))
    item("2 bracket picture drawn", os.path.isfile(pic) and os.path.getsize(pic) > 5000,
         pic)
    r2 = fea.check(s, fea.holes("Bracket", d=4.5, axis="z"), fea.holes("Bracket", d=4.5, axis="x"),
                   2000, direction=(0, 0, -1), hand=hand, name="hook load", label="Bracket")
    print("  LINE", fea.line(r2))
    item("2 sabotage: 2000 N FAIL with sf < 2", r2["verdict"] == "FAIL" and r2["sf"] < 2,
         "%s sf %s" % (r2["verdict"], r2["sf"]))


def t3():
    s, _b = plate("fillet")
    t = time.time()
    r = plate_case(s)
    wall = time.time() - t
    PLAIN[0] = r["stress_MPa"]
    item("3 filleted plate < 10k points and < 5 s",
         r["nodes"] < 10000 and wall < 5.0 and r["verdict"] == "PASS",
         "%s points, %.2f s wall, h %s, stress %s" % (r["nodes"], wall, r["h_mm"], r["stress_MPa"]))
    keep = fea.CURVATURE, fea.MAX_NODES
    fea.CURVATURE, fea.MAX_NODES = 12, 10 ** 7
    try:
        r12 = plate_case(s, budget_s=200)
    finally:
        fea.CURVATURE, fea.MAX_NODES = keep
    item("3 sabotage: curvature 12 gives > 60k points at h0",
         (r12["nodes"] or 0) > 60000 and r12["h_mm"] == r["h_mm"],
         "%s points at h %s, %s s" % (r12["nodes"], r12["h_mm"], r12["seconds"]))


PLAIN = [None]


def t4():
    if PLAIN[0] is None:
        PLAIN[0] = plate_case(plate("fillet")[0])["stress_MPa"]
    s, box = plate("text")
    r = plate_case(s, decor=[box])
    print("  LINE", fea.line(r))
    item("4 lettering left out: body within 12 % of the plain plate",
         abs(r["stress_MPa"] / PLAIN[0] - 1) <= 0.12,
         "%s vs %s MPa (%s points)" % (r["stress_MPa"], PLAIN[0], r["nodes"]))
    item("4 the lettering measured on its own > 1.5 x the body",
         (r["decor_MPa"] or 0) > 1.5 * r["stress_MPa"],
         "decor %s, body %s" % (r["decor_MPa"], r["stress_MPa"]))
    r0 = plate_case(s)
    item("4 sabotage: no box -> body > 1.5 x the plain plate",
         r0["stress_MPa"] > 1.5 * PLAIN[0] and r0["decor_MPa"] is None,
         "%s vs %s" % (r0["stress_MPa"], PLAIN[0]))


def t5():
    s = bracket_shape()
    keep = fea.MAX_NODES
    fea.MAX_NODES = 500
    try:
        r = fea.check(s, fea.holes("B", d=4.5, axis="z"), fea.holes("B", d=4.5, axis="x"), 50,
                      direction=(0, 0, -1), name="c", label="Bracket")
    finally:
        fea.MAX_NODES = keep
    item("5 MAX_NODES 500: too many small details after 3 tries",
         r["verdict"] == fea.CD and "too many small details" in r["why"]
         and r.get("coarsened") == 3, "%s / %s / tries %s" % (r["verdict"], r["why"],
                                                            r.get("coarsened")))


def t6():
    beam = Part.makeBox(50, 10, 2)
    t = time.time()
    r = fea.check(beam, fea.faces_at("B", "xmin"), fea.faces_at("B", "xmin"), 2.0,
                  direction=(0, 0, -1))
    r2 = fea.check(beam, fea.holes("B", d=99), fea.faces_at("B", "xmax"), 2.0,
                   direction=(0, 0, -1))
    dt = time.time() - t
    item("6 load = hold: CANNOT DETERMINE",
         r["verdict"] == fea.CD and "same faces" in r["why"], r["why"])
    item("6 hole selection finds nothing: CANNOT DETERMINE",
         r2["verdict"] == fea.CD and "nothing holds the part" in r2["why"], r2["why"])
    item("6 both without a child (< 1 s)", dt < 1.0, "%.3f s" % dt)


def _beam_job():
    beam = Part.makeBox(50, 10, 2)
    r, prep = fea._prepare(beam, fea.faces_at("B", "xmin"), fea.faces_at("B", "xmax"), 2.0,
                           (0, 0, -1), "PLA", "static", None, (0, 0, -1), "c", "Beam", None)
    return prep


def t7():
    beam = Part.makeBox(50, 10, 2)
    os.environ["ATECH_FEA_CCX"] = "/nonexistent/ccx"
    try:
        r = fea.check(beam, fea.faces_at("B", "xmin"), fea.faces_at("B", "xmax"), 2.0,
                      direction=(0, 0, -1))
    finally:
        del os.environ["ATECH_FEA_CCX"]
    item("7 missing ccx: CANNOT DETERMINE naming ccx",
         r["verdict"] == fea.CD and "ccx" in r["why"], r["why"])


def t8():
    job, brep = _beam_job()
    os.environ["ATECH_FEA_TEST_RAISE"] = "1"
    try:
        raw = fea._execute(job, brep, 40)
    finally:
        del os.environ["ATECH_FEA_TEST_RAISE"]
    item("8 child raised: stopped without an answer, rc 0",
         raw.get("verdict") == fea.CD and raw.get("why") ==
         "the strength check stopped without an answer" and raw.get("rc") == 0, repr(raw))


def _children():
    pids = []
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % p, "rb") as fh:
                cmd = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        if "atech_fea_child" in cmd or "atech-fea-" in cmd:
            pids.append(int(p))
    return pids


def t9():
    beam = Part.makeBox(50, 10, 2)
    before = set(_children())
    r = fea.check(beam, fea.faces_at("B", "xmin"), fea.faces_at("B", "xmax"), 2.0,
                  direction=(0, 0, -1), budget_s=0.5, name="tip", label="Beam")
    time.sleep(0.3)
    left = [p for p in _children() if p not in before]
    ln = fea.line(r)
    print("  LINE", ln)
    item("9 budget 0.5 s: timed out", r["verdict"] == fea.CD and r["timed_out"] is True
         and "not measured this time" in ln, r["why"])
    item("9 no ./check in the text", "./check" not in ln and "./check" not in r["why"]
         and "./check" not in fea.sentence(r))
    item("9 no child process left (process group killed)", not left, repr(left))


def t10():
    with open(os.path.join(KIT, "reference", "STRENGTH.md"), encoding="utf-8") as fh:
        md = fh.read()
    blocks = re.findall(r"```python\n(.*?)```", md, re.S)
    item("10 STRENGTH.md has 3 python blocks and <= 90 lines",
         len(blocks) == 3 and len(md.splitlines()) <= 90,
         "%d blocks, %d lines" % (len(blocks), len(md.splitlines())))
    names = []
    for i, src in enumerate(blocks):
        fea.reset()
        doc = FreeCAD.newDocument("Strength%d" % i)
        exec(compile(src, "STRENGTH.md block %d" % (i + 1), "exec"),   # noqa: S102
             {"doc": doc, "App": FreeCAD, "FreeCAD": FreeCAD, "__name__": "__agent__"})
        doc.recompute()
        got = fea.cases()
        names = [c["name"] for c in got]
        ws = tempfile.mkdtemp(prefix="ws-", dir=OUT)
        res = fea.run_cases(doc, ws)
        for r in res:
            print("  LINE", fea.line(r))
        item("10 block %d declares and measures its case" % (i + 1),
             len(got) >= 1 and res and all(r["verdict"] in ("PASS", "FAIL") and not r["flag"]
                                           for r in res),
             "; ".join("%s %s sf %s flag %r" % (r["case"], r["verdict"], r["sf"], r["flag"])
                       for r in res))
    item("10 cases() holds the last block's cases only",
         [c["name"] for c in fea.cases()] == names and len(names) == 1, repr(names))
    fea.reset()


def t11():
    d = tempfile.mkdtemp(prefix="readable-", dir=OUT)
    shutil.copyfile(os.path.join(KIT, "atech_fea.py"), os.path.join(d, "atech_fea.py"))
    saved = sys.modules.pop("atech_fea")
    sys.path.insert(0, d)
    try:
        import atech_fea as copy
        child = copy._child()
        beam = Part.makeBox(50, 10, 2)
        r = copy.check(beam, copy.faces_at("B", "xmin"), copy.faces_at("B", "xmax"), 2.0,
                       direction=(0, 0, -1))
        item("11 the readable copy finds the kit's child",
             os.path.dirname(copy.__file__) == d and child ==
             os.path.join(KIT, "atech_fea_child.py") and r["verdict"] == "PASS",
             "%s -> %s: %s" % (copy.__file__, child, r["verdict"]))
    finally:
        sys.path.remove(d)
        sys.modules["atech_fea"] = saved


def t12():
    fea.reset()
    doc = FreeCAD.newDocument("Runs")
    obj = doc.addObject("Part::Feature", "Beam")
    obj.Shape = Part.makeBox(50, 10, 2)
    doc.recompute()
    fea.case("tip push", obj, fea.faces_at(obj, "xmin"), fea.faces_at(obj, "xmax"), 2.0,
             direction=(0, 0, -1))
    ws = tempfile.mkdtemp(prefix="ws-", dir=OUT)
    st = fea.run_cases(doc, ws, studio=True)
    item("12 Studio, empty cache: not measured for this version",
         st[0]["verdict"] == fea.CD and st[0]["why"] == "not measured for this version"
         and "not measured for this version" in fea.sentence(st[0]), repr(st[0]["why"]))
    t = time.time()
    a = fea.run_cases(doc, ws)
    item("12 the agent's run measures and draws",
         a[0]["verdict"] == "PASS" and not a[0]["cached"]
         and a[0]["picture"] == ".atech_strength/tip-push.png"
         and os.path.isfile(os.path.join(ws, ".atech_strength", "tip-push.png")),
         "%s %s %.2f s" % (a[0]["verdict"], a[0]["picture"], time.time() - t))
    t = time.time()
    b = fea.run_cases(doc, ws)
    dt = time.time() - t
    item("12 the next run is cached (< 1 s)", b[0]["cached"] is True and dt < 1.0
         and b[0]["stress_MPa"] == a[0]["stress_MPa"], "%.3f s" % dt)
    st2 = fea.run_cases(doc, ws, studio=True)
    with open(os.path.join(ws, ".atech_strength", "strength.json"), encoding="utf-8") as fh:
        js = json.load(fh)
    item("12 Studio after the agent's run: the cached result",
         st2[0]["verdict"] == "PASS" and js["version"] == 2 and js["cases"][0]["cached"] is True)
    fea.reset()


def t13():
    import atech_cad as cad
    import atech_detail
    if PLAIN[0] is None:
        PLAIN[0] = plate_case(plate("fillet")[0])["stress_MPa"]
    s0, _b = plate("fillet")
    cad.reset_details()
    font = os.path.join(FreeCAD.getHomePath(), "fonts", "DejaVuSans.ttf")
    s = cad.text(s0, "HELLO MIA", (40, 10, 4), (0, 0, 1), 7, depth=1.2, mode="deboss",
                 up=(0, 1, 0), font=font)
    if len(s.Solids) == 1:
        s = s.Solids[0]
    rec = [e for e in atech_detail._TEXTS if isinstance(e, dict)]
    boxes = fea.decor_boxes()
    item("13 cad.text records its box and decor_boxes reads it",
         len(rec) == 1 and rec[0].get("box") and boxes == [rec[0]["box"]],
         "records %r, boxes %r" % (rec, boxes))
    r = plate_case(s, decor=boxes)
    print("  LINE", fea.line(r))
    item("13 real lettering left out: body within 12 % of the plain plate",
         abs(r["stress_MPa"] / PLAIN[0] - 1) <= 0.12 and (r["decor_MPa"] or 0) > 1.5 * r["stress_MPa"],
         "body %s vs %s MPa, lettering %s (%s points, %s decor faces)"
         % (r["stress_MPa"], PLAIN[0], r["decor_MPa"], r["nodes"], r.get("decor_faces")))
    cad.reset_details()
    gone = fea.decor_boxes()
    r0 = plate_case(s, decor=gone)
    item("13 sabotage: records cleared -> no box, the lettering counts as body",
         gone == [] and r0["stress_MPa"] > 1.5 * PLAIN[0] and r0["decor_MPa"] is None,
         "boxes %r, body %s vs %s MPa" % (gone, r0["stress_MPa"], PLAIN[0]))


for name, fn in (("1", t1), ("2", t2), ("3", t3), ("4", t4), ("5", t5), ("6", t6), ("7", t7),
                 ("8", t8), ("9", t9), ("10", t10), ("11", t11), ("12", t12),
                 ("13", t13)):
    if os.environ.get("FC_FEA_ONLY") and name not in os.environ["FC_FEA_ONLY"].split(","):
        continue
    run(name, fn)

shutil.rmtree(OUT, ignore_errors=True)
print("FC_FEA_OK" if not FAILS else "FC_FEA_FAIL %d: %s" % (len(FAILS), "; ".join(FAILS)),
      flush=True)
sys.stdout.flush()
os._exit(0)
