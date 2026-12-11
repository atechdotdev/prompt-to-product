"""R730: the assembly video (acadagent/promo/, promo_video.py).
R1782-R1784 (Julius, 2026-12-10): it is made only on a press; it shows the
assembly ./check checked, each step from the side that shows it; it is lit
and shaded like a photograph, with the modules' own materials, on the
studio editor's floor.

No FreeCAD: a synthetic product of boxes (a board, two modules, a cable,
printed parts, screws). Needs numpy and PIL (the bundled Python has both);
skips without them. Each block has a sabotage test: the fix broken on
purpose, the check seen to fail.

    <bundled python> -m unittest -v test_promo_video_r730
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, "..", "acadagent"))
PROMO = os.path.join(PKG, "promo")
for p in (PROMO, os.path.join(PKG, "agent_kit"), os.path.dirname(PKG)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import numpy as np
    import PIL  # noqa: F401
    HAVE = True
except ImportError:                                       # pragma: no cover
    HAVE = False

import mux  # noqa: E402


def box(lo, hi):
    """(T, N) of an axis-aligned box: 12 triangles."""
    import numpy as np
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    quads = [(0, 3, 2, 1, (0, 0, -1)), (4, 5, 6, 7, (0, 0, 1)), (0, 1, 5, 4, (0, -1, 0)),
             (2, 3, 7, 6, (0, 1, 0)), (1, 2, 6, 5, (1, 0, 0)), (3, 0, 4, 7, (-1, 0, 0))]
    T, N = [], []
    for a, b, c, d, n in quads:
        T += [[v[a], v[b], v[c]], [v[a], v[c], v[d]]]
        N += [[n] * 3, [n] * 3]
    return np.array(T), np.array(N, float)


def product():
    """(records, tris) of a small boxy product."""
    recs, tris = [], []

    def add(rec, lo, hi):
        recs.append(rec)
        tris.append(box(lo, hi))
    add({"label": "Lid", "kind": "body", "color": [0.9, 0.4, 0.3]}, (0, 0, 20), (60, 40, 24))
    # the screws are flush with the underside: seen from below only
    add({"label": "Screw_2", "kind": "body", "color": [0.8, 0.8, 0.8]}, (4, 4, 0), (6, 6, 8))
    add({"label": "Base", "kind": "body", "color": [0.3, 0.3, 0.3]}, (0, 0, 0), (60, 40, 4))
    add({"label": "Shell", "kind": "body", "color": [0.4, 0.8, 0.7]}, (0, 0, 4), (60, 40, 20))
    add({"label": "Screw_1", "kind": "body", "color": [0.8, 0.8, 0.8]}, (54, 4, 0), (56, 6, 8))
    add({"label": "light_p14", "kind": "module", "name": "Light", "ports": [14],
         "slide_axis": [-1, 0, 0], "slide_out": 12.0, "color": [0.3, 0.3, 0.3]},
        (40, 10, 8), (48, 18, 14))
    add({"label": "button_p6", "kind": "module", "name": "Button", "ports": [6],
         "slide_axis": [1, 0, 0], "slide_out": 12.0, "color": [0.3, 0.3, 0.3]},
        (10, 10, 8), (18, 18, 14))
    add({"label": "motherboard", "kind": "board", "name": "Atech board",
         "color": [0.16, 0.17, 0.2]}, (5, 5, 5), (55, 35, 8))
    add({"label": "motor_cable", "kind": "cable", "cable_of": "button_p6", "cable_to": "Button",
         "color": [0.85, 0.85, 0.82]}, (20, 18, 6), (22, 20, 18))
    return recs, tris


#: The assembly as ./check would leave it for this product (its report's
#: "steps"): NOT the order a guess would give - the lid goes on before the
#: shell's screws, the light from the +X side.
CHECKED = [
    {"title": "Base", "moves": [{"label": "Base", "from": None, "with": []}]},
    {"title": "Atech board", "moves": [{"label": "motherboard", "from": [0, 0, 1], "with": []}]},
    {"title": "Light", "moves": [{"label": "light_p14", "from": [1, 0, 0], "with": []}]},
    {"title": "Button", "moves": [{"label": "button_p6", "from": [-1, 0, 0], "with": []}]},
    {"title": "Shell", "moves": [{"label": "Shell", "from": [0, 0, 1], "with": []}]},
    {"title": "Lid", "moves": [{"label": "Lid", "from": [0, 1, 0], "with": []}]},
    {"title": "Screw", "moves": [{"label": "Screw_1", "from": [0, 0, -1], "with": []},
                                 {"label": "Screw_2", "from": [0, 0, -1], "with": []}]},
]


def scene_of():
    import numpy as np
    import render
    recs, tris = product()
    T = np.concatenate([t for t, _n in tris])
    N = np.concatenate([n for _t, n in tris])
    starts = np.cumsum([0] + [len(t) for t, _n in tris])
    return render.Scene(recs, T, N, starts)


def scene_and_plan(spec=None, steps=CHECKED):
    import timeline
    sc = scene_of()
    plan = timeline.Plan(sc, spec or {"title": "Box"}, {"steps": steps}, fps=12)
    return sc, plan


def labels_of(sc, plan):
    return [[sc.parts[k]["label"] for k in s.parts] for s in plan.steps]


class Mux(unittest.TestCase):
    def test_mov_atoms_and_sample_table(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        frames = []
        for i in range(5):
            p = os.path.join(d, "%05d.jpg" % i)
            with open(p, "wb") as fh:
                fh.write(b"\xff\xd8" + bytes([i]) * (100 + i) + b"\xff\xd9")
            frames.append(p)
        out = mux.write_mov(frames, 24, os.path.join(d, "m.mov"), 64, 36)
        with open(out, "rb") as fh:
            data = fh.read()
        kinds, pos = [], 0
        while pos < len(data):
            size, kind = struct.unpack(">I4s", data[pos:pos + 8])
            kinds.append(kind)
            pos += size
        self.assertEqual(kinds, [b"ftyp", b"mdat", b"moov"])
        self.assertEqual(pos, len(data))
        i = data.index(b"stsz")
        _vf, _fixed, n = struct.unpack(">III", data[i + 4:i + 16])
        sizes = struct.unpack(">5I", data[i + 16:i + 36])
        self.assertEqual(n, 5)
        self.assertEqual(list(sizes), [os.path.getsize(f) for f in frames])
        i = data.index(b"stco")
        offs = struct.unpack(">5I", data[i + 12:i + 32])
        self.assertEqual(data[offs[3]:offs[3] + 2], b"\xff\xd8")     # each points at its JPEG
        self.assertIn(b"jpeg", data[data.index(b"stsd"):])

    @unittest.skipUnless(mux.find_ffmpeg(), "no ffmpeg here")
    def test_ffmpeg_reads_the_mov(self):
        if not HAVE:
            self.skipTest("numpy / PIL")
        from PIL import Image
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        frames = []
        for i in range(6):
            p = os.path.join(d, "%05d.jpg" % i)
            Image.new("RGB", (64, 36), (i * 40, 20, 90)).save(p, quality=90)
            frames.append(p)
        out = mux.write_mov(frames, 12, os.path.join(d, "m.mov"), 64, 36)
        p = subprocess.run([mux.find_ffmpeg(), "-v", "error", "-i", out, "-f", "null", "-"],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)


@unittest.skipUnless(HAVE, "numpy and PIL")
class Director(unittest.TestCase):
    def test_says_what_the_product_is_and_asks_nobody(self):
        import director
        parts = product()[0]
        sp = director.defaults({"title": "mini_arcade"}, parts)
        self.assertEqual(sp["title"], "Mini arcade")
        self.assertEqual(sp["accent"], "#e5664c")          # the lid: the most colourful part
        self.assertIn("2 Atech modules", sp["summary"])
        self.assertEqual(sp["source"], "defaults")
        # R1783: no reply from an engine styles the video any more
        for gone in ("direct", "prompt", "merge", "parse"):
            self.assertFalse(hasattr(director, gone), gone)
        with open(os.path.join(PROMO, "director.py"), encoding="utf-8") as fh:
            self.assertNotIn("subprocess", fh.read())


@unittest.skipUnless(HAVE, "numpy and PIL")
class Timeline(unittest.TestCase):
    def test_the_video_follows_the_checked_steps(self):
        sc, plan = scene_and_plan()
        # R1786: the cable is a step of its own, after the module it ends at
        self.assertEqual(labels_of(sc, plan), [
            ["Base"], ["motherboard"], ["light_p14"], ["button_p6"], ["motor_cable"],
            ["Shell"], ["Lid"], ["Screw_1", "Screw_2"]])
        self.assertEqual([s.kind for s in plan.steps],
                         ["base", "place", "slide", "slide", "cable", "place", "place",
                          "screw"])
        cable = plan.steps[4]
        self.assertEqual((cable.title, cable.sub),
                         ("Button cable", "From Button to port 6 on the board"))
        self.assertIn("x2", plan.steps[-1].title)
        self.assertEqual(plan.steps[1].sub, "From above")
        self.assertEqual(plan.steps[2].sub, "From the right")       # a person's words

    def test_each_part_comes_from_where_the_check_found(self):
        import numpy as np
        sc, plan = scene_and_plan()
        by = {sc.parts[m["ks"][0]]["label"]: (s, m) for s in plan.steps for m in s.moves}
        for lab, want in (("motherboard", (0, 0, 1)), ("Lid", (0, 1, 0)),
                          ("Screw_1", (0, 0, -1))):
            s, m = by[lab]
            np.testing.assert_allclose(m["from"], want, atol=1e-9)
            self.assertGreater(s.travel, 0)
        # a module slides along its port's own axis whatever the report says
        s, m = by["light_p14"]
        np.testing.assert_allclose(m["from"], (1, 0, 0), atol=1e-9)   # slides in along -X
        # half way through its move it is on its way, along that line only
        s, m = by["Lid"]
        f = int((s.t_in + 0.5 * s.t_move) * plan.fps)
        pose = plan.state(f)["xf"][m["ks"][0]]
        self.assertGreater(pose["t"][1], 1.0)
        self.assertAlmostEqual(pose["t"][0], 0.0)
        self.assertAlmostEqual(pose["t"][2], 0.0)
        self.assertNotIn("R", pose, "a part does not tumble")
        # ... but a screw turns about its own way in
        s, m = by["Screw_1"]
        pose = plan.state(int((s.t_in + 0.4 * s.t_move) * plan.fps))["xf"][m["ks"][0]]
        np.testing.assert_allclose(pose["R"] @ np.array([0, 0, 1.0]), [0, 0, 1], atol=1e-9)

    def test_a_module_goes_into_the_part_that_waits_and_its_cable_is_plugged_in(self):
        """R1786 (Julius, 2026-12-10: "the button at the back is never
        shown how it is put there ... the wires are never shown"). The
        shell waits lifted where its own step brings it from; the eye goes
        into it there; the cable is drawn from the waiting eye down to the
        board; then all of it comes down together."""
        import numpy as np
        import render
        import timeline
        recs, tris = [], []

        def add(rec, lo, hi):
            recs.append(rec)
            tris.append(box(lo, hi))
        add({"label": "Base", "kind": "body", "color": [0.3, 0.3, 0.3]}, (0, 0, 0), (60, 40, 4))
        add({"label": "motherboard", "kind": "board", "name": "Atech board",
             "color": [0.2, 0.2, 0.2]}, (5, 5, 4), (55, 35, 7))
        add({"label": "Shell", "kind": "body", "color": [0.9, 0.5, 0.6]},
            (0, 0, 24), (60, 40, 28))
        add({"label": "eye", "kind": "module", "name": "Distance sensor", "ports": [6],
             "slide_out": 0.0, "color": [0.3, 0.3, 0.3]}, (40, 14, 20), (52, 26, 24))
        add({"label": "eye_cable_p6", "kind": "cable", "cable_of": "eye",
             "cable_to": "Distance sensor", "color": [0.85, 0.85, 0.82]},
            (44, 20, 7), (46, 22, 20))
        T = np.concatenate([t for t, _n in tris])
        N = np.concatenate([n for _t, n in tris])
        sc = render.Scene(recs, T, N, np.cumsum([0] + [len(t) for t, _n in tris]))
        # a report from before R1786: the eye and its cable ride with the shell
        told = [{"title": "Base", "moves": [{"label": "Base", "from": None, "with": []}]},
                {"title": "Atech board",
                 "moves": [{"label": "motherboard", "from": [0, 0, 1], "with": []}]},
                {"title": "Shell", "moves": [{"label": "Shell", "from": [0, 0, 1],
                                              "with": ["eye", "eye_cable_p6"]}]}]
        plan = timeline.Plan(sc, {"title": "Box"}, {"steps": told}, fps=24)
        idx = {p["label"]: i for i, p in enumerate(sc.parts)}
        self.assertEqual([(s.kind, s.title) for s in plan.steps],
                         [("base", "Base"), ("place", "Atech board"), ("fit", "Distance sensor"),
                          ("cable", "Distance sensor cable"), ("place", "Shell")])
        fit, cable, shell = plan.steps[2:]
        self.assertEqual(fit.sub, "Into Shell from below, before Shell goes on")
        self.assertEqual(cable.sub, "From Distance sensor to port 6 on the board")
        lift = fit.lift
        self.assertGreater(lift[2], 10.0)
        self.assertAlmostEqual(float(lift[2]), shell.travel)
        # before the eye's step neither the shell nor the eye is there
        st = plan.state(int((fit.t_in - 0.05) * 24))
        self.assertTrue(st["xf"][idx["Shell"]].get("hidden"))
        self.assertTrue(st["xf"][idx["eye"]].get("hidden"))
        # in it the shell waits lifted, and the eye comes into it from below
        st = plan.state(int((fit.t_in + 0.5 * fit.t_move) * 24))
        np.testing.assert_allclose(st["xf"][idx["Shell"]]["t"], lift)
        eye = st["xf"][idx["eye"]]["t"]
        self.assertLess(eye[2], lift[2] - 1.0)
        self.assertGreater(eye[2], 0.0)
        self.assertTrue(st["xf"][idx["eye_cable_p6"]].get("hidden"))
        # the eye is in: it waits with the shell
        st = plan.state(int((fit.t_end - 0.02) * 24))
        np.testing.assert_allclose(st["xf"][idx["eye"]]["t"], lift)
        # the cable's step: lit, and stretched from the waiting eye to the board
        f = int((cable.t_in + cable.t_move + 0.1) * 24)
        st = plan.state(f)
        self.assertEqual(list(st["glow"]), [idx["eye_cable_p6"]])
        x = st["xf"][idx["eye_cable_p6"]]
        np.testing.assert_allclose(x["t"], lift)
        Tc, _n, O = sc.pose({idx["eye_cable_p6"]: x})[:3]
        P = Tc[O == idx["eye_cable_p6"]].reshape(-1, 3)
        self.assertAlmostEqual(float(P[:, 2].max()), 20.0 + lift[2], places=5)
        self.assertLess(float(P[:, 2].min()), 7.0 + 0.2 * lift[2])
        # its picture rests: the frames of the hold are one drawing
        self.assertEqual(plan.key(f), plan.key(f + 3))
        self.assertIsNone(plan.state(int((shell.t_in + 0.1) * 24)).get("glow"))
        # the shell's step brings all of it down, from exactly where it waited
        st = plan.state(int(shell.t_in * 24))
        np.testing.assert_allclose(st["xf"][idx["Shell"]]["t"], lift, atol=1.0)
        self.assertIsNone(st["fade"], "nothing appears: it was all there, waiting")
        mid = plan.state(int((shell.t_in + 0.5 * shell.t_move) * 24))
        for lab in ("Shell", "eye"):
            self.assertLess(mid["xf"][idx[lab]]["t"][2], lift[2] - 1.0)
            self.assertGreater(mid["xf"][idx[lab]]["t"][2], 0.5)
        np.testing.assert_allclose(mid["xf"][idx["eye_cable_p6"]]["t"],
                                   mid["xf"][idx["Shell"]]["t"])
        self.assertIn("w", mid["xf"][idx["eye_cable_p6"]])
        end = plan.state(int((shell.t_end + 0.01) * 24))
        self.assertEqual(end["xf"], {})
        # a report from after R1786 names the steps itself: the same video
        new = told[:2] + [
            {"title": "Eye", "kind": "fit", "into": "Shell",
             "moves": [{"label": "eye", "from": [0, 0, -1], "with": []}]},
            {"title": "Eye cable", "kind": "cable",
             "moves": [{"label": "eye_cable_p6", "from": None, "with": []}]},
            told[2]]
        again = timeline.Plan(sc, {"title": "Box"}, {"steps": new}, fps=24)
        self.assertEqual([(s.kind, s.title) for s in again.steps],
                         [(s.kind, s.title) for s in plan.steps])

    def test_without_a_report_the_order_is_worked_out(self):
        sc, plan = scene_and_plan(steps=[])
        got = labels_of(sc, plan)
        self.assertEqual(got[0], ["motherboard"])
        self.assertEqual(got[-1], ["Screw_1", "Screw_2"])
        self.assertEqual(plan.steps[-1].kind, "screw")
        self.assertEqual(sorted(x for g in got for x in g),
                         sorted(p["label"] for p in sc.parts))
        self.assertLess(got.index(["Base"]), got.index(["Shell"]))   # from the floor up

    def test_phases(self):
        sc, plan = scene_and_plan()
        n = len(sc.parts)
        intro = plan.state(1)
        self.assertEqual(intro["phase"], "intro")
        self.assertFalse(any(x.get("hidden") for x in intro["xf"].values()))
        empty = plan.state(int((plan.t_asm0 - 0.02) * plan.fps))
        self.assertEqual(empty["phase"], "clear")
        self.assertEqual(sum(1 for x in empty["xf"].values() if x.get("hidden")), n)
        # while the shell goes on: the lid and the screws are not there
        # yet, the board is at home
        shell = [s for s in plan.steps if s.title == "Shell"][0]
        st = plan.state(int((shell.t_in + 0.5 * shell.t_move) * plan.fps))
        idx = {p["label"]: i for i, p in enumerate(sc.parts)}
        self.assertNotIn(idx["motherboard"], st["xf"])
        for lab in ("Lid", "Screw_1", "Screw_2"):
            self.assertTrue(st["xf"][idx[lab]].get("hidden"), lab)
        self.assertEqual(st["step"][1], shell)
        last = plan.state(plan.frames - 1)
        self.assertEqual(last["phase"], "finale")
        self.assertGreater(last["end"], 0.99)
        self.assertEqual(last["xf"], {})
        self.assertGreater(plan.frames, plan.fps * 12)

    def test_a_part_that_appears_fades_in_over_what_was_there(self):
        """The fade is FROM the picture without the new part - and without
        every part of a later step (MEASURED: the tail of step 12 showed
        through step 11's fade)."""
        sc, plan = scene_and_plan()
        idx = {p["label"]: i for i, p in enumerate(sc.parts)}
        lid = [s for s in plan.steps if s.title == "Lid"][0]
        st = plan.state(int(lid.t_in * plan.fps) + 1)
        self.assertIsNotNone(st["fade"])
        a, before = st["fade"]
        self.assertTrue(0 < a < 1)
        self.assertTrue(before[idx["Lid"]].get("hidden"))
        for lab in ("Screw_1", "Screw_2"):
            self.assertTrue(before[idx[lab]].get("hidden"), lab)
            self.assertTrue(st["xf"][idx[lab]].get("hidden"), lab)

    def test_the_camera_goes_where_the_step_shows(self):
        """A screw that comes in from below is watched from below; a part
        from above, from above; and the camera stays put between steps a
        side shows equally well."""
        sc, plan = scene_and_plan()
        by = {s.title.split("  ")[0]: s for s in plan.steps}
        self.assertLess(by["Screw"].cam["el"], 0)
        self.assertGreater(by["Shell"].cam["el"], 0)
        for s in plan.steps:
            self.assertGreaterEqual(s.cam["zoom"], 0.72)
            v = plan.view(s.t_in + 0.5 * s.t_move)
            self.assertAlmostEqual(v["az"], s.cam["az"])
            self.assertAlmostEqual(v["el"], s.cam["el"])
        # the camera moves BEFORE a part appears, never while it travels
        s = by["Screw"]
        self.assertGreater(s.t_cam, 0)
        self.assertNotEqual(plan.view(s.t0 + 0.5 * s.t_cam)["el"], s.cam["el"])

    def test_sabotage_one_camera_for_every_step_is_caught(self):
        import atech_steps
        from unittest import mock
        real = atech_steps.views

        def lazy(steps, bodies, **kw):
            out = real(steps, bodies, **kw)
            return [dict(v, az=32.0, el=20.0) for v in out]
        with mock.patch.object(atech_steps, "views", lazy):
            sc, plan = scene_and_plan()
        screw = [s for s in plan.steps if s.title.startswith("Screw")][0]
        self.assertFalse(screw.cam["el"] < 0)

    def test_held_pictures_are_drawn_once(self):
        import job
        sc, plan = scene_and_plan()
        groups = job.groups(plan)
        self.assertEqual(sorted(f for g in groups for f in g), list(range(plan.frames)))
        self.assertLess(len(groups), plan.frames)
        hold = [g for g in groups if len(g) > 1][0]
        self.assertEqual(plan.key(hold[0]), plan.key(hold[-1]))
        s = plan.steps[2]
        moving = int((s.t_in + 0.4 * s.t_move) * plan.fps)
        self.assertNotEqual(plan.key(moving), plan.key(moving + 1))


@unittest.skipUnless(HAVE, "numpy and PIL")
class Render(unittest.TestCase):
    def test_the_stage_draws_the_product(self):
        import numpy as np
        import render
        import stage
        sc = scene_of()
        for theme in ("light", "dark"):
            env = stage.environment(theme=theme)
            cam = render.camera(sc, 30, 25, 1.2)
            img = render.render(sc, {}, cam, env, 96, 54, 1)
            self.assertEqual(img.shape, (54, 96, 3), theme)
            self.assertTrue(np.isfinite(img).all(), theme)
            self.assertTrue(0.0 <= img.min() and img.max() <= 1.0)
            empty = render.render(sc, {k: {"hidden": True} for k in range(len(sc.parts))},
                                  cam, env, 96, 54, 1)
            self.assertGreater(float(np.abs(img - empty).mean()), 0.01, theme)
        self.assertEqual(list(stage.ENVIRONMENTS), ["studio"])

    def test_light_is_added_in_linear_values_and_keeps_a_colour(self):
        import numpy as np
        import render
        self.assertAlmostEqual(float(render.to_display(render.to_linear(0.5))), 0.5, places=6)
        self.assertAlmostEqual(float(render.to_linear(0.5)), 0.2140, places=3)
        mid = np.array([[0.5, 0.2, 0.3]])
        np.testing.assert_allclose(render.tone(mid), mid, atol=1e-3)   # true below the knee
        hot = render.tone(np.array([[4.0, 1.5, 2.0]]))
        self.assertTrue((hot <= 1.0).all())
        self.assertGreater(hot[0, 0], hot[0, 1])                       # still the same hue

    def test_a_shape_is_lit_from_the_side_and_has_no_outline(self):
        """A cube's top is brighter than the face toward the key light,
        and that one brighter than the face turned away - by light, not by
        an ink line: no pixel of the product is near black."""
        import numpy as np
        import render
        import stage
        T, N = box((0, 0, 0), (40, 40, 40))
        sc = render.Scene([{"label": "Cube", "kind": "body", "color": [0.9, 0.9, 0.9]}], T, N,
                          np.array([0, len(T)]))
        env = stage.environment()
        cam = render.camera(sc, 32, 25, 1.0)
        W, H = 160, 120
        img = render.render(sc, {}, cam, env, W, H, 2)
        key, _fill = stage.lights(cam)
        # the key light stands to the camera's right and above
        self.assertGreater(float(key @ cam["r"]), 0.5)
        self.assertGreater(float(key[2]), 0.5)

        def at(p):
            x, y, _d = render.project_px(cam, sc, W, H, np.array([p], float))
            return float(img[int(round(y[0])), int(round(x[0]))].mean())
        top, toward, away = at((20, 20, 40)), at((20, 0, 20)), at((0, 20, 20))
        self.assertGreater(top - toward, 0.04, (top, toward, away))
        self.assertGreater(toward - away, 0.04, (top, toward, away))
        empty = render.render(sc, {0: {"hidden": True}}, cam, env, W, H, 2)
        body = img[np.abs(img - empty).sum(-1) > 0.3]
        self.assertGreater(float(body.min()), 0.12, "an ink outline would be near black")

    def test_materials_metal_and_see_through(self):
        import numpy as np
        import render
        import stage
        T, N = box((0, 0, 0), (40, 40, 40))
        T2, N2 = box((10, -30, 5), (30, -20, 35))
        recs = [{"label": "Back", "kind": "body", "color": [0.9, 0.2, 0.2]},
                {"label": "Pane", "kind": "body", "color": [0.9, 0.9, 1.0]}]
        TT, NN = np.concatenate([T, T2]), np.concatenate([N, N2])
        starts = np.array([0, len(T), len(T) + len(T2)])
        mats = [render.material((0.9, 0.2, 0.2)), render.material((0.9, 0.9, 1.0), alpha=0.3)]
        M = np.concatenate([np.zeros(len(T), int), np.ones(len(T2), int)])
        env = stage.environment()
        clear = render.Scene(recs, TT, NN, starts, M, mats)
        cam = render.camera(clear, 0, 10, 1.2)
        a = render.render(clear, {}, cam, env, 120, 90, 1)
        mats2 = [mats[0], render.material((0.9, 0.9, 1.0), alpha=1.0)]
        b = render.render(render.Scene(recs, TT, NN, starts, M, mats2), {}, cam, env, 120, 90, 1)
        mid = (slice(40, 55), slice(55, 65))
        # through the clear pane the red box behind it still shows
        self.assertGreater(float(a[mid][..., 0].mean() - a[mid][..., 1].mean()),
                           float(b[mid][..., 0].mean() - b[mid][..., 1].mean()) + 0.15)
        # a rough metal mirrors more of the room than a plastic of its colour
        sc = render.Scene(recs[:1], T, N, np.array([0, len(T)]), np.zeros(len(T), int),
                          [render.material((0.5, 0.5, 0.5), rough=0.3, metal=1.0)])
        n = np.array([[0.0, 0.0, 1.0]])
        vd = np.array([[0.0, -0.6, 0.8]])
        lamps = stage.lights(render.camera(sc, 0, 50))
        _b, shine_metal = render._shade(sc, env, n, vd, np.zeros(1, int), lamps, np.ones(1),
                                        np.zeros(1))
        sc.m_metal[:] = 0.0
        _b, shine_plastic = render._shade(sc, env, n, vd, np.zeros(1, int), lamps, np.ones(1),
                                          np.zeros(1))
        self.assertGreater(float(shine_metal.mean()), 3 * float(shine_plastic.mean()))
        self.assertLess(float(shine_plastic.mean()), 0.12, "a satin plastic is no mirror")

    def test_the_floor_is_the_studio_editors_mat(self):
        import numpy as np
        import stage
        # viewer.js: 10 mm between dots up to a product ~133 mm across,
        # then spread in proportion; never under 40 cells; dot 0.9 mm
        g = stage.grid((100, 60, 40))
        self.assertEqual((g["cell"], g["half"]), (10.0, 200.0))
        self.assertAlmostEqual(g["dot"], 0.9)
        g = stage.grid((400, 100, 50))
        self.assertAlmostEqual(g["cell"], 30.0)
        self.assertAlmostEqual(g["half"], 600.0)
        self.assertAlmostEqual(g["dot"], 2.7)
        g = stage.grid((100, 60, 40))
        on = stage.dots(np.array([0.0, 10.0, 5.0]), np.array([0.0, 0.0, 5.0]), g, 0.1)
        self.assertAlmostEqual(float(on[0]), stage.DOT_OPACITY, places=3)    # a dot in the middle
        self.assertGreater(float(on[1]), 0.5)                                 # the next one
        self.assertEqual(float(on[2]), 0.0)                                   # between dots
        rim = stage.dots(np.array([190.0, 200.0]), np.array([0.0, 0.0]), g, 0.1)
        self.assertTrue((rim < 0.01).all(), "the mat has no edge")
        self.assertEqual(tuple(round(c * 255) for c in stage.DOT_COLOR), (0x6b, 0x72, 0x80))

    def test_the_product_throws_a_shadow_on_the_floor(self):
        import numpy as np
        import render
        import stage
        T, N = box((0, 0, 0), (40, 40, 60))
        sc = render.Scene([{"label": "Tower", "kind": "body", "color": [0.8, 0.8, 0.8]}], T, N,
                          np.array([0, len(T)]))
        env = stage.environment()
        cam = render.camera(sc, 30, 40, 0.8)
        key, _f = stage.lights(cam)
        with_it = stage.backdrop(env, sc, cam, 160, 120, *render._px(cam, sc, 160, 120),
                                 render.Shadow(sc, T, np.zeros(len(T), np.int32), key))
        without = stage.backdrop(env, sc, cam, 160, 120, *render._px(cam, sc, 160, 120),
                                 render.Shadow(sc, T[:0], np.zeros(0, np.int32), key))
        dark = (without - with_it).max(-1)
        self.assertGreater(float(dark.max()), 0.15)
        self.assertLessEqual(float(dark.max()), stage.SHADOW + render.CONTACT + 0.05)
        # from under the floor there is no floor
        low = render.camera(sc, 30, -25, 0.8)
        under = stage.backdrop(env, sc, low, 160, 120, *render._px(low, sc, 160, 120), None)
        grad = stage.backdrop(env, sc, low, 4, 120, 0.001, 2, 60, None)
        np.testing.assert_allclose(under[:, 0], grad[:, 0], atol=1e-9)


@unittest.skipUnless(HAVE, "numpy and PIL")
class Collect(unittest.TestCase):
    def test_materials_reach_the_job(self):
        import numpy as np
        from acadagent import promo_video as pv
        job = tempfile.mkdtemp(prefix="atech-video-test-")
        self.addCleanup(shutil.rmtree, job, True)
        recs, tris = product()
        # the board with a model of its own: two materials, per triangle
        k = [i for i, r in enumerate(recs) if r["kind"] == "board"][0]
        T, N = tris[k]
        gold = pv.gltf_material({"pbrMetallicRoughness": {
            "baseColorFactor": [0.479, 0.323, 0.068, 1], "metallicFactor": 0.85,
            "roughnessFactor": 0.42}})
        glass = pv.gltf_material({"alphaMode": "BLEND", "pbrMetallicRoughness": {
            "baseColorFactor": [0.86, 0.9, 0.93, 0.42], "metallicFactor": 0,
            "roughnessFactor": 0.08}})
        tris[k] = (T, N, np.array([0] * 6 + [1] * 6), [gold, glass])
        self.assertEqual(pv.write_job(job, recs, tris), len(recs))
        import job as J
        sc, parts, _ctx = J.load(job)
        self.assertEqual(len(sc.materials), len(recs) + 1)
        m = sc.M[k]
        self.assertEqual(len(set(m.tolist())), 2)
        self.assertAlmostEqual(sc.m_metal[m[0]], 0.85)
        self.assertAlmostEqual(sc.m_alpha[m[-1]], 0.42)
        lid = [i for i, r in enumerate(recs) if r["label"] == "Lid"][0]
        # a part in one colour: satin plastic of that colour, in linear values
        np.testing.assert_allclose(sc.m_color[sc.M[lid][0]],
                                   [pv._linear(c) for c in (0.9, 0.4, 0.3)])
        self.assertAlmostEqual(sc.m_rough[sc.M[lid][0]], pv.ROUGH)

    def test_near_tangent_faces_shade_as_one_surface(self):
        import numpy as np
        from acadagent import promo_video as pv
        # two flat patches 10 degrees apart share an edge; a third at 90
        a = np.radians(10)
        T = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                      [[0, 0, 0], [0, 1, 0], [-np.cos(a), 0, -np.sin(a)]],
                      [[0, 0, 0], [0, 1, 0], [0, 0, -1]]], float)
        fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        fn /= np.linalg.norm(fn, axis=1)[:, None]
        N = np.repeat(fn[:, None, :], 3, axis=1)
        out = pv.soften(T[:2], N[:2])
        np.testing.assert_allclose(out[0, 0], out[1, 0], atol=1e-9)     # one normal on the seam
        self.assertGreater(float(out[0, 0] @ N[0, 0]), 0.99)
        np.testing.assert_allclose(out[0, 1], N[0, 1])                  # away from it: its own
        sharp = pv.soften(T[[0, 2]], N[[0, 2]])
        np.testing.assert_allclose(sharp[0, 0], N[0, 0])                # a real edge stays one

    def test_the_checked_steps_are_read_from_the_chat_folder(self):
        from acadagent import promo_video as pv
        ws = tempfile.mkdtemp(prefix="atech-video-ws-")
        self.addCleanup(shutil.rmtree, ws, True)
        self.assertEqual(pv.checked_steps(ws), [])
        with open(os.path.join(ws, pv.CHECK_REPORT), "w") as fh:
            json.dump({"steps": CHECKED}, fh)
        got = pv.checked_steps(ws, [r["label"] for r in product()[0]])
        self.assertEqual([s["title"] for s in got], [s["title"] for s in CHECKED])
        self.assertEqual(got[1]["moves"][0]["from"], [0, 0, 1])
        # a report of another design is not this design's assembly
        self.assertEqual(pv.checked_steps(ws, ["Hull", "Deck", "Mast"]), [])
        with open(os.path.join(ws, pv.CHECK_REPORT), "w") as fh:
            fh.write("not json")
        self.assertEqual(pv.checked_steps(ws), [])


@unittest.skipUnless(HAVE, "numpy and PIL")
class Job(unittest.TestCase):
    def test_tiny_job_end_to_end(self):
        from acadagent import promo_video as pv
        job = tempfile.mkdtemp(prefix="atech-video-test-")
        self.addCleanup(shutil.rmtree, job, True)
        recs, tris = product()
        self.assertEqual(pv.write_job(job, recs, tris), len(recs))
        ctx = {"title": "Tiny box", "size": [96, 54], "supersample": 1, "fps": 4,
               "workers": 2, "interpreter": [sys.executable], "steps": CHECKED,
               "theme": "dark", "out_base": os.path.join(job, "tiny")}
        with open(os.path.join(job, "context.json"), "w") as fh:
            json.dump(ctx, fh)
        p = subprocess.run([sys.executable, os.path.join(PROMO, "job.py"), job],
                           capture_output=True, text=True, timeout=600)
        with open(os.path.join(job, "result.json")) as fh:
            res = json.load(fh)
        self.assertTrue(res.get("ok"), res.get("error") or p.stderr)
        self.assertTrue(os.path.getsize(res["path"]) > 1000)
        self.assertTrue(res["path"].endswith((".mp4", ".mov")))
        self.assertEqual(res["steps"], len(CHECKED) + 1)               # + the cable's
        self.assertFalse(os.path.isdir(os.path.join(job, "frames")))   # cleaned up
        with open(os.path.join(job, "steps.json")) as fh:
            told = json.load(fh)
        self.assertEqual([s["title"].split("  ")[0] for s in told
                          if s["title"] != "Button cable"],
                         [s["title"] for s in CHECKED])


class OnlyOnAPress(unittest.TestCase):
    """R1782: no build makes a video; the button does."""

    def _src(self, name):
        with open(os.path.join(PKG, name), encoding="utf-8") as fh:
            return fh.read()

    def test_no_setting_and_no_start_after_a_build(self):
        from acadagent import settings
        for key in ("assembly_video", "assembly_video_claude"):
            self.assertNotIn(key, settings.DEFAULTS)
        panel = self._src("panel.py")
        for gone in ("_video_after_build", "_video_due", "promo_video.enabled"):
            self.assertNotIn(gone, panel)
        pv = self._src("promo_video.py")
        for gone in ("def enabled", "director_argv", "claude_cli"):
            self.assertNotIn(gone, pv)
        self.assertEqual(panel.count("self._videos().start("), 1)       # make_video's

    def test_the_button_is_on_the_bar_by_name(self):
        from acadagent import export_tools, shell
        self.assertIn("video", shell.TOOL_INLINE)
        for _k, _label, keys in shell.TOOL_MENUS:
            self.assertNotIn("video", keys)
        self.assertEqual(export_tools.VIDEO_TEXT, "Assembly video")
        self.assertIn("only", export_tools.VIDEO_TIP)
        self.assertIn('("Assembly video", video)', self._src("panel.py"))


if __name__ == "__main__":
    unittest.main()
