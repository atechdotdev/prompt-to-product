"""R1753: the app's build gate judges the form stage as ./check does.

MEASURED 2026-12-09 (the second whole-product run): the agent's ./check
passed the volume model of a car - solid masses with the board, the
motors and the cables standing inside them, as the form stage asks - and
build.failures() failed it for 15 overlaps and "interference FAIL", so a
fix turn set about hollowing the form.

Pure: no FreeCAD.
"""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

os.environ.setdefault("ATECH_SDK_CATALOG", "snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
sys.path.insert(0, ADDON)
sys.path.insert(0, os.path.join(ADDON, "acadagent", "agent_kit"))

from acadagent import build                  # noqa: E402
import p2p_plan as P                         # noqa: E402

HIT = {"a": "Body_Shell", "b": "motherboard", "mesh_points_inside": 1476,
       "mesh_points_tested": 1476}
USER_HIT = {"a": "Body_Shell", "b": "Vase", "volume_mm3": 12.0, "user": "Vase"}


class Gate(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1753-")
        self.addCleanup(shutil.rmtree, self.ws, True)

    def stage(self, name):
        path = os.path.join(self.ws, P.STAGE_FILE)
        if name is None:
            if os.path.exists(path):
                os.unlink(path)
            return
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"stage": name}, fh)

    def result(self, **kw):
        r = types.SimpleNamespace(
            ok=False, workspace=self.ws,
            measurements=[{"label": "Body_Shell", "name": "Body_Shell", "valid": True,
                           "solids": 1}],
            overlaps=[dict(HIT)], intent_problems=[], layout_problems=[
                "the board sticks 4 mm out of Chassis"],
            fitted_problems=["Lid crosses the slide path of eyes"],
            motion_problems=["Wheel_1 cannot turn: it meets Chassis"],
            atech_verdicts={"eyes": {"interference": "FAIL", "seated": "PASS"},
                            "left_motor": {"interference": "FAIL", "slide_path": "FAIL"}})
        for k, v in kw.items():
            setattr(r, k, v)
        return r

    def test_the_form_stage_is_read_from_the_chat_folder(self):
        r = self.result()
        self.assertFalse(build.form_stage(r))
        for name, want in (("form", True), ("build", False), ("finish", False)):
            self.stage(name)
            self.assertEqual(build.form_stage(r), want, name)
        self.assertFalse(build.form_stage(types.SimpleNamespace(workspace=None)))

    def test_outside_the_form_stage_everything_counts(self):
        for name in (None, "build", "finish"):
            self.stage(name)
            bad = build.failures(self.result())
            self.assertIn("Body_Shell and motherboard intersect", bad)
            self.assertIn("the board sticks 4 mm out", bad)
            self.assertIn("slide path of eyes", bad)
            self.assertIn("Wheel_1 cannot turn", bad)
            self.assertIn("Atech eyes: interference FAIL", bad)
            self.assertIn("Atech left_motor: interference, slide_path FAIL", bad)

    def test_the_volume_model_passes_the_form_stage(self):
        self.stage("form")
        self.assertEqual(build.failures(self.result()), "")

    def test_what_still_fails_the_form_stage(self):
        self.stage("form")
        broken = self.result(measurements=[{"label": "Body_Shell", "valid": False,
                                            "solids": 1}])
        self.assertIn("Body_Shell: 1 solids, valid=False", build.failures(broken))
        empty = self.result(measurements=[{"label": "Body_Shell", "valid": True,
                                           "solids": 0}])
        self.assertIn("0 solids", build.failures(empty))
        intent = self.result(intent_problems=["size_mm: asked 180, built 240"])
        self.assertIn("size_mm: asked 180, built 240", build.failures(intent))
        port = self.result(atech_verdicts={"button": {"port_rule": "FAIL",
                                                      "interference": "FAIL"}})
        bad = build.failures(port)
        self.assertIn("Atech button: port_rule FAIL", bad)
        self.assertNotIn("interference", bad)
        users = self.result(overlaps=[dict(HIT), dict(USER_HIT)])
        bad = build.failures(users)
        self.assertIn("Vase", bad)
        self.assertNotIn("motherboard", bad)


if __name__ == "__main__":
    unittest.main()
