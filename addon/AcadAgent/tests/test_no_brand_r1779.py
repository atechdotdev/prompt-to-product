"""R1779: what a person makes carries no maker's name unless they ask.

Julius, 9 December 2026, of a robot Prompt2Product made for him with
"atech" debossed on its shell: "We do not want this to be the default.
This program will be used by consumers and other non-atech people, they do
not want 'Atech' on what they make by default."

The name reached products four ways, and each is held here:

  * the style block's Lettering line ended 'the front mark is
    S.mark("ATECH")';
  * S.mark() fell back to "ATECH" when the owner gave no text;
  * 52 of the kit's 64 examples (what the agent forks and copies from)
    lettered it on the product: 56 debossed "ATECH", and 21 model plates
    began with it ("ATECH CL-1");
  * the reference sheet's recipes listed '"ATECH" debossed on ...' as a
    detail, and the refinement level asked for "lettering and the logo".

Pure python (no FreeCAD): cad.text("") adding nothing is in
fc_atech_detail.py (t_text).
"""
import ast
import glob
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
sys.path.insert(0, ADDON)
sys.path.insert(0, KIT)

import atech_levels as lv  # noqa: E402
import atech_style as S  # noqa: E402
from acadagent import build  # noqa: E402

#: the maker's name as lettering: the bare word, any case, not part of an
#: identifier (atech_cad, ATECH_PRODUCTS.md, AtechRole) or of "Atech
#: modules / hardware / board" in prose
NAME = re.compile(r"(?<![A-Za-z_])atech(?![A-Za-z_])", re.I)
TEXT_CALLS = ("text", "ring_text", "makeWireString")


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def lettering(src):
    """Every string a script hands to a lettering call, with its line."""
    out = []
    for n in ast.walk(ast.parse(src)):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        if name not in TEXT_CALLS:
            continue
        for a in list(n.args) + [k.value for k in n.keywords]:
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                out.append((n.lineno, a.value))
    return out


class Examples(unittest.TestCase):
    """What the agent forks: no example letters the maker's name."""

    def files(self):
        got = sorted(glob.glob(os.path.join(KIT, "examples", "*.py"))
                     + glob.glob(os.path.join(KIT, "starters", "*.py"))
                     + [os.path.join(KIT, "hw_example.py")])
        self.assertGreater(len(got), 60)
        return got

    def test_no_example_letters_the_name(self):
        seen = 0
        for p in self.files():
            src = _read(p)
            for line, text in lettering(src):
                seen += 1
                with self.subTest(example=os.path.basename(p), line=line):
                    self.assertIsNone(NAME.search(text), text)
        self.assertGreater(seen, 100)          # the scan does find lettering

    def test_no_example_lists_the_name_as_a_detail(self):
        for p in self.files():
            src = _read(p)
            with self.subTest(example=os.path.basename(p)):
                # '"ATECH" on the tail', '"ATECH CL-1" under the base'
                self.assertNotRegex(src, r'["\']ATECH\b')
                # 'ATECH on the chin', 'STEEP / ATECH lettering' in prose
                self.assertNotRegex(src, r'\bATECH (on|under|low|between|and|lettering|wordmark)\b')

    def test_the_scan_finds_a_name(self):
        bad = 'shell = cad.text(shell, "Atech", (0, 0, 0), (0, 0, 1), 5)\n'
        self.assertEqual([t for _, t in lettering(bad) if NAME.search(t)], ["Atech"])
        self.assertTrue(NAME.search("ATECH CL-1"))
        self.assertIsNone(NAME.search("atech_cad"))

    def test_the_reference_sheet_lists_no_name(self):
        ref = _read(os.path.join(KIT, "reference", "ATECH_PRODUCTS.md"))
        self.assertNotIn('"ATECH"', ref)
        self.assertNotRegex(ref, r"(?i)\bbrand badge\b|\bwordmark\b|\bthe logo\b")


class Mark(unittest.TestCase):
    """S.mark(): the owner's text, never the maker's."""

    def test_no_text_no_mark(self):
        for d in (None, {"preset": "retro"}, {"preset": "bubbly", "personal": {"text": ""}}):
            with self.subTest(style=d):
                st = S.Style(S.normalize(d) if d else None)
                self.assertEqual(st.mark(), "")
                self.assertEqual(st.mark(None), "")
                self.assertEqual(st.mark(""), "")

    def test_the_owners_text_in_the_styles_case(self):
        st = S.Style(S.normalize({"preset": "bubbly", "personal": {"text": "Mia"}}))
        self.assertEqual(st.mark(), "mia")                # bubbly: lower case
        self.assertEqual(st.mark("anything"), "mia")      # the owner's text wins
        st = S.Style(S.normalize({"preset": "retro", "personal": {"text": "Mia"}}))
        self.assertEqual(st.mark(), "MIA")

    def test_a_default_is_the_callers_own_word(self):
        st = S.Style(S.normalize({"preset": "retro"}))
        self.assertEqual(st.mark("on air"), "ON AIR")

    def test_the_fallback_style_has_no_name_either(self):
        src = _read(os.path.join(KIT, "atech_look.py"))
        m = re.search(r"    def mark\(self, default=([^)]*)\):\n        return ([^\n]+)\n", src)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), '""')
        self.assertNotIn("ATECH", m.group(2))

    def test_no_helper_names_the_name_as_a_default(self):
        for name in ("atech_style.py", "atech_look.py", "atech_detail.py", "atech_cad.py",
                     "atech_form.py", "atech_levels.py"):
            src = _read(os.path.join(KIT, name))
            with self.subTest(kit=name):
                self.assertNotRegex(src, r'["\']ATECH["\']')


class Instructions(unittest.TestCase):
    """What the agent is told."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nobrand-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_the_style_block_asks_for_no_name(self):
        for pid in S.PRESET_IDS:
            with self.subTest(preset=pid):
                t = S.prompt_block({"preset": pid})
                line = [x for x in t.split("\n- ") if x.startswith("Lettering")][0]
                self.assertIn(S.NO_BRAND, " ".join(line.split()))
                self.assertNotIn("mark", line)
                self.assertIsNone(NAME.search(t), t)

    def test_with_the_owners_text_it_asks_for_that(self):
        t = S.prompt_block({"preset": "retro", "personal": {"text": "Mia"}})
        flat = " ".join(t.split())
        self.assertIn('the front mark S.mark() gives "Mia"', flat)
        self.assertNotIn(S.NO_BRAND, flat)
        self.assertIsNone(NAME.search(t), t)

    def test_the_line_is_no_longer_than_the_one_it_replaced(self):
        # the prompt has a size budget (R601); the old words were
        # 'the front mark is S.mark("ATECH")'
        self.assertLessEqual(len(S.NO_BRAND), len('the front mark is S.mark("ATECH")'))

    def test_no_level_or_stage_asks_for_a_logo(self):
        for rows in (lv.LEVELS_NINE, lv.STAGES):
            for row in rows:
                text = " ".join(str(x) for x in row)
                with self.subTest(step=row[0]):
                    self.assertNotIn("logo", text.lower())
        said = [r[0] for rows in (lv.LEVELS_NINE, lv.STAGES) for r in rows
                if "where the person indicated it or it obviously belongs"
                in " ".join(" ".join(str(x) for x in r).split())]
        self.assertEqual(len(said), 2, said)       # the refinement level and the last stage
        # R1788: and neither invites lettering as a detail to add
        for rows in (lv.LEVELS_NINE, lv.STAGES):
            for row in rows:
                self.assertNotIn("lettering", " ".join(str(x) for x in row).lower(), row[0])

    def prompt(self, style=None):
        ws = os.path.join(self.tmp, "ws")
        shutil.rmtree(ws, ignore_errors=True)
        os.makedirs(ws)
        if style:
            S.save(ws, style)
        old = os.environ.get("ATECH_PROMPT_OFF")
        os.environ["ATECH_PROMPT_OFF"] = "levels"
        try:
            return build.system_prompt(ws, request="a toy car", atech=True)
        finally:
            if old is None:
                os.environ.pop("ATECH_PROMPT_OFF", None)
            else:
                os.environ["ATECH_PROMPT_OFF"] = old

    def test_without_a_style_the_prompt_says_it_itself(self):
        plain = self.prompt()
        self.assertIn(build.NO_BRAND_RULE, plain)
        self.assertIn("no brand, logo or maker's name unless asked",
                      " ".join(build.NO_BRAND_RULE.split()))
        styled = self.prompt({"preset": "retro"})
        self.assertNotIn(build.NO_BRAND_RULE, styled)      # the block's Lettering line says it
        self.assertIn(S.NO_BRAND, " ".join(styled.split()))

    def test_no_prompt_tells_the_agent_to_letter_the_name(self):
        for t in (self.prompt(), self.prompt({"preset": "retro"}),
                  self.prompt({"preset": "bubbly", "personal": {"text": "Mia"}})):
            self.assertNotRegex(t, r'["\']ATECH["\']')
            self.assertNotRegex(t, r"S\.mark\([\"']")


if __name__ == "__main__":
    unittest.main()
