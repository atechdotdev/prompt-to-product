"""R1350: whoever reads a check result knows CHECK UNFINISHED.

docs/BUSY_COMPUTER.md. The agent is told what UNFINISHED means and that
./check may take 600 s; the CLI's shell gives a command those 600 s even
when the agent does not ask; the broker's client, the crash texts and the
eval harness never call a busy computer a heavy build.

Plain Python, no FreeCAD.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from acadagent import check_broker, claude_cli, sandbox  # noqa: E402


class Agent(unittest.TestCase):
    def test_the_prompts_name_unfinished_and_the_timeout(self):
        with open(os.path.join(os.path.dirname(HERE), "acadagent", "build.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertEqual(src.count("(CHECK UNFINISHED: the computer was busy - run it again"), 2)
        self.assertEqual(src.count("give the Bash call timeout 600000)"), 2)

    def test_the_cli_shell_gives_a_command_ten_minutes(self):
        saved = dict(os.environ)
        try:
            os.environ.pop("BASH_DEFAULT_TIMEOUT_MS", None)
            os.environ["BASH_MAX_TIMEOUT_MS"] = "120000"
            env = claude_cli._child_env()
            self.assertEqual(env["BASH_DEFAULT_TIMEOUT_MS"], "600000")
            self.assertEqual(env["BASH_MAX_TIMEOUT_MS"], "600000")
            os.environ["BASH_MAX_TIMEOUT_MS"] = "900000"        # the person's own
            self.assertEqual(claude_cli._child_env()["BASH_MAX_TIMEOUT_MS"], "900000")
        finally:
            os.environ.clear()
            os.environ.update(saved)

    def test_the_check_fits_in_the_cli_shell(self):
        self.assertLess((sandbox.CHECK_PATIENCE_S + sandbox.CHECK_HARD_AFTER_S + 5) * 1000,
                        claude_cli.BASH_TIMEOUT_MS)


class Texts(unittest.TestCase):
    def test_the_broker_client_waiting_too_long_is_unfinished(self):
        text = check_broker.client_script("/tmp/ws", 650)
        self.assertIn("CHECK UNFINISHED: the computer is busy - no answer", text)
        self.assertIn("exit 4", text)

    def test_death_texts_never_say_lighter(self):
        for rc in (-9, -11, -24, -6, 3, 124):
            self.assertNotIn("lighter", sandbox.death_text(rc, 180))
            self.assertNotIn("wall clock", sandbox.death_text(rc, 180))


if __name__ == "__main__":
    unittest.main()
