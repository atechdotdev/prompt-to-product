"""R1535: what the agent can read about designs people rejected, and the
TRAPS entries on strength, sizes and meshes (R1500).

    cd addon/AcadAgent/tests && python3 -m unittest test_knowledge_r1535

  - agent_kit/reference/REJECTED.md is short, plain, free of machine paths,
    every numbered item tells the agent what to do, and prepare_workspace's
    reference copy puts it in <ws>/reference/
  - TRAPS.md ends with a "## Strength, sizes and meshes (R1500)" section of
    exactly R43, R44, R45; R44's size comments use the same MEASURE mark
    that ./check reads (the test runs check.py's own _measure_marks on them)
  - test_cadwf_r1280 reads only its own section now, and still fails when
    an entry of it is gone

Pure Python.
"""
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.dirname(HERE)
KIT = os.path.join(ADDON, "acadagent", "agent_kit")
sys.path.insert(0, HERE)
sys.path.insert(0, ADDON)

from acadagent import build  # noqa: E402

REJECTED = os.path.join(KIT, "reference", "REJECTED.md")
TRAPS = os.path.join(KIT, "examples", "TRAPS.md")
R1500 = "## Strength, sizes and meshes (R1500)"

#: the words a "do this" sentence of REJECTED.md starts with
DO_WORDS = ("close", "show", "let", "remove", "decide", "draw", "hold", "keep",
            "look", "compare", "build", "make", "put", "read", "use")
DASHES = ("\u2014", "\u2013")


def _plain_problems(text):
    """The dashes and machine paths found in a text, or []."""
    return [bad for bad in DASHES + ("/home/", "/Users/", "C:\\") if bad in text]


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _items(text):
    """{number: text} of the numbered items ("1. ..." up to the next blank
    line)."""
    out = {}
    for m in re.finditer(r"(?m)^(\d+)\. (.*?)(?=\n\s*\n|\Z)", text, re.S):
        out[int(m.group(1))] = " ".join(m.group(2).split())
    return out


def _says_what_to_do(item):
    """True when one sentence of the item is an instruction: it starts with
    a do-word, or with "If ...," and its main clause does."""
    for sentence in re.split(r"(?<=[.!])\s+", item):
        words = re.findall(r"[a-z']+", sentence.lower())
        if words and words[0] in DO_WORDS:
            return True
        if words and words[0] == "if" and "," in sentence:
            rest = re.findall(r"[a-z']+", sentence.split(",", 1)[1].lower())
            if rest and rest[0] in DO_WORDS:
                return True
    return False


def _no_instruction(text):
    """The numbers of the items that do not say what to do."""
    return sorted(n for n, item in _items(text).items() if not _says_what_to_do(item))


def _r1500(text):
    m = re.search(r"\n" + re.escape(R1500) + r".*?(?=\n## |\Z)", text, re.S)
    return m.group(0) if m else ""


def _entry(section, n):
    m = re.search(r"(?ms)^R%d\. .*?(?=^R\d+\. |\Z)" % n, section)
    return m.group(0) if m else ""


def _code_lines(entry):
    """The indented example lines of an entry that are code (NAME = ...)."""
    return [ln.strip() for ln in entry.splitlines()
            if re.match(r"^\s{8}[A-Z_][A-Z0-9_]* = ", ln)]


def _check_module():
    """agent_kit/check.py loaded as a module (its main() does not run)."""
    if KIT not in sys.path:
        sys.path.insert(0, KIT)
    spec = importlib.util.spec_from_file_location("atech_check_r1535",
                                                  os.path.join(KIT, "check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _marks(lines):
    res = {}
    _check_module()._measure_marks(res, "\n".join(lines) + "\n")
    return res.get("measure", [])


class Rejected(unittest.TestCase):

    def setUp(self):
        self.text = _read(REJECTED)

    def test_it_is_short_and_plain(self):
        self.assertLessEqual(len(self.text.splitlines()), 40)
        self.assertTrue(self.text.startswith("# Rejected on sight\n"))
        self.assertEqual(_plain_problems(self.text), [])
        # no names of files or modules the person would not know
        self.assertNotRegex(self.text, r"\b\w+\.py\b")

    def test_every_item_says_what_to_do(self):
        items = _items(self.text)
        self.assertEqual(sorted(items), list(range(1, 8)))
        self.assertEqual(_no_instruction(self.text), [])

    def test_an_item_without_its_instruction_is_caught(self):
        """Sabotage: item 1 keeps only what went wrong."""
        broken = self.text.replace(
            "Close the product around what it holds. Show only what the\n"
            "   person touches or looks at.", "Nobody liked it.")
        self.assertNotEqual(broken, self.text)
        self.assertEqual(_no_instruction(broken), [1])
        # and an "If ..., remove it." still counts as one
        self.assertTrue(_says_what_to_do("If you cannot say why, remove it."))
        self.assertFalse(_says_what_to_do("If you cannot say why, it is wrong."))

    def test_a_dash_or_a_home_path_is_caught(self):
        """Sabotage: the plain-text checks bite."""
        self.assertEqual(_plain_problems(self.text + "a tray \u2014 open"), ["\u2014"])
        self.assertEqual(_plain_problems(self.text + "see /home/someone/notes"), ["/home/"])

    def test_the_reference_copy_puts_it_in_the_workspace(self):
        ws = tempfile.mkdtemp(prefix="atech-r1535-ws-")
        self.addCleanup(shutil.rmtree, ws, True)
        written = build._copy_reference(ws)
        self.assertIn("reference/REJECTED.md", written)
        copy = os.path.join(ws, "reference", "REJECTED.md")
        self.assertEqual(_read(copy), self.text)
        self.assertEqual(os.stat(copy).st_mode & 0o777, 0o444)
        self.assertTrue(build.kit_reference("REJECTED.md"))
        # the catalogue is still copied beside it
        self.assertIn("reference/ATECH_PRODUCTS.md", written)


class Traps(unittest.TestCase):

    def setUp(self):
        self.text = _read(TRAPS)
        self.sec = _r1500(self.text)

    def test_the_section_is_there_with_exactly_r43_to_r45(self):
        self.assertTrue(self.sec, "no R1500 section in TRAPS.md")
        self.assertEqual(re.findall(r"(?m)^R(\d+)\. ", self.sec), ["43", "44", "45"])
        # in the file's own format: a bold first sentence, 4-space continuation
        for n in (43, 44, 45):
            entry = _entry(self.sec, n)
            self.assertRegex(entry, r"^R%d\. \*\*[^*]+\*\*" % n)
            for ln in entry.splitlines()[1:]:
                self.assertTrue(ln.startswith("    "), ln)
        # every R number in the file is used once
        numbers = re.findall(r"(?m)^R(\d+)\. ", self.text)
        self.assertEqual(len(numbers), len(set(numbers)))
        self.assertEqual(_plain_problems(self.sec), [])

    def test_r43_asks_for_a_strength_case(self):
        r43 = " ".join(_entry(self.sec, 43).split())
        for needle in ("fea.case(", "import atech_fea as fea", "reference/STRENGTH.md",
                       "hand number of R42", "NOTE STRENGTH", "It never blocks",
                       "shallower or moved, never removed"):
            self.assertIn(needle, r43, needle)

    def test_r44_says_where_sizes_came_from(self):
        r44 = _entry(self.sec, 44)
        for needle in ("from:", "MEASURE", "user (turn"):
            self.assertIn(needle, r44, needle)
        # R41's mark, not a new word for it
        self.assertNotRegex(r44.lower(), r"\bguess")
        self.assertIn("R41", r44)

    def test_r44s_example_is_what_check_lists(self):
        """R44 and ./check agree: check.py's own _measure_marks, run on R44's
        code lines, gives the battery line back and nothing else."""
        lines = _code_lines(_entry(self.sec, 44))
        self.assertEqual(len(lines), 4, lines)
        self.assertEqual(_marks(lines), ["the battery's length, assumed 65"])
        # every MEASURE example of R44 is one check.py reads
        for ln in lines:
            if "MEASURE" in ln:
                self.assertTrue(_marks([ln]), ln)

    def test_a_mark_check_cannot_read_is_caught(self):
        """Sabotage: a new word for the mark is a size ./check never lists."""
        lines = _code_lines(_entry(self.sec, 44))
        swapped = [ln.replace("# MEASURE:", "# GUESS:") for ln in lines]
        self.assertNotEqual(swapped, lines)
        self.assertEqual(_marks(swapped), [])

    def test_r45_names_the_mesh_calls(self):
        r45 = " ".join(_entry(self.sec, 45).split())
        self.assertIn("Never Mesh.difference, Mesh.union or Mesh.intersection.", r45)


class R1280Bound(unittest.TestCase):
    """test_cadwf_r1280 reads its own section only, and still bites."""

    def _run(self, path):
        import test_cadwf_r1280 as t
        old = t.TRAPS
        t.TRAPS = path
        try:
            case = t.Traps("test_the_printed_lessons_are_there")
            result = unittest.TestResult()
            case.run(result)
        finally:
            t.TRAPS = old
        return result

    def _copy(self, text):
        d = tempfile.mkdtemp(prefix="atech-r1535-traps-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "TRAPS.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_the_section_stops_at_the_next_heading(self):
        import test_cadwf_r1280 as t
        sec = t._section()
        self.assertTrue(sec)
        self.assertNotIn(R1500, sec)
        self.assertNotIn("R43. ", sec)
        self.assertEqual(re.findall(r"(?m)^R(\d+)\. ", sec),
                         [str(n) for n in range(33, 43)])
        # the old regex (to the end of the file) would have read R43..R45
        old = re.search(r"\n## From parts that were designed and printed \(R1280\).*",
                        _read(TRAPS), re.S).group(0)
        self.assertIn("43", re.findall(r"(?m)^R(\d+)\. ", old))

    def test_the_real_file_passes(self):
        result = self._run(TRAPS)
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)

    def test_r42_removed_still_fails(self):
        """Sabotage: R42 deleted from a temp copy (the R1500 section after it
        stays) fails test_the_printed_lessons_are_there."""
        text = _read(TRAPS)
        start = text.index("\nR42. ")
        end = text.index("\n## ", start)
        broken = text[:start] + text[end:]
        self.assertNotIn("R42. ", broken)
        self.assertIn(R1500, broken)
        result = self._run(self._copy(broken))
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(len(result.failures), 1, result.errors)

    def test_the_section_at_the_end_of_the_file_is_read_too(self):
        """\\Z: with no heading after it, the R1280 section still runs to the end."""
        text = _read(TRAPS)
        result = self._run(self._copy(text[:text.index("\n" + R1500)] + "\n"))
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)


if __name__ == "__main__":
    unittest.main()
