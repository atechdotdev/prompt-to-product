"""R1702: a usage limit, a busy service and a lost session are named, and a
turn they stopped can be resumed without ending the design steps.

Pure: claude_cli.classify_failure / limit_reset and build.start_levels'
resume mark. The notices are covered by the panel's own offscreen tests.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from acadagent import build, claude_cli as cli   # noqa: E402


class Classes(unittest.TestCase):
    def test_usage_limits(self):
        for msg in ("You've hit your weekly limit",
                    "Claude AI usage limit reached|1796800000",
                    "5-hour limit reached ∙ resets 3pm",
                    "You've hit your session limit · resets 9:30pm (Europe/Stockholm)",
                    'API Error: 429 {"type":"error","error":{"type":"rate_limit_error"}}',
                    "stream error: unexpected status 429 Too Many Requests",
                    "You're out of extra usage · resets 4am"):
            self.assertEqual(cli.classify_failure(msg), cli.LIMIT, msg)

    def test_busy_service(self):
        for msg in ('API Error: 529 {"type":"error","error":{"type":"overloaded_error",'
                    '"message":"Overloaded"}}',
                    "API Error: 500 Internal server error",
                    "unexpected status 503 Service Unavailable"):
            self.assertEqual(cli.classify_failure(msg), cli.OVERLOADED, msg)

    def test_lost_session(self):
        msg = "No conversation found with session ID: 83ac9932-d5de"
        self.assertEqual(cli.classify_failure(msg), cli.SESSION)

    def test_the_old_classes_keep_their_answers(self):
        self.assertEqual(cli.classify_failure("cancelled"), cli.CANCELLED)
        self.assertEqual(cli.classify_failure("Not logged in · Please run /login"),
                         cli.AUTH)
        self.assertEqual(cli.classify_failure("Reached maximum budget ($3)"),
                         cli.BUDGET)
        self.assertEqual(cli.classify_failure("could not reach the Claude API"),
                         cli.OFFLINE)
        # sabotage: words that only look like a cause stay OTHER
        for msg in ("the agent exited with code 1", "model.py has a limiter part",
                    "wrote the load path", ""):
            self.assertEqual(cli.classify_failure(msg), cli.OTHER, msg)

    def test_a_dropped_connection_is_not_called_a_busy_service(self):
        msg = "API Error: Connection error. fetch failed ECONNRESET"
        self.assertEqual(cli.classify_failure(msg), cli.OFFLINE)

    def test_wait_and_resume(self):
        self.assertEqual(set(cli.WAIT_AND_RESUME),
                         {cli.LIMIT, cli.OVERLOADED, cli.OFFLINE})


class Reset(unittest.TestCase):
    def test_words(self):
        self.assertEqual(cli.limit_reset("5-hour limit reached ∙ resets 3pm"), "3pm")
        self.assertEqual(
            cli.limit_reset("You've hit your session limit · resets 9:30pm "
                            "(Europe/Stockholm). Upgrade for more."),
            "9:30pm (Europe/Stockholm)")
        self.assertEqual(cli.limit_reset("Your limit will reset at 3pm."), "3pm")

    def test_epoch(self):
        got = cli.limit_reset("Claude AI usage limit reached|1796800000",
                              now=1796790000)
        self.assertRegex(got, r"^\d\d:\d\d$")

    def test_says_nothing_when_the_message_does_not(self):
        self.assertEqual(cli.limit_reset("You've hit your weekly limit"), "")
        self.assertEqual(cli.limit_reset(""), "")
        self.assertEqual(cli.limit_reset(None), "")


class ResumeKeepsTheLadder(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="atech-r1702-")
        self.addCleanup(__import__("shutil").rmtree, self.ws, True)
        os.environ["ATECH_PROMPT_MODE"] = "quality"
        self.addCleanup(os.environ.pop, "ATECH_PROMPT_MODE", None)

    def _ladder(self):
        lv = build._levels()
        lv.write(self.ws, 1, None, None)
        with open(os.path.join(self.ws, build.SCRIPT), "w", encoding="utf-8") as fh:
            fh.write("# a design the agent had started\n")
        return lv

    def test_a_plain_resend_ends_the_ladder_as_before(self):
        lv = self._ladder()
        self.assertIsNotNone(lv.read(self.ws))
        ladder, _seed = build.start_levels(self.ws, "a desk lamp", True)
        self.assertIsNone(ladder)
        self.assertIsNone(lv.read(self.ws))

    def test_a_resumed_turn_keeps_it(self):
        lv = self._ladder()
        build.mark_resume(self.ws)
        ladder, seed = build.start_levels(self.ws, "a desk lamp", True)
        self.assertIsNotNone(ladder)
        self.assertIsNone(seed)
        self.assertIsNotNone(lv.read(self.ws))

    def test_the_mark_is_used_once(self):
        lv = self._ladder()
        build.mark_resume(self.ws)
        build.start_levels(self.ws, "a desk lamp", True)
        ladder, _seed = build.start_levels(self.ws, "now make it red", True)
        self.assertIsNone(ladder)
        self.assertIsNone(lv.read(self.ws))

    def test_a_design_step_turn_takes_the_mark_too(self):
        lv = self._ladder()
        build.mark_resume(self.ws)
        build.start_levels(self.ws, None, True)          # not a user turn
        ladder, _seed = build.start_levels(self.ws, "now make it red", True)
        self.assertIsNone(ladder, "a stale mark kept the ladder")
        self.assertIsNone(lv.read(self.ws))


if __name__ == "__main__":
    unittest.main()
