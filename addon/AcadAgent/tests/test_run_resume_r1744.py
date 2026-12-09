"""R1744: a run that stopped before its end is taken up again.

The resume message (where the work stands, what the person chose, the
running step's text), and the chat panel's part: which runs count as
stopped, and what Go on sends. The panel's methods are run on a stand-in
(no window, no agent).
"""
import os
import shutil
import sys
import tempfile
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
os.environ.pop("ATECH_LADDER", None)
HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
sys.path.insert(0, ADDON)
sys.path.insert(0, os.path.join(ADDON, "acadagent", "agent_kit"))
sys.path.insert(0, HERE)

import atech_levels as L        # noqa: E402
import p2p_flow as F            # noqa: E402
import p2p_plan as P            # noqa: E402
from acadagent import build     # noqa: E402
from test_p2p_plan_r1720 import CAR   # noqa: E402

DIRECTION = {"id": "b", "name": "Leaning wedge", "idea": "A box whose lid slopes.",
             "silhouette": "From the side a wedge.", "proportions": "86 : 56 : 44",
             "details": []}
QUESTIONS = [{"id": "who", "ask": "Who is it for?", "default": "Me",
              "options": ["A child", "Me"]}]


def workspace(case, level=2, model="x = 1\n"):
    ws = tempfile.mkdtemp(prefix="atech-r1744-")
    case.addCleanup(shutil.rmtree, ws, True)
    P.save(P.assign_ports(CAR)[0], ws)
    rec = F.load_record(ws)
    rec.update(questions=QUESTIONS)
    F._save_record(ws, rec)
    F.save_choice(ws, {"who": "A child", "_note": "no sharp corners"}, DIRECTION, None)
    if model is not None:
        with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write(model)
    if level:
        L.write(ws, level)
    return ws


class Message(unittest.TestCase):
    def test_no_steps_no_message(self):
        self.assertIsNone(build.resume_message(workspace(self, level=None)))

    def test_it_says_where_the_work_stands_and_what_was_chosen(self):
        ws = workspace(self, level=2)
        m = build.resume_message(ws)
        self.assertTrue(m.startswith(F.RESUME_NOTE))
        self.assertIn("Do not start over", m)
        self.assertIn("- Who is it for? A child", m)
        self.assertIn("- They added: no sharp corners", m)
        self.assertIn("Leaning wedge: A box whose lid slopes.", m)
        self.assertIn("Proportions: 86 : 56 : 44", m)
        self.assertIn("STAGE 2 of 3 - BUILD", m)
        self.assertLess(m.index("Leaning wedge"), m.index("STAGE 2 of 3"))

    def test_the_steps_survive_it(self):
        # a message of the app's own, as a step's message is: start_levels
        # keeps the steps (a person's own message would end them)
        ws = workspace(self, level=2)
        m = build.resume_message(ws)
        self.assertTrue(L.is_level_turn(m))
        self.assertFalse(F.is_plan_turn(m))
        ladder, _seed = build.start_levels(ws, m, atech=True)
        self.assertEqual(ladder["level"], 2)
        self.assertEqual(L.read(ws)["level"], 2)

    def test_each_step_has_its_own(self):
        for level, word in ((1, "STAGE 1 of 3 - FORM"), (3, "STAGE 3 of 3 - FINISH")):
            self.assertIn(word, build.resume_message(workspace(self, level=level)))

    def test_the_first_build_message_is_unchanged(self):
        m = F.build_message("a box", QUESTIONS, {"who": "A child"}, DIRECTION)
        self.assertTrue(m.startswith("a box\n\nWHAT THE PERSON ANSWERED:"))
        self.assertTrue(m.endswith(F.START_NOW))
        self.assertIn("Silhouette: From the side a wedge.", m)


class Panel(unittest.TestCase):
    """panel.AgentPanel's R1744 methods on a stand-in."""

    def setUp(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from acadagent import panel
        self.P = panel
        self.sent = []

    def stand_in(self, ws, busy=False):
        P = self.P
        state = types.SimpleNamespace(ws=ws, key="k", run_wait=None)

        def send(text, state=None, fix=False, title=None):
            self.sent.append((text, state, title))
            return True
        me = types.SimpleNamespace(
            _busy=busy, _cur=state, _docs={"k": state}, _shown_key="k", _attempt=3,
            _send_claude=send, _flash_hint=lambda *_a: None, _refresh_run=lambda: None,
            _level_title=lambda m: "title", _ladder_level=P.AgentPanel._ladder_level)
        for name in ("_level_built", "_run_waits", "_run_stopped", "_run_go_on"):
            fn = P.AgentPanel.__dict__[name]
            fn = fn.__func__ if isinstance(fn, staticmethod) else fn
            if isinstance(P.AgentPanel.__dict__[name], staticmethod):
                setattr(me, name, fn)
            else:
                setattr(me, name, types.MethodType(fn, me))
        return me, state

    def test_a_step_in_work_is_taken_up_again(self):
        ws = workspace(self, level=2)
        me, state = self.stand_in(ws)
        self.assertEqual(me._run_stopped(state), "work")
        self.assertTrue(me._run_go_on())
        text, st, _title = self.sent[0]
        self.assertIs(st, state)
        self.assertTrue(text.startswith(F.RESUME_NOTE))
        self.assertIn("STAGE 2 of 3", text)
        self.assertEqual(L.read(ws)["level"], 2)
        self.assertEqual(me._attempt, 0)

    def test_a_built_step_goes_on_to_the_next(self):
        ws = workspace(self, level=2)
        self.assertTrue(self.P.save_level_checkpoint(ws, 2))
        me, state = self.stand_in(ws)
        self.assertEqual(me._run_stopped(state), "built")
        self.assertTrue(me._run_go_on())
        self.assertIn("STAGE 3 of 3", self.sent[0][0])
        self.assertFalse(self.sent[0][0].startswith(F.RESUME_NOTE))
        self.assertEqual(L.read(ws)["level"], 3)

    def test_a_checkpoint_of_an_older_model_is_not_built(self):
        ws = workspace(self, level=2)
        self.P.save_level_checkpoint(ws, 2)
        with open(os.path.join(ws, "model.py"), "a", encoding="utf-8") as fh:
            fh.write("y = 2\n")
        me, state = self.stand_in(ws)
        self.assertEqual(me._run_stopped(state), "work")

    def test_nothing_while_it_works_or_something_waits(self):
        ws = workspace(self, level=2)
        me, state = self.stand_in(ws, busy=True)
        self.assertFalse(me._run_go_on())
        self.assertEqual(self.sent, [])
        me, state = self.stand_in(ws)
        state.run_wait = types.SimpleNamespace(isHidden=lambda: False)
        self.assertIsNone(me._run_stopped(state), "the strip offers nothing beside it")
        # the notice was closed: the header is the way on again
        state.run_wait = types.SimpleNamespace(isHidden=lambda: True)
        self.assertEqual(me._run_stopped(state), "work")

        def gone():
            raise RuntimeError("deleted")
        state.run_wait = types.SimpleNamespace(isHidden=gone)
        self.assertEqual(me._run_stopped(state), "work")

    def test_go_on_pressed_on_a_notice_that_held_the_run(self):
        # R1757: a step that ended without passing shows a notice with Go
        # on; pressing it takes the step up again (the notice no longer
        # waits)
        ws = workspace(self, level=2)
        me, state = self.stand_in(ws)
        state.run_wait = types.SimpleNamespace(isHidden=lambda: False)
        self.assertTrue(me._run_go_on())
        self.assertIsNone(state.run_wait)
        self.assertTrue(self.sent[0][0].startswith(F.RESUME_NOTE))
        self.assertIn("STAGE 2 of 3", self.sent[0][0])

    def test_a_step_that_did_not_pass_keeps_its_work(self):
        ws = workspace(self, level=2, model="work = 'in progress'\n")
        self.P.save_level_checkpoint(ws, 1)
        with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write("work = 'stage two, eight problems left'\n")
        me, state = self.stand_in(ws)
        shown = []
        me.show_notice = lambda title, body, actions=None, detail=None: (
            shown.append((title, body, actions)) or types.SimpleNamespace(
                isHidden=lambda: False))
        me._refresh_run_soon = lambda: None
        me._turn_failed = True
        for name in ("STEP_STOPPED_TITLE", "STEP_STOPPED_BODY"):
            setattr(me, name, getattr(self.P.AgentPanel, name))
        me._step_stopped = types.MethodType(self.P.AgentPanel._step_stopped, me)
        me._level_rollback = types.MethodType(self.P.AgentPanel._level_rollback, me)
        self.assertTrue(me._level_rollback("still failing after 5 fixes"))
        title, body, actions = shown[0]
        self.assertEqual(title, "Build is not finished")
        self.assertIn("Nothing is thrown away", body)
        self.assertEqual(actions[0][0], "Go on")
        with open(os.path.join(ws, "model.py"), encoding="utf-8") as fh:
            self.assertIn("eight problems left", fh.read(), "the work was rolled back")
        self.assertEqual(L.read(ws)["level"], 2, "the run left its step")
        self.assertIsNotNone(state.run_wait)
        self.assertFalse(me._turn_failed)

    def test_the_nine_level_ladder_still_rolls_back(self):
        ws = workspace(self, level=2)
        me, state = self.stand_in(ws)
        me._step_stopped = types.MethodType(self.P.AgentPanel._step_stopped, me)
        os.environ["ATECH_LADDER"] = "nine"
        try:
            self.assertFalse(me._step_stopped(state, 2, "x"))
        finally:
            os.environ.pop("ATECH_LADDER", None)

    def test_a_chat_without_steps_is_not_stopped(self):
        ws = workspace(self, level=None)
        me, state = self.stand_in(ws)
        self.assertIsNone(me._run_stopped(state))
        self.assertFalse(me._run_go_on())


if __name__ == "__main__":
    unittest.main()
