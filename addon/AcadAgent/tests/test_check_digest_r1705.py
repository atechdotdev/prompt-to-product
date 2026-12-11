"""R1705: ./check's digest - a report the agent can read whole - and the
R1704 timing of the kit calls.

Pure: check.digest_text / _kind / _cut / kit_times on made-up results. A
real ./check with the digest on is run by tools/bench_check.py.
"""
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "acadagent", "agent_kit")


def load_check():
    """check.py as a module that does not run main()."""
    if KIT not in sys.path:
        sys.path.insert(0, KIT)
    spec = importlib.util.spec_from_file_location(
        "atech_check_r1705", os.path.join(KIT, "check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = load_check()

LONG = ("button_p3 (a button) is sealed in: 0 of 169 rays from its working "
        "face (-Y) get out of the product within 200 mm - Button_Cap is in "
        "the way. Cut the opening in front of that face, not elsewhere.")


def lines_of(n_objects=30, n_notes=4, warnings=(), problems=()):
    out = ["TURN CLOCK 03:10"]
    out += ["OBJECT Part_%d: valid=True solids=1 volume=10 mm3 size=1 x 1 x 1 mm" % i
            for i in range(n_objects)]
    out += ["ATECH module button_p3 on port(s) 3 (plugged in)",
            "WIRING power modules: USB-C on port 8",
            "ELECTRICAL 0 errors, 0 warnings, 1 note",
            "TIME model.py ran 29 s; the kit calls that took most of it: cad.cut 6.9 s (29 calls)",
            "PRINT fits the Bambu Lab A1 mini and up: 5 plates",
            "PRINT Part_1: on its 97 mm2 flat side",
            "MARGIN motherboard inside Case's outline: -X 3.0 +X 3.0 mm"]
    out += ["NOTE note number %d" % i for i in range(n_notes)]
    out += ["PROBLEM " + p for p in problems]
    out += ["WARNING " + w for w in warnings]
    out += ["PNG /ws/check.png  <- the hero view alone",
            "REVIEW /ws/review.png  <- six views"]
    return out


def payload(problems=(), ok=True, **kw):
    d = {"ok": ok, "problems": list(problems), "seconds": 64.2,
         "whole_size": [177.0, 92.0, 224.61], "objects": [{}] * 20,
         "error": None}
    d.update(kw)
    return d


class Digest(unittest.TestCase):
    def test_a_pass(self):
        body = C.digest_text(payload(), lines_of(), [])
        self.assertEqual(body[0], "CHECK PASS (64 s)")
        self.assertEqual(body[-1], "CHECK PASS")
        text = "\n".join(body)
        self.assertIn("SIZE 177 x 92 x 224.6 mm overall, 20 parts", text)
        self.assertIn("ATECH module button_p3 on port(s) 3", text)
        self.assertIn("TURN CLOCK 03:10", text)
        self.assertIn("REVIEW /ws/review.png", text)
        self.assertIn("check_report.txt", text)
        self.assertNotIn("OBJECT Part_", text, "the part list belongs in the file")
        self.assertFalse([ln for ln in body if ln.startswith("MARGIN")],
                         "the margins belong in the file")
        # only the first PRINT line (the plan), not one per part
        self.assertEqual(sum(1 for ln in body if ln.startswith("PRINT ")), 1)

    def test_a_fail_names_every_problem_in_full(self):
        probs = [LONG, "Atech usbc_p8: slide_path FAIL"]
        body = C.digest_text(payload(probs), lines_of(problems=probs), probs)
        self.assertEqual(body[0], "CHECK FAIL - 2 things to fix (64 s)")
        self.assertEqual(body[1], "PROBLEM 1: " + LONG)
        self.assertEqual(body[2], "PROBLEM 2: Atech usbc_p8: slide_path FAIL")
        self.assertTrue(body[-1].startswith("CHECK FAIL: button_p3 (a button)"))
        self.assertTrue(body[-1].endswith("(+1 more, listed above)"))
        self.assertLess(len(body[-1]), 260)

    def test_the_verdict_is_first_and_last_whatever_the_size(self):
        probs = ["problem %d: %s" % (i, "x" * 800) for i in range(30)]
        warns = ["w" * 600] * 40
        body = C.digest_text(payload(probs), lines_of(60, 40, warns, probs), probs)
        text = "\n".join(body)
        self.assertLessEqual(len(text), C.DIGEST_MAX)
        self.assertTrue(body[0].startswith("CHECK FAIL - 30 things to fix"))
        self.assertTrue(body[-1].startswith("CHECK FAIL: "))
        self.assertIn("check_report.txt", body[-2])
        self.assertIn("PROBLEM 1:", text)

    def test_warnings_and_notes_are_capped_and_counted(self):
        warns = ["warning %d" % i for i in range(12)]
        body = C.digest_text(payload(), lines_of(n_notes=10, warnings=warns), [])
        text = "\n".join(body)
        self.assertEqual(body[0], "CHECK PASS (64 s, 12 warnings)")
        self.assertIn("WARNING warning 7", text)
        self.assertNotIn("WARNING warning 8", text)
        self.assertIn("WARNING (+4 more in check_report.txt)", text)
        self.assertIn("NOTE (+4 more in check_report.txt)", text)

    def test_a_script_error(self):
        lines = ["ERROR model.py line 12: box = cad.bx(10)",
                 "ERROR AttributeError: module 'atech_cad' has no attribute 'bx'"]
        reasons = ["AttributeError: module 'atech_cad' has no attribute 'bx' "
                   "(model.py line 12)"]
        body = C.digest_text(payload(ok=False, error="Traceback...\nAttributeError: x",
                                     whole_size=None, objects=[]), lines, reasons)
        self.assertEqual(body[0], "CHECK FAIL - 1 thing to fix (64 s)")
        self.assertEqual(body[1:3], lines)
        self.assertTrue(body[-1].startswith("CHECK FAIL: AttributeError"))

    def test_an_error_with_no_error_line_still_says_it(self):
        body = C.digest_text(payload(ok=False, error="Traceback (most recent)\n"
                                     "ValueError: no such part"), [], ["ValueError: x"])
        self.assertIn("ERROR ValueError: no such part", body)

    def test_unfinished_is_not_a_verdict(self):
        body = C.digest_text({"unfinished": "the computer is busy - run ./check again",
                              "ok": False, "problems": []}, [], [])
        self.assertEqual(body[0], "CHECK UNFINISHED")
        self.assertEqual(body[-1], "CHECK UNFINISHED: the computer is busy - "
                                   "run ./check again")
        self.assertNotIn("CHECK FAIL", "\n".join(body))
        self.assertNotIn("CHECK PASS", "\n".join(body))

    def test_the_report_line_counts_the_kinds(self):
        body = C.digest_text(payload(), lines_of(n_objects=3, n_notes=2), [])
        where = body[-2]
        self.assertIn("3 OBJECT", where)
        self.assertIn("2 NOTE", where)
        self.assertIn("2 PRINT", where)

    def test_small_helpers(self):
        self.assertEqual(C._cut("a  b\n c", 20), "a b c")
        self.assertEqual(len(C._cut("x" * 50, 10)), 10)
        self.assertEqual(C._kind("MARGIN board"), "MARGIN")
        self.assertEqual(C._kind("model said hello"), "other")


class ReportFile(unittest.TestCase):
    def test_written_and_never_through_a_link(self):
        ws = tempfile.mkdtemp(prefix="atech-r1705-")
        self.addCleanup(__import__("shutil").rmtree, ws, True)
        outside = os.path.join(ws, "outside.txt")
        with open(outside, "w", encoding="utf-8") as fh:
            fh.write("keep me")
        sub = os.path.join(ws, "chat")
        os.mkdir(sub)
        if hasattr(os, "symlink"):
            try:
                os.symlink(outside, os.path.join(sub, C.REPORT_TXT))
                os.symlink(outside, os.path.join(sub, C.REPORT_TXT + ".tmp"))
            except OSError:
                pass
        self.assertTrue(C._write_report(sub, C.REPORT_TXT, "the report\n"))
        with open(os.path.join(sub, C.REPORT_TXT), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "the report\n")
        self.assertFalse(os.path.islink(os.path.join(sub, C.REPORT_TXT)))
        with open(outside, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "keep me", "the link was followed")

    def test_a_folder_that_is_not_there(self):
        self.assertFalse(C._write_report(os.path.join(tempfile.gettempdir(),
                                                      "atech-no-such-folder-r1705"),
                                         C.REPORT_TXT, "x"))


class KitTimes(unittest.TestCase):
    def test_only_the_outermost_call_counts(self):
        C._KIT_TIMES.clear()
        C._KIT_DEPTH[0] = 0
        import time as _t

        def inner():
            _t.sleep(0.02)
            return 1

        ti = C._timed(inner, "cad.inner")

        def outer():
            return ti() + ti()

        to = C._timed(outer, "cad.outer")
        self.assertEqual(to(), 2)
        self.assertEqual(ti(), 1)
        kt = C.kit_times(1.0)
        calls = {r["call"]: r for r in kt["calls"]}
        self.assertEqual(calls["cad.outer"]["n"], 1)
        self.assertEqual(calls["cad.inner"]["n"], 1, "the nested calls were counted")
        self.assertGreaterEqual(calls["cad.outer"]["s"], 0.03)
        self.assertAlmostEqual(kt["kit_s"] + kt["other_s"], 1.0, places=2)
        self.assertEqual(to.__name__, "outer")

    def test_an_exception_passes_through_and_is_timed(self):
        C._KIT_TIMES.clear()
        C._KIT_DEPTH[0] = 0

        def boom():
            raise ValueError("no")

        tb = C._timed(boom, "cad.boom")
        with self.assertRaises(ValueError):
            tb()
        self.assertEqual(C._KIT_DEPTH[0], 0)
        self.assertEqual(C.kit_times()["calls"][0]["n"], 1)

    def test_the_line(self):
        res = {"run_seconds": 29.0, "kit_times": {"calls": [
            {"call": "cad.cut", "s": 6.9, "n": 29},
            {"call": "cad.box", "s": 0.2, "n": 3}]}}
        self.assertEqual(
            C._kit_time_line(res),
            "TIME model.py ran 29 s; the kit calls that took most of it: "
            "cad.cut 6.9 s (29 calls)")
        self.assertIsNone(C._kit_time_line({"run_seconds": 2.0, "kit_times": {
            "calls": [{"call": "cad.box", "s": 0.2, "n": 3}]}}))


class Printed(unittest.TestCase):
    """R1768: what model.py itself printed reaches the agent."""

    OUT = "\n".join([
        "soften: 2/2 edges rounded at r=0.2 (0.11 s)",
        "wheel: d 60 x 14, block tread x 26, 5 window spokes, 2.54 s",
        "BB outer BoundBox (-90, -62, 0, 90, 62, 55) 1e-07 1",
        "hw: seated motor_left (dc_motor) on 2, motor_right (dc_motor) on 10",
        "hw: mount eyes (distance_sensor, port 7): pins toward -Z, 67.6 mm of the 72 mm reach",
        "ADD 0 BoundBox (1, 2, 3, 4, 5, 6)",
        "detail.screw_boss: boss 7.5 x 12",
        "x = 12.5"])

    def test_its_own_lines_and_the_hardware_lines(self):
        rows = C.printed_lines(self.OUT)
        self.assertEqual(rows[0], "PRINTED by model.py:")
        self.assertIn("BB outer BoundBox (-90, -62, 0, 90, 62, 55) 1e-07 1", rows)
        self.assertIn("ADD 0 BoundBox (1, 2, 3, 4, 5, 6)", rows)
        self.assertIn("x = 12.5", rows)
        self.assertTrue(any(r.startswith("hw: mount eyes") for r in rows))
        # the kit's own chatter stays in the report
        self.assertFalse(any(r.startswith(("soften:", "wheel:", "detail.")) for r in rows))

    def test_only_the_last_lines(self):
        many = "\n".join("LINE %d" % i for i in range(40))
        rows = C.printed_lines(many)
        self.assertEqual(len(rows), 1 + C.PRINTED_OWN)
        self.assertIn("30 before them", rows[0])
        self.assertEqual(rows[-1], "LINE 39")
        long = C.printed_lines("X" * 900)
        self.assertLessEqual(len(long[1]), C.PRINTED_CUT + 3)

    def test_nothing_printed_nothing_said(self):
        self.assertEqual(C.printed_lines(""), [])
        self.assertEqual(C.printed_lines(None), [])
        self.assertEqual(C.printed_lines("soften: 1/1 edges rounded"), [])

    def test_the_digest_carries_them(self):
        payload = {"ok": True, "problems": [], "seconds": 12.0, "stdout": self.OUT,
                   "objects": [], "whole_size": None}
        text = "\n".join(C.digest_text(payload, ["CHECK PASS"], []))
        self.assertIn("PRINTED by model.py:", text)
        self.assertIn("ADD 0 BoundBox", text)
        self.assertTrue(text.splitlines()[0].startswith("CHECK PASS"))
        self.assertEqual(text.splitlines()[-1], "CHECK PASS")


if __name__ == "__main__":
    unittest.main()
