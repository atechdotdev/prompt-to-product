"""R1743/R1741: check.py's plan gates (a motor-shaft bore without its key,
electrical errors) and the form stage's rule, on made-up results.

Pure: the functions take the result dict; no FreeCAD.
"""
import json
import os
import sys
import tempfile
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)
sys.path.insert(0, HERE)

import p2p_plan as P                         # noqa: E402
from test_check_digest_r1705 import load_check   # noqa: E402
from test_p2p_plan_r1720 import CAR          # noqa: E402

C = load_check()

ROUND = {"kind": "round", "level": "warning",
         "text": "Wheel_1 sits on the shaft of motor_rl with a ROUND 3.3 bore"}
FLATS = {"kind": "flats", "level": "note",
         "text": "Wheel_2 on the shaft of motor_rr: its bore has 2 flats"}
TURNED = {"kind": "dbore", "level": "note", "flat_off_deg": 90.0,
          "text": "Gear on the shaft of m: its D-bore's flat is turned 90 degrees"}
GOOD = {"kind": "dbore", "level": "info", "flat_off_deg": 0.0,
        "text": "Rim on the shaft of m: D-bore 3.4 / 2.9, the push fit that printed"}
LOOSE = {"kind": "dbore", "level": "note", "flat_off_deg": 0.0,
         "text": "Rim2 on the shaft of m: D-bore 3.6 / 3.1, looser than the 3.4 / 2.9"}
ATECH = {"modules": [{"module": "dc_motor", "ports": [6], "label": "m"},
                     {"module": "usbc", "ports": [8], "label": "usb"}]}


def res(**kw):
    d = {"problems": [], "warnings": [ROUND["text"]], "notes": [FLATS["text"]],
         "fits": {"motors": [ROUND, FLATS, TURNED, GOOD, LOOSE]}, "atech": ATECH}
    d.update(kw)
    return d


class Gates(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1743-")
        self.addCleanup(__import__("shutil").rmtree, self.ws, True)

    def plan(self, stage=None, mode="product"):
        P.save(P.assign_ports(dict(CAR, mode=mode))[0], self.ws)
        path = os.path.join(self.ws, P.STAGE_FILE)
        if stage:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"stage": stage}, fh)
        elif os.path.exists(path):
            os.unlink(path)

    def test_without_a_plan_nothing_changes(self):
        r = res()
        C._plan_gates(r, self.ws)
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["warnings"], [ROUND["text"]])

    def test_a_bore_without_its_key_fails_a_planned_product(self):
        self.plan()
        r = res()
        C._plan_gates(r, self.ws)
        self.assertEqual(r["problems"], ["SHAFT: " + ROUND["text"], "SHAFT: " + FLATS["text"],
                                         "SHAFT: " + TURNED["text"]])
        self.assertEqual(r["warnings"], [], "said twice")
        self.assertEqual(r["notes"], [])

    def test_a_good_or_a_merely_loose_d_bore_passes(self):
        self.plan()
        r = res(fits={"motors": [GOOD, LOOSE]}, warnings=[], notes=[])
        C._plan_gates(r, self.ws)
        self.assertEqual(r["problems"], [])

    def test_no_bore_is_asked_for_in_the_form_stage(self):
        self.plan(stage="form")
        r = res()
        C._plan_gates(r, self.ws)
        self.assertEqual(r["problems"], [])

    def test_a_shape_only_plan_has_no_such_gates(self):
        self.plan(mode="cad")
        r = res()
        C._plan_gates(r, self.ws)
        self.assertEqual(r["problems"], [])

    def test_an_electrical_error_fails_it(self):
        self.plan()
        r = res(fits={}, warnings=[], notes=[],
                atech={"modules": [{"module": "dc_motor", "ports": [6], "label": "m"}]})
        C._plan_gates(r, self.ws)
        self.assertEqual(len(r["problems"]), 1)
        self.assertTrue(r["problems"][0].startswith("ELECTRICAL: Nothing powers the board"),
                        r["problems"][0])
        self.assertIn("port 8", r["problems"][0])

    def test_electrics_that_are_sound_pass(self):
        self.plan()
        r = res(fits={}, warnings=[], notes=[])
        C._plan_gates(r, self.ws)
        self.assertEqual(r["problems"], [])


class FormStage(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1741-")
        self.addCleanup(__import__("shutil").rmtree, self.ws, True)

    def stage(self, name):
        with open(os.path.join(self.ws, P.STAGE_FILE), "w", encoding="utf-8") as fh:
            json.dump({"stage": name}, fh)

    def problems(self):
        return {"problems": [
            "OVERLAP Body_Shell and motherboard intersect (120 of 900 sampled mesh points inside)",
            "eyes (a sensor) is sealed in: 0 of 169 rays get out",
            "Atech motor_rl: slide_path FAIL",
            "joint: Lid only touches Base - a face touch",
            "PLAN: eyes (distance_sensor on port 7) is in the plan and not in model.py.",
            "CABLE: the ribbon of the light on port 2 is 149 mm long in the model.",
            "ELECTRICAL: Nothing powers the board.",
            "Atech button_p8: port_rule FAIL: Port 8 is the USB-C port",
            "Body: shape is INVALID",
            "size_mm: the user asked for 180 mm, the build is 240 mm"],
            "intent_problems": ["size_mm: the user asked for 180 mm, the build is 240 mm"],
            "notes": []}

    def test_in_the_form_stage_the_next_stages_work_does_not_fail(self):
        self.stage("form")
        r = self.problems()
        C._form_stage(r, self.ws)
        self.assertEqual(len(r["problems"]), 6)
        for p in r["problems"]:
            self.assertFalse(p.startswith(("OVERLAP", "joint:", "eyes")), p)
        self.assertEqual(len(r["later"]), 4)
        self.assertTrue(r["notes"][0].startswith("FORM STAGE: 4 findings"))
        self.assertEqual(sum(1 for n in r["notes"] if n.startswith(C.FORM_LATER)), 4)

    def test_in_the_other_stages_everything_counts(self):
        for name in ("build", "finish"):
            self.stage(name)
            r = self.problems()
            C._form_stage(r, self.ws)
            self.assertEqual(len(r["problems"]), 10)
            self.assertNotIn("later", r)

    def test_without_a_stage_file_everything_counts(self):
        r = self.problems()
        C._form_stage(r, self.ws)
        self.assertEqual(len(r["problems"]), 10)


if __name__ == "__main__":
    unittest.main()
