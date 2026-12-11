"""R1740: atech_assembly - can each part come in by a straight move, in the
plan's order?

Pure numpy: bodies are boxes made of twelve triangles (and things built of
such boxes). The check on real tessellations runs in ./check.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)

try:
    import numpy as np
except ImportError:                                     # pragma: no cover
    np = None

import atech_assembly as A   # noqa: E402


def box(x0, y0, z0, x1, y1, z1):
    """Twelve triangles of a box, normals outward."""
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6),
             (1, 2, 6, 5), (3, 0, 4, 7)]
    tris = []
    for a, b, c, d in quads:
        tris += [(v[a], v[b], v[c]), (v[a], v[c], v[d])]
    return np.array(tris, dtype=float)


def join(*parts):
    return np.concatenate(parts)


def tray(x0, y0, z0, x1, y1, z1, wall=2.0, top=False, open_side=None):
    """A box-shaped housing made of plates: floor, four walls, and a roof
    when `top`; `open_side` ("+X" ...) leaves that wall out."""
    plates = [box(x0, y0, z0, x1, y1, z0 + wall)]
    if top:
        plates.append(box(x0, y0, z1 - wall, x1, y1, z1))
    walls = {"-X": box(x0, y0, z0, x0 + wall, y1, z1),
             "+X": box(x1 - wall, y0, z0, x1, y1, z1),
             "-Y": box(x0, y0, z0, x1, y0 + wall, z1),
             "+Y": box(x0, y1 - wall, z0, x1, y1, z1)}
    for side, w in walls.items():
        if side != open_side:
            plates.append(w)
    return join(*plates)


def body(label, T, kind="part", move=True):
    return {"label": label, "T": T, "kind": kind, "move": move}


def placed(*bodies):
    out = []
    for i, (label, T) in enumerate(bodies):
        pts, area, normals = A.samples(T)
        out.append({"id": "b%d" % i, "label": label, "pts": pts, "area": area,
                    "normals": normals})
    return out


@unittest.skipIf(np is None, "numpy is not installed")
class Rays(unittest.TestCase):
    def test_a_ray_meets_what_is_ahead_and_not_what_is_behind(self):
        T = box(0, 0, 10, 10, 10, 20)
        Q = np.array([(5, 5, 0), (5, 5, 30), (50, 5, 0), (5, 5, 15)], dtype=float)
        self.assertEqual(A.ray_hits(Q, T, (0, 0, 1)).tolist(), [True, False, False, True])
        self.assertEqual(A.ray_hits(Q, T, (0, 0, -1)).tolist(), [False, True, False, True])

    def test_samples_sit_inside_the_body_and_carry_its_area(self):
        pts, area, normals = A.samples(box(0, 0, 0, 10, 20, 30))
        self.assertAlmostEqual(float(abs(normals).sum(axis=1).min()), 1.0, places=6)
        self.assertAlmostEqual(float(area.sum()), 2 * (200 + 300 + 600), places=6)
        self.assertTrue((pts[:, 0] > 0).all() and (pts[:, 0] < 10).all())
        self.assertTrue((pts[:, 2] > 0).all() and (pts[:, 2] < 30).all())
        self.assertGreater(len(pts), 12, "the large faces were not split")


@unittest.skipIf(np is None, "numpy is not installed")
class WayIn(unittest.TestCase):
    def test_a_block_in_an_open_tray_comes_in_from_above_only(self):
        tr = tray(0, 0, 0, 40, 40, 20)
        block = box(2.3, 2.3, 2.3, 37.7, 37.7, 18)
        got = A.way_in(block, placed(("Tray", tr)))
        self.assertTrue(got["ok"])
        self.assertEqual(got["dir"], "+Z")
        every = A.way_in(block, placed(("Tray", tr)), axes=A.AXES[1:])
        self.assertFalse(every["ok"], "it passed through a wall or the floor")
        self.assertEqual(every["by"], "Tray")
        self.assertGreater(every["blocked_mm2"], 100)

    def test_a_closed_box_round_a_block_has_no_way_in(self):
        closed = tray(0, 0, 0, 40, 40, 20, top=True)
        block = box(5, 5, 5, 35, 35, 15)
        got = A.way_in(block, placed(("Case", closed)))
        self.assertFalse(got["ok"])
        self.assertEqual(sorted(got["all"]), ["+X", "+Y", "+Z", "-X", "-Y", "-Z"])
        self.assertTrue(all(v > 50 for v in got["all"].values()), got["all"])

    def test_the_closed_case_cannot_be_put_over_the_block_either(self):
        closed = tray(0, 0, 0, 40, 40, 20, top=True)
        block = box(5, 5, 5, 35, 35, 15)
        got = A.way_in(closed, placed(("Board", block)))
        self.assertFalse(got["ok"], "a sealed box went on round its contents")

    def test_a_drawer_slides_out_of_its_open_side(self):
        sleeve = tray(0, 0, 0, 60, 40, 20, top=True, open_side="+X")
        drawer = box(2.2, 2.2, 2.2, 58, 37.8, 17.8)
        got = A.way_in(drawer, placed(("Sleeve", sleeve)))
        self.assertTrue(got["ok"])
        self.assertEqual(got["dir"], "+X")

    def test_faces_that_lie_against_each_other_do_not_block(self):
        tr = tray(0, 0, 0, 40, 40, 20)
        snug = box(2, 2, 2, 38, 38, 18)             # no clearance at all
        self.assertTrue(A.way_in(snug, placed(("Tray", tr)))["ok"])

    def test_a_lid_on_top(self):
        tr = tray(0, 0, 0, 40, 40, 20)
        lid = box(0, 0, 20, 40, 40, 22)
        got = A.way_in(lid, placed(("Tray", tr)))
        self.assertTrue(got["ok"])
        self.assertEqual(got["dir"], "+Z")

    def test_a_small_hook_blocks_unless_the_joint_is_a_snap(self):
        tr = tray(0, 0, 0, 40, 40, 20)
        rim = box(2, 14, 17, 4.0, 26, 18)           # a lip inside the wall, 2 x 12 mm
        housing = join(tr, rim)
        block = box(2.3, 2.3, 2.3, 37.7, 37.7, 16)  # sits under the lip
        plain = A.way_in(block, placed(("Tray", housing)))
        self.assertFalse(plain["ok"])
        # the lip's underside is what stands in the way: 2 x 12 mm, less
        # the 0.3 mm the block clears the wall by
        self.assertAlmostEqual(plain["blocked_mm2"], 1.7 * 12, delta=6.0)
        self.assertEqual(plain["dir"], "+Z")
        snapped = A.way_in(block, placed(("Tray", housing)), allow={"b0": A.SNAP_MM2})
        self.assertTrue(snapped["ok"])

    def test_what_blocks_is_named_with_a_place(self):
        tr = tray(0, 0, 0, 40, 40, 20)
        bar = box(0, 18, 20, 40, 22, 23)            # a bar across the opening
        block = box(5, 5, 5, 35, 35, 15)
        got = A.way_in(block, placed(("Tray", tr), ("Crossbar", bar)), axes=A.AXES[:1])
        self.assertFalse(got["ok"])
        self.assertEqual(got["by"], "Crossbar")
        self.assertAlmostEqual(got["at"][1], 20.0, delta=1.5)


@unittest.skipIf(np is None, "numpy is not installed")
class Order(unittest.TestCase):
    def setUp(self):
        self.bodies = {
            "chassis": body("Chassis", tray(0, 0, 0, 60, 40, 12)),
            "board": body("the board", box(4, 4, 3, 56, 36, 9), kind="board"),
            "motor": body("motor", box(56.2, 10, 3, 57.5, 30, 9), kind="module",
                          move=False),
            "body": body("Body_Shell", join(box(0, 0, 12, 60, 40, 14),
                                            box(0, 0, 14, 60, 2, 30))),
        }

    def test_a_buildable_order(self):
        rows = A.check_order(self.bodies, ["chassis", "board", "motor", "body"],
                             [("board", "chassis", "slot"), ("body", "chassis", "screws")])
        self.assertEqual([r["id"] for r in rows], ["board", "body"])
        self.assertTrue(all(r["ok"] for r in rows), rows)
        self.assertEqual(rows[0]["dir"], "+Z")
        self.assertIn("ASSEMBLY the board goes in from above", A.sentence(rows[0]))

    def test_the_wrong_order_is_put_right(self):
        """R1789: the shell first, so the board would have to pass through
        it. Until then that failed the check and the agent was told to
        change the order in plan.json; now the board goes on at the last
        moment it still has a way in, and the check says so."""
        rows = A.check_order(self.bodies, ["chassis", "body", "board"],
                             [("board", "chassis", "slot")])
        self.assertEqual([r["id"] for r in rows], ["board", "body"])
        board = rows[0]
        self.assertTrue(board["ok"])
        self.assertEqual(board["dir"], "+Z")
        self.assertIn("once Body_Shell is on it has no way in", A.sentence(board))

    def test_a_part_with_no_way_in_at_any_moment_is_caught(self):
        # a board in a tray that is closed all round: no order helps
        self.bodies["chassis"]["T"] = tray(0, 0, 0, 60, 40, 12, top=True)
        rows = A.check_order(self.bodies, ["chassis", "body", "board"],
                             [("board", "chassis", "slot")])
        board = [r for r in rows if r["id"] == "board"][0]
        self.assertFalse(board["ok"])
        self.assertGreater(min(board["all"].values()), 100)
        self.assertEqual(board["by"], "Chassis")
        text = A.sentence(board)
        self.assertIn("the board cannot be put in its place by a straight move", text)
        self.assertIn("No other moment in the assembly lets it in either", text)

    def test_a_module_is_an_obstacle_but_is_not_moved(self):
        rows = A.check_order(self.bodies, ["chassis", "board", "motor"], [])
        self.assertEqual([r["id"] for r in rows], ["board"])

    def test_a_part_comes_in_with_the_modules_it_holds(self):
        # R1762: a button in a pocket of the lid's own roof, held from
        # below by the lid's own cap. Placed before the lid (the plan's
        # order), it blocks the lid coming down - unless it is known to
        # sit in the lid, with which it comes in.
        lid = join(box(0, 0, 20, 60, 40, 22),                       # the roof
                   box(22, 12, 14, 38, 28, 15),                     # the cap under the button
                   box(21, 11, 15, 22, 29, 20), box(38, 11, 15, 39, 29, 20),   # its pocket's
                   box(22, 11, 15, 38, 12, 20), box(22, 28, 15, 38, 29, 20))   # four walls
        b = {
            "chassis": body("Chassis", tray(0, 0, 0, 60, 40, 12)),
            "button": body("start_button", box(23, 13, 15.2, 37, 27, 19.8),
                           kind="module", move=False),
            "lid": body("Lid", lid),
        }
        order, joints = ["chassis", "button", "lid"], [("lid", "chassis", "screws")]
        row = [r for r in A.check_order(b, order, joints) if r["id"] == "lid"][0]
        self.assertFalse(row["ok"], "a module that is not the lid's blocks it")
        self.assertEqual(row["by"], "start_button")
        b["button"]["with"] = "lid"
        row = [r for r in A.check_order(b, order, joints) if r["id"] == "lid"][0]
        self.assertTrue(row["ok"], row)
        self.assertEqual(row["carries"], ["start_button"])
        self.assertIn("with start_button in it", A.sentence(row))
        # held by another part, it still blocks
        b["button"]["with"] = "chassis"
        row = [r for r in A.check_order(b, order, joints) if r["id"] == "lid"][0]
        self.assertFalse(row["ok"])

    def test_a_threaded_or_hinged_part_is_not_a_straight_move(self):
        self.bodies["cap"] = body("Cap", box(20, 15, 14, 40, 25, 20))
        rows = A.check_order(self.bodies, ["chassis", "body", "cap"],
                             [("cap", "body", "thread")])
        cap = [r for r in rows if r["id"] == "cap"][0]
        self.assertIsNone(cap["ok"])
        self.assertIn("not a straight move (thread)", A.sentence(cap))

    def test_out_of_time_is_not_a_pass(self):
        clock = iter([0.0, 100.0, 200.0, 300.0, 400.0])
        rows = A.check_order(self.bodies, ["chassis", "board", "body"], [],
                             budget_s=1.0, now=lambda: next(clock))
        self.assertTrue(rows)
        self.assertTrue(all(r["ok"] is None for r in rows))
        self.assertIn("not checked", A.sentence(rows[0]))

    def test_a_body_with_no_surface_is_left_out(self):
        self.bodies["ghost"] = body("Ghost", None)
        rows = A.check_order(self.bodies, ["chassis", "ghost", "board"], [])
        self.assertEqual([r["id"] for r in rows], ["board"])


class Outward(unittest.TestCase):
    """R1786: of several free ways in, the one that leads away from what
    the part is joined to. MEASURED 2026-12-10 on a robot: a wheel pressed
    on a motor shaft "came down from above" in the assembly video. The
    thin shaft blocks less than the noise of the sampling, so the wheel
    is free from above as well as from the side, and "from above" was
    tried first."""

    def setUp(self):
        # a motor with a thin shaft out of its +Y end, a wheel (a ring of
        # four walls) round the shaft
        shaft = box(29.6, 20, 5.6, 30.4, 23, 6.4)
        self.bodies = {
            "chassis": body("Chassis", box(0, 0, 0, 60, 20, 2)),
            "motor": body("motor", join(box(24, 4, 2, 36, 20, 10), shaft),
                          kind="module", move=False),
            "wheel": body("Wheel", join(
                box(20, 20.5, -4, 40, 22.5, 5), box(20, 20.5, 7, 40, 22.5, 16),
                box(20, 20.5, 5, 29, 22.5, 7), box(31, 20.5, 5, 40, 22.5, 7))),
        }
        self.order = ["chassis", "motor", "wheel"]

    def test_the_directions_along_a_lean_come_first(self):
        names = [n for n, _d in A.leaning(A.AXES, (0, 3, 0.2))]
        self.assertEqual(names[0], "+Y")
        self.assertEqual(names[-1], "-Y")
        # what is as much along it keeps its order: "from above" before the sides
        self.assertLess(names.index("+Z"), names.index("+X"))
        self.assertEqual(A.leaning(A.AXES, None), A.AXES)
        self.assertEqual(A.leaning(A.AXES, (0, 0, 0)), A.AXES)

    def test_where_a_part_lies_from_its_mate(self):
        got = A.outward(self.bodies["wheel"]["T"], [self.bodies["motor"]["T"]])
        self.assertGreater(got[1], 5.0)                 # out along the shaft
        self.assertLess(abs(got[0]), 1.0)
        # a part in the middle of its mate lies nowhere from it
        self.assertIsNone(A.outward(box(28, 11.5, 4, 32, 15.5, 8), [self.bodies["motor"]["T"]]))
        self.assertIsNone(A.outward(self.bodies["wheel"]["T"], []))

    def test_a_wheel_on_a_shaft_comes_in_along_the_shaft(self):
        rows = A.check_order(self.bodies, self.order, [("wheel", "motor", "shaft")])
        row = [r for r in rows if r["id"] == "wheel"][0]
        self.assertTrue(row["ok"])
        self.assertEqual(row["dir"], "+Y")

    def test_sabotage_without_the_joint_it_is_from_above_again(self):
        """The joint is what says where the wheel lies from: without it
        the first free direction is taken, as before."""
        rows = A.check_order(self.bodies, self.order, [])
        row = [r for r in rows if r["id"] == "wheel"][0]
        self.assertTrue(row["ok"])
        self.assertEqual(row["dir"], "+Z")

    def test_a_direction_that_is_blocked_is_still_not_taken(self):
        """Leaning toward a side does not make it free: a wall in the way
        sends the part round by the next one."""
        self.bodies["fender"] = body("Fender", box(15, 26, -6, 45, 28, 18))
        rows = A.check_order(self.bodies, ["chassis", "motor", "fender", "wheel"],
                             [("wheel", "motor", "shaft")])
        row = [r for r in rows if r["id"] == "wheel"][0]
        self.assertTrue(row["ok"])
        self.assertNotEqual(row["dir"], "+Y")

if __name__ == "__main__":
    unittest.main()
