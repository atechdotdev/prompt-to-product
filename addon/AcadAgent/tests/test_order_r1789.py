"""R1789: the order of assembly is the plan's where it can be followed, a
way in that is free comes before one a snap allows, and what a step is
about can be seen.

Julius, 2026-12-11, on the assembly video of a robot: "The green button
cannot be placed floating in the air during assembly ... the actual atech
button is put in place before the green button on top of it which won't
work in practice"; "the ring at the bottom should also slide in from the
bottom and not from the side as that would make it phase through the
purple base. Look over how the agent/harness handles direction in
combination with ordering of steps in general"; "the user does not get to
see the wires be plugged in to the modules in the Shell as the shell is
blocking the view"; and: "take care in making changes that generalize".

None of the products below is that robot. Each rule is tested on boxes
of twelve triangles, and each block has a sabotage test: the rule broken
on purpose, the check seen to fail.

  Touch     atech_assembly.touching: do two bodies lie against each other
  FreeFirst way_in: a free way in before one that needs a snap's allowance
  Held      settle/resolve: a part goes on when something holds it; one
            that has no way in afterwards is fitted in first; one that is
            blocked at its turn goes on earlier; what the plan does not
            place
  Plan      p2p_plan: the plan's own rule and sentences for a part fitted
            into another first; which body is which part
  Steps     atech_steps.build / views: any part can be fitted into a part
            that waits; what covers a step is named
  Video     promo: those parts are drawn see-through

    cd addon/AcadAgent/tests && <built python> -m unittest -v test_order_r1789
"""
import importlib.util
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.normpath(os.path.join(HERE, "..", "acadagent"))
KIT = os.path.join(PKG, "agent_kit")
for p in (HERE, KIT, os.path.join(PKG, "promo"), os.path.dirname(PKG)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import numpy as np
    import PIL  # noqa: F401
    HAVE = True
except ImportError:                                       # pragma: no cover
    np = None
    HAVE = False

import atech_assembly as A   # noqa: E402
import p2p_plan as P         # noqa: E402
from test_assembly_r1740 import body, box, join, placed, tray  # noqa: E402


def smp(T, name="x"):
    pts, area, normals = A.samples(T)
    return {"id": name, "label": name, "T": T, "pts": pts, "area": area, "normals": normals}


def frame(x0, y0, x1, y1, z0, z1, hx0, hy0, hx1, hy1):
    """A plate with a rectangular hole through it (four plates)."""
    return join(box(x0, y0, z0, x1, hy0, z1), box(x0, hy1, z0, x1, y1, z1),
                box(x0, hy0, z0, hx0, hy1, z1), box(hx1, hy0, z0, x1, hy1, z1))


@unittest.skipIf(np is None, "numpy is not installed")
class Touch(unittest.TestCase):
    def test_a_block_on_a_plate(self):
        plate = smp(box(0, 0, 0, 40, 40, 2))
        self.assertTrue(A.touching(smp(box(10, 10, 2.2, 20, 20, 8)), plate))
        self.assertFalse(A.touching(smp(box(10, 10, 5, 20, 20, 8)), plate),
                         "3 mm above it is not on it")

    def test_a_pin_smaller_than_the_plates_triangles(self):
        # none of the plate's own samples lies under the pin: it is found
        # from the pin's side
        plate = smp(box(0, 0, 0, 400, 400, 2))
        self.assertTrue(A.touching(plate, smp(box(200, 200, 2.1, 201, 201, 6))))

    def test_a_press_fit_drawn_tight_touches(self):
        self.assertTrue(A.touching(smp(box(0, 0, 0, 10, 10, 10)),
                                   smp(box(9.8, 2, 2, 14, 8, 8))))

    def test_side_by_side_with_a_sliding_clearance(self):
        self.assertTrue(A.touching(smp(box(0, 0, 0, 10, 10, 10)),
                                   smp(box(10.3, 0, 0, 20, 10, 10))))
        self.assertFalse(A.touching(smp(box(0, 0, 0, 10, 10, 10)),
                                    smp(box(14, 0, 0, 20, 10, 10))))


def fine_ball(n=60000, r=20.0, seed=0):
    """A sphere of `n` tiny triangles (points on it, each with two
    neighbours a hair away), normals outward."""
    rng = np.random.default_rng(seed)
    c = rng.normal(size=(n, 3))
    c /= np.linalg.norm(c, axis=1)[:, None]
    u = np.cross(c, rng.normal(size=(n, 3)))
    u /= np.linalg.norm(u, axis=1)[:, None]
    v = np.cross(c, u)
    return np.stack([c * r, c * r + u * 0.25, c * r + v * 0.25], axis=1)


@unittest.skipIf(np is None, "numpy is not installed")
class Fast(unittest.TestCase):
    """A body drawn with hundreds of thousands of triangles must not use
    up the check's time (MEASURED: a robot with two wheels of 290 000
    triangles each ran out of its 25 s)."""

    def test_the_strips_give_the_same_answer(self):
        T = fine_ball(30000)
        self.assertGreater(len(T), A.SLAB_MIN)
        rng = np.random.default_rng(1)
        Q = rng.uniform(-30, 30, size=(3000, 3))
        for d in ((0, 0, 1), (1, 0, 0), (0, -1, 0)):
            for kw in ({}, {"near": -1e-6, "far": 1.5}):
                with mock.patch.object(A, "SLAB_MIN", 10 ** 9):
                    plain = A.ray_hits(Q, T, d, **kw)
                fast = A.ray_hits(Q, T, d, **kw)
                self.assertTrue(plain.any())
                np.testing.assert_array_equal(fast, plain)

    def test_fine_samples_are_made_fewer_and_no_area_is_lost(self):
        pts, area, normals = A.samples(fine_ball(120000, r=10.0))
        p, a, n = A.thinned(pts, area, normals)
        self.assertLess(len(p), len(pts) / 3)
        self.assertAlmostEqual(float(a.sum()), float(area.sum()), places=6)
        np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1.0, atol=1e-9)
        # each still lies on the ball (inset as samples are) and faces out
        self.assertLess(float(np.abs(np.linalg.norm(p, axis=1) - 10.0).max()), 0.3)
        self.assertGreater(float((n * p).sum(axis=1).min()), 0.0)

    def test_what_is_in_the_way_reads_the_same(self):
        ball = fine_ball(120000, r=10.0)
        rod = box(-3, -3, -40, 3, 3, 40)                     # through the ball
        full = A.samples(ball)
        want = A.blocked(rod, *full[:2], (0, 0, 1), full[2])[0]
        p, a, n = A.thinned(*full)
        self.assertLess(len(p), len(full[0]) / 3)
        got = A.blocked(rod, p, a, (0, 0, 1), n)[0]
        self.assertGreater(want, 50.0)
        self.assertLess(abs(got - want), 0.05 * want)

    def test_a_coarse_or_small_body_is_left_as_it_is(self):
        pts, area, normals = A.samples(box(0, 0, 0, 100, 60, 40))
        self.assertIs(A.thinned(pts, area, normals)[0], pts)
        few = A.samples(fine_ball(2000))
        self.assertIs(A.thinned(*few)[0], few[0])


@unittest.skipIf(np is None, "numpy is not installed")
class FreeFirst(unittest.TestCase):
    """A ring pressed into a counterbore under a base. From below nothing
    is in its way; sideways it passes through the counterbore's rim, less
    than a press joint may pass through."""

    def setUp(self):
        self.base = join(box(0, 0, 4, 40, 40, 10),
                         frame(13, 13, 27, 27, 2, 4, 15, 15, 25, 25))
        self.ring = box(15.2, 15.2, 2, 24.8, 24.8, 3.8)
        self.there = placed(("Base", self.base))

    def test_from_below_though_the_side_was_tried_first_and_is_allowed(self):
        got = A.way_in(self.ring, self.there, allow={"b0": A.SNAP_MM2}, lean=(0, 1, 0))
        self.assertEqual(got["dir"], "-Z", got["all"])
        self.assertEqual(got["raw_mm2"], 0.0)
        self.assertTrue(got["ok"])
        # the side was measured before it, passes with the allowance, and
        # does pass through material
        self.assertLessEqual(got["all"]["+Y"], A.CLEAR_MM2)
        self.assertGreater(got["per"]["+Y"]["b0"], A.CLEAR_MM2)

    def test_sabotage_the_allowance_deciding_from_where(self):
        with mock.patch.object(A, "CLEAR_MM2", A.SNAP_MM2):
            # "free" now means "what a snap may pass through": the first
            # side tried is taken again
            got = A.way_in(self.ring, self.there, allow={"b0": A.SNAP_MM2}, lean=(0, 1, 0))
        self.assertEqual(got["dir"], "+Y")

    def test_a_snap_with_no_free_way_takes_the_one_with_least_in_it(self):
        # the pocket closed from below as well: every way needs the allowance
        closed = join(self.base, box(13, 13, 1.5, 27, 20, 2))
        got = A.way_in(self.ring, placed(("Base", closed)), allow={"b0": 200.0},
                       lean=(0, 1, 0))
        self.assertTrue(got["ok"])
        self.assertEqual(got["raw_mm2"], min(sum(v.values()) for v in got["per"].values()))

    def test_no_allowance_no_way_in_sideways(self):
        got = A.way_in(self.ring, self.there, axes=[a for a in A.AXES if a[0] != "-Z"])
        self.assertFalse(got["ok"])


def lidded():
    """A tray, a lid on it with a hole in its roof, a cap whose stem
    stands in the hole and whose flange lies under the roof (it cannot
    come out upward), and a button under the cap that sits in the lid."""
    lid = join(frame(0, 0, 60, 40, 20, 22, 28, 18, 32, 22),          # the roof, a hole in it
               frame(0, 0, 60, 40, 12, 20, 2, 2, 58, 38))            # its skirt, on the tray
    return {
        "chassis": body("Chassis", tray(0, 0, 0, 60, 40, 12)),
        "cap": body("Cap", join(box(28.3, 18.3, 19.8, 31.7, 21.7, 24),
                                box(25, 15, 17.5, 35, 25, 19.8))),
        "button": dict(body("button", box(26, 16, 13, 34, 24, 17.3), kind="module",
                            move=False), **{"with": "lid"}),
        "lid": body("Lid", lid),
    }


JOINTS = [("lid", "chassis", "screws"), ("cap", "lid", "slider"),
          ("cap", "button", "rests"), ("lid", "button", "holds")]


@unittest.skipIf(np is None, "numpy is not installed")
class Held(unittest.TestCase):
    def test_a_cap_kept_in_by_its_flange_goes_into_the_lid_first(self):
        b = lidded()
        got = A.resolve(b, ["chassis", "button", "cap", "lid"], JOINTS)
        # the plan had the button before the cap: the cap is behind it
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "cap", "button", "lid"])
        self.assertEqual({e["id"]: e["into"] for e in got["seq"]},
                         {"chassis": None, "cap": "Lid", "button": "Lid", "lid": None})
        rows = {r["id"]: r for r in got["rows"]}
        self.assertTrue(rows["cap"]["ok"], rows["cap"])
        self.assertEqual((rows["cap"]["dir"], rows["cap"]["into"], rows["cap"]["waits"]),
                         ("-Z", "Lid", True))
        self.assertEqual(rows["lid"]["carries"], ["Cap", "button"])
        self.assertTrue(rows["lid"]["ok"])
        text = A.sentence(rows["cap"])
        self.assertIn("ASSEMBLY Cap goes into Lid from below, before Lid goes on", text)
        self.assertIn("nothing holds it before Lid", text)
        self.assertIn("with Cap, button in it", A.sentence(rows["lid"]))

    def test_listed_after_the_lid_it_is_still_fitted_in_first(self):
        got = A.resolve(lidded(), ["chassis", "button", "lid", "cap"], JOINTS)
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "cap", "button", "lid"])
        row = [r for r in got["rows"] if r["id"] == "cap"][0]
        self.assertTrue(row["ok"])
        self.assertIn("once Lid is on it has no way in", row["moved"])

    def test_sabotage_a_part_nothing_holds_is_put_down_in_mid_air(self):
        b = lidded()
        with mock.patch.object(A._Work, "mates", lambda self, bid, among: []):
            got = A.resolve(b, ["chassis", "button", "cap", "lid"], JOINTS)
        # as it was: the cap "goes in from above" before the lid is there
        self.assertEqual([e["id"] for e in got["seq"]][:2], ["chassis", "cap"])
        row = [r for r in got["rows"] if r["id"] == "cap"][0]
        self.assertEqual((row["dir"], row.get("into")), ("+Z", None))

    def test_a_cap_with_no_way_into_the_lid_either_fails(self):
        b = lidded()
        # the lid has a floor under the cap too: nothing gets in
        b["lid"]["T"] = join(b["lid"]["T"], box(22, 12, 14, 38, 28, 15))
        b.pop("button")
        got = A.resolve(b, ["chassis", "cap", "lid"], [j for j in JOINTS if "button" not in j])
        row = [r for r in got["rows"] if r["id"] == "cap"][0]
        self.assertFalse(row["ok"])
        text = A.sentence(row)
        self.assertIn("Cap cannot be put in its place by a straight move", text)
        self.assertIn("No other moment in the assembly lets it in either", text)

    def test_a_part_that_only_has_to_wait_goes_on_after_what_holds_it(self):
        b = {"chassis": body("Chassis", box(0, 0, 0, 60, 40, 4)),
             "knob": body("Knob", box(26, 16, 20.2, 34, 24, 26)),
             "post": body("Post", box(28, 18, 4, 32, 22, 20))}
        got = A.resolve(b, ["chassis", "knob", "post"],
                        [("post", "chassis", "press"), ("knob", "post", "press")])
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "post", "knob"])
        row = [r for r in got["rows"] if r["id"] == "knob"][0]
        self.assertTrue(row["ok"])
        self.assertIsNone(row.get("into"))
        self.assertIn("nothing holds it until Post is on", A.sentence(row))

    def test_a_part_that_knows_nobody_keeps_the_plans_place(self):
        b = {"chassis": body("Chassis", box(0, 0, 0, 60, 40, 4)),
             "flag": body("Flag", box(10, 10, 30, 20, 20, 32)),
             "post": body("Post", box(28, 18, 4, 32, 22, 20))}
        got = A.resolve(b, ["chassis", "flag", "post"], [("post", "chassis", "press")])
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "flag", "post"])

    def test_a_part_that_is_blocked_at_its_turn_goes_on_earlier(self):
        b = {"chassis": body("Chassis", tray(0, 0, 0, 60, 40, 12)),
             "board": body("the board", box(4, 4, 3, 56, 36, 9), kind="board"),
             "body": body("Body_Shell", join(box(0, 0, 12, 60, 40, 14),
                                             box(0, 0, 14, 60, 2, 30)))}
        got = A.resolve(b, ["chassis", "body", "board"],
                        [("board", "chassis", "slot"), ("body", "chassis", "screws")])
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "board", "body"])
        self.assertTrue(all(r["ok"] for r in got["rows"]), got["rows"])
        row = [r for r in got["rows"] if r["id"] == "board"][0]
        self.assertIn("once Body_Shell is on it has no way in", A.sentence(row))

    def test_not_earlier_past_a_module_nobody_can_vouch_for(self):
        """A module is not asked for its way in here (the port library
        does that). A part is moved before one only when the module's own
        slide still clears it."""
        # a plate on the floor of a tray, a motor over it
        b = {"chassis": body("Chassis", tray(0, 0, 0, 60, 40, 12)),
             "motor": body("motor", box(20, 10, 8, 40, 30, 20), kind="module", move=False),
             "plate": body("Plate", box(4, 4, 2.2, 56, 36, 6))}
        joints = [("plate", "chassis", "screws"), ("chassis", "motor", "holds")]
        row = A.check_order(b, ["chassis", "motor", "plate"], joints)[0]
        self.assertFalse(row["ok"], "moved past a module that was never asked")
        # it slides in along +X, over the plate: the plate may go first
        b["motor"]["slide"] = (1.0, 0.0, 0.0)
        got = A.resolve(b, ["chassis", "motor", "plate"], joints)
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "plate", "motor"])
        self.assertTrue(got["rows"][0]["ok"])
        # the plate has a bridge over the motor, which comes straight
        # down: with the plate there first it would not get in
        b["motor"]["slide"] = (0.0, 0.0, -1.0)
        b["plate"]["T"] = join(b["plate"]["T"], box(15, 9, 21, 45, 31, 23),
                               box(15, 9, 6, 19, 31, 21))
        row = A.check_order(b, ["chassis", "motor", "plate"], joints)[0]
        self.assertFalse(row["ok"])

    def socket(self):
        """A ball in a socket under a base, kept in by a ring pressed in
        under it. The plan does not place the ball."""
        base = join(box(0, 0, 10, 40, 40, 12), frame(14, 14, 26, 26, 2, 10, 16, 16, 24, 24))
        return {"chassis": body("Chassis", base),
                "keeper": body("Keeper", frame(14, 14, 26, 26, 0, 1.9, 18, 18, 22, 22)),
                "+Ball": dict(body("Ball", box(16.3, 16.3, 2.2, 23.7, 23.7, 9.7)), late=True),
                "+Lens": dict(body("Lens", box(10, 10, 12.1, 30, 30, 13)), late=True)}

    def test_what_the_plan_does_not_place_goes_on_while_it_still_can(self):
        got = A.resolve(self.socket(), ["chassis", "keeper"],
                        [("keeper", "chassis", "press")])
        # the ball before the ring that keeps it in, the lens last
        self.assertEqual([e["id"] for e in got["seq"]],
                         ["chassis", "+Ball", "keeper", "+Lens"])
        rows = {r["id"]: r for r in got["rows"]}
        self.assertEqual((rows["+Ball"]["dir"], rows["+Ball"]["ok"]), ("-Z", True))
        self.assertTrue(rows["+Ball"]["late"] and rows["+Lens"]["late"])
        self.assertIn("it has no way in later", rows["+Ball"]["moved"])
        self.assertNotIn("moved", rows["+Lens"])
        self.assertEqual(rows["keeper"]["dir"], "-Z")

    def test_sabotage_everything_the_plan_leaves_out_last(self):
        b = self.socket()
        with mock.patch.object(A, "CLEAR_MM2", 1e9):       # "it can always still go on"
            got = A.resolve(b, ["chassis", "keeper"], [("keeper", "chassis", "press")])
        self.assertEqual([e["id"] for e in got["seq"]][:2], ["chassis", "keeper"])


@unittest.skipIf(np is None, "numpy is not installed")
class Sound(unittest.TestCase):
    """What an independent review of settle() found (2026-12-11), each
    reproduced before it was fixed."""

    def test_two_parts_that_hold_only_each_other(self):
        # the rim's own mate (an axle) has no body: rim and tyre wait to
        # the end, and putting the rim on takes the tyre with it
        b = {"chassis": body("Chassis", box(0, 0, 0, 60, 40, 4)),
             "rim": body("Rim", box(10, 10, 10, 20, 20, 14)),
             "tyre": body("Tyre", box(10, 10, 14.2, 20, 20, 18))}
        got = A.resolve(b, ["chassis", "axle", "rim", "tyre"],
                        [("rim", "axle", "press"), ("axle", "chassis", "press"),
                         ("tyre", "rim", "rests")])
        self.assertEqual([e["id"] for e in got["seq"]], ["chassis", "rim", "tyre"])

    def test_a_module_in_a_part_that_is_fitted_in_goes_in_with_it(self):
        lid = join(box(0, 0, 20, 60, 40, 22), box(0, 0, 12, 2, 40, 20),
                   box(58, 0, 12, 60, 40, 20), box(0, 0, 12, 60, 2, 20),
                   box(0, 38, 12, 60, 40, 20))
        b = {"chassis": body("Chassis", tray(0, 0, 0, 60, 40, 12)),
             "led": dict(body("led", box(25, 15, 14, 35, 25, 17.5), kind="module",
                              move=False), **{"with": "panel"}),
             "panel": body("Panel", box(20, 10, 17.6, 40, 30, 19.9)),
             "lid": body("Lid", lid)}
        joints = [("lid", "chassis", "screws"), ("panel", "lid", "screws"),
                  ("panel", "led", "holds")]
        for order in (["chassis", "led", "panel", "lid"], ["chassis", "panel", "led", "lid"]):
            got = A.resolve(b, order, joints)
            self.assertEqual([(e["id"], e["into"]) for e in got["seq"]],
                             [("chassis", None), ("panel", "Lid"), ("led", "Lid"),
                              ("lid", None)], order)
            lid_row = [r for r in got["rows"] if r["id"] == "lid"][0]
            self.assertEqual(lid_row["carries"], ["Panel", "led"])

    def test_nothing_is_fitted_into_a_module_without_being_measured(self):
        """A wheel beside a motor that comes down from above, under a lip
        of the tray: riding down with the motor it would pass through the
        lip. Whichever of the two the plan lists first, it has no way in."""
        chassis = join(tray(0, 0, 0, 60, 40, 12, open_side="-X"), box(44, 0, 13.5, 60, 40, 15))
        b = {"chassis": body("Chassis", chassis),
             "motor": dict(body("motor", box(20, 10, 2.2, 40, 30, 10), kind="module",
                                move=False), slide=(0.0, 0.0, -1.0)),
             "wheel": body("Wheel", box(41, 12, 4, 56, 28, 11))}
        joints = [("wheel", "motor", "press"), ("chassis", "motor", "holds")]
        for order in (["chassis", "wheel", "motor"], ["chassis", "motor", "wheel"]):
            got = A.resolve(b, order, joints)
            row = [r for r in got["rows"] if r["id"] == "wheel"][0]
            self.assertFalse(row["ok"], order)
            self.assertIsNone(row.get("into"), order)
        # a module that says no way it comes in holds nothing either
        b["motor"].pop("slide")
        row = A.check_order(b, ["chassis", "wheel", "motor"], joints)[0]
        self.assertFalse(row["ok"])

    def test_out_of_time_every_body_is_still_there_and_nothing_is_passed(self):
        got = A.resolve(lidded(), ["chassis", "button", "cap", "lid"], JOINTS, budget_s=-1.0)
        self.assertEqual(sorted(e["id"] for e in got["seq"]),
                         ["button", "cap", "chassis", "lid"])
        self.assertTrue(got["rows"])
        self.assertTrue(all(r["ok"] is None for r in got["rows"]))

    def test_a_way_in_is_measured_once(self):
        # settling the order and writing the rows ask the same questions.
        # (What is fitted into the lid is listed before it when the order
        # is settled and after it when the rows are written: for the
        # badge that goes on the lid, the same things are in the way.)
        b = lidded()
        b["badge"] = body("Badge", box(5, 5, 22.2, 15, 15, 24))
        calls = []
        real = A.way_in

        def counted(T, there, **kw):
            calls.append((len(T), tuple(sorted(x["id"] for x in there))))
            return real(T, there, **kw)
        with mock.patch.object(A, "way_in", counted):
            got = A.resolve(b, ["chassis", "button", "cap", "lid", "badge"],
                            JOINTS + [("badge", "lid", "press")])
        self.assertEqual([e["id"] for e in got["seq"]][-2:], ["lid", "badge"])
        self.assertEqual(len(calls), len(set(calls)), calls)

    def test_random_designs_lose_no_body_and_raise_nothing(self):
        rng = random.Random(1789)
        kinds = ["screws", "press", "snap", "slider", "rests", "thread", "slot"]
        for it in range(120):
            n = rng.randint(3, 7)
            b = {"p0": body("P0", tray(0, 0, 0, 60, 40, 12, top=rng.random() < 0.2))}
            ids = ["p0"]
            for i in range(1, n):
                x0, y0 = rng.uniform(0, 50), rng.uniform(0, 30)
                z0 = rng.choice([2, 4, 12, 12.2, 14, 20])
                dx, dy, dz = rng.uniform(2, 20), rng.uniform(2, 20), rng.uniform(1, 8)
                T = box(x0, y0, z0, x0 + dx, y0 + dy, z0 + dz)
                if rng.random() < 0.3:
                    T = join(T, box(x0 - 2, y0 - 2, z0 + dz, x0 + dx + 2, y0 + dy + 2,
                                    z0 + dz + 1.5))
                kind = rng.choice(["part"] * 4 + ["module", "board"])
                bd = body("P%d" % i, T, kind=kind, move=(kind != "module"))
                if kind == "module" and rng.random() < 0.6:
                    bd["with"] = rng.choice(ids)
                if kind == "module" and rng.random() < 0.4:
                    bd["slide"] = rng.choice([(0, 0, -1), (1, 0, 0)])
                if rng.random() < 0.15:
                    bd["late"] = True
                if kind == "part":
                    bd["plan_id"] = "p%d" % i
                b["p%d" % i] = bd
                ids.append("p%d" % i)
            if rng.random() < 0.2:
                b["ghost"] = body("Ghost", None)
                ids.append("ghost")
            order = [x for x in ids if not b[x].get("late")]
            rest = order[1:]
            rng.shuffle(rest)
            order = order[:1] + rest + (["nobody"] if rng.random() < 0.2 else [])
            joints = [(x, rng.choice(ids + ["nobody"]), rng.choice(kinds))
                      for x in ids[1:] if rng.random() < 0.7]
            got = A.resolve(b, order, joints, budget_s=-1.0 if rng.random() < 0.1 else 25.0)
            seq = [e["id"] for e in got["seq"]]
            want = sorted(x for x in b if b[x].get("T") is not None and len(b[x]["T"])
                          and (x in order or b[x].get("late")))
            self.assertEqual(sorted(seq), want, (it, order))
            rows = [r["id"] for r in got["rows"]]
            self.assertEqual(len(rows), len(set(rows)), it)

    def test_a_fastener_is_a_word_of_the_label(self):
        for lab in ("Screw_1", "M3_Screw", "Screws", "Hex_Nut_2", "Washer", "Rivet_12"):
            self.assertTrue(A.FASTENER.search(lab), lab)
        for lab in ("Minute_Hand", "Donut", "Thumbscrewdriver_Holder", "Inserted_Tray"):
            self.assertFalse(A.FASTENER.search(lab), lab)


def plan_of(order):
    return P.clean({
        "name": "Lamp", "mode": "product",
        "parts": [{"id": "base", "name": "Base", "kind": "printed"},
                  {"id": "shell", "name": "Shell", "kind": "printed"},
                  {"id": "cap", "name": "Key cap", "kind": "printed"},
                  {"id": "ball", "name": "Caster ball (16 mm steel ball)", "kind": "bought"}],
        "modules": [{"id": "key", "module": "button", "link": "cable", "ports": [1],
                     "part": "shell"}],
        "joints": [{"a": "shell", "b": "base", "type": "screws"},
                   {"a": "board", "b": "base", "type": "slot"},
                   {"a": "cap", "b": "shell", "type": "slider", "note": "kept in by its flange"},
                   {"a": "ball", "b": "base", "type": "rests"}],
        "assembly": order})


class Plan(unittest.TestCase):
    def errors(self, order):
        ns = P.nodes(plan_of(order))
        return [e["text"] for e in P._order_problems(plan_of(order), ns)
                if e["level"] == P.ERROR]

    def test_a_part_listed_just_before_the_part_it_is_fitted_into(self):
        self.assertEqual(self.errors(["base", "ball", "board", "cap", "key", "shell"]), [])
        self.assertEqual(self.errors(["base", "ball", "board", "cap", "shell", "key"]), [])

    def test_a_part_before_what_holds_it_with_other_things_between_is_still_wrong(self):
        got = self.errors(["base", "cap", "ball", "board", "key", "shell"])
        self.assertEqual(len(got), 1, got)
        self.assertIn("Key cap comes in step 2, before anything it is joined to", got[0])

    def test_sabotage_without_the_rule_the_settled_order_is_refused(self):
        with mock.patch.object(P, "fitted_first", lambda *a, **k: None):
            got = self.errors(["base", "ball", "board", "cap", "key", "shell"])
        self.assertEqual(len(got), 1, got)

    def test_the_papers_say_it_as_it_is_done(self):
        steps = P.assembly_steps(plan_of(["base", "ball", "board", "cap", "key", "shell"]))
        line = [s for s in steps if "Key cap" in s][0]
        self.assertEqual(line, "Before the Shell goes on, put the Key cap into it: "
                               "sliding, kept in by its flange.")
        self.assertTrue(steps.index(line) < [i for i, s in enumerate(steps)
                                             if s.startswith("Fit the Shell")][0])

    def test_which_body_is_which_part(self):
        plan = plan_of(["base", "ball", "board", "cap", "key", "shell"])
        got = P.bodies_of_parts(plan, ["Base", "Shell", "Key_Cap", "Caster_Ball", "Screw_1",
                                       "Cap_Ring"])
        self.assertEqual(got, {"base": ["Base"], "shell": ["Shell"], "cap": ["Key_Cap"],
                               "ball": ["Caster_Ball"]})
        # a body that carries a part's NAME is not handed to another by id
        plan = plan_of(["base"])
        plan["parts"].append({"id": "shell_2", "name": "Lid", "kind": "printed", "count": 1,
                              "parent": None, "does": ""})
        self.assertEqual(P.bodies_of_parts(plan, ["Shell_2", "Shell_1"])["shell_2"], [])

    def test_several_things_fitted_into_one_part(self):
        plan = plan_of(["base", "ball", "board", "cap", "key", "shell"])
        plan["parts"].append(dict(plan["parts"][2], id="cap2", name="Lens"))
        plan["joints"].append({"a": "cap2", "b": "cap", "type": "press", "note": ""})
        ns = P.nodes(plan)

        def errors(order):
            return [e["text"] for e in P._order_problems(dict(plan, assembly=order), ns)
                    if e["level"] == P.ERROR]
        # the lens is joined to the cap only, the cap to the shell
        self.assertEqual(errors(["base", "ball", "board", "cap2", "cap", "key", "shell"]), [])
        self.assertEqual(errors(["base", "ball", "board", "cap", "key", "cap2", "shell"]), [])
        # a module that plugs into the board is never "fitted into" a part
        got = errors(["base", "cap", "board", "key", "shell"])
        self.assertEqual(len(got), 1, got)

    def test_a_bag_of_screws_does_not_take_the_screws(self):
        plan = plan_of(["base"])
        plan["parts"].append({"id": "screw", "name": "M3 screws", "kind": "bought", "count": 1,
                              "parent": None, "does": ""})
        self.assertEqual(P.bodies_of_parts(plan, ["Base", "Screw_1", "Screw_2"])["screw"], [])

    def test_a_bought_part_drawn_under_its_id_is_no_stray_body(self):
        plan = plan_of(["base", "ball", "board", "cap", "key", "shell"])
        _probs, notes = P.compare(plan, {"modules": [], "parts": ["Base", "Shell", "Key_Cap",
                                                                  "Caster_Ball", "Screw_1"]})
        stray = [n for n in notes if "bodies the plan does not list" in n]
        self.assertEqual(len(stray), 1)
        self.assertIn("Screw_1", stray[0])
        self.assertNotIn("Caster_Ball", stray[0])


def load_check():
    """check.py as a module, without running it."""
    spec = importlib.util.spec_from_file_location("atech_check_r1789",
                                                  os.path.join(KIT, "check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PlanFollows(unittest.TestCase):
    """check._plan_order_sync: plan.json's order of assembly follows the
    one that was settled."""

    @classmethod
    def setUpClass(cls):
        cls.C = load_check()

    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="r1789-")
        self.addCleanup(shutil.rmtree, self.ws, True)
        self.plan = plan_of(["base", "ball", "board", "key", "cap", "shell"])
        P.save(self.plan, self.ws)
        self.full = P.with_power(P.load(self.ws))
        self.was = P.full_order(self.full)

    def run_sync(self, seq, rows):
        res = {"notes": [], "assembly_order": seq}
        self.C._plan_order_sync(res, self.ws, self.full, self.was, rows)
        return res, P.load(self.ws)["assembly"]

    def seq(self, ids):
        kinds = {"board": "board", "key": "module", "power": "module"}
        return [{"id": x, "label": x, "into": None, "kind": kinds.get(x, "part"),
                 "part": None if x in kinds else x, "late": x.startswith("+")}
                for x in ids]

    def settled(self):
        # the cap goes into the shell before the key behind it
        ids = [x for x in self.was if x != "ball"]      # the ball has no body
        i, j = ids.index("key"), ids.index("cap")
        ids[i], ids[j] = ids[j], ids[i]
        return ids

    def test_the_settled_order_is_written_and_said(self):
        ids = self.settled()
        res, order = self.run_sync(self.seq(ids), [
            {"id": "cap", "label": "Key_Cap", "ok": True, "moved": "nothing holds it"}])
        self.assertEqual(order, ["base", "ball", "board", "cap", "key", "shell"])
        self.assertEqual(res["plan_order"], order)
        self.assertEqual(len(res["notes"]), 1)
        self.assertIn("plan.json's order of assembly now has Key_Cap", res["notes"][0])
        # the part nobody drew kept its place, the implied USB-C module stays unlisted
        self.assertNotIn("power", order)

    def test_a_named_usb_c_module_the_plan_does_not_list_stays_unlisted(self):
        """The robot's plan names the USB-C module among its modules and
        leaves it out of the order (it is implied there). Moving the cap
        put "power" into the list."""
        named = dict(self.plan, modules=P.with_power(self.plan)["modules"])
        self.assertIn(P.USBC, [m["module"] for m in named["modules"]])
        P.save(named, self.ws)
        self.assertNotIn(P.USBC_ID, P.load(self.ws)["assembly"])
        self.full = P.with_power(P.load(self.ws))
        self.was = P.full_order(self.full)
        self.assertIn(P.USBC_ID, self.was)
        res, order = self.run_sync(self.seq(self.settled()), [
            {"id": "cap", "label": "Key_Cap", "ok": True, "moved": "nothing holds it"}])
        self.assertEqual(order, ["base", "ball", "board", "cap", "key", "shell"])
        self.assertEqual(res["plan_order"], order)

    def test_not_when_nothing_was_moved_or_a_part_failed_or_time_ran_out(self):
        ids = self.settled()
        before = P.load(self.ws)["assembly"]
        for rows in ([{"id": "cap", "label": "Key_Cap", "ok": True}],
                     [{"id": "cap", "label": "Key_Cap", "ok": True, "moved": "x"},
                      {"id": "shell", "label": "Shell", "ok": False}],
                     [{"id": "cap", "label": "Key_Cap", "ok": True, "moved": "x"},
                      {"id": "shell", "label": "Shell", "ok": None,
                       "why": "not checked: the assembly check ran out of its 25 s"}]):
            res, order = self.run_sync(self.seq(ids), rows)
            self.assertEqual(order, before, rows)
            self.assertNotIn("plan_order", res)

    def test_a_detail_that_has_no_way_in_does_not_hold_the_plan_back(self):
        ids = self.settled() + ["+Badge"]
        res, order = self.run_sync(self.seq(ids), [
            {"id": "cap", "label": "Key_Cap", "ok": True, "moved": "x"},
            {"id": "+Badge", "label": "Badge", "ok": False, "late": True}])
        self.assertEqual(order.index("cap") + 1, order.index("key"))
        self.assertNotIn("+Badge", order)

    def test_only_what_was_moved_changes_its_place(self):
        """The settled order also lists a module on a cable with the part
        it sits in, wherever the plan has it. That is no reason to move
        it in the plan: model.py cuts a part for the modules the plan
        fits after it (hw.clear), so the less the order changes, the
        less the next build does."""
        plan = plan_of(["base", "ball", "board", "eye", "key", "cap", "shell"])
        plan["modules"].append(dict(plan["modules"][0], id="eye", module="distance_sensor",
                                    ports=[7], part="base"))
        P.save(plan, self.ws)
        full = P.with_power(P.load(self.ws))
        was = P.full_order(full)
        # as settled: the eye with the base it sits in, the cap before the key
        seq = [{"id": x, "label": x, "into": None, "late": False,
                "kind": "module" if x in ("eye", "key", "power") else
                "board" if x == "board" else "part",
                "part": None if x in ("eye", "key", "power", "board") else x}
               for x in ["base", "eye", "board", "power", "cap", "key", "shell"]]
        res = {"notes": [], "assembly_order": seq}
        self.C._plan_order_sync(res, self.ws, full, was, [
            {"id": "cap", "label": "Key_Cap", "ok": True, "moved": "x"}])
        self.assertEqual(P.load(self.ws)["assembly"],
                         ["base", "ball", "board", "eye", "cap", "key", "shell"])
        # a row that says "moved" of a part that is where the plan has it
        # writes nothing
        res = {"notes": [], "assembly_order": seq}
        self.C._plan_order_sync(res, self.ws, P.with_power(P.load(self.ws)),
                                P.full_order(P.with_power(P.load(self.ws))), [
            {"id": "cap", "label": "Key_Cap", "ok": True, "moved": "x"}])
        self.assertNotIn("plan_order", res)

    def test_several_bodies_of_one_part_move_as_the_part(self):
        ids = self.settled()
        seq = self.seq(ids)
        k = [e["id"] for e in seq].index("cap")
        seq.insert(k + 1, dict(seq[k], id="cap#2"))
        res, order = self.run_sync(seq, [
            {"id": "cap", "label": "Key_Cap_1", "ok": True, "moved": "x"},
            {"id": "cap#2", "label": "Key_Cap_2", "ok": True, "moved": "x"}])
        self.assertEqual(order, ["base", "ball", "board", "cap", "key", "shell"])


def shelled():
    """A base with a board, a shell that goes over it, a lamp module on a
    cable inside the shell with its ribbon, and a cap fitted into the
    shell (label-keyed, as atech_steps takes them)."""
    from test_steps_r1780 import box as bx
    shell = np.concatenate([
        bx((0, 0, 40), (100, 60, 43)),                                # its roof
        bx((0, 0, 8), (3, 60, 40)), bx((97, 0, 8), (100, 60, 40)),
        bx((0, 0, 8), (100, 3, 40)), bx((0, 57, 8), (100, 60, 40))])
    return {
        "Base": {"T": bx((0, 0, 0), (100, 60, 8)), "kind": "body"},
        "board": {"T": bx((20, 15, 8), (80, 45, 11)), "kind": "board"},
        "lamp": {"T": bx((44, 24, 34), (56, 36, 40)), "kind": "module", "holder": "Shell",
                 "ports": [3]},
        "lamp_cable": {"T": bx((49, 29, 11), (51, 31, 34)), "kind": "cable",
                       "cable_of": "lamp"},
        "Cap": {"T": bx((70, 24, 36), (80, 36, 40)), "kind": "body", "holder": "Shell",
                "name": "Key cap"},
        "Shell": {"T": shell, "kind": "body"},
    }


SHELL_ORDER = [("Base", ["Base"]), ("Atech board", ["board"]), ("Key cap", ["Cap"]),
               ("Lamp", ["lamp"]), ("Shell", ["Shell"])]


@unittest.skipUnless(HAVE, "numpy and PIL")
class Steps(unittest.TestCase):
    def setUp(self):
        import atech_steps
        self.S = atech_steps
        self.B = shelled()
        self.steps = atech_steps.build(self.B, SHELL_ORDER, {"board": "+Z", "Shell": "+Z",
                                                             "Cap": "-Z"})
        self.views = atech_steps.views(self.steps, self.B)

    def test_a_part_is_fitted_into_the_part_that_waits_in_the_order_given(self):
        self.assertEqual([(s["kind"], s["moves"][0]["label"]) for s in self.steps],
                         [("base", "Base"), ("place", "board"), ("fit", "Cap"), ("fit", "lamp"),
                          ("cable", "lamp_cable"), ("place", "Shell")])
        cap = self.steps[2]
        self.assertEqual((cap["title"], cap["into"]), ("Key cap", "Shell"))
        self.assertEqual(cap["stage"]["holder"], "Shell")
        self.assertEqual(cap["moves"][0]["from"], (0.0, 0.0, -1.0))
        self.assertEqual(self.steps[3]["stage"]["shown"], ["Shell", "Cap"])
        self.assertEqual(self.steps[-1]["moves"][0]["with"], ["Cap", "lamp", "lamp_cable"])
        self.assertIn("into Shell from below, before Shell goes on",
                      self.S.caption(cap, plain=True))

    def test_the_other_way_round_when_the_order_says_so(self):
        order = [SHELL_ORDER[0], SHELL_ORDER[1], SHELL_ORDER[3], SHELL_ORDER[2], SHELL_ORDER[4]]
        steps = self.S.build(self.B, order, {"board": "+Z", "Shell": "+Z"})
        self.assertEqual([s["moves"][0]["label"] for s in steps if s["kind"] == "fit"],
                         ["lamp", "Cap"])

    def test_the_shell_is_named_where_it_covers_a_plug(self):
        by = {s["moves"][0]["label"]: v for s, v in zip(self.steps, self.views)}
        self.assertEqual(by["lamp_cable"]["hides"], ["Shell"])
        self.assertLess(by["lamp_cable"]["shown"], self.S.SHOWN_MIN)
        # a part that is seen on its way in is not opened for, though it
        # ends up covered; nor is anything for a part in the open
        for lab in ("Base", "board", "Cap", "lamp", "Shell"):
            self.assertEqual(by[lab]["hides"], [], lab)
        self.assertEqual(by["board"]["shown"], 1.0)

    def test_from_whichever_side_the_shell_covers_the_plug(self):
        # square on, the shell's wall is a grid of points with rows of
        # empty cells between them: the plug must not "show" through
        for az in (0.0, 90.0, 180.0, 33.0):
            views = self.S.views(self.steps, self.B, hero_az=az,
                                 prev=self.S.direction(az, 14.0))
            v = [w for s, w in zip(self.steps, views) if s["kind"] == "cable"][0]
            self.assertEqual(v["hides"], ["Shell"], (az, v))

    def test_sabotage_nothing_is_ever_opened(self):
        with mock.patch.object(self.S, "SHOWN_MIN", 0.0):
            views = self.S.views(self.steps, self.B)
        self.assertEqual([v["hides"] for v in views], [[]] * len(views))

    def test_a_wall_is_covered_with_points_whatever_else_the_body_has(self):
        # a flat-walled shell of large triangles, and 20 000 tiny ones on
        # top of it: the wall gets as many points as it does alone
        from test_steps_r1780 import box as bx
        shell = self.B["Shell"]["T"]
        rng = np.random.default_rng(0)
        tiny = np.array([50, 30, 43.0]) + rng.random((20000, 3, 3)) * 0.3
        counts = []
        for T in (shell, np.concatenate([shell, tiny])):
            Q = self.S._points(T, 1.0)
            counts.append(int(((Q[:, 1] > 56.9) & (Q[:, 2] < 40) & (Q[:, 2] > 8)).sum()))
        self.assertGreater(counts[0], 1000)
        self.assertEqual(counts[0], counts[1])
        # a box of twelve triangles: a point within a cell or so of
        # every place on it, and no more than about the limit of them
        Q = self.S._points(bx((0, 0, 0), (100, 60, 43)), 2.0)
        self.assertLess(len(Q), 2 * self.S.POINTS + 12)
        top = Q[Q[:, 2] > 42.9][:, :2]
        grid = np.stack(np.meshgrid(np.arange(1, 100, 7.0), np.arange(1, 60, 7.0)), -1)
        far = np.linalg.norm(grid.reshape(-1, 1, 2) - top[None], axis=2).min(axis=1)
        self.assertLess(float(far.max()), 2.0)

    def test_only_printed_parts_are_opened_and_no_more_than_the_limit(self):
        for v in self.views:
            self.assertLessEqual(len(v["hides"]), self.S.HIDES_MAX)
            self.assertTrue(all(self.B[x]["kind"] == "body" for x in v["hides"]))


@unittest.skipUnless(HAVE, "numpy and PIL")
class Video(unittest.TestCase):
    def scene(self):
        import render
        from test_promo_video_r730 import box as bx
        b = shelled()
        recs, Ts, Ns = [], [], []
        for lab in ("Base", "board", "lamp", "lamp_cable", "Cap", "Shell"):
            lo = b[lab]["T"].reshape(-1, 3).min(0)
            hi = b[lab]["T"].reshape(-1, 3).max(0)
            rec = {"label": lab, "kind": b[lab]["kind"], "color": [0.9, 0.3, 0.3]}
            if lab == "lamp":
                rec.update(name="Lamp", ports=[3])
            if lab == "lamp_cable":
                rec.update(cable_of="lamp")
            if lab == "Shell":
                # a closed box will do for the picture
                rec["color"] = [0.2, 0.3, 0.9]
            T, N = bx(tuple(lo), tuple(hi))
            if lab == "Shell":
                T, N = b[lab]["T"], np.repeat(np.cross(
                    b[lab]["T"][:, 1] - b[lab]["T"][:, 0],
                    b[lab]["T"][:, 2] - b[lab]["T"][:, 0])[:, None, :], 3, axis=1)
                N = N / np.linalg.norm(N, axis=2, keepdims=True)
            recs.append(rec)
            Ts.append(T)
            Ns.append(N)
        starts = np.cumsum([0] + [len(t) for t in Ts])
        return render.Scene(recs, np.concatenate(Ts), np.concatenate(Ns), starts)

    CHECKED = [
        {"title": "Base", "moves": [{"label": "Base", "from": None, "with": []}]},
        {"title": "Atech board", "moves": [{"label": "board", "from": [0, 0, 1], "with": []}]},
        {"title": "Key cap", "kind": "fit", "into": "Shell",
         "moves": [{"label": "Cap", "from": [0, 0, -1], "with": []}]},
        {"title": "Lamp", "kind": "fit", "into": "Shell",
         "moves": [{"label": "lamp", "from": [0, 0, -1], "with": []}]},
        {"title": "Lamp cable", "kind": "cable",
         "moves": [{"label": "lamp_cable", "from": None, "with": []}]},
        {"title": "Shell", "moves": [{"label": "Shell", "from": [0, 0, 1],
                                      "with": ["Cap", "lamp", "lamp_cable"]}]},
    ]

    def plan(self):
        import timeline
        sc = self.scene()
        return sc, timeline.Plan(sc, {"title": "Lamp"}, {"steps": self.CHECKED}, fps=12)

    def test_the_video_follows_the_checked_order_of_what_is_fitted_in(self):
        sc, plan = self.plan()
        got = [(s.kind, [sc.parts[k]["label"] for k in s.parts][0]) for s in plan.steps]
        self.assertEqual(got, [("base", "Base"), ("place", "board"), ("fit", "Cap"),
                               ("fit", "lamp"), ("cable", "lamp_cable"), ("place", "Shell")])
        self.assertEqual(plan.steps[2].title, "Key cap")
        self.assertIn("with Key cap, Lamp", plan.steps[-1].sub)

    def test_the_shell_is_see_through_while_the_cable_is_plugged_in(self):
        import timeline
        sc, plan = self.plan()
        shell = [k for k, p in enumerate(sc.parts) if p["label"] == "Shell"][0]
        cable = [s for s in plan.steps if s.kind == "cable"][0]
        self.assertEqual(cable.ghost, [shell])
        mid = plan.state(int((cable.t_in + cable.t_end) / 2 * plan.fps))
        self.assertAlmostEqual(mid["ghost"][shell], timeline.GHOST_ALPHA, places=3)
        # it comes back before the shell's own step, and two frames that
        # differ only in it are not one picture
        own = plan.steps[-1]
        late = plan.state(int((own.t_in + own.t_end) / 2 * plan.fps))
        self.assertNotIn("ghost", late)
        # two frames that differ only in how much of the shell shows are
        # not one picture: while it comes back the camera stands still
        f0 = int((cable.t_end - 0.6 * timeline.GHOST_FADE) * plan.fps)
        a, b = plan.key(f0), plan.key(f0 + 1)
        self.assertEqual(a[:-1], b[:-1])
        self.assertNotEqual(a[-1], b[-1])

    def test_a_ghost_lets_what_is_behind_it_show(self):
        import render
        import stage
        sc = self.scene()
        shell = [k for k, p in enumerate(sc.parts) if p["label"] == "Shell"][0]
        cam = render.camera(sc, 0.0, 10.0, 1.0)
        env = stage.environment()
        solid = render.render(sc, {}, cam, env, 96, 54, ss=1)
        thin = render.render(sc, {}, cam, env, 96, 54, ss=1, ghost={shell: 0.2})
        # the shell is blue, what it covers red: with the shell thin the
        # middle of the picture is redder
        mid = (slice(20, 34), slice(38, 58))

        def red(img):                   # how much redder than blue the middle is
            return float(img[mid][..., 0].mean() - img[mid][..., 2].mean())
        self.assertLess(red(solid), 0.0)
        self.assertGreater(red(thin), red(solid) + 0.1)
        same = render.render(sc, {}, cam, env, 96, 54, ss=1, ghost={shell: 1.0})
        np.testing.assert_allclose(same, solid, atol=1e-9)


if __name__ == "__main__":
    unittest.main()
