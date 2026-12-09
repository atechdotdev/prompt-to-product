"""R1742: the assembly paper follows the plan's order and says how a module
really goes on (it slides in from the side; it is not pushed down)."""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit"))
sys.path.insert(0, HERE)

import p2p_plan as P                    # noqa: E402
from acadagent import product           # noqa: E402
from test_p2p_plan_r1720 import CAR     # noqa: E402

FACTS = {
    "project": "Explorer car",
    "bom": {"printed": [{"part": "Chassis", "count": 1, "mass_g": 40.0, "colour": "grey"},
                        {"part": "Body_Shell", "count": 1, "mass_g": 60.0}],
            "hardware": [{"kind": "Board", "name": "Atech board", "ports": ""},
                         {"kind": "Module", "name": "DC Motor", "ports": "6"}]},
    "electrical": {"wiring": {"connections": [
        {"module": "usbc", "name": "USB-C", "ports": [8], "how": "plugged in"},
        {"module": "dc_motor", "name": "DC Motor", "ports": [6], "how": "plugged in"}]},
        "firmware": {"entries": [{"id": "dc_motor"}]}},
}


class Assembly(unittest.TestCase):
    def test_without_a_plan_the_old_steps_with_the_true_motion(self):
        steps = product.assembly(dict(FACTS))
        text = " ".join(ln for s in steps for ln in s["lines"])
        self.assertNotIn("straight down", text)
        self.assertIn("slides into its port flat on the board", text)
        self.assertIn("Slide the USB-C module into port 8, from the board's end.", text)
        self.assertIn("Close it", [s["title"] for s in steps])

    def test_with_a_plan_the_plans_order(self):
        ws = tempfile.mkdtemp(prefix="atech-r1742-")
        self.addCleanup(__import__("shutil").rmtree, ws, True)
        P.save(P.assign_ports(CAR)[0], ws)
        steps = product.assembly(dict(FACTS, ws=ws))
        titles = [s["title"] for s in steps]
        self.assertEqual(titles, ["Print the parts", "Get the electronics ready",
                                  "Put it together, in this order", "Flash and test"])
        lines = steps[2]["lines"]
        self.assertEqual(lines[0], "Start with the Chassis.")
        self.assertEqual(lines[1], "Put the Atech board into the Chassis.")
        self.assertIn("Slide the usbc (power) into port 8 of the board, from the "
                      "board's end.", lines)
        self.assertIn("Fit the Body shell to the Chassis: screwed together, "
                      "4 x M3 from below.", lines)
        self.assertLess(lines.index("Put the Atech board into the Chassis."),
                        lines.index("Fit the Body shell to the Chassis: screwed "
                                    "together, 4 x M3 from below."))
        md = product.assembly_md(dict(FACTS, ws=ws))
        self.assertIn("## 3. Put it together, in this order", md)

    def test_a_folder_without_a_plan_changes_nothing(self):
        ws = tempfile.mkdtemp(prefix="atech-r1742-")
        self.addCleanup(__import__("shutil").rmtree, ws, True)
        self.assertEqual(product.assembly(dict(FACTS, ws=ws)),
                         product.assembly(dict(FACTS)))


if __name__ == "__main__":
    unittest.main()
