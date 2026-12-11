"""R1737: the hardware half of the prompt for a product with a plan.

With a plan and the hardware calls in the kit, the agent is told which
hw.* call holds what, not how to draw a cradle by hand; without them the
prompt is the one it was. And every hw.* call the prompt names exists.

Pure: no FreeCAD.
"""
import ast
import os
import re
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

HW_PY = os.path.join(KIT, "atech_hw.py")


def named_calls(*texts):
    return sorted(set(re.findall(r"\bhw\.([a-z_]+)", "\n".join(texts))))


class PlanPrompt(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1737-")
        self.addCleanup(shutil.rmtree, self.ws, True)

    def plan(self, mode="product"):
        P.save(P.assign_ports(dict(CAR, mode=mode))[0], self.ws)

    def test_the_fit_section_names_the_calls_and_has_its_numbers(self):
        t = build.atech_fit_plan()
        self.assertTrue(t.startswith("2. FIT THE REAL HARDWARE"), t[:60])
        self.assertNotIn("{", t)
        for call in ("hw.board_cradle", "hw.pocket", "hw.motor_saddle", "hw.stop_wall",
                     "hw.usbc_opening", "hw.mount", "hw.clear", "cad.d_bore"):
            self.assertIn(call, t)
        # what the calls now draw is not described by hand any more
        for old in ("fences", "preload rib", "fitted_after", "via="):
            self.assertNotIn(old, t)
        self.assertLess(len(t), len(build.atech_fit_section()))
        self.assertLessEqual(max(len(x) for x in t.splitlines()), 80)

    def test_planned_hardware_needs_a_product_plan_and_the_kit(self):
        with mock.patch.object(build, "hw_kit", lambda: True):
            self.assertFalse(build.planned_hw(self.ws), "no plan")
            self.plan()
            self.assertTrue(build.planned_hw(self.ws))
            self.assertFalse(build.planned_hw(self.ws, atech=False))
            self.plan(mode="cad")
            self.assertFalse(build.planned_hw(self.ws), "shape only")
        self.plan()
        with mock.patch.object(build, "hw_kit", lambda: False):
            self.assertFalse(build.planned_hw(self.ws), "a kit without the calls")

    def test_the_plan_block_carries_the_card_only_then(self):
        self.plan()
        with mock.patch.object(build, "hw_kit", lambda: True):
            self.assertIn("HARDWARE CALLS: import atech_hw as hw", build.plan_block(self.ws))
        with mock.patch.object(build, "hw_kit", lambda: False):
            self.assertNotIn("HARDWARE CALLS", build.plan_block(self.ws))

    def test_the_note_before_the_reference(self):
        self.assertIn("never with ap.seat or ap.cable", build.ATECH_PLAN_NOTE)
        self.assertIn("hw.mount", build.HW_DESIGN_PLAN)
        self.assertNotIn("ap.cable", build.HW_DESIGN_PLAN)

    def test_the_agent_can_read_the_calls_and_cannot_rewrite_them(self):
        from acadagent import sandbox
        self.assertIn("atech_hw.py", build.KIT_READABLE)
        self.assertIn("atech_hw.py", sandbox.PROTECTED)

    @unittest.skipUnless(os.path.isfile(HW_PY), "the kit has no atech_hw.py yet")
    def test_every_call_the_prompt_names_exists(self):
        with open(HW_PY, encoding="utf-8") as fh:
            defs = {n.name for n in ast.parse(fh.read()).body
                    if isinstance(n, ast.FunctionDef)}
        stage = "".join(v[0] + v[1] for v in L.HW_STAGE.values())
        named = named_calls(build.HW_CARD, build.ATECH_FIT_PLAN, build.HW_DESIGN_PLAN,
                            build.ATECH_PLAN_NOTE, stage)
        self.assertGreaterEqual(len(named), 9, named)
        self.assertEqual([n for n in named if n not in defs], [])


if __name__ == "__main__":
    unittest.main()
