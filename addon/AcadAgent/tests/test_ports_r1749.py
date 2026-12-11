"""R1749: what the first whole-product run taught ("I want a car",
2026-12-09: six modules on cables, 18 minutes of moving them about).

- the plan: modules plug in unless their job is elsewhere - at most
  MAX_CABLED on cables, never a two-port module; plugged-in motors go on
  ports that face each other;
- a cabled module is cabled from the free port its ribbon reaches best
  (atech_hw.mount, tested with FreeCAD in test_hw_r1730); here: the plan
  follows what was built (sync_ports), and compare accepts it.

Pure: no FreeCAD.
"""
import copy
import os
import sys
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)
sys.path.insert(0, HERE)

import p2p_flow as F                         # noqa: E402
import p2p_plan as P                         # noqa: E402
from test_p2p_plan_r1720 import CAR          # noqa: E402


def car(**change):
    d = copy.deepcopy(CAR)
    d.update(change)
    return d


def texts(plan, level=None):
    return [p["text"] for p in P.problems(P.assign_ports(plan)[0])
            if level is None or p["level"] == level]


def built(*rows):
    out = []
    for label, module, ports, joint in rows:
        m = {"module": module, "ports": list(ports), "label": label, "joint": joint}
        if joint == "cable":
            m["cables"] = [{"port": p, "length": 60.0} for p in ports]
        out.append(m)
    return {"modules": out, "parts": ["Chassis", "Wheel_1", "Wheel_2", "Body_Shell"]}


BUILT = (("motor_rl", "dc_motor", [6], "seat"), ("motor_rr", "dc_motor", [14], "seat"),
         ("power", "usbc", [8], "seat"))


class PlanRules(unittest.TestCase):
    def test_motors_with_no_port_face_each_other(self):
        d = car()
        for m in d["modules"]:
            if m["module"] == "dc_motor":
                m["ports"] = []
        plan, changes = P.assign_ports(d)
        ports = {m["id"]: m["ports"] for m in plan["modules"]}
        self.assertEqual((ports["motor_rl"], ports["motor_rr"]), ([2], [10]))
        self.assertTrue(any("opposite each other" in c for c in changes), changes)
        self.assertEqual(P.errors(plan), [])

    def test_four_motors_take_two_such_pairs(self):
        d = car()
        d["modules"] = [dict(m, ports=[]) for m in d["modules"] if m["module"] == "dc_motor"]
        d["modules"] += [dict(d["modules"][0], id="motor_fl"), dict(d["modules"][1], id="motor_fr")]
        plan, _ = P.assign_ports(d)
        got = [tuple(m["ports"]) for m in plan["modules"] if m["module"] == "dc_motor"]
        self.assertEqual(got, [(2,), (10,), (5,), (13,)])

    def test_a_pair_that_is_taken_is_passed_over(self):
        d = car()
        for m in d["modules"]:
            if m["module"] == "dc_motor":
                m["ports"] = []
            if m["id"] == "eyes":
                m["ports"] = [10]
        plan, _ = P.assign_ports(d)
        ports = {m["id"]: m["ports"] for m in plan["modules"]}
        self.assertEqual((ports["motor_rl"], ports["motor_rr"]), ([5], [13]))

    def test_named_ports_are_kept(self):
        plan, _ = P.assign_ports(car())
        ports = {m["id"]: m["ports"] for m in plan["modules"]}
        self.assertEqual((ports["motor_rl"], ports["motor_rr"]), ([6], [14]))

    def test_every_mirror_pair_is_one(self):
        board = P._board()
        for a, b in P.MIRROR_PORTS:
            self.assertIn(a, board["ports"])
            self.assertIn(b, board["ports"])
            self.assertNotIn(P.RESET_PORT, (a, b))
            self.assertEqual(b - a, 8)

    def test_a_two_port_module_is_not_cabled(self):
        d = car()
        d["modules"].append({"id": "horn", "module": "speaker", "link": "cable",
                             "part": "body"})
        errs = texts(d, P.ERROR)
        self.assertTrue(any("horn (speaker) takes two ports" in t for t in errs), errs)
        d["modules"][-1]["link"] = "board"
        self.assertEqual(texts(d, P.ERROR), [])

    def test_at_most_four_on_cables(self):
        d = car()
        d["modules"] += [{"id": "start", "module": "button", "link": "cable", "part": "body"}]
        self.assertEqual(texts(d, P.ERROR), [], "four is allowed")
        d["modules"] += [{"id": "tilt", "module": "orientation", "link": "cable",
                          "part": "body"}]
        errs = texts(d, P.ERROR)
        self.assertTrue(any(t.startswith("5 modules are on cables") for t in errs), errs)

    def test_a_cabled_motor_is_a_warning(self):
        d = car()
        d["modules"][0]["link"] = "cable"
        self.assertEqual(texts(d, P.ERROR), [])
        self.assertTrue(any("motor_rl is a motor on a cable" in t
                            for t in texts(d, P.WARNING)))

    def test_the_planner_is_told(self):
        t = F.plan_system_prompt("/ws")
        self.assertIn("THIS IS THE NORMAL WAY", t)
        self.assertIn("at most\n  %d in a product" % P.MAX_CABLED, t)
        self.assertIn("never a module that takes two ports", t)
        self.assertIn("two ports that face each other across", t)


class PlanFollows(unittest.TestCase):
    def plan(self):
        return P.assign_ports(car())[0]

    def ports(self, plan):
        return {m["id"]: m["ports"] for m in plan["modules"]}

    def test_nothing_to_do_when_the_build_is_the_plan(self):
        plan = self.plan()
        p = self.ports(plan)
        b = built(*BUILT, ("eyes", "distance_sensor", p["eyes"], "cable"),
                  ("lamp_l", "light", p["lamp_l"], "cable"),
                  ("lamp_r", "light", p["lamp_r"], "cable"))
        new, changes = P.sync_ports(plan, b)
        self.assertEqual(changes, [])
        self.assertEqual(self.ports(new), p)

    def test_cabled_modules_move_to_where_they_were_cabled(self):
        plan = self.plan()
        p = self.ports(plan)
        b = built(*BUILT, ("eyes", "distance_sensor", [5], "cable"),
                  ("lamp_l", "light", [1], "cable"), ("lamp_r", "light", [9], "cable"))
        new, changes = P.sync_ports(plan, b)
        got = self.ports(new)
        self.assertEqual((got["eyes"], got["lamp_l"], got["lamp_r"]), ([5], [1], [9]))
        self.assertEqual(sorted(c[0] for c in changes),
                         sorted(i for i in ("eyes", "lamp_l", "lamp_r") if p[i] != got[i]))
        self.assertEqual(P.errors(new), [])
        self.assertEqual(self.ports(plan), p, "the plan given was not changed")
        # and the build is then the plan
        probs, _notes = P.compare(new, b)
        self.assertEqual([x for x in probs if x.startswith("PLAN:")], [])

    def test_twins_are_told_apart_by_their_labels(self):
        plan = self.plan()
        b = built(*BUILT, ("eyes", "distance_sensor", [7], "cable"),
                  ("lamp_r", "light", [1], "cable"), ("lamp_l", "light", [9], "cable"))
        got = self.ports(P.sync_ports(plan, b)[0])
        self.assertEqual((got["lamp_l"], got["lamp_r"]), ([9], [1]))

    def test_without_labels_they_are_matched_in_order(self):
        plan = self.plan()
        b = built(*BUILT, ("", "distance_sensor", [7], "cable"),
                  ("", "light", [1], "cable"), ("", "light", [9], "cable"))
        got = self.ports(P.sync_ports(plan, b)[0])
        self.assertEqual(sorted([got["lamp_l"][0], got["lamp_r"][0]]), [1, 9])

    def test_a_plugged_in_module_never_moves(self):
        plan = self.plan()
        p = self.ports(plan)
        b = built(("motor_rl", "dc_motor", [5], "seat"), ("motor_rr", "dc_motor", [14], "seat"),
                  ("power", "usbc", [8], "seat"),
                  ("eyes", "distance_sensor", p["eyes"], "cable"),
                  ("lamp_l", "light", p["lamp_l"], "cable"),
                  ("lamp_r", "light", p["lamp_r"], "cable"))
        new, changes = P.sync_ports(plan, b)
        self.assertEqual(changes, [])
        self.assertEqual(self.ports(new)["motor_rl"], [6])
        probs, _ = P.compare(plan, b)
        self.assertTrue(any("motor_rl (dc_motor) is planned on port 6" in x for x in probs),
                        probs)

    def test_compare_takes_a_cabled_module_on_another_port_as_a_note(self):
        plan = self.plan()
        p = self.ports(plan)
        other = next(n for n in (1, 2, 3, 5, 9, 10, 11, 13)
                     if all(n not in v for v in p.values()))
        b = built(*BUILT, ("eyes", "distance_sensor", [other], "cable"),
                  ("lamp_l", "light", p["lamp_l"], "cable"),
                  ("lamp_r", "light", p["lamp_r"], "cable"))
        probs, notes = P.compare(plan, b)
        self.assertEqual([x for x in probs if x.startswith("PLAN:")], [])
        self.assertTrue(any("eyes (distance_sensor) is cabled from port %d" % other in n
                            for n in notes), notes)

    def test_a_shape_only_plan_has_nothing_to_follow(self):
        plan = P.assign_ports(car(mode="cad", modules=[]))[0]
        self.assertEqual(P.sync_ports(plan, built(*BUILT))[1], [])

    def test_a_cable_that_is_too_long_still_fails(self):
        plan = self.plan()
        p = self.ports(plan)
        b = built(*BUILT, ("eyes", "distance_sensor", p["eyes"], "cable"),
                  ("lamp_l", "light", p["lamp_l"], "cable"),
                  ("lamp_r", "light", p["lamp_r"], "cable"))
        b["modules"][3]["cables"][0]["length"] = 102.0
        probs, _ = P.compare(plan, b)
        cable = [x for x in probs if x.startswith("CABLE:")]
        self.assertEqual(len(cable), 1)
        self.assertIn("hw.mount picks the nearest free port", cable[0])
        self.assertNotIn("plan.json", cable[0])


class Pairs(unittest.TestCase):
    """R1756: a two-port module only gets a pair of ports it seats on."""

    def horn(self, ports=()):
        d = car()
        d["modules"].append({"id": "horn", "module": "speaker", "link": "board",
                             "part": "body", "ports": list(ports)})
        plan, changes = P.assign_ports(d)
        return next(m["ports"] for m in plan["modules"] if m["id"] == "horn"), changes, plan

    def test_the_pairs_handed_out_seat(self):
        board = P._board()
        self.assertEqual(board["pairs"], [(1, 2), (4, 5), (9, 10), (10, 11), (13, 14)])
        for q in ((2, 3), (3, 4), (5, 6)):
            self.assertIn(q, board["adjacent"])
            self.assertNotIn(q, board["pairs"])

    def test_a_speaker_with_no_port_gets_one_of_them(self):
        ports, _changes, plan = self.horn()
        self.assertIn(tuple(ports), P.PAIRS_THAT_SEAT)
        self.assertEqual(P.errors(plan), [])

    def test_a_pair_it_does_not_seat_on_is_moved_and_said(self):
        ports, changes, _plan = self.horn([3, 4])
        self.assertIn(tuple(ports), P.PAIRS_THAT_SEAT)
        self.assertTrue(any("does not seat on ports 3 and 4" in c for c in changes), changes)

    def test_a_pair_that_seats_is_kept(self):
        self.assertEqual(self.horn([10, 11])[0], [10, 11])

    def test_the_planner_is_given_only_those(self):
        t = F.plan_system_prompt("/ws")
        self.assertIn("1+2 4+5 9+10 10+11 13+14", t)
        self.assertNotIn("3+4", t)


class PartNames(unittest.TestCase):
    """R1757: the hardware calls take a part's name or label for its id."""

    def setUp(self):
        import atech_hw as hw
        self.hw = hw
        self.plan = hw.use_plan(P.assign_ports(car())[0])

    def test_ids_names_and_labels(self):
        f = self.hw.part_id
        for said in ("chassis", "Chassis", "CHASSIS"):
            self.assertEqual(f(said), "chassis")
        for said in ("body", "Body shell", "Body_Shell", "body-shell"):
            self.assertEqual(f(said), "body", said)
        for said in ("wheel", "Wheel", "Wheel_1", "Wheel_2"):
            self.assertEqual(f(said), "wheel", said)
        self.assertEqual(f("board"), "board")
        self.assertEqual(f("eyes"), "eyes")
        self.assertIsNone(f(None))

    def test_a_name_that_is_nothing_of_the_plan_comes_back(self):
        self.assertEqual(self.hw.part_id("Roof"), "Roof")
        with self.assertRaises(self.hw.PlanError) as cm:
            self.hw.part_labels("Roof")
        self.assertIn("the plan has no part", str(cm.exception))

    def test_part_labels_takes_a_label(self):
        self.assertEqual(self.hw.part_labels("Body_Shell"), ["Body_Shell"])
        self.assertEqual(self.hw.part_labels("Wheel"), ["Wheel_1", "Wheel_2"])


class NoWayWords(unittest.TestCase):
    """R1760: what a ribbon's ways ran into, said once each."""

    TRIED = [
        ("straight", None, "the ribbon comes 0.00 mm from the keep-in volume near "
                           "(43.2, -83.1, 15.1)"),
        ("straight on out of the plug", None, "the ribbon comes 0.00 mm from the "
                                              "keep-in volume near (40.1, -86.0, 19.2)"),
        ("routed (smooth)", 80.0, "the ribbon comes 0.00 mm from the keep-in volume near "
                                  "(38.6, -87.6, 14.7)"),
        ("routed (grid)", 80.0, "the ribbon comes 0.00 mm from the keep-in volume near "
                                "(33.5, -90.9, 15.3)"),
        ("routed (grid)", 80.0, "the cable bends 1.0 mm round near (33.2, -89.2, 21.2), "
                                "tighter than a ribbon can without running through "
                                "itself: move the waypoint there further out"),
        ("routed (grid)", 80.0, "the ribbon comes 0.14 mm from Chassis near "
                                "(32.3, -91.7, 14.6)"),
        ("routed (grid)", None, None)]

    def test_each_thing_in_the_way_is_said_once(self):
        import atech_hw as hw
        t = hw._tried_words(self.TRIED)
        self.assertTrue(t.startswith("7 ways tried"), t)
        self.assertEqual(t.count("it meets the keep-in volume"), 1)
        self.assertIn("in 4 of the ways tried", t)
        self.assertIn("(43.2, -83.1, 15.1)", t)
        self.assertNotIn("(33.5, -90.9, 15.3)", t, "at most three places each")
        self.assertIn("it meets Chassis, near (32.3, -91.7, 14.6)", t)
        self.assertIn("the cable bends 1.0 mm round, near (33.2, -89.2, 21.2)", t)
        self.assertIn("no way found", t)
        self.assertIn("The inner volume is too tight there", t)
        self.assertLess(len(t), 520)

    def test_no_hint_about_the_inner_volume_when_it_was_not_in_the_way(self):
        import atech_hw as hw
        t = hw._tried_words(self.TRIED[4:])
        self.assertNotIn("inner volume", t)
        self.assertTrue(t.startswith("3 ways tried"), t)


class ScrewLabels(unittest.TestCase):
    """R1761: a screw is known by the word in its label, wherever it stands."""

    def test_the_rule(self):
        import re
        with open(os.path.join(KIT, "atech_geom.py"), encoding="utf-8") as fh:
            m = re.search(r'^SCREW_RE = r"(.+)"$', fh.read(), re.M)
        self.assertIsNotNone(m)
        rule = re.compile(m.group(1), re.I)
        for label in ("Screw_1", "screw", "Screws", "M3_Screw_Set_1", "M3 screw set",
                      "Body_Screw_2"):
            self.assertTrue(rule.search(label), label)
        for label in ("Screwdriver_Holder", "Corkscrew", "Screwed_Lid", "Thumbscrew",
                      "Body_Shell", "Chassis"):
            self.assertFalse(rule.search(label), label)

    def test_the_check_searches_the_label(self):
        # re.match would only find the word at the start of the label
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            code = fh.read()
        self.assertNotIn("re.match(atech_geom.SCREW_RE", code)
        self.assertGreaterEqual(code.count("re.search(atech_geom.SCREW_RE"), 2)


class Kept(unittest.TestCase):
    """R1764/R1766: what the hardware calls keep between checks (the parts
    of it that need no FreeCAD; cold against warm is measured on whole
    models, see the plan's log)."""

    def setUp(self):
        import atech_hw as hw
        import tempfile
        self.hw = hw
        self.d = tempfile.mkdtemp(prefix="atech-r1766-")
        self.addCleanup(__import__("shutil").rmtree, self.d, True)

    def test_plain_results_come_back_as_they_were(self):
        hw = self.hw
        out = {"report": {"gap_mm": 0.9, "sides": ("+X", "-X"), "n": 3, "ok": True,
                          "note": None}, "list": [1, 2.5, "a"], "none": None}
        rec = hw._enc(out, "k", self.d, [0])
        import json
        back = hw._dec(json.loads(json.dumps(rec)), "k", self.d)
        self.assertEqual(back, out)
        self.assertIsInstance(back["report"]["sides"], tuple)

    def test_what_cannot_be_kept_is_not(self):
        hw = self.hw
        with self.assertRaises(hw._NotKept):
            hw._enc({"x": object()}, "k", self.d, [0])
        with self.assertRaises(hw._NotKept):
            hw._enc({1: "a key that is not text"}, "k", self.d, [0])

    def test_a_plan_given_as_a_dict_keeps_nothing(self):
        hw = self.hw
        hw.use_plan(P.assign_ports(car())[0])
        self.assertIsNone(hw._cache_path())
        self.assertIsNone(hw._fixture_dir())
        self.assertIsNone(hw._fixture_key("pocket", None, ("eyes",), {}))

    def test_a_tests_sabotage_switch_turns_it_off(self):
        hw = self.hw
        ws = self.d
        P.save(P.assign_ports(car())[0], ws)
        hw.use_plan(ws)
        self.assertEqual(hw._cache_path(), os.path.join(ws, hw.CACHE_FILE))
        hw._SABOTAGE["pocket_shrink"] = 0.5
        try:
            self.assertIsNone(hw._cache_path())
        finally:
            hw._SABOTAGE.clear()
        os.environ[hw.CACHE_OFF_ENV] = "1"
        try:
            self.assertIsNone(hw._cache_path())
        finally:
            os.environ.pop(hw.CACHE_OFF_ENV, None)

    def test_arguments_are_told_apart(self):
        f = self.hw._fp_arg
        self.assertEqual(f((1.00004, "x", None, True)), [1.0, "x", None, True])
        self.assertNotEqual(f(1.001), f(1.002))

    def test_the_records_are_kept_small(self):
        self.assertLessEqual(self.hw.FIXTURE_MAX, 60)
        self.assertLessEqual(self.hw.CACHE_MAX, 200)


class LeftOut(unittest.TestCase):
    """R1755: a module the assembly order leaves out goes on where it can."""

    def order(self, assembly, **change):
        d = car(assembly=assembly, **change)
        plan = P.assign_ports(d)[0]
        return P.full_order(plan), plan

    def test_the_usbc_module_goes_on_right_after_the_board_and_its_modules(self):
        order, plan = self.order(["chassis", "board", "motor_rl", "motor_rr", "body",
                                  "eyes", "lamp_l", "lamp_r", "wheel", "caster"])
        self.assertLess(order.index("power"), order.index("body"))
        self.assertEqual(order[:5], ["chassis", "board", "motor_rl", "motor_rr", "power"])
        # the planner never lists it: no warning for that alone
        self.assertEqual([p["text"] for p in P.problems(plan)
                          if "leaves out" in p["text"]], [])

    def test_a_cabled_module_goes_on_after_the_part_that_holds_it(self):
        order, plan = self.order(["chassis", "board", "motor_rl", "motor_rr", "power",
                                  "body", "lamp_l", "lamp_r", "wheel", "caster"])
        self.assertEqual(order.index("eyes"), order.index("body") + 1)
        self.assertTrue(any("leaves out eyes" in p["text"] for p in P.problems(plan)))

    def test_a_plugged_in_module_goes_on_with_the_others(self):
        order, _plan = self.order(["chassis", "board", "motor_rl", "power", "body",
                                   "eyes", "lamp_l", "lamp_r", "wheel", "caster"])
        self.assertLess(order.index("motor_rr"), order.index("body"))
        self.assertGreater(order.index("motor_rr"), order.index("board"))

    def test_an_order_that_names_everything_is_kept(self):
        full = ["chassis", "board", "motor_rl", "motor_rr", "power", "body", "eyes",
                "lamp_l", "lamp_r", "wheel", "caster"]
        self.assertEqual(self.order(full)[0], full)


if __name__ == "__main__":
    unittest.main()
