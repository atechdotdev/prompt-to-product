"""R1732: the plan card and the plan-first start of a new product.

Offscreen Qt for the card; build.plan_first and its helpers pure.
"""
import json
import os
import sys
import tempfile
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
os.environ.pop("ATECH_LADDER", None)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit"))
sys.path.insert(0, HERE)

from PySide6 import QtWidgets   # noqa: E402

import p2p_flow as F            # noqa: E402
import p2p_plan as P            # noqa: E402
import p2p_setup                # noqa: E402
from test_p2p_plan_r1720 import CAR   # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def tmp(case):
    d = tempfile.mkdtemp(prefix="atech-r1732-")
    case.addCleanup(__import__("shutil").rmtree, d, True)
    return d


def proposal(ws):
    raw = dict(CAR, questions=[
        {"id": "use", "ask": "Where will it drive?", "options": ["Desk", "Floor"],
         "default": "Floor"}],
        directions=[{"id": "a", "name": "Low racer", "idea": "long and low"},
                    {"id": "b", "name": "Tall buggy", "idea": "short and high"},
                    {"id": "c", "name": "Round pod", "idea": "a rolling pebble"}])
    with open(os.path.join(ws, P.PLAN_FILE), "w", encoding="utf-8") as fh:
        json.dump(raw, fh)
    return F.read_proposal(ws)


class _Panel(object):
    def __init__(self):
        self.built, self.replanned, self.added = [], [], []
        self._plan_cards, self._docs, self._shown_key = [], {}, None
        self._busy = False

    def _add(self, w):
        self.added.append(w)
        return w

    def _build_from_plan(self, state, prop, answers, direction, number, request):
        self.built.append((answers, direction, number, request))
        return True

    def _plan_again(self, state, request, words):
        self.replanned.append((request, words))
        return True


class Card(unittest.TestCase):
    def setUp(self):
        from acadagent import plan_ui
        self.ui = plan_ui
        self.ws = tmp(self)
        self.prop = proposal(self.ws)
        self.panel = _Panel()
        self.state = types.SimpleNamespace(ws=self.ws, key="k")
        self.card = plan_ui.PlanCard(self.panel, self.state, self.prop,
                                     request="a small car")

    def texts(self):
        return " | ".join(w.text() for w in self.card.findChildren(QtWidgets.QLabel))

    def test_it_says_the_plan_in_plain_words(self):
        t = self.texts()
        self.assertIn("Explorer car", t)
        self.assertIn("<b>Motor</b>: drives the rear left wheel", t)
        self.assertIn("<b>Distance sensor</b>: sees what is ahead", t)
        self.assertIn("<b>USB-C power</b>", t)
        self.assertIn("• Drive train\n    • Chassis\n    • Wheel × 2\n• Body shell", t)
        self.assertIn("• Caster ball", t)
        for word in ("dc_motor", "distance_sensor", "plan.json", "intent", "port 6 |"):
            self.assertNotIn(word, t)

    def test_one_main_button(self):
        primary = [b for b in self.card.findChildren(QtWidgets.QAbstractButton)
                   if b.property("variant") == "primary"]
        self.assertEqual([b.text() for b in primary], ["Build it"])

    def test_build_sends_the_defaults_and_the_first_direction(self):
        self.card.on_build()
        answers, direction, number, request = self.panel.built[0]
        self.assertEqual(answers, {"use": "Floor"})
        self.assertEqual(direction["name"], "Low racer")
        self.assertIsNone(number)
        self.assertEqual(request, "a small car")
        self.assertEqual(self.card.done, "build")
        self.assertEqual(self.card.status.text(), "Building: Low racer")
        self.assertTrue(self.card.build_btn.isHidden())
        self.card.on_build()
        self.assertEqual(len(self.panel.built), 1, "built twice")

    def test_the_persons_choices_are_what_is_sent(self):
        self.card._chips["use"]["Desk"].setChecked(True)
        self.card._radios["b"].setChecked(True)
        self.card.note.setText("  make it red ")
        self.card.on_build()
        answers, direction, _n, _r = self.panel.built[0]
        self.assertEqual(answers, {"use": "Desk", "_note": "make it red"})
        self.assertEqual(direction["name"], "Tall buggy")

    def test_surprise_me_picks_one_and_keeps_the_number(self):
        self.card.surprise.setChecked(True)
        self.card.on_build()
        _a, direction, number, _r = self.panel.built[0]
        self.assertIn(direction["name"], ("Low racer", "Tall buggy", "Round pod"))
        self.assertEqual(F.pick_direction(self.prop["directions"], number), direction)

    def test_change_the_plan_needs_words(self):
        self.card.on_change()
        self.assertFalse(self.card.change_box.isHidden())
        self.card.on_replan()
        self.assertEqual(self.panel.replanned, [])
        self.card.change_words.setText("no lights, add a speaker")
        self.card.on_replan()
        self.assertEqual(self.panel.replanned, [("a small car", "no lights, add a speaker")])
        self.assertEqual(self.card.done, "replan")

    def test_a_refused_build_leaves_the_card_live(self):
        self.panel._build_from_plan = lambda *a: False
        self.card.on_build()
        self.assertEqual(self.card.done, "")
        self.assertFalse(self.card.build_btn.isHidden())

    def test_a_newer_card_replaces_the_old_one(self):
        first = self.ui.show(self.panel, self.state, self.prop, "a small car")
        second = self.ui.show(self.panel, self.state, self.prop, "a small car")
        self.assertEqual(first.done, "superseded")
        self.assertEqual(second.done, "")
        self.assertEqual(len(self.panel.added), 2)

    def test_kept_and_drawn_again(self):
        self.panel._docs = {"k": self.state}
        self.panel._shown_key = "k"
        entry = self.card.to_entry()
        self.assertEqual(entry["kind"], "plan")
        again = self.ui.from_entry(self.panel, entry)
        self.assertEqual(again.done, "", "an unanswered card came back dead")
        self.assertEqual(sorted(again._radios), ["a", "b", "c"])
        self.card.on_build()
        built = self.ui.from_entry(self.panel, self.card.to_entry())
        self.assertEqual(built.done, "build")
        self.assertEqual(built.status.text(), "Building: Low racer")

    def test_a_card_without_a_plan_is_not_live(self):
        self.panel._docs = {"k": types.SimpleNamespace(ws=tmp(self), key="k")}
        self.panel._shown_key = "k"
        dead = self.ui.from_entry(self.panel, {"kind": "plan", "request": "x"})
        self.assertEqual(dead.done, "superseded")


class PlanFirst(unittest.TestCase):
    def setUp(self):
        os.environ["ATECH_PROMPT_MODE"] = "quality"
        self.addCleanup(os.environ.pop, "ATECH_PROMPT_MODE", None)
        from acadagent import build
        self.build = build
        self.ws = tmp(self)

    def sheet(self, **kw):
        p2p_setup.save(dict(p2p_setup.default(), **kw), self.ws)

    def test_only_a_project_from_the_sheet_plans_first(self):
        self.assertFalse(self.build.plan_first(self.ws, "a desk lamp with a button"))
        self.sheet()
        self.assertTrue(self.build.plan_first(self.ws, "a desk lamp with a button"))

    def test_not_for_a_question_a_design_step_or_a_fix(self):
        self.sheet()
        self.assertFalse(self.build.plan_first(self.ws, "hi"))
        self.assertFalse(self.build.plan_first(self.ws, F.plan_message("a lamp")))
        self.assertFalse(self.build.plan_first(
            self.ws, "it fails. " + self.build.FIX_TURN_TAIL))

    def test_not_once_there_is_a_design_or_a_plan(self):
        self.sheet()
        with open(os.path.join(self.ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write("# a design\n")
        self.assertFalse(self.build.plan_first(self.ws, "a desk lamp with a button"))
        os.unlink(os.path.join(self.ws, "model.py"))
        P.save(P.assign_ports(CAR)[0], self.ws)
        self.assertFalse(self.build.plan_first(self.ws, "a desk lamp with a button"))

    def test_the_switch_and_the_old_ladder(self):
        self.sheet()
        os.environ["ATECH_PROMPT_OFF"] = "plan"
        self.addCleanup(os.environ.pop, "ATECH_PROMPT_OFF", None)
        self.assertFalse(self.build.plan_first(self.ws, "a desk lamp with a button"))

    def test_the_plan_message_carries_the_sheets_choices(self):
        self.sheet(mode="cad", material="PETG")
        m = self.build.plan_message(self.ws, "a hinged box")
        self.assertTrue(F.is_plan_turn(m))
        self.assertIn("THE PERSON'S CHOICES", m)
        self.assertIn("PETG", m)

    def test_just_build_it(self):
        self.assertTrue(self.build.ask_first(self.ws))
        self.sheet(ask_first=False)
        self.assertFalse(self.build.ask_first(self.ws))


if __name__ == "__main__":
    unittest.main()
