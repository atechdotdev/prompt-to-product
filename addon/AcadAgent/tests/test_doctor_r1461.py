"""R1461: `prompt2product --doctor` - acadagent/doctor.py run as the AppRun runs it.

The built python with -I, an empty temp HOME whose name is a marker, and
PATH=/usr/bin:/bin: valid JSON whose "exit" is the process's exit code
(1 here: no claude in that HOME), --help exits 0, a bad option exits 64,
and neither output shows the HOME marker.

    cd addon/AcadAgent/tests && $PY -m unittest -v test_doctor_r1461
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DOCTOR = os.path.join(os.path.dirname(HERE), "acadagent", "doctor.py")
MARK = "zz-home-marker-q7"


class DoctorCli(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="doctor-")
        cls.home = os.path.join(cls.tmp, MARK)
        os.makedirs(cls.home)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def run_doctor(self, *args, extra=None):
        env = {"HOME": self.home, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
               "QT_QPA_PLATFORM": "offscreen",
               # The app's own sandbox override (not the probe) and the
               # freecadcmd this tree was built with, like the tests run.
               "ATECH_SANDBOX_ISOLATION": "bwrap"}
        if os.environ.get("ATECH_FREECADCMD"):
            env["ATECH_FREECADCMD"] = os.environ["ATECH_FREECADCMD"]
        env.update(extra or {})
        out = subprocess.run([sys.executable, "-I", DOCTOR] + list(args),
                             capture_output=True, text=True, env=env,
                             cwd=self.tmp, timeout=120)
        return out

    def test_json(self):
        out = self.run_doctor("--json")
        data = json.loads(out.stdout)
        self.assertEqual(data["exit"], out.returncode, out.stderr)
        self.assertEqual(out.returncode, 1)
        self.assertEqual(data["schema"], 1)
        self.assertEqual(data["product"], "Prompt2Product")
        self.assertEqual(data["engine"], "claude")
        by = {c["id"]: c for c in data["checks"]}
        self.assertEqual(by["engine"]["state"], "MISSING")
        self.assertEqual(by["signin"]["state"], "SKIPPED")
        self.assertEqual([c["title"] for c in data["checks"][:4]],
                         ["AI engine", "Signed in", "FreeCAD", "Design sandbox"])
        self.assertNotIn(MARK, out.stdout + out.stderr)
        self.assertNotIn(self.home, out.stdout)

    def test_text(self):
        out = self.run_doctor()
        self.assertEqual(out.returncode, 1, out.stderr)
        lines = out.stdout.splitlines()
        self.assertRegex(lines[0], r"^Prompt2Product \S+ setup check$")
        self.assertEqual(lines[0].count("Prompt2Product"), 1)
        self.assertTrue(lines[1].startswith("System: "))
        self.assertIn("  MISSING  AI engine          Claude Code is not installed", out.stdout)
        self.assertIn("           Fix: curl -fsSL https://claude.ai/install.sh | bash", out.stdout)
        self.assertRegex(lines[-1], r"^Required: [0-2] of 3 pass\.$")
        self.assertNotIn(MARK, out.stdout + out.stderr)
        # No line repeats the product name ("Claude Code 2.1.x (Claude Code)").
        for line in lines:
            self.assertLessEqual(line.count("Claude Code"), 1, line)

    def test_engine_option(self):
        out = self.run_doctor("--json", "--engine", "codex")
        data = json.loads(out.stdout)
        self.assertEqual(data["engine"], "codex")
        self.assertIn("Codex is not installed", data["checks"][0]["detail"])

    def test_help_and_usage_errors(self):
        out = self.run_doctor("--help")
        self.assertEqual(out.returncode, 0)
        self.assertIn("--json", out.stdout)
        out = self.run_doctor("--bogus")
        self.assertEqual(out.returncode, 64)
        self.assertIn("unrecognized arguments", out.stderr)
        out = self.run_doctor("--engine", "api")
        self.assertEqual(out.returncode, 64)

    def test_main_in_process(self):
        """main() returns the code instead of exiting (the package import)."""
        import contextlib
        import io
        sys.path.insert(0, os.path.dirname(HERE))
        from acadagent import doctor
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            self.assertEqual(doctor.main(["--nope"]), 64)
            self.assertEqual(doctor.main(["-h"]), 0)
        self.assertIn("usage: prompt2product --doctor", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
