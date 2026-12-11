"""R1730/R1731: the three stages and the plan-first hand-over.

Pure: p2p_flow (the plan turn's words, the proposal read back, the first
build message), atech_levels' stage ladder and stage file, and what
build.py puts into the agent's instructions for a chat with a plan.
"""
import json
import os
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
os.environ.pop("ATECH_LADDER", None)
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import atech_levels as L   # noqa: E402
import p2p_flow as F       # noqa: E402
import p2p_plan as P       # noqa: E402
from test_p2p_plan_r1720 import CAR   # noqa: E402


def tmp(case):
    d = tempfile.mkdtemp(prefix="atech-r1731-")
    case.addCleanup(__import__("shutil").rmtree, d, True)
    return d


class PlanTurn(unittest.TestCase):
    def test_the_message_is_recognised_and_a_build_message_is_not(self):
        m = F.plan_message("a small car", "Size: fits in a hand.", "Chunky toy")
        self.assertTrue(F.is_plan_turn(m))
        self.assertIn("THE PERSON'S CHOICES", m)
        self.assertIn("Chunky toy", m)
        self.assertFalse(F.is_plan_turn("a small car"))
        self.assertFalse(F.is_plan_turn(None))
        self.assertTrue(F.is_plan_turn(F.repair_message([{"text": "x", "fix": "y"}])))
        self.assertFalse(F.is_plan_turn(F.build_message("a small car")))
        self.assertFalse(L.is_level_turn(m))

    def test_the_planners_instructions(self):
        t = F.plan_system_prompt("/ws/chat", product=True)
        self.assertIn("/ws/chat/plan.json", t)
        self.assertIn("No model.py, no ./check", t)
        self.assertIn("dc_motor", t)
        self.assertIn("80 mm long", t)
        self.assertIn("72 mm of ribbon", t)
        self.assertIn("1+2 4+5 9+10 10+11 13+14", t)       # R1756: the pairs that seat
        self.assertIn("exactly 3", t)
        self.assertNotIn("motherboard_14_port", t, "the board is not a module to pick")
        # R1787: each module is a card now (what it is, what to reach for it
        # for, what it needs), not one line: 15,254 characters where there
        # were under 8,000. The guard stays, round the new size: what is
        # added to the planner's words after this has to be meant.
        self.assertLess(len(t), 17000)
        self.assertLess(len(F.module_table()), 10500)
        cad = F.plan_system_prompt("/ws/chat", product=False)
        self.assertLess(len(cad), 8000)
        self.assertNotIn("dc_motor", cad)
        # 2026-12-09 (Julius): the one product rule the planner is given -
        # of six planned cars, four stood on two wheels and a caster
        flat = " ".join(t.split())
        self.assertIn("A car has four wheels unless the person asks", flat)
        self.assertIn("the two without a motor turn freely on an axle", flat)
        self.assertIn("A car has four wheels", " ".join(cad.split()))
        self.assertNotIn("without a motor", cad)
        self.assertIn('"mode": "cad"', cad)

    def test_no_standing_example_product_in_the_planners_words(self):
        t = F.plan_system_prompt("/ws", True).lower()
        for word in ("toy car", "a car is", "wheel at each corner"):
            self.assertNotIn(word, t)


class Proposal(unittest.TestCase):
    def write(self, ws, data):
        with open(os.path.join(ws, P.PLAN_FILE), "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))

    def test_nothing_written(self):
        got = F.read_proposal(tmp(self))
        self.assertFalse(got["found"])
        self.assertIsNone(got["plan"])

    def test_not_json(self):
        ws = tmp(self)
        self.write(ws, "{ this is not json")
        got = F.read_proposal(ws)
        self.assertFalse(got["found"])
        self.assertEqual(len(got["errors"]), 1)
        self.assertIn("not valid JSON", got["errors"][0]["text"])

    def test_a_good_plan_is_assigned_and_written_back(self):
        ws = tmp(self)
        raw = dict(CAR, questions=[
            {"id": "use", "ask": "Where will it drive?", "options": ["Desk", "Floor"],
             "default": "Floor"},
            {"ask": "no options"}, "rubbish"],
            directions=[{"name": "Low racer", "idea": "long and low"},
                        {"name": "Tall buggy", "idea": "short and high",
                         "details": ["big wheels", "roll bar"]},
                        {"name": "Round pod", "idea": "a rolling pebble"}])
        self.write(ws, raw)
        got = F.read_proposal(ws)
        self.assertTrue(got["found"])
        self.assertEqual(got["errors"], [])
        self.assertEqual(len(got["changes"]), 2)
        self.assertEqual([q["id"] for q in got["questions"]], ["use"])
        self.assertEqual(got["questions"][0]["default"], "Floor")
        self.assertEqual([d["name"] for d in got["directions"]],
                         ["Low racer", "Tall buggy", "Round pod"])
        saved = P.load(ws)
        self.assertTrue(all(m["ports"] for m in saved["modules"]))
        self.assertIn("usbc", [m["module"] for m in saved["modules"]])

    def test_a_broken_plan_comes_back_with_what_to_fix(self):
        ws = tmp(self)
        bad = json.loads(json.dumps(CAR))
        bad["modules"][2]["part"] = None
        bad["joints"] = bad["joints"][1:]
        self.write(ws, bad)
        got = F.read_proposal(ws)
        self.assertGreaterEqual(len(got["errors"]), 2)
        m = F.repair_message(got["errors"])
        self.assertIn("Nothing holds eyes.", m)
        self.assertIn("Nothing holds the Atech board.", m)
        self.assertTrue(F.is_plan_turn(m))

    def test_a_default_that_is_not_an_option_becomes_the_first(self):
        q = F.clean_questions([{"ask": "Colour?", "options": ["Red", "Blue"],
                                "default": "Green"}])
        self.assertEqual(q[0]["default"], "Red")
        self.assertEqual(len(F.clean_questions([{"ask": "Q%d?" % i, "options": ["a", "b"]}
                                               for i in range(9)])), F.QUESTIONS_MAX)

    def test_the_pick_can_be_made_again(self):
        ds = F.clean_directions([{"name": "A"}, {"name": "B"}, {"name": "C"}])
        self.assertEqual(F.pick_direction(ds, 4)["name"], "B")
        self.assertEqual(F.pick_direction(ds, 4), F.pick_direction(ds, 4))
        self.assertIsNone(F.pick_direction([], 3))
        self.assertEqual(F.pick_direction(ds, "x")["name"], "A")

    def test_the_first_build_message(self):
        qs = F.clean_questions([{"id": "use", "ask": "Where will it drive?",
                                 "options": ["Desk", "Floor"], "default": "Floor"}])
        d = F.clean_directions([{"name": "Tall buggy", "idea": "short and high",
                                 "silhouette": "a box on big wheels",
                                 "proportions": "1 : 1 : 1",
                                 "details": ["big wheels", "roll bar"]}])[0]
        m = F.build_message("a small car", qs, {"use": "Desk", "_note": "make it red"}, d)
        self.assertTrue(m.startswith("a small car"))
        self.assertIn("- Where will it drive? Desk", m)
        self.assertIn("- They added: make it red", m)
        self.assertIn("Tall buggy: short and high", m)
        self.assertIn("Signature details: big wheels; roll bar", m)
        self.assertTrue(m.rstrip().endswith(F.START_NOW))
        self.assertIn("Your FIRST tool call writes model.py", m)
        # an unanswered question takes its default
        self.assertIn("- Where will it drive? Floor", F.build_message("x", qs, {}, None))

    def test_the_choice_is_kept(self):
        ws = tmp(self)
        F.save_choice(ws, {"use": "Desk"}, {"id": "b", "name": "Tall buggy"}, 4)
        with open(os.path.join(ws, F.PROPOSAL_FILE), encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertEqual(rec["answers"], {"use": "Desk"})
        self.assertEqual(rec["number"], 4)


class Stages(unittest.TestCase):
    def test_three_stages_unless_asked_for_nine(self):
        self.assertFalse(L.nine())
        self.assertEqual(L.COUNT, 3)
        self.assertEqual(len(L.LEVELS_NINE), 9)
        self.assertEqual(L.STAGE_NAMES, P.STAGES)
        self.assertEqual(L.STAGE_FILE, P.STAGE_FILE)

    def test_the_stage_texts(self):
        one = L.level_text(1, module_plan=True, firmware=True)
        self.assertTrue(one.startswith("STAGE 1 of 3 - FORM"))
        self.assertIn("hw.seat_all", one)
        self.assertIn("at most 12 lines", one)
        self.assertNotIn("SEEDED", one)
        two = L.level_text(2, module_plan=True, firmware=True)
        self.assertIn("hw.clear", two)
        self.assertIn("hw.board_cradle", two)
        self.assertIn("project.yaml", two)
        self.assertIn("cad.d_bore", two)
        three = L.level_text(3, module_plan=True)
        self.assertIn("FINAL REPLY", three)
        # a shape-only design has no hardware lines
        self.assertNotIn("hw.", L.level_text(1) + L.level_text(2))
        for t in (one, two, three):
            self.assertTrue(t.rstrip().endswith("."), t[-60:])
            self.assertNotIn("{", t.split("GATE")[1], "an unfilled value")

    def test_a_seed_or_a_kind_note_changes_nothing(self):
        self.assertEqual(L.level_text(1, seed="toy_car.py", archetype="vehicle - long"),
                         L.level_text(1))

    def test_no_standing_example_product(self):
        text = " ".join(L.level_text(n, module_plan=True) for n in (1, 2, 3)).lower()
        for word in ("a car:", "toy car", "wheel arches", "bumpers"):
            self.assertNotIn(word, text)

    def test_a_style_still_edits_the_wording(self):
        try:
            import atech_style as S
        except ImportError:
            self.skipTest("no style module")
        self.assertIn(S.EDIT_L1[0], L.level_text(1))
        self.assertIn(S.EDIT_L1_COLOUR[0], L.level_text(1))
        self.assertIn(S.EDIT_L3_RADIUS_OLD, L.level_text(2))
        self.assertIn(S.EDIT_L3_GATE[0], L.level_text(2))

    def test_the_ladder_and_the_stage_file(self):
        ws = tmp(self)
        L.write(ws, 1)
        self.assertEqual(P.stage(ws), "form")
        msg = L.advance(ws)
        self.assertTrue(msg.startswith("STAGE 2 of 3"))
        self.assertTrue(L.is_level_turn(msg))
        self.assertEqual(P.stage(ws), "build")
        self.assertTrue(L.advance(ws).startswith("STAGE 3 of 3"))
        self.assertEqual(P.stage(ws), "finish")
        self.assertIsNone(L.advance(ws))
        self.assertIsNone(L.read(ws))
        self.assertIsNone(P.stage(ws), "the stage file outlived the ladder")


class NoTimePressure(unittest.TestCase):
    """R510 (Julius, 2026-10-20: "It's about results, not how long it
    takes") holds for the three steps too: no minutes, no hurry, in what
    the agent is told."""

    WORDS = ("TURN CLOCK", "add nothing new", "do not deliberate", "minutes in silence",
             "Count the minutes", "not an hour", "half a minute", "hurry", "quickly")

    def texts(self):
        out = [L.level_text(n, module_plan=True, firmware=True) for n in (1, 2, 3)]
        out += [L.level_text(n) for n in (1, 2, 3)]
        out += [F.START_NOW, F.RESUME_NOTE, F.LENS_TAIL, F.PLAN_TAIL]
        return out

    def test_no_minutes_and_no_hurry(self):
        import re
        for t in self.texts():
            flat = " ".join(t.split())
            for w in self.WORDS:
                self.assertNotIn(w, flat, flat[:80])
            self.assertIsNone(re.search(r"\b\d+ ?(min|minutes|s|sec|seconds)\b", flat),
                              flat[:80])

    def test_what_is_not_about_time_stays(self):
        one = L.level_text(1)
        self.assertIn("Then STOP.", one)
        self.assertIn("the person looks", one)
        three = L.level_text(3)
        self.assertIn("ONE ./check after each group of three or four", three)


class Instructions(unittest.TestCase):
    """What build.py tells the agent for a chat with a plan."""

    def setUp(self):
        os.environ["ATECH_PROMPT_MODE"] = "quality"
        self.addCleanup(os.environ.pop, "ATECH_PROMPT_MODE", None)
        from acadagent import build
        self.build = build
        self.ws = tmp(self)

    def test_the_plan_turn_gets_the_planners_instructions(self):
        t = self.build.system_prompt(self.ws, request=F.plan_message("a small car"),
                                     atech=True)
        self.assertTrue(t.startswith("You are the product planner"))
        self.assertIsNone(L.read(self.ws), "the plan turn started the stages")
        self.assertFalse(os.path.exists(os.path.join(self.ws, "model.py")))

    def test_a_build_turn_carries_the_plan_and_nothing_copied(self):
        plan, _ch = P.assign_ports(CAR)
        P.save(plan, self.ws)
        t = self.build.system_prompt(self.ws, request="a small car", atech=True)
        self.assertIn("THE DESIGN STAGES - one stage per turn, 3 in all", t)
        self.assertIn("THE PLAN (binding", t)
        self.assertIn("motor_rl: dc_motor, plugged into port 6", t)
        self.assertIn("STAGE 1 of 3 - FORM", t)
        self.assertNotIn("SEEDED:", t)
        self.assertFalse(os.path.exists(os.path.join(self.ws, "model.py")),
                         "an example was copied into model.py")
        self.assertEqual(P.stage(self.ws), "form")
        self.assertNotIn("NEVER ask clarifying questions", t)
        self.assertNotIn("A car is long and low", t)
        self.assertIn("check_report.txt", t)

    def test_a_shape_only_product_with_a_plan_is_staged_too(self):
        cad = dict(CAR, mode="cad")
        P.save(P.clean(cad), self.ws)
        t = self.build.system_prompt(self.ws, request="a hinged box", atech=False)
        self.assertIn("STAGE 1 of 3 - FORM", t)
        self.assertEqual(P.stage(self.ws), "form")
        self.assertNotIn("hw.seat_all", t)

    def test_the_effort_follows_the_stage(self):
        self.assertEqual(self.build.stage_effort(self.ws, F.plan_message("a lamp")),
                         "medium")
        self.assertIsNone(self.build.stage_effort(self.ws, "a lamp"))
        P.save(P.assign_ports(CAR)[0], self.ws)
        self.build.system_prompt(self.ws, request="a small car", atech=True)
        self.assertEqual(self.build.stage_effort(self.ws, "a small car"), "medium")
        L.advance(self.ws)
        self.assertEqual(self.build.stage_effort(self.ws, "x"), "high")
        L.advance(self.ws)
        self.assertEqual(self.build.stage_effort(self.ws, "x"), "high")

    def test_a_chat_without_a_plan_is_told_so(self):
        t = self.build.system_prompt(self.ws, request="a small car", atech=True)
        self.assertIn("No plan.json in this chat", t)
        self.assertNotIn("THE PLAN (binding", t)


if __name__ == "__main__":
    unittest.main()
