"""R1745: what a chat with a plan gets to read.

- examples/: the scripts that seat modules on typed ports are left out
  (they teach the old way, and one of them is always "the car"); a
  working product gets one complete script on the hw.* calls;
- that script is the desk gadget the hardware tests build
  (tests/data/hw_r1730/gadget), kept equal here;
- the Atech reference of such a chat has no seat-and-cable lessons.

Pure: no FreeCAD.
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
sys.path.insert(0, ADDON)
sys.path.insert(0, KIT)
sys.path.insert(0, HERE)

from acadagent import build                  # noqa: E402
import atech_levels as L                     # noqa: E402
import p2p_plan as P                         # noqa: E402
from test_p2p_plan_r1720 import CAR          # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class Example(unittest.TestCase):
    def test_it_is_the_gadget_the_hardware_tests_build(self):
        self.assertEqual(read(os.path.join(KIT, build.HW_EXAMPLE)),
                         read(os.path.join(HERE, "data", "hw_r1730", "gadget", "model.py")))

    def test_it_types_no_port_and_no_waypoint(self):
        code = read(os.path.join(KIT, build.HW_EXAMPLE))
        for old in ("ap.seat", "ap.cable", "atech_ports", "via="):
            self.assertNotIn(old, code)
        for call in ("hw.board(", "hw.seat_all(", "hw.board_cradle(", "hw.usbc_opening(",
                     "hw.clear("):
            self.assertIn(call, code)

    def test_it_is_not_among_the_kit_examples(self):
        # every examples/*.py is a product the app offers and checks alone;
        # this one needs its plan.json
        self.assertFalse(os.path.exists(os.path.join(KIT, "examples", build.HW_EXAMPLE)))


class Workspace(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1745-")
        self.addCleanup(self._clean)

    def _clean(self):
        for root, dirs, files in os.walk(self.ws):
            for n in dirs + files:
                try:
                    os.chmod(os.path.join(root, n), 0o755)
                except OSError:
                    pass
        shutil.rmtree(self.ws, True)

    def examples(self):
        return sorted(os.listdir(os.path.join(self.ws, "examples")))

    def test_without_a_plan_every_example_is_there(self):
        build.prepare_workspace(self.ws)
        got = self.examples()
        self.assertIn("toy_car.py", got)
        self.assertNotIn(build.HW_EXAMPLE, got)

    def test_with_a_plan_the_hand_wired_ones_go_and_the_hw_example_comes(self):
        build.prepare_workspace(self.ws)            # the plan turn: no plan yet
        self.assertIn("toy_car.py", self.examples())
        P.save(P.assign_ports(CAR)[0], self.ws)
        build.prepare_workspace(self.ws)            # the first build turn
        got = self.examples()
        self.assertNotIn("toy_car.py", got)
        self.assertIn(build.HW_EXAMPLE, got)
        for f in got:
            self.assertNotIn("atech_ports", read(os.path.join(self.ws, "examples", f)), f)
        for f in ("bracket.py", "enclosure.py", "gear.py", "hinged_box.py"):
            self.assertIn(f, got)

    def test_a_shape_only_plan_gets_neither(self):
        P.save(P.assign_ports(dict(CAR, mode="cad", modules=[]))[0], self.ws)
        build.prepare_workspace(self.ws)
        got = self.examples()
        self.assertNotIn("toy_car.py", got)
        self.assertNotIn(build.HW_EXAMPLE, got)
        self.assertIn("hinged_box.py", got)

    def test_the_agent_can_read_the_calls(self):
        build.prepare_workspace(self.ws)
        self.assertTrue(os.path.isfile(os.path.join(self.ws, "atech_hw.py")))


class Words(unittest.TestCase):
    def test_the_planned_card_has_no_seat_and_cable_lessons(self):
        head = build.ATECH_PLAN_HEAD
        for old in ("ap.seat", "ap.cable", "place_board", "atech_case", "fitted_after"):
            self.assertNotIn(old, head)
        self.assertIn("hw.* calls", head)
        self.assertIn("ap.bbox", head)
        card = "BOARD FRAME\n  x\nCALLS (import atech_ports as ap)\n  ap.seat(doc)\n" \
               "  CABLES: long\nPRINTING: vouchers\n"
        self.assertEqual(build._planned_card(card), "BOARD FRAME\n  x\nPRINTING: vouchers")

    def test_stage_one_ends_on_its_stop(self):
        t = L.level_text(1, module_plan=True, firmware=True)
        self.assertLess(t.index("- HARDWARE from THE PLAN"), t.index(L.STAGE_STOP))
        self.assertLess(t.index(L.STAGE_STOP), t.index("GATE:"))
        plain = L.level_text(1)
        self.assertNotIn("HARDWARE from THE PLAN", plain)

    def test_the_power_line_reads(self):
        plan = P.assign_ports(CAR)[0]
        text = P.agent_text(P.with_power(plan) if hasattr(P, "with_power") else plan)
        self.assertNotIn("it power in", text)

    def test_the_check_times_the_hardware_calls(self):
        from test_check_digest_r1705 import load_check
        C = load_check()
        self.assertIn(("atech_hw", "hw"), C.KIT_TIMED)


if __name__ == "__main__":
    unittest.main()
