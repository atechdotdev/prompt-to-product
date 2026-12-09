"""R1210: printed fit numbers in atech_fit (docs/CAD_WORKFLOW_MERGE.md).

The values that came from Gustav's prints (tag P, each with a source), the
fit classes, and the user's own values (tag U) that beat the table.

Pure Python:
    cd addon/AcadAgent/tests && python3 -m unittest test_cadwf_r1210
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")
sys.path.insert(0, KIT)

import atech_fit  # noqa: E402


class PrintedValues(unittest.TestCase):

    def tearDown(self):
        atech_fit.reset_user()

    def test_dbore_is_the_printed_one(self):
        # cad-workflow builds/wheels/wheel.py: shaft 3.0 / 2.5 + 0.2 a side
        self.assertEqual(atech_fit.value("dbore_d3"), (3.40, 2.90))
        self.assertEqual(atech_fit.value("dbore_depth"), 12.0)
        self.assertEqual(atech_fit.FIT["dbore_d3"][1], "P")
        shaft_d = atech_fit.value("motor_shaft")[0]
        flat = atech_fit.value("motor_shaft_flat")
        bore, across = atech_fit.value("dbore_d3")
        self.assertAlmostEqual(bore - shaft_d, 0.4)
        self.assertAlmostEqual(across - flat, 0.4)

    def test_shaft_flat_is_measured(self):
        self.assertEqual(atech_fit.value("motor_shaft_flat"), 2.5)
        self.assertEqual(atech_fit.FIT["motor_shaft_flat"][1], "CAD")

    def test_every_printed_value_has_a_source(self):
        for key, (_v, tag, _note) in atech_fit.FIT.items():
            if "P" in tag.split("/"):
                self.assertIn(key, atech_fit.SOURCES, key)
                s = atech_fit.SOURCES[key]
                for field in ("by", "date", "material", "printer", "ref",
                              "result"):
                    self.assertTrue(s.get(field), "%s: no %s" % (key, field))
                self.assertIn(s["date"], atech_fit.source(key))
        self.assertEqual(atech_fit.source("wall"), "")

    def test_no_source_without_a_printed_tag(self):
        for key in atech_fit.SOURCES:
            self.assertIn("P", atech_fit.FIT[key][1].split("/"), key)

    def test_hole_for_a_turning_shaft(self):
        # 3.0 shaft + 0.25 running clearance + 0.25 shrink
        self.assertEqual(atech_fit.hole_for(3.0, "running"), 3.5)
        self.assertEqual(atech_fit.value("bearing_d3"),
                         atech_fit.hole_for(3.0, "running"))
        self.assertEqual(atech_fit.value("face_dc_motor")["bearing_d"], 3.5)
        with self.assertRaises(KeyError):
            atech_fit.hole_for(3.0, "tight")

    def test_fit_classes(self):
        self.assertAlmostEqual(atech_fit.printed_clearance(3.3, 3.0), 0.05)
        self.assertEqual(atech_fit.fit_word(-0.1), "interference")
        self.assertEqual(atech_fit.fit_word(0.0), "press")
        self.assertEqual(atech_fit.fit_word(0.25), "running")
        self.assertEqual(atech_fit.fit_word(0.6), "clearance")
        self.assertEqual(atech_fit.fit_word(-0.5), "interference")
        self.assertEqual(atech_fit.fit_word(3.0), "loose")
        # the bands touch: every clearance has one word
        self.assertEqual(atech_fit.fit_word(0.1), "push")
        self.assertEqual(atech_fit.fit_word(0.2), "running")
        self.assertEqual(atech_fit.fit_word(0.4), "clearance")
        self.assertFalse(hasattr(atech_fit, "fit_classes"))

    def test_the_bands_agree_with_what_printed(self):
        """R1295 review: the classes are anchored on the motor-shaft prints
        (3.0 shaft): 3.1 had to be drilled, 3.3 went on hot, 3.4 is the
        push fit. The first bands called 3.1 a valid press fit and the
        proven 3.4 'running'."""
        def word(d):
            return atech_fit.fit_word(round(atech_fit.printed_clearance(d, 3.0), 3))
        self.assertEqual(word(3.1), "interference")
        self.assertEqual(word(3.3), "press")
        self.assertEqual(word(3.4), "push")
        self.assertEqual(word(3.5), "running")
        # and the hole each class asks for is the one that printed that way
        self.assertEqual(atech_fit.hole_for(3.0, "press"), 3.3)
        self.assertEqual(atech_fit.hole_for(3.0, "push"), 3.4)
        self.assertEqual(atech_fit.hole_for(3.0, "running"), 3.5)
        self.assertEqual(atech_fit.hole_for(3.0, "running"), atech_fit.value("bearing_d3"))
        self.assertEqual(atech_fit.hole_for(3.0, "push"), atech_fit.value("dbore_d3")[0])
        for name in atech_fit.FIT_ORDER:
            lo, hi = atech_fit.value("fit_bands")[name]
            self.assertTrue(lo <= atech_fit.value("fit_targets")[name] < hi, name)
        with self.assertRaises(KeyError):
            atech_fit.hole_for(3.0, "transition")

    def test_only_what_printed_is_tagged_printed(self):
        """R1295 review: 'slide' 0.3 and the 3.5 running hole were tagged
        as printed; no print of either is on record."""
        self.assertEqual(atech_fit.FIT["slide"][1], "A")
        self.assertEqual(atech_fit.FIT["bearing_d3"][1], "A")
        self.assertNotIn("P", atech_fit.FIT["face_dc_motor"][1].split("/"))
        self.assertEqual(atech_fit.FIT["dbore_d3"][1], "P")
        for key in ("slide", "bearing_d3", "face_dc_motor"):
            self.assertNotIn(key, atech_fit.SOURCES)
        self.assertIn("PETG", atech_fit.FIT["dbore_d3"][2])
        self.assertIn("no PLA", atech_fit.FIT["dbore_d3"][2])
        # second review: the shrink was worked out from how the bores fitted,
        # never measured on a hole; "press 0.00" drawn printed as an
        # interference, which the fit classes call "has to be drilled"
        self.assertEqual(atech_fit.FIT["hole_shrink"][1], "P/A")
        self.assertIn("not measured", atech_fit.SOURCES["hole_shrink"]["result"])
        self.assertEqual(atech_fit.FIT["press"][:2], (0.15, "A"))
        d = 3.0 + 2 * atech_fit.value("press")
        self.assertEqual(round(d, 2), atech_fit.hole_for(3.0, "press"))
        self.assertEqual(atech_fit.fit_word(round(atech_fit.printed_clearance(d, 3.0), 3)),
                         "press")
        # R1730: Gustav's module pocket (box insert, PETG-CF) and board
        # recess (scale v4) were printed too, each with its source
        self.assertEqual(sorted(k for k, v in atech_fit.FIT.items() if v[1] == "P"),
                         ["board_recess_clear", "dbore_d3", "dbore_depth",
                          "pocket_clear", "pocket_corner_r"])
        for k in ("board_recess_clear", "pocket_clear", "pocket_corner_r"):
            self.assertIn("Gustav", atech_fit.SOURCES[k]["by"])
        text = " ".join(str(v[2]) for v in atech_fit.FIT.values())
        self.assertNotIn("snug by hand", text)

    def test_a_user_value_must_make_sense(self):
        """R1295 review: a D-bore that is not a D, and a negative size,
        were stored and broke every later build."""
        for bad in ([3.4, 3.6], [3.4, 1.5], [3.4, 3.4]):
            with self.assertRaises(ValueError, msg=bad):
                atech_fit.user_value("dbore_d3", bad)
        self.assertEqual(atech_fit.user_value("dbore_d3", [3.5, 3.0]), (3.5, 3.0))
        with self.assertRaises(ValueError):
            atech_fit.user_value("hole_shrink", -0.1)
        self.assertEqual(atech_fit.user_value("hole_shrink", 0.0), 0.0)

    def test_prompt_tables(self):
        out = atech_fit.render_tables()
        self.assertIn("P printed and fitted in PETG / PETG-CF", out)
        self.assertIn("hole_shrink 0.25 (P/A)", out)
        self.assertIn("press 0.15 (A)", out)
        self.assertIn("bearing_d3 3.5 (A)", out)
        self.assertIn("slide 0.3 (A)", out)
        # applied by a kit call, so not in the table
        self.assertNotIn("dbore_d3 ", out)
        self.assertLess(len(out), 2600, len(out))
        # every value still formats for the rule texts
        vals = atech_fit.prompt_values()
        self.assertEqual(vals["dbore_d3"], "3.4 x 2.9")


class UserValues(unittest.TestCase):

    def tearDown(self):
        atech_fit.reset_user()

    def test_a_user_value_beats_the_table(self):
        got = atech_fit.set_user("dbore_d3", [3.5, 3.0], note="35 was snug",
                                 date="2026-11-27", profile="X1C | PLA")
        self.assertEqual(got, (3.5, 3.0))
        self.assertEqual(atech_fit.value("dbore_d3"), (3.5, 3.0))
        val, tag, note = atech_fit.FIT["dbore_d3"]
        self.assertEqual(tag, "U")
        self.assertIn("35 was snug", note)
        self.assertIn("3.4 x 2.9", note)
        atech_fit.reset_user()
        self.assertEqual(atech_fit.value("dbore_d3"), (3.40, 2.90))
        self.assertEqual(atech_fit.FIT["dbore_d3"][1], "P")
        self.assertEqual(atech_fit.USER, {})

    def test_a_scalar_stays_a_scalar(self):
        atech_fit.set_user("slide", 0.35)
        self.assertEqual(atech_fit.value("slide"), 0.35)
        self.assertIn("slide 0.35 (U)", atech_fit.render_tables())

    def test_hardware_and_ports_cannot_change(self):
        for key in ("board_thickness", "motor_shaft", "motor_shaft_flat",
                    "usbc_open", "module_size", "fit_bands", "wall"):
            with self.assertRaises(ValueError, msg=key):
                atech_fit.set_user(key, 1.0)
        for key in atech_fit.USER_KEYS:
            self.assertIn(key, atech_fit.FIT)
            self.assertNotIn("CAD", atech_fit.FIT[key][1].split("/"), key)

    def test_wrong_shape_and_wild_values_are_refused(self):
        with self.assertRaises(ValueError):
            atech_fit.set_user("dbore_d3", 3.5)
        with self.assertRaises(ValueError):
            atech_fit.set_user("slide", [0.3, 0.3])
        with self.assertRaises(ValueError):
            atech_fit.set_user("slide", "0.3")
        with self.assertRaises(ValueError):
            atech_fit.set_user("slide", 2.0)
        with self.assertRaises(ValueError):
            atech_fit.set_user("slide", float("nan"))
        self.assertEqual(atech_fit.value("slide"), 0.30)

    def test_span_is_measured_from_the_table_not_the_last_value(self):
        atech_fit.set_user("slide", 1.2)
        with self.assertRaises(ValueError):
            atech_fit.set_user("slide", 2.0)
        self.assertEqual(atech_fit.value("slide"), 1.2)

    def test_file_with_profiles(self):
        data = {"version": 1, "active": "X1C | PLA", "profiles": {
            "X1C | PLA": {"printer": "Bambu X1C 0.4", "material": "PLA",
                          "values": {"dbore_d3": {"value": [3.5, 3.0],
                                                  "date": "2026-11-27"},
                                     "board_thickness": {"value": 6.5},
                                     "slide": 0.25}},
            "H2S | PETG": {"values": {"slide": {"value": 0.4}}}}}
        applied, refused = atech_fit.apply_user(data)
        self.assertEqual(applied, ["dbore_d3", "slide"])
        self.assertEqual([k for k, _ in refused], ["board_thickness"])
        self.assertEqual(atech_fit.value("slide"), 0.25)
        self.assertEqual(atech_fit.value("board_thickness"), 7.00)
        # another profile, and the first one's values are gone
        data["active"] = "H2S | PETG"
        applied, refused = atech_fit.apply_user(data)
        self.assertEqual(applied, ["slide"])
        self.assertEqual(atech_fit.value("slide"), 0.4)
        self.assertEqual(atech_fit.value("dbore_d3"), (3.40, 2.90))

    def test_load_user_never_raises(self):
        self.assertEqual(atech_fit.load_user("/no/such/fit_user.json"), [])
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "fit_user.json")
            with open(bad, "w") as fh:
                fh.write("{not json")
            self.assertEqual(atech_fit.load_user(bad), [])
            for junk in ([], "x", {"active": "a"}, {"profiles": []},
                         {"active": "a", "profiles": {"a": {"values": 3}}}):
                with open(bad, "w") as fh:
                    json.dump(junk, fh)
                self.assertEqual(atech_fit.load_user(bad), [], junk)
            with open(bad, "w") as fh:
                json.dump({"active": "a", "profiles": {"a": {"values": {
                    "rotate": {"value": 0.3}}}}}, fh)
            self.assertEqual(atech_fit.load_user(bad), ["rotate"])
            self.assertEqual(atech_fit.value("rotate"), 0.3)

    def test_fit_helpers_follow_the_users_shrink(self):
        atech_fit.set_user("hole_shrink", 0.15)
        self.assertEqual(atech_fit.hole_for(3.0, "running"), 3.4)


if __name__ == "__main__":
    unittest.main()
