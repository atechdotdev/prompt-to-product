"""R1733: the run header (Plan, Form, Build, Finish; the time; pause after
this step) and the state it draws.
"""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
os.environ.pop("ATECH_LADDER", None)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit"))
sys.path.insert(0, HERE)

from PySide6 import QtWidgets   # noqa: E402

import atech_levels as L        # noqa: E402
import p2p_flow as F            # noqa: E402
import p2p_plan as P            # noqa: E402
from test_p2p_plan_r1720 import CAR   # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def tmp(case):
    d = tempfile.mkdtemp(prefix="atech-r1733-")
    case.addCleanup(__import__("shutil").rmtree, d, True)
    return d


class State(unittest.TestCase):
    def test_a_chat_without_a_plan_shows_nothing(self):
        self.assertFalse(F.run_state(tmp(self))["show"])

    def test_planning(self):
        rs = F.run_state(tmp(self), planning=True)
        self.assertTrue(rs["show"])
        self.assertEqual(rs["current"], 0)
        self.assertFalse(rs["waiting"])

    def test_the_plan_is_made_and_the_person_has_not_said_build(self):
        ws = tmp(self)
        P.save(P.assign_ports(CAR)[0], ws)
        rs = F.run_state(ws)
        self.assertTrue(rs["waiting"])
        self.assertEqual(rs["current"], 0)

    def test_the_stages(self):
        ws = tmp(self)
        P.save(P.assign_ports(CAR)[0], ws)
        for level in (1, 2, 3):
            L.write(ws, level)
            rs = F.run_state(ws)
            self.assertEqual(rs["current"], level)
            self.assertFalse(rs["done"] or rs["waiting"])

    def test_done(self):
        ws = tmp(self)
        P.save(P.assign_ports(CAR)[0], ws)
        with open(os.path.join(ws, "model.py"), "w", encoding="utf-8") as fh:
            fh.write("# built\n")
        rs = F.run_state(ws)
        self.assertTrue(rs["done"])
        self.assertIsNone(rs["current"])

    def test_minutes(self):
        self.assertEqual(F.minutes(20), "under a minute")
        self.assertEqual(F.minutes(61), "1 min")
        self.assertEqual(F.minutes(27 * 60 + 40), "27 min")
        self.assertEqual(F.minutes(3900), "1 h 5 min")
        self.assertEqual(F.minutes(None), "")


class Header(unittest.TestCase):
    def setUp(self):
        from acadagent import run_ui
        self.ui = run_ui
        self.h = run_ui.RunHeader()

    def states(self):
        return [(lab.text(), lab.property("runState")) for lab in self.h.steps]

    def test_hidden_without_a_plan(self):
        self.h.refresh({"show": False})
        self.assertTrue(self.h.isHidden())
        self.h.refresh(None)
        self.assertTrue(self.h.isHidden())

    def test_a_step_in_work(self):
        self.h.refresh({"show": True, "current": 2, "done": False, "waiting": False},
                       elapsed_s=12 * 60, busy=True)
        self.assertFalse(self.h.isHidden())
        self.assertEqual(self.states(), [("✓ Plan", "done"), ("✓ Form", "done"),
                                         ("Build", "now"), ("Finish", "todo")])
        self.assertEqual(self.h.time.text(), "12 min")
        self.assertFalse(self.h.pause.isHidden())
        self.assertIn("Build in work", self.h.accessibleDescription())

    def test_no_pause_on_the_last_step_or_while_planning(self):
        self.h.refresh({"show": True, "current": 3, "done": False, "waiting": False},
                       busy=True)
        self.assertTrue(self.h.pause.isHidden())
        self.h.refresh({"show": True, "current": 0, "done": False, "waiting": False},
                       busy=True)
        self.assertTrue(self.h.pause.isHidden())

    def test_waiting_for_the_person(self):
        self.h.refresh({"show": True, "current": 0, "done": False, "waiting": True})
        self.assertEqual(self.h.note.text(), self.ui.WAITING)
        self.assertFalse(self.h.note.isHidden())
        self.assertTrue(self.h.pause.isHidden())

    def test_done(self):
        self.h.refresh({"show": True, "current": None, "done": True, "waiting": False},
                       elapsed_s=27 * 60)
        self.assertTrue(all(st == "done" for _t, st in self.states()))
        self.assertEqual(self.h.time.text(), "Done in 27 min")
        self.assertTrue(self.h.pause.isHidden())

    def test_done_offers_make_it(self):
        # R1738
        done = {"show": True, "current": None, "done": True, "waiting": False}
        got = []
        self.h.make_it.connect(lambda: got.append(1))
        self.h.refresh(done, elapsed_s=27 * 60)
        self.assertFalse(self.h.next_row.isHidden())
        self.assertEqual(self.h.next.text(), self.ui.NEXT)
        self.assertEqual(self.h.make.accessibleName(), "Make it")
        self.assertEqual(self.h.make.property("variant"), "primary")
        self.h.make.click()
        self.assertEqual(got, [1])
        # not while the agent works, not for a design that is not on screen
        self.h.refresh(done, elapsed_s=27 * 60, busy=True)
        self.assertTrue(self.h.next_row.isHidden())
        self.h.refresh(done, elapsed_s=27 * 60, makeable=False)
        self.assertTrue(self.h.next_row.isHidden())

    def test_no_make_it_before_the_end(self):
        for cur in (0, 1, 2, 3):
            self.h.refresh({"show": True, "current": cur, "done": False,
                            "waiting": False})
            self.assertTrue(self.h.next_row.isHidden(), cur)

    def test_a_stopped_run_offers_go_on(self):
        # R1744
        work = {"show": True, "current": 2, "done": False, "waiting": False}
        got = []
        self.h.go_on.connect(lambda: got.append(1))
        self.h.refresh(work, stopped="work")
        self.assertFalse(self.h.stop_row.isHidden())
        self.assertEqual(self.h.stopped.text(), "Stopped in Build.")
        self.assertTrue(self.h.pause.isHidden(), "nothing runs: nothing to pause")
        self.h.resume.click()
        self.assertEqual(got, [1])
        self.h.refresh(work, stopped="built")
        self.assertEqual(self.h.stopped.text(), "Build is built. Finish is next.")
        self.h.refresh({"show": True, "current": 3, "done": False, "waiting": False},
                       stopped="built")
        self.assertEqual(self.h.stopped.text(), "Stopped in Finish.")

    def test_no_go_on_while_it_works_waits_or_is_done(self):
        work = {"show": True, "current": 2, "done": False, "waiting": False}
        self.h.refresh(work, busy=True, stopped="work")
        self.assertTrue(self.h.stop_row.isHidden())
        self.assertFalse(self.h.pause.isHidden())
        self.h.refresh(work)
        self.assertTrue(self.h.stop_row.isHidden())
        self.h.refresh({"show": True, "current": 0, "done": False, "waiting": True},
                       stopped="work")
        self.assertTrue(self.h.stop_row.isHidden())
        self.h.refresh({"show": True, "current": None, "done": True, "waiting": False},
                       stopped="work")
        self.assertTrue(self.h.stop_row.isHidden())

    def test_the_pause_switch(self):
        work = {"show": True, "current": 1, "done": False, "waiting": False}
        self.h.refresh(work, busy=True)
        self.h.show()
        self.assertFalse(self.h.pause_wanted())
        self.h.pause.setChecked(True)
        self.assertTrue(self.h.pause_wanted())
        # the step ended: the switch leaves the screen, the tick still counts
        self.h.refresh(work, busy=False)
        self.assertTrue(self.h.pause.isHidden())
        self.assertTrue(self.h.pause_wanted())
        self.h.clear_pause()
        self.assertFalse(self.h.pause_wanted())

    def test_the_tick_does_not_outlive_the_run(self):
        self.h.refresh({"show": True, "current": 2, "done": False, "waiting": False},
                       busy=True)
        self.h.pause.setChecked(True)
        self.h.refresh({"show": True, "current": None, "done": True, "waiting": False})
        self.assertFalse(self.h.pause_wanted())


if __name__ == "__main__":
    unittest.main()
