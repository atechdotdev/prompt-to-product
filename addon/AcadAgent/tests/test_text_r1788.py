"""R1788: the agent is told to put text on a product only where the person
indicated it or it obviously belongs. A hint, not a check.

Julius, 2026-12-11: "I think the agent should only add text on the product
if the user has asked for it". MEASURED that day: asked for "A robot that
follows my cat", the agent wrote "hi, cat!" on the chassis. Two design
steps listed lettering among the details to add, the style block had a
Lettering line that forbade only a brand name, and a line of text counted
toward the number of details the steps ask for.

Pure Python: the words the agent is given.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "acadagent")
KIT = os.path.join(APP, "agent_kit")
for p in (KIT, os.path.dirname(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import atech_levels as lv   # noqa: E402
import atech_style as S   # noqa: E402
import p2p_accept as A   # noqa: E402


def flat(x):
    return " ".join(" ".join(str(v) for v in x).split()) if isinstance(x, (tuple, list)) \
        else " ".join(str(x).split())


class Words(unittest.TestCase):
    def test_no_step_lists_lettering_among_the_details_to_add(self):
        said = 0
        for rows in (lv.LEVELS_NINE, lv.STAGES):
            for row in rows:
                text = flat(row).lower()
                self.assertNotIn("lettering", text, row[0])
                self.assertNotIn("emboss", text, row[0])
                said += "where the person indicated it or it obviously belongs" in text
        self.assertEqual(said, 2)

    def test_the_style_block_and_the_plain_prompt_say_no_text(self):
        from acadagent import build
        self.assertEqual(S.NO_BRAND, "text only if indicated or obvious")
        block = S.prompt_block({"preset": "retro"})
        line = [x for x in block.split("\n- ") if x.startswith("Lettering")][0]
        self.assertIn("text only if indicated or obvious", flat(line))
        asked = S.prompt_block({"preset": "retro", "personal": {"text": "Mia"}})
        self.assertIn('S.mark() gives "Mia"', flat(asked))
        self.assertNotIn(S.NO_BRAND, flat(asked))
        self.assertIn("text on it only where they indicated it or it obviously belongs",
                      flat(build.NO_BRAND_RULE))
        self.assertIn("no brand, logo or maker's name unless asked", flat(build.NO_BRAND_RULE))

    def test_the_helper_card_does_not_show_a_made_up_name(self):
        with open(os.path.join(KIT, "examples", "TRAPS.md"), encoding="utf-8") as fh:
            traps = fh.read()
        d5 = traps[traps.index("D5. Lettering"):traps.index("D6. ")]
        self.assertIn("only where the person indicated it or it obviously belongs",
                      " ".join(d5.split()))
        self.assertNotIn("ATECH", d5)


class NoCheck(unittest.TestCase):
    """Julius, later that day: "I am not sure hard checks like the text
    check you mentioned will work. A user could ask the agent to 'Add a
    friendly greeting on the front' ... it is enough to give a hint ... No
    need to runtime tests for it, this is a subjective feature of the
    product". A first version had ./check name any text that was not in
    the person's own words; it is gone."""

    def test_check_does_not_judge_the_text(self):
        self.assertFalse(hasattr(A, "unasked_texts"))
        self.assertFalse(hasattr(A, "text_lines"))
        with open(os.path.join(KIT, "check.py"), encoding="utf-8") as fh:
            self.assertNotIn("nobody asked for", fh.read())

    def test_text_is_not_counted_as_an_exterior_detail(self):
        import review
        code = 'a = cad.cut(a, b)\na = cad.text(a, "HI", at, n, 5)\na = det.text(a, "YO", at, n, 5)\n'
        self.assertEqual(review.detail_calls(code), {"cut": 1})
        self.assertNotIn("text", review.DETAIL_CALLS)


if __name__ == "__main__":
    unittest.main()
