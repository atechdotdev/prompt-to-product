"""R1720: p2p_plan - the product plan (parts tree, modules, joints,
assembly order), its port assignment and its checks.

Pure Python. The SDK catalog is the snapshot in the repository
($ATECH_SDK_CATALOG=snapshot), so the port facts do not depend on what is
installed.
"""
import copy
import os
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)

import p2p_plan as P   # noqa: E402

CAR = {
    "name": "Explorer car", "summary": "A small car that drives itself round "
    "things in its way.", "mode": "product", "size_mm": [220, 140, 80],
    "modules": [
        {"id": "motor_rl", "module": "dc_motor", "does": "drives the rear left wheel",
         "where": "rear left, shaft out to the side", "link": "board", "ports": [6],
         "part": "chassis"},
        {"id": "motor_rr", "module": "dc_motor", "does": "drives the rear right wheel",
         "link": "board", "ports": [14], "part": "chassis"},
        {"id": "eyes", "module": "distance_sensor", "does": "sees what is ahead",
         "where": "in the nose, looking forward", "link": "cable", "ports": [7],
         "part": "body"},
        {"id": "lamp_l", "module": "light", "link": "cable", "part": "body"},
        {"id": "lamp_r", "module": "light", "link": "cable", "part": "body"},
    ],
    "behaviours": [{"when": "something is nearer than 15 cm", "then": "it turns away",
                    "uses": ["eyes", "motor_rl", "motor_rr"]}],
    "parts": [
        {"id": "drive", "name": "Drive train", "kind": "assembly"},
        {"id": "chassis", "name": "Chassis", "kind": "printed", "parent": "drive",
         "does": "carries the board and the motors"},
        {"id": "wheel", "name": "Wheel", "kind": "printed", "parent": "drive", "count": 2},
        {"id": "body", "name": "Body shell", "kind": "printed"},
        {"id": "caster", "name": "Caster ball", "kind": "bought"},
    ],
    "joints": [
        {"a": "board", "b": "chassis", "type": "slot", "note": "slides in from the back"},
        {"a": "body", "b": "chassis", "type": "screws", "note": "4 x M3 from below"},
        {"a": "wheel", "b": "motor_rl", "type": "shaft"},
        {"a": "wheel", "b": "motor_rr", "type": "shaft"},
        {"a": "caster", "b": "chassis", "type": "snap"},
    ],
    "assembly": ["chassis", "board", "motor_rl", "motor_rr", "power", "body",
                 "eyes", "lamp_l", "lamp_r", "wheel", "caster"],
}


def car(**kw):
    d = copy.deepcopy(CAR)
    d.update(kw)
    return d


def texts(problems, level=None):
    return [p["text"] for p in problems if level is None or p["level"] == level]


class Clean(unittest.TestCase):
    def test_never_raises_on_rubbish(self):
        for junk in (None, [], "a plan", 7, {"modules": "many"}, {"parts": [1, None]},
                     {"joints": [{"a": 1}]}, {"size_mm": ["a", 2, 3]},
                     {"assembly": {"x": 1}}, {"modules": [{"module": None}]}):
            c = P.clean(junk)
            self.assertEqual(c["v"], P.VERSION)
            self.assertIsInstance(P.problems(junk), list)

    def test_ids_are_made_safe_and_unique(self):
        c = P.clean({"parts": [{"name": "Body Shell!"}, {"name": "body shell"},
                               {"id": "../../etc", "name": "X"}],
                     "modules": [{"module": "light"}, {"module": "light"},
                                 {"id": "board", "module": "button"}]})
        self.assertEqual([p["id"] for p in c["parts"]], ["body_shell", "etc"])
        self.assertEqual([m["id"] for m in c["modules"]], ["light", "light_2", "board_2"])

    def test_a_shape_only_plan_has_no_modules(self):
        c = P.clean(car(mode="cad"))
        self.assertEqual(c["modules"], [])
        self.assertNotIn(P.BOARD_ID, P.nodes(c))

    def test_save_and_load(self):
        d = tempfile.mkdtemp(prefix="atech-r1720-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        P.save(CAR, d)
        self.assertEqual(P.load(d), P.clean(CAR))
        self.assertIsNone(P.load(os.path.join(d, "nothing")))

    def test_labels(self):
        self.assertEqual(P.label_for("body shell"), "Body_Shell")
        self.assertEqual(P.norm_label("Body_Shell"), P.norm_label("body-shell"))


class Ports(unittest.TestCase):
    def test_power_is_added_on_port_8(self):
        plan, _ch = P.assign_ports(CAR)
        usb = [m for m in plan["modules"] if m["module"] == "usbc"]
        self.assertEqual(len(usb), 1)
        self.assertEqual(usb[0]["ports"], [8])
        self.assertEqual(usb[0]["id"], "power")

    def test_asked_ports_are_kept_and_the_rest_filled(self):
        plan, changes = P.assign_ports(CAR)
        by = {m["id"]: m["ports"] for m in plan["modules"]}
        self.assertEqual(by["motor_rl"], [6])
        self.assertEqual(by["motor_rr"], [14])
        self.assertEqual(by["eyes"], [7])
        self.assertTrue(by["lamp_l"] and by["lamp_r"])
        used = [p for ps in by.values() for p in ps]
        self.assertEqual(len(used), len(set(used)), "a port was given twice")
        self.assertNotIn(12, used)
        self.assertEqual(len(changes), 2)
        self.assertEqual(P.errors(plan), [])

    def test_a_forbidden_port_is_moved_and_said(self):
        d = car()
        d["modules"][0]["ports"] = [8]          # a motor on the USB-C port
        d["modules"][1]["ports"] = [12]         # ... and on the reset port
        plan, changes = P.assign_ports(d)
        by = {m["id"]: m["ports"] for m in plan["modules"]}
        self.assertNotIn(8, by["motor_rl"])
        self.assertNotIn(12, by["motor_rr"])
        self.assertTrue(any("motor_rl moved from port 8" in c for c in changes))
        self.assertEqual(P.errors(plan), [])

    def test_two_port_modules_get_a_pair(self):
        d = car()
        d["modules"] += [{"id": "face", "module": "screen", "link": "board", "part": "body"},
                         {"id": "voice", "module": "speaker", "link": "board", "part": "body"}]
        plan, _ch = P.assign_ports(d)
        pairs = {(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (9, 10), (10, 11), (13, 14)}
        by = {m["id"]: tuple(m["ports"]) for m in plan["modules"]}
        self.assertIn(by["face"], pairs)
        self.assertIn(by["voice"], pairs)
        self.assertEqual(P.errors(plan), [])

    def test_the_search_finds_a_fit_a_greedy_pass_would_miss(self):
        # the robot arm can only use ports 3 or 4 (uart); six lights would
        # take them first in port order
        mods = [{"id": "l%d" % i, "module": "light", "part": "case"} for i in range(11)]
        mods.append({"id": "arm", "module": "robot_arm", "part": "case"})
        plan, _ch = P.assign_ports({"name": "x", "modules": mods, "parts": [
            {"id": "case", "name": "Case"}], "joints": [
            {"a": "board", "b": "case", "type": "slot"}]})
        arm = [m for m in plan["modules"] if m["id"] == "arm"][0]
        self.assertIn(arm["ports"], ([3], [4]))
        self.assertTrue(all(m["ports"] for m in plan["modules"]))

    def test_too_many_modules_is_an_error_that_says_what_to_do(self):
        mods = [{"id": "l%d" % i, "module": "light", "part": "case"} for i in range(13)]
        plan, _ch = P.assign_ports({"name": "x", "modules": mods, "parts": [
            {"id": "case", "name": "Case"}], "joints": [
            {"a": "board", "b": "case", "type": "slot"}]})
        errs = P.errors(plan)
        self.assertEqual(len([e for e in errs if "No port is free" in e["text"]]), 1)
        self.assertIn("Take a module away", errs[0]["fix"])

    def test_the_reset_button_may_sit_on_12(self):
        d = car()
        d["modules"].append({"id": "reset", "module": "button", "ports": [12],
                             "link": "board", "part": "chassis"})
        plan, changes = P.assign_ports(d)
        self.assertEqual([m["ports"] for m in plan["modules"] if m["id"] == "reset"], [[12]])
        self.assertFalse([c for c in changes if c.startswith("reset")])


class Problems(unittest.TestCase):
    def setUp(self):
        self.plan, _ch = P.assign_ports(CAR)

    def test_the_car_is_sound(self):
        self.assertEqual(P.errors(self.plan), [])

    def test_an_unknown_module(self):
        d = car()
        d["modules"].append({"id": "laser", "module": "laser_cannon", "part": "body"})
        plan, _ch = P.assign_ports(d)
        self.assertIn('There is no Atech module called "laser_cannon".',
                      texts(P.errors(plan)))

    def test_a_module_nothing_holds(self):
        d = car()
        d["modules"][2]["part"] = None
        plan, _ch = P.assign_ports(d)
        self.assertIn("Nothing holds eyes.", texts(P.errors(plan)))
        d["modules"][2]["part"] = "bonnet"
        plan, _ch = P.assign_ports(d)
        self.assertTrue(any("not a part of the plan" in t for t in texts(P.errors(plan))))

    def test_a_part_joined_to_nothing(self):
        d = car()
        d["parts"].append({"id": "spoiler", "name": "Spoiler"})
        plan, _ch = P.assign_ports(d)
        self.assertIn("Spoiler is not joined to the rest of the product.",
                      texts(P.errors(plan)))

    def test_nothing_holds_the_board(self):
        d = car()
        d["joints"] = [j for j in d["joints"] if "board" not in (j["a"], j["b"])]
        plan, _ch = P.assign_ports(d)
        self.assertIn("Nothing holds the Atech board.", texts(P.errors(plan)))

    def test_a_shaft_joint_needs_a_motor(self):
        d = car()
        d["joints"].append({"a": "wheel", "b": "body", "type": "shaft"})
        plan, _ch = P.assign_ports(d)
        self.assertTrue(any("has no motor" in t for t in texts(P.errors(plan))))

    def test_an_unknown_joint_and_an_unknown_end(self):
        d = car()
        d["joints"] += [{"a": "body", "b": "chassis", "type": "welded"},
                        {"a": "body", "b": "roof", "type": "snap"}]
        errs = texts(P.errors(P.assign_ports(d)[0]))
        self.assertTrue(any('"welded"' in t for t in errs))
        self.assertTrue(any('names "roof"' in t for t in errs))

    def test_a_part_that_only_rests_is_a_warning(self):
        d = car()
        d["parts"].append({"id": "tray", "name": "Tray"})
        d["joints"].append({"a": "tray", "b": "body", "type": "rests"})
        got = P.problems(P.assign_ports(d)[0])
        self.assertTrue(any("only rests in place" in p["text"] and p["level"] == "warning"
                            for p in got))
        self.assertEqual([p for p in got if p["level"] == "error"], [])

    def test_assembly_order(self):
        d = car(assembly=["motor_rl", "board", "chassis"])
        errs = texts(P.errors(P.assign_ports(d)[0]))
        self.assertTrue(any("motor_rl plugs into the board but comes before it" in t
                            for t in errs))
        d = car(assembly=["body", "wheel", "chassis"])
        errs = texts(P.errors(P.assign_ports(d)[0]))
        self.assertTrue(any("before anything it is joined to" in t for t in errs))

    def test_the_full_order_holds_everything_once(self):
        order = P.full_order(P.clean(car(assembly=["chassis"])))
        self.assertEqual(order[0], "chassis")
        self.assertEqual(sorted(order), sorted(P.nodes(P.clean(CAR))))
        self.assertLess(order.index("board"), order.index("motor_rl"))

    def test_no_printed_part(self):
        errs = texts(P.errors({"name": "x", "mode": "cad", "parts": []}))
        self.assertIn("The plan has no printed part.", errs)

    def test_usbc_on_a_cable_is_refused(self):
        d = car()
        d["modules"].append({"id": "usb", "module": "usbc", "link": "cable",
                             "ports": [8], "part": "chassis"})
        errs = texts(P.errors(P.assign_ports(d)[0]))
        self.assertTrue(any("it has no cable" in t for t in errs))

    def test_every_problem_says_how_to_fix_it_or_is_a_warning(self):
        d = car()
        d["modules"][2]["part"] = None
        d["parts"].append({"id": "spoiler", "name": "Spoiler"})
        d["joints"].append({"a": "body", "b": "chassis", "type": "welded"})
        for p in P.errors(P.assign_ports(d)[0]):
            self.assertTrue(p["fix"], p["text"])


class Shapes(unittest.TestCase):
    def setUp(self):
        self.plan, _ch = P.assign_ports(CAR)

    def test_to_atech_feeds_the_wiring_and_the_firmware(self):
        at = P.to_atech(self.plan)
        self.assertEqual(len(at["modules"]), 6)
        cabled = [m for m in at["modules"] if m["joint"] == "cable"]
        self.assertEqual(len(cabled), 3)
        self.assertEqual(cabled[0]["cables"][0]["length"], 80.0)
        fw = P.firmware_modules(self.plan)
        self.assertEqual(sorted(e["id"] for e in fw),
                         ["dc_motor", "dc_motor", "distance_sensor", "neopixel", "neopixel"])

    def test_the_agents_text(self):
        t = P.agent_text(self.plan)
        self.assertIn("THE PLAN (binding", t)
        self.assertIn("motor_rl: dc_motor, plugged into port 6; in Chassis", t)
        self.assertIn("eyes: distance_sensor, on a cable from port 7; in Body_Shell", t)
        self.assertIn("at most 72 mm", t)
        self.assertIn("- Wheel x 2 (Wheel_1 ..) (printed)", t)
        self.assertIn("Body_Shell and Chassis: screwed together (4 x M3 from below)", t)
        self.assertIn("ASSEMBLY ORDER", t)
        self.assertNotIn("Drive train", t, "a group is not a part to build")

    def test_markdown_shows_the_tree(self):
        md = P.markdown(self.plan)
        self.assertIn("- Drive train (a group)\n  - Chassis\n  - Wheel x 2", md)
        self.assertIn("- **dc_motor** on port 6: drives the rear left wheel", md)
        self.assertIn("## Putting it together", md)

    def test_assembly_steps_say_how_each_thing_goes_in(self):
        steps = P.assembly_steps(self.plan)
        self.assertEqual(steps[0], "Start with the Chassis.")
        self.assertEqual(steps[1], "Put the Atech board into the Chassis.")
        self.assertIn("Slide the dc_motor (motor_rl) into port 6 of the board, "
                      "from the side.", steps)
        self.assertIn("Fit the Body shell to the Chassis: screwed together, "
                      "4 x M3 from below.", steps)
        self.assertTrue(any(s.startswith("Seat the distance_sensor (eyes) in the "
                                         "Body shell and run its cable to port 7")
                            for s in steps))
        self.assertEqual(len(steps), len(P.full_order(self.plan)))

    def test_moving_joints(self):
        self.assertEqual(sorted(t for _a, _b, t in P.moving(self.plan)), ["shaft", "shaft"])


class Cables(unittest.TestCase):
    def test_reach(self):
        self.assertEqual(P.cable_reach_mm(), 72.0)
        self.assertEqual(P.cable_for(60), 80)
        self.assertEqual(P.cable_for(72), 80)
        self.assertIsNone(P.cable_for(73))
        self.assertIsNone(P.cable_for(149))


class Compare(unittest.TestCase):
    def setUp(self):
        self.plan, _ch = P.assign_ports(CAR)
        self.built = {"modules": [], "parts": ["Chassis", "Body_Shell", "Wheel_1",
                                               "Wheel_2", "Caster_Ball", "Grille"]}
        for m in self.plan["modules"]:
            rec = {"module": m["module"], "ports": list(m["ports"]),
                   "joint": "cable" if m["link"] == "cable" else "seat"}
            if m["link"] == "cable":
                rec["cables"] = [{"port": m["ports"][0], "length": 64.0}]
            self.built["modules"].append(rec)

    def test_a_build_that_follows_the_plan(self):
        probs, notes = P.compare(self.plan, self.built)
        self.assertEqual(probs, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("Grille", notes[0])

    def test_a_missing_module_a_wrong_port_and_an_extra_one(self):
        b = copy.deepcopy(self.built)
        b["modules"] = [m for m in b["modules"] if m["module"] != "distance_sensor"]
        b["modules"][0]["ports"] = [5]
        b["modules"].append({"module": "button", "ports": [1], "joint": "seat"})
        probs, _n = P.compare(self.plan, b)
        self.assertEqual(len(probs), 3)
        joined = " | ".join(probs)
        self.assertIn("eyes (distance_sensor on port 7) is in the plan and not in "
                      "model.py", joined)
        self.assertIn("is planned on port 6; model.py has it on port 5", joined)
        self.assertIn("has a button on port 1 that the plan does not", joined)

    def test_plugged_in_where_a_cable_was_planned(self):
        b = copy.deepcopy(self.built)
        for m in b["modules"]:
            if m["module"] == "distance_sensor":
                m["joint"] = "seat"
                m.pop("cables")
        probs, _n = P.compare(self.plan, b)
        self.assertEqual(probs, ["PLAN: eyes is planned on a cable; model.py has it "
                                 "plugged into the board."])

    def test_a_cable_longer_than_the_real_one(self):
        b = copy.deepcopy(self.built)
        for m in b["modules"]:
            if m["module"] == "light":
                m["cables"][0]["length"] = 149.0
        probs, _n = P.compare(self.plan, b)
        self.assertEqual(len(probs), 2)
        self.assertIn("is 149 mm long in the model. The Atech cable is 80 mm, and "
                      "72 mm of route is what it reaches", probs[0])

    def test_a_planned_part_with_no_body(self):
        b = copy.deepcopy(self.built)
        b["parts"] = ["Chassis", "Wheel_1", "body shell lid"]
        probs, _n = P.compare(self.plan, b)
        joined = " | ".join(probs)
        self.assertIn("the plan has Body shell; model.py has none", joined)
        self.assertIn("the plan has Wheel x 2; model.py has 1", joined)
        self.assertNotIn("Caster", joined, "a bought part needs no body")

    def test_in_the_first_stage_a_part_still_to_come_is_a_note(self):
        b = copy.deepcopy(self.built)
        b["parts"] = ["Chassis"]
        probs, notes = P.compare(self.plan, b, parts_to_come=True)
        self.assertEqual(probs, [])
        self.assertTrue(any("the plan has Body shell; model.py has none" in n
                            for n in notes))
        # the hardware is held to the plan from the first stage on
        b["modules"] = b["modules"][1:]
        probs, _n = P.compare(self.plan, b, parts_to_come=True)
        self.assertEqual(len(probs), 1)

    def test_the_stage_file(self):
        import json as _json
        d = tempfile.mkdtemp(prefix="atech-r1721-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        self.assertIsNone(P.stage(d))
        for text, want in (('{"stage": "form"}', "form"), ('{"stage": "finish"}', "finish"),
                           ('{"stage": "nonsense"}', None), ("not json", None),
                           ("[1]", None)):
            with open(os.path.join(d, P.STAGE_FILE), "w", encoding="utf-8") as fh:
                fh.write(text)
            self.assertEqual(P.stage(d), want, text)
        self.assertEqual(_json.loads('{"stage": "form"}')["stage"], P.STAGES[0])

    def test_a_shape_only_plan_ignores_modules(self):
        plan = P.clean(car(mode="cad"))
        probs, _n = P.compare(plan, {"modules": [], "parts": [
            "Chassis", "Body_Shell", "Wheel_1", "Wheel_2"]})
        self.assertEqual(probs, [])


if __name__ == "__main__":
    unittest.main()
