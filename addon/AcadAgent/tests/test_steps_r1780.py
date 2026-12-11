"""R1780 / R1781: the agent LOOKS at what it built, a bounded number of times.

Julius, 2026-12-10, on a product whose smooth shell had "little leftover
bits sticking out": "I suspect a lot of these smaller issues are due to
the agent not really seeing the spatial relationships of all parts ...
letting it take actual pictures of the product will remedy that", and of
the assembly: "it should perform them step by step and actually look at
what each partial result is"; then: "forcing the agent to actually look
at the build and then edit -> iterate is a good pattern, with some limits
on number of iterations so that it does not loop forever".

  Steps    atech_steps: the plan's order as steps (what moves, from where,
           what rides along), and for each the side that shows it
  Pictures review.draw_looks / draw_steps: the six sides at full size and
           the assembly one step to a panel
  Rounds   atech_levels: after the last stage Prompt2Product sends the
           agent to look, at most LOOK_ROUNDS times, and stops as soon as
           a round changes nothing
  Check    (needs freecadcmd) ./check on a real build writes the pictures
           and the steps once the build is past Form and Build and passes

No FreeCAD for the first three: boxes of twelve triangles. Each block has
a sabotage test: the fix broken on purpose, the check seen to fail.

    cd addon/AcadAgent/tests && <built python> -m unittest -v test_steps_r1780
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, "..", "acadagent"))
KIT = os.path.join(PKG, "agent_kit")
for p in (KIT, os.path.dirname(PKG)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import numpy as np
    import PIL  # noqa: F401
    HAVE = True
except ImportError:                                       # pragma: no cover
    HAVE = False

import atech_levels as lv  # noqa: E402


def box(lo, hi):
    """Triangles (12, 3, 3) of an axis-aligned box, outward normals."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    T = []
    for a, b, c, d in quads:
        T += [[v[a], v[b], v[c]], [v[a], v[c], v[d]]]
    return np.array(T)


def tray(lo, hi, wall=3.0):
    """An open-topped tray: a floor and four walls."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    return np.concatenate([
        box((x0, y0, z0), (x1, y1, z0 + wall)),
        box((x0, y0, z0), (x0 + wall, y1, z1)), box((x1 - wall, y0, z0), (x1, y1, z1)),
        box((x0, y0, z0), (x1, y0 + wall, z1)), box((x0, y1 - wall, z0), (x1, y1, z1))])


def product():
    """A tray, a board in it, a module that slides into the board, a
    cabled sensor in the lid with its ribbon, the lid, two feet pressed in
    from below (the plan does not list them) and two screws from above."""
    return {
        "Tray": {"T": tray((0, 0, 0), (100, 60, 30)), "kind": "body"},
        "board": {"T": box((20, 15, 4), (80, 45, 7)), "kind": "board"},
        "knob": {"T": box((30, 20, 7), (42, 32, 15)), "kind": "module", "slide": (1, 0, 0),
                 "ports": [3]},
        "eye": {"T": box((60, 22, 26), (72, 34, 30)), "kind": "module", "holder": "Lid",
                "ports": [7]},
        "eye_cable": {"T": box((64, 30, 8), (66, 32, 26)), "kind": "cable", "cable_of": "eye"},
        "Lid": {"T": box((0, 0, 30), (100, 60, 34)), "kind": "body"},
        "Foot_1": {"T": box((10, 10, -3), (16, 16, 1)), "kind": "body"},
        "Foot_2": {"T": box((84, 44, -3), (90, 50, 1)), "kind": "body"},
        "Screw_1": {"T": box((4, 4, 26), (6, 6, 36)), "kind": "body"},
        "Screw_2": {"T": box((94, 54, 26), (96, 56, 36)), "kind": "body"},
    }


ORDER = [("Tray", ["Tray"]), ("Atech board", ["board"]), ("Knob", ["knob"]), ("Lid", ["Lid"])]
DIRS = {"board": "+Z", "Lid": "+Z"}


@unittest.skipUnless(HAVE, "numpy and PIL")
class Steps(unittest.TestCase):
    def setUp(self):
        import atech_steps
        self.S = atech_steps
        self.B = product()
        self.steps = atech_steps.build(self.B, ORDER, DIRS)

    def by(self, title):
        return [s for s in self.steps if s["title"] == title][0]

    def test_the_plans_order_then_what_it_left_out_screws_last(self):
        self.assertEqual([[m["label"] for m in s["moves"]] for s in self.steps],
                         [["Tray"], ["board"], ["knob"], ["eye"], ["eye_cable"], ["Lid"],
                          ["Foot_1", "Foot_2"], ["Screw_1", "Screw_2"]])
        self.assertEqual([s["n"] for s in self.steps], [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual([s["kind"] for s in self.steps],
                         ["base", "place", "slide", "fit", "cable", "place", "place", "screw"])

    def test_where_each_part_comes_from(self):
        self.assertIsNone(self.by("Tray")["moves"][0]["from"])          # the base is put down
        self.assertEqual(self.by("Atech board")["moves"][0]["from"], (0.0, 0.0, 1.0))
        # a module that slides INTO its port along +X comes from -X
        self.assertEqual(self.by("Knob")["moves"][0]["from"], (-1.0, -0.0, -0.0))
        # what the plan leaves out is measured here: the feet go in from below
        for m in self.by("Foot")["moves"]:
            self.assertEqual(m["from"], (0.0, 0.0, -1.0))
            self.assertTrue(m["measured"])
        # a screw comes in along its own length
        for m in self.by("Screw")["moves"]:
            self.assertAlmostEqual(abs(m["from"][2]), 1.0, places=6)

    def test_a_cabled_module_goes_into_its_holder_and_is_plugged_in_before_it_goes_on(self):
        """R1786: the module and its ribbon are steps of their own, shown
        while the part that holds them waits where it will come from; that
        part's step then brings all of it on together."""
        fit, cable, lid = self.by("Eye"), self.by("Eye cable"), self.by("Lid")
        self.assertEqual(fit["into"], "Lid")
        self.assertEqual(fit["stage"], {"holder": "Lid", "dir": (0.0, 0.0, 1.0),
                                        "shown": ["Lid"]})
        # the eye sits under the lid: it goes into it from below, measured
        self.assertEqual(fit["moves"][0]["from"], (0.0, 0.0, -1.0))
        self.assertTrue(fit["moves"][0]["measured"])
        self.assertEqual(cable["joins"], {"module": "eye", "ports": [7]})
        self.assertEqual(cable["stage"]["shown"], ["Lid", "eye"])
        self.assertIsNone(cable["moves"][0]["from"])
        self.assertEqual(lid["moves"][0]["with"], ["eye", "eye_cable"])
        self.assertEqual(self.S.labels_of(lid), ["Lid", "eye", "eye_cable"])
        # every part is put on in exactly one step of its own
        moved = [m["label"] for s in self.steps for m in s["moves"]]
        self.assertEqual(sorted(moved), sorted(self.B))

    def test_where_the_holder_waits_and_how_the_cable_reaches_it(self):
        plan = self.S.lifts(self.steps, self.B, 60.0)
        by = {s["title"]: p for s, p in zip(self.steps, plan)}
        lift = by["Eye"][1]
        self.assertIsNotNone(lift)
        np.testing.assert_allclose(lift[:2], 0.0)
        # the lid waits exactly where its own step then brings it from ...
        self.assertAlmostEqual(float(lift[2]), by["Lid"][0])
        np.testing.assert_allclose(by["Eye cable"][1], lift)
        self.assertIsNone(by["Lid"][1])
        self.assertIsNone(by["Atech board"][1])
        # ... far enough off that the eye, coming into it from below,
        # starts clear of the product
        self.assertGreater(float(lift[2]), by["Eye"][0])
        # the cable gives along its length: all of the lift at the module,
        # next to none at the board
        cable = self.B["eye_cable"]["T"].reshape(-1, 3)
        w = self.S.stretch(cable, self.B["eye"]["T"], self.B["board"]["T"])
        self.assertAlmostEqual(float(w[cable[:, 2] >= 26].min()), 1.0)
        self.assertLess(float(w[cable[:, 2] <= 8].max()), 0.1)

    def test_a_module_down_a_well_starts_outside_the_part(self):
        """A light dropped down a chimney of the shell: its own length
        above its place it is still down the chimney, unseen (MEASURED on
        a robot). When its way is free it starts outside the part; when
        it is not, it is not drawn coming through a wall."""
        B = {"Shell": {"T": box((0, 0, 0), (60, 60, 50)), "kind": "body"},
             "glow": {"T": box((20, 20, 10), (40, 40, 14)), "kind": "module"}}
        step = {"kind": "fit", "into": "Shell", "moves": [
            {"label": "glow", "from": (0.0, 0.0, 1.0), "blocked_mm2": 0.0}]}
        free = self.S.travel(step, B, 60.0)
        self.assertGreater(free, 40.0)                  # 50 - 10: its underside clears the top
        step["moves"][0]["blocked_mm2"] = 188.0
        self.assertLess(self.S.travel(step, B, 60.0), 20.0)
        step["moves"][0]["blocked_mm2"] = None          # not measured: as any part
        self.assertLess(self.S.travel(step, B, 60.0), 20.0)
        # what ./check measured comes back with a step read from its report
        steps = self.S.build(self.B, ORDER, dict(DIRS, eye=(0, 0, -1)), blocked={"eye": 0.0})
        eye = [s for s in steps if s["title"] == "Eye"][0]["moves"][0]
        self.assertEqual((eye["from"], eye["blocked_mm2"]), ((0.0, 0.0, -1.0), 0.0))

    def test_a_holder_that_stands_in_its_place_takes_its_modules_there(self):
        """The first part is put down, not brought in: a module it holds
        goes into it where it stands, after it."""
        B = product()
        B["eye"]["holder"] = "Tray"
        steps = self.S.build(B, ORDER, DIRS)
        self.assertEqual([m["label"] for s in steps[:2] for m in s["moves"]], ["Tray", "eye"])
        fit = steps[1]
        self.assertEqual((fit["kind"], fit["into"]), ("fit", "Tray"))
        self.assertNotIn("stage", fit)
        # its cable waits for the board
        self.assertEqual([s["title"] for s in steps[2:4]], ["Atech board", "Eye cable"])
        self.assertNotIn("stage", steps[3])
        self.assertTrue(all(p[1] is None for p in self.S.lifts(steps, B, 60.0)))

    def test_a_given_way_in_may_be_a_vector(self):
        steps = self.S.build(self.B, ORDER, {"Lid": [0, 3, 0], "board": "+Z"})
        lid = [s for s in steps if s["title"] == "Lid"][0]["moves"][0]
        self.assertEqual(lid["from"], (0.0, 1.0, 0.0))
        self.assertTrue(lid["measured"])

    def test_captions(self):
        self.assertEqual(self.S.caption(self.by("Atech board"), 8),
                         "2 of 8  Atech board - from above")
        self.assertEqual(self.S.caption(self.by("Lid"), 8),
                         "6 of 8  Lid - from above, with eye, eye_cable")
        # for a person: the sides in plain words, the ribbon not named
        self.assertEqual(self.S.caption(self.by("Lid"), 8, plain=True, names={"eye": "Eye"}),
                         "6 of 8  Lid - from above, with Eye")
        self.assertEqual(self.S.caption(self.by("Knob"), 8), "3 of 8  Knob - from the left (-X)")
        self.assertEqual(self.S.caption(self.by("Knob"), 8, plain=True),
                         "3 of 8  Knob - from the left")
        # R1786: a module into its holder, and its cable
        self.assertEqual(self.S.caption(self.by("Eye"), 8),
                         "4 of 8  Eye - into Lid from below, before Lid goes on")
        self.assertEqual(self.S.caption(self.by("Eye cable"), 8),
                         "5 of 8  Eye cable - from Eye to port 7 on the board")
        # in a picture a sideways way in is named as the picture shows it:
        # the knob comes from -X, which is the right of a picture taken
        # from behind the product
        back = self.S.direction(180.0, 20.0)
        self.assertEqual(self.S.caption(self.by("Knob"), 8, plain=True, view=back),
                         "3 of 8  Knob - from the right")
        self.assertEqual(self.S.words((0, -1, 0), True, view=self.S.direction(0.0, 20.0)),
                         "from the front")
        self.assertEqual(self.S.words((0, 0, 1), True, view=back), "from above")
        # for the agent, a way in that is not free says so
        hit = dict(self.by("Lid"), moves=[dict(self.by("Lid")["moves"][0], blocked_mm2=188.0)])
        self.assertIn("NOT a free way in: it passes through 188 mm2",
                      self.S.caption(hit, 8))
        self.assertNotIn("NOT a free", self.S.caption(hit, 8, plain=True))
        self.assertIn("x2", self.S.caption(self.by("Foot")))
        self.assertIn("from below", self.S.caption(self.by("Foot")))
        self.assertIn("everything else goes onto", self.S.caption(self.by("Tray")))

    def test_without_a_plan_the_order_and_the_holder_are_worked_out(self):
        B = product()
        del B["eye"]["holder"]
        self.assertEqual(self.S.guess_holders(B), {"eye": "Lid"})
        order = self.S.guess_order(B)
        self.assertEqual(order[0][1], ["board"])
        self.assertEqual(order[1][1], ["knob"])
        flat = [x for _t, labs in order for x in labs]
        self.assertLess(flat.index("Tray"), flat.index("Lid"))          # from the floor up
        self.assertNotIn("Screw_1", flat)                                # build() adds them last

    def test_each_step_is_watched_from_the_side_that_shows_it(self):
        views = self.S.views(self.steps, self.B)
        self.assertEqual(len(views), len(self.steps))
        by = {s["title"]: v for s, v in zip(self.steps, views)}
        # the feet go in under the tray: only from below are they seen
        self.assertLess(by["Foot"]["el"], 0)
        # the board drops into an open tray: from above, never from below
        self.assertGreater(by["Atech board"]["el"], 0)
        # the knob moves along X: the line of sight is not along X
        self.assertLess(abs(by["Knob"]["v"][0]), 0.8)
        for v in views:
            self.assertGreater(v["seen"], 0.5)
            self.assertGreater(v["radius"], 0)
        # the camera stays where it was when that side shows the step as
        # well as any other: the first part can be watched from anywhere
        for az in (120.0, 240.0):
            first = self.S.views(self.steps[:1], self.B, prev=self.S.direction(az, 32.0))[0]
            self.assertEqual((first["az"], first["el"]), (az, 32.0))

    def test_sabotage_ignoring_what_is_in_the_way_is_caught(self):
        """With the tray counted as hiding nothing (it has no surface),
        the feet under it are seen from above as well as from below, and
        the side that costs nothing (above) wins."""
        feet = [s for s in self.steps if s["title"] == "Foot"]
        blind = {k: dict(v, T=v["T"][:0]) if k == "Tray" else v for k, v in self.B.items()}
        self.assertGreater(self.S.views(feet, blind)[0]["el"], 0)
        at = [s["title"] for s in self.steps].index("Foot")
        self.assertLess(self.S.views(self.steps, self.B)[at]["el"], 0)

    def test_a_module_in_a_waiting_holder_is_watched_from_its_open_side(self):
        """The eye goes in under the lid, and the lid waits lifted: only
        from below is it seen (MEASURED on a robot: with the lid outside
        the depth pictures every side counted as showing it)."""
        views = self.S.views(self.steps, self.B)
        by = {s["title"]: v for s, v in zip(self.steps, views)}
        self.assertLess(by["Eye"]["el"], 0)
        self.assertGreater(by["Eye"]["seen"], 0.5)
        self.assertGreater(by["Eye"]["lift"][2], 0)
        self.assertIsNone(by["Lid"]["lift"])
        self.assertAlmostEqual(by["Lid"]["travel"], by["Eye"]["lift"][2])


@unittest.skipUnless(HAVE, "numpy and PIL")
class Pictures(unittest.TestCase):
    def setUp(self):
        import atech_steps
        import review
        self.S, self.R = atech_steps, review
        self.B = product()
        self.out = tempfile.mkdtemp(prefix="atech-r1780-")
        self.addCleanup(shutil.rmtree, self.out, True)
        cols = {"Tray": (0.9, 0.8, 0.6), "Lid": (0.9, 0.4, 0.5)}
        Ts, Ns, O, labels, kinds, colors = [], [], [], [], [], []
        for k, (lab, b) in enumerate(self.B.items()):
            T = b["T"]
            n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            n /= np.linalg.norm(n, axis=1)[:, None]
            Ts.append(T)
            Ns.append(np.repeat(n[:, None, :], 3, axis=1))
            O.append(np.full(len(T), k, np.int32))
            labels.append(lab)
            kinds.append(b["kind"])
            colors.append(cols.get(lab, (0.5, 0.5, 0.55)))
        T = np.concatenate(Ts)
        P = T.reshape(-1, 3)
        self.scene = {"T": T, "N": np.concatenate(Ns), "obj": np.concatenate(O),
                      "colors": np.array(colors, float), "labels": labels, "kinds": kinds,
                      "problem": np.zeros(len(labels), bool), "min": P.min(0), "max": P.max(0)}

    def test_six_sides_each_a_picture_of_its_own(self):
        from PIL import Image
        got = self.R.draw_looks(None, self.out, scene=self.scene, size=(400, 300), threads=1)
        self.assertEqual(sorted(got["files"]),
                         ["back", "bottom", "front", "left", "right", "top"])
        for key, path in got["files"].items():
            self.assertEqual(os.path.basename(path), "look_%s.png" % key)
            self.assertEqual(Image.open(path).size, (400, 300))
        # the product fills its picture: the wide side spans most of the width
        im = np.asarray(Image.open(got["files"]["front"]).convert("RGB"), float)
        bg = im[2, 2]
        on = np.abs(im - bg).sum(-1) > 60
        cols = np.nonzero(on.any(0))[0]
        self.assertGreater(cols[-1] - cols[0], 0.75 * 400)
        # top and bottom differ (the feet are under it, the lid on top)
        a = np.asarray(Image.open(got["files"]["top"]), float)
        b = np.asarray(Image.open(got["files"]["bottom"]), float)
        self.assertGreater(float(np.abs(a - b).mean()), 1.0)
        self.assertEqual(self.R.LOOK_SIZE, (1500, 1125))               # what ./check draws

    def test_the_steps_one_to_a_panel(self):
        from PIL import Image
        steps = self.S.build(self.B, ORDER, DIRS)
        views = self.S.views(steps, self.B)
        got = self.R.draw_steps(None, steps, views, self.out, scene=self.scene,
                                size=(320, 240), threads=1)
        self.assertEqual(got["steps"], 8)
        self.assertEqual([os.path.basename(p) for p in got["files"]],
                         ["steps_1.png", "steps_2.png"])
        self.assertEqual(Image.open(got["files"][0]).size, (640, 480))   # four panels
        self.assertEqual(Image.open(got["files"][1]).size, (640, 480))   # the last four

        def moving(im, row, col):
            panel = im[240 * row:240 * row + 240, 320 * col:320 * col + 320]
            return float((np.abs(panel - np.array(self.R.MOVING)).sum(-1) < 0.45).mean())
        im = np.asarray(Image.open(got["files"][0]).convert("RGB"), float) / 255.0
        im2 = np.asarray(Image.open(got["files"][1]).convert("RGB"), float) / 255.0
        # the part a step puts on is drawn in the moving colour
        orange = moving(im2, 0, 1)                                     # step 6: the lid
        self.assertGreater(orange, 0.02)
        # ... and what is already in place is not
        self.assertLess(moving(im, 0, 1), orange)                      # step 2: the board
        # R1786: the eye going into the lid that waits, and its cable, are
        # pictures of their own with the moving part in them
        self.assertGreater(moving(im, 1, 1), 0.001)                    # step 4: the eye
        self.assertGreater(moving(im2, 0, 0), 0.0005)                  # step 5: its cable

    def test_what_waits_is_drawn_where_it_waits(self):
        """In the eye's step the lid is not on the tray: it is drawn
        lifted, and the cable's step draws the cable up to it."""
        steps = self.S.build(self.B, ORDER, DIRS)
        views = self.S.views(steps, self.B)
        lab_k = {lab: k for k, lab in enumerate(self.scene["labels"])}
        at = [s["title"] for s in steps].index("Eye")
        before = [lab_k[x] for s in steps[:at] for x in self.S.labels_of(s)]
        sc, arrows, _fit = self.R._step_scene(self.scene, steps[at], views[at],
                                              {"placed": before, "cable_of": {}})
        lift = views[at]["lift"][2]
        lid = sc["T"][sc["obj"] == lab_k["Lid"]].reshape(-1, 3)
        self.assertAlmostEqual(float(lid[:, 2].min()), 30.0 + lift)
        self.assertEqual(len(arrows), 1)
        self.assertAlmostEqual(arrows[0][1][2], 28.0 + lift)           # the eye's place, lifted
        self.assertLess(arrows[0][0][2], arrows[0][1][2])              # it comes up from below
        cb = at + 1
        before = [lab_k[x] for s in steps[:cb] for x in self.S.labels_of(s)]
        sc, _a, _f = self.R._step_scene(self.scene, steps[cb], views[cb],
                                        {"placed": before, "cable_of": {"eye_cable": "eye"}})
        cable = sc["T"][sc["obj"] == lab_k["eye_cable"]].reshape(-1, 3)
        self.assertAlmostEqual(float(cable[:, 2].max()), 26.0 + lift)  # at the waiting eye
        self.assertLess(float(cable[:, 2].min()), 8.0 + 0.1 * lift)    # still at the board

    def test_no_more_sheets_than_the_limit(self):
        steps = self.S.build(self.B, ORDER, DIRS)
        views = self.S.views(steps, self.B)
        with mock.patch.object(self.R, "STEPS_MAX", 4):
            got = self.R.draw_steps(None, steps, views, self.out, scene=self.scene,
                                    size=(160, 120), threads=1)
        self.assertEqual((got["steps"], got["left_out"], len(got["files"])), (4, 4, 1))

    def test_an_old_checks_pictures_are_cleared(self):
        for name in ("look_front.png", "steps_3.png", "review_Lid.png", "review.png",
                     "check.png", "notes.png"):
            open(os.path.join(self.out, name), "w").close()
        self.R.clear(self.out)
        self.assertEqual(sorted(os.listdir(self.out)), ["check.png", "notes.png"])


class Rounds(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1781-")
        self.addCleanup(shutil.rmtree, self.ws, True)
        self.model("a = 1\n")

    def model(self, text):
        with open(os.path.join(self.ws, "model.py"), "w") as fh:
            fh.write(text)

    def pictures(self, steps=2):
        for k in lv.LOOK_SIDES:
            open(os.path.join(self.ws, "look_%s.png" % k), "w").close()
        for i in range(steps):
            open(os.path.join(self.ws, "steps_%d.png" % (i + 1)), "w").close()

    def test_after_the_last_stage_the_agent_is_sent_to_look(self):
        self.pictures(steps=11)
        lv.write(self.ws, lv.COUNT)
        msg = lv.advance(self.ws)
        self.assertTrue(msg.startswith("LOOK IT OVER - round 1 of %d" % lv.LOOK_ROUNDS))
        self.assertTrue(lv.is_level_turn(msg), "it is Prompt2Product's message, not the user's")
        self.assertTrue(lv.is_look_turn(msg))
        for k in lv.LOOK_SIDES:
            self.assertIn("look_%s.png" % k, msg)
        # the step sheets in their own order, not the alphabet's
        self.assertIn("steps_9.png, steps_10.png, steps_11.png", msg)
        for word in ("Read EVERY", "sticks out", "Measure", "change nothing"):
            self.assertIn(word, msg)
        state = lv.read(self.ws)
        self.assertEqual((state["level"], state["look"]["round"]), (lv.COUNT, 1))

    def test_a_round_that_changes_nothing_ends_it(self):
        self.pictures()
        lv.write(self.ws, lv.COUNT)
        self.assertIsNotNone(lv.advance(self.ws))
        self.assertIsNone(lv.advance(self.ws))            # model.py as it was
        self.assertIsNone(lv.read(self.ws), "the ladder is over")

    def test_no_more_rounds_than_the_limit(self):
        self.pictures()
        lv.write(self.ws, lv.COUNT)
        sent = []
        for i in range(lv.LOOK_ROUNDS + 3):
            msg = lv.advance(self.ws)
            if msg is None:
                break
            sent.append(msg)
            self.model("a = %d\n" % (i + 2))               # every round changes it
        self.assertEqual(len(sent), lv.LOOK_ROUNDS)
        self.assertTrue(sent[-1].startswith(
            "LOOK IT OVER - round %d of %d" % (lv.LOOK_ROUNDS, lv.LOOK_ROUNDS)))
        self.assertIn("again", sent[-1])
        self.assertTrue(all(lv.is_look_turn(m) for m in sent))
        self.assertIsNone(lv.read(self.ws))

    def test_no_pictures_no_round_and_the_switch(self):
        lv.write(self.ws, lv.COUNT)
        self.assertIsNone(lv.advance(self.ws))            # ./check drew nothing
        self.pictures()
        lv.write(self.ws, lv.COUNT)
        with mock.patch.dict(os.environ, {lv.LOOK_ROUNDS_ENV: "0"}):
            self.assertIsNone(lv.advance(self.ws))
        lv.write(self.ws, lv.COUNT)
        with mock.patch.dict(os.environ, {lv.LOOK_ROUNDS_ENV: "1"}):
            self.assertIn("round 1 of 1", lv.advance(self.ws))
            self.model("a = 9\n")
            self.assertIsNone(lv.advance(self.ws))

    def test_a_stage_before_the_last_goes_on_as_before(self):
        self.pictures()
        lv.write(self.ws, 1)
        msg = lv.advance(self.ws)
        self.assertFalse(lv.is_look_turn(msg))
        self.assertEqual(lv.read(self.ws)["level"], 2)
        self.assertNotIn("look", lv.read(self.ws))

    def test_a_stopped_round_is_taken_up_again(self):
        self.pictures()
        lv.write(self.ws, lv.COUNT)
        first = lv.advance(self.ws)
        self.assertEqual(lv.look_again(self.ws), first)
        lv.write(self.ws, lv.COUNT)
        self.assertIsNone(lv.look_again(self.ws))         # no round runs

    def test_sabotage_without_the_unchanged_check_it_never_stops_early(self):
        self.pictures()
        lv.write(self.ws, lv.COUNT)
        with mock.patch.object(lv, "_model_sha", lambda ws: None):
            n = 0
            while lv.advance(self.ws) is not None:
                n += 1
        self.assertEqual(n, lv.LOOK_ROUNDS, "only the limit stops it then")

    def test_the_words_carry_no_time_pressure_and_no_product_rule(self):
        text = lv.look_message(1, 2, ["look_front.png"], ["steps_1.png"]) \
            + lv.look_message(2, 2, ["look_front.png"], ["steps_1.png"])
        for word in ("minute", "min ", "quick", "hurry", "TIME", "wheel", "car "):
            self.assertNotIn(word, text)

    def test_the_chat_names_the_turn(self):
        with open(os.path.join(PKG, "panel.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('"Looking it over (%s of %s)"', src)
        self.assertIn("LOOK IT OVER - round", src)


def _fc():
    try:
        from acadagent import sandbox
        return sandbox.find_freecadcmd()
    except Exception:                                      # noqa: BLE001
        return os.environ.get("ATECH_FREECADCMD")


MODEL = '''
import FreeCAD as App
import Part
doc = App.ActiveDocument
def add(name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o
# a stand and a peg that stands 10 mm deep in its hole
stand = Part.makeBox(60, 40, 20).cut(Part.makeCylinder(5.1, 10, App.Vector(30, 20, 10)))
add("Stand", stand)
add("Peg", Part.makeCylinder(5, 40, App.Vector(30, 20, 10)))
doc.recompute()
'''


@unittest.skipUnless(HAVE and _fc(), "numpy, PIL and freecadcmd (set ATECH_FREECADCMD)")
class Check(unittest.TestCase):
    """./check itself, on a stand with a peg in it."""

    def run_check(self, stage=None, off=False, extra=None):
        ws = tempfile.mkdtemp(prefix="atech-r1780-ws-")
        self.addCleanup(shutil.rmtree, ws, True)
        with open(os.path.join(ws, "model.py"), "w") as fh:
            fh.write(MODEL)
        if stage:
            with open(os.path.join(ws, ".atech_stage.json"), "w") as fh:
                json.dump({"stage": stage, "level": 1}, fh)
        env = dict(os.environ, ATECH_CHECK_SCRIPT=os.path.join(ws, "model.py"),
                   ATECH_CHECK_PNG=os.path.join(ws, "check.png"), ATECH_CHECK_TIMEOUT="300",
                   QT_QPA_PLATFORM="offscreen")
        if off:
            env["ATECH_LOOKS_OFF"] = "1"
        env.update(extra or {})
        p = subprocess.run([_fc(), os.path.join(KIT, "check.py")], env=env, cwd=ws,
                           capture_output=True, text=True, timeout=900)
        out = p.stdout + p.stderr
        res = None
        for line in reversed(out.splitlines()):
            if line.startswith("ATECH_CHECK="):
                res = json.loads(line[len("ATECH_CHECK="):])
                break
        return ws, res, out

    def test_a_passing_build_gets_its_pictures_and_its_steps(self):
        ws, res, out = self.run_check()
        self.assertIn("CHECK PASS", out, out[-1500:])
        names = sorted(n for n in os.listdir(ws) if n.endswith(".png"))
        for k in lv.LOOK_SIDES:
            self.assertIn("look_%s.png" % k, names)
        self.assertIn("steps_1.png", names)
        self.assertIn("\nLOOK look_front.png look_back.png", out)
        self.assertIn("\nSTEPS steps_1.png", out)
        steps = res["steps"]
        self.assertEqual([[m["label"] for m in s["moves"]] for s in steps], [["Stand"], ["Peg"]])
        self.assertEqual(steps[0]["kind"], "base")
        self.assertEqual(steps[1]["moves"][0]["from"], [0.0, 0.0, 1.0])   # the peg: from above
        self.assertIn("az", steps[1]["view"])
        # ... which is what the rounds then send the agent to
        self.assertEqual(lv.look_files(ws),
                         (["look_%s.png" % k for k in lv.LOOK_SIDES], ["steps_1.png"]))

    def test_a_check_short_of_time_leaves_the_pictures_out_and_says_so(self):
        """The agent waits a limited time for ./check; the pictures never
        turn a passing check into an unfinished one."""
        ws, res, out = self.run_check(extra={"ATECH_CHECK_PATIENCE": "60"})
        self.assertIn("CHECK PASS", out, out[-1500:])
        self.assertFalse([n for n in os.listdir(ws) if n.startswith(("look_", "steps_"))])
        self.assertIn("\nLOOK not drawn: the computer was busy", out)
        self.assertEqual(len(res["steps"]), 2, "the steps are still worked out")

    def test_not_while_the_shape_is_still_being_formed_and_the_switch(self):
        ws, _res, out = self.run_check(stage="form")
        self.assertFalse([n for n in os.listdir(ws) if n.startswith(("look_", "steps_"))])
        self.assertNotIn("\nLOOK ", out)
        ws, res, out = self.run_check(off=True)
        self.assertFalse([n for n in os.listdir(ws) if n.startswith(("look_", "steps_"))])
        self.assertNotIn("steps", res)


if __name__ == "__main__":
    unittest.main()
