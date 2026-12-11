"""R1776: a plan the engine would not let the agent save.

MEASURED 2026-12-09 (Julius, the app on a profile kept under
<repo>/.claude/...): Claude Code refused to write plan.json ("the file is
sensitive because it sits under a .claude folder"), the app asked for the
plan again, that was refused again (28 s, 1.28 USD in all), and the card
then said "The agent could not settle on a plan ... the plan still had a
fault" with a button "Build without a plan", which would have been refused
in the same way.

Now: a plan turn that ends with no plan.json and a refused write says so at
once, names the protected folder when there is one, sends nothing back and
offers no build. A missing plan with no refusal, and a plan with faults, go
back once as before. The panel's methods are run on a stand-in (no window,
no agent).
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

from acadagent import build     # noqa: E402

REASON = "no permission to write to plan.json"


class Note(unittest.TestCase):

    def test_the_protected_folder_on_a_path(self):
        self.assertEqual(build.protected_part("/home/u/repo/.claude/x/agent/chat-1"), ".claude")
        self.assertEqual(build.protected_part("/home/u/.claude"), ".claude")
        for ok in ("/home/u/.local/share/Prompt2Product/v1-1/agent/chat-1",
                   "/home/u/claude/chat", "/home/u/.claude-old/chat",
                   "/home/u/my.claude/chat", "", None):
            self.assertIsNone(build.protected_part(ok), ok)

    def test_the_note_names_the_folder_and_why(self):
        ws = "/home/u/repo/.claude/trial/agent/chat-1"
        title, body, detail = build.plan_refused_note(ws, REASON)
        self.assertEqual(title, build.PLAN_REFUSED_TITLE)
        self.assertIn("refused to write plan.json", body)
        self.assertIn("A build would be refused in the same way", body)
        self.assertIn("under one named .claude", body)
        self.assertIn(ws, detail)
        self.assertIn(REASON, detail)

    def test_a_folder_that_is_not_protected_is_not_blamed(self):
        ws = "/home/u/.local/share/Prompt2Product/v1-1/agent/chat-1"
        _title, body, detail = build.plan_refused_note(ws, "")
        self.assertNotIn(".claude", body)
        self.assertIn("in the details", body)
        self.assertIn(ws, detail)
        self.assertIn("no reason given", detail)

    def test_the_note_does_not_say_the_plan_had_a_fault(self):
        _t, body, _d = build.plan_refused_note("/x/.claude/y", REASON)
        for word in ("fault", "settle", "tried twice", "other words"):
            self.assertNotIn(word, build.PLAN_REFUSED_TITLE + body)


class Panel(unittest.TestCase):
    """panel.AgentPanel._plan_done and the refusal's record, on a stand-in."""

    def setUp(self):
        try:
            from acadagent import panel
        except Exception as exc:                       # noqa: BLE001
            self.skipTest("no Qt here: %r" % (exc,))
        self.P = panel
        self.ws = tempfile.mkdtemp(prefix="atech-r1776-")
        self.addCleanup(shutil.rmtree, self.ws, True)
        self.sent, self.shown = [], []
        self.state = types.SimpleNamespace(ws=self.ws, key="k")
        me = types.SimpleNamespace(
            PLAN_REPAIRS=panel.AgentPanel.PLAN_REPAIRS, PLAN_TITLE=panel.AgentPanel.PLAN_TITLE,
            _plan_request="a car", _plan_repairs=0, _write_refused=None, _tool_fail=None,
            _card=None, _heard=lambda *a: None,
            _send_claude=lambda text, **kw: self.sent.append(text),
            show_notice=lambda title, body, actions=None, detail=None:
                self.shown.append((title, body, actions, detail)),
            _build_without_plan=lambda *a: None)
        me._plan_done = types.MethodType(panel.AgentPanel._plan_done, me)
        me._refused = types.MethodType(panel.AgentPanel._on_claude_tool_refused, me)
        self.me = me

    def test_a_refused_write_is_said_at_once_and_nothing_is_sent_back(self):
        self.me._refused("Write", "plan.json", REASON)
        self.assertEqual(self.me._write_refused, ("Write", "plan.json", REASON))
        self.me._plan_done(self.state)
        self.assertEqual(self.sent, [], "the plan was asked for again")
        self.assertEqual(len(self.shown), 1)
        title, body, actions, detail = self.shown[0]
        self.assertEqual(title, build.PLAN_REFUSED_TITLE)
        self.assertFalse(actions, "a build is offered that would be refused too")
        self.assertIn(self.ws, detail)
        self.assertIn(REASON, detail)
        self.assertIsNone(self.me._plan_request)

    def test_a_refused_read_is_not_a_refused_write(self):
        # R216's case: a Read outside the chat's folder; the agent carries on
        self.me._refused("Read", "atech_geom.py", "no permission to read from atech_geom.py")
        self.assertIsNone(self.me._write_refused)
        self.me._plan_done(self.state)
        self.assertEqual(len(self.sent), 1, "a missing plan goes back once")
        self.assertEqual(self.shown, [])

    def test_no_plan_and_no_refusal_goes_back_once_then_the_old_card(self):
        self.me._plan_done(self.state)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("No plan.json was written", self.sent[0])
        self.me._plan_done(self.state)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.shown[0][0], "The agent could not settle on a plan")
        self.assertEqual([a[0] for a in self.shown[0][2]], ["Build without a plan"])

    def test_a_plan_that_was_written_after_a_refusal_is_read(self):
        # one refused write, then one that worked: the plan counts
        self.me._refused("Write", "plan.json", REASON)
        with open(os.path.join(self.ws, "plan.json"), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.me._plan_done(self.state)
        self.assertEqual(self.shown, [])
        self.assertEqual(len(self.sent), 1)
        self.assertIn("not valid JSON", self.sent[0])

    def test_sabotage_without_the_record_the_plan_is_asked_for_again(self):
        self.me._refused("Write", "plan.json", REASON)
        self.me._write_refused = None
        self.me._plan_done(self.state)
        self.assertEqual(len(self.sent), 1)

    def test_a_new_turn_forgets_the_refusal(self):
        import inspect
        src = inspect.getsource(self.P.AgentPanel)
        at = src.find("self._write_refused = None")
        self.assertGreater(at, 0)
        self.assertLess(abs(at - src.find("self._tool_fail = None")), 200,
                        "not reset where a turn starts")


if __name__ == "__main__":
    unittest.main(verbosity=2)
